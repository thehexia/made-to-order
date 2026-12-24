"""The factory's deterministic parts, shared by the skills and the status pane.
Only `approve` and `complete` write, and only the Status line of spec.md.

    factory.py stage   every feature, where it stands, and its cards, as JSON
    factory.py lint      what is wrong with each feature's files; exit status 1 if anything
    factory.py approve   Draft -> Approved, once clarify is behind the current feature
    factory.py complete  -> Complete, on the branch of the last card to get a pull request
"""
import json
import pathlib
import re
import subprocess
import sys

KEY = r"[A-Z][A-Z0-9]*-\d+"
TASK = re.compile(r"^\s*- \[([ xX])\]\s*(T\d+)?", re.M)
STATUS = re.compile(r"^(\*\*Status\*\*:[ \t]*)([^\r\n]*)", re.M)


def read(path):
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def load_json(path):
    try:
        value = json.loads(read(path) or "")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def feature_dir(root):
    """The folder Spec Kit points at, or else the last one under specs/."""
    pointed = load_json(root / ".specify" / "feature.json").get("feature_directory")
    if isinstance(pointed, str) and pointed:
        return root / pointed
    found = sorted(d for d in (root / "specs").glob("*") if d.is_dir())
    return found[-1] if found else None


def phases(tasks):
    """Each `## ` section of tasks.md that holds tasks, or is headed as a phase."""
    for section in re.split(r"^(?=## )", tasks, flags=re.M):
        heading = section.split("\n", 1)[0]
        if not heading.startswith("## "):
            continue
        boxes = TASK.findall(section)
        if not boxes and not heading.startswith("## Phase"):
            continue
        key = re.search(rf"^\s*Jira:\s*({KEY})", section, re.M)
        depends = re.search(r"^[ \t]*Depends:[ \t]*(.*)$", section, re.M)
        if depends:
            text = depends[1].strip()
            depends = [] if text.lower() == "none" else [k.strip() for k in text.split(",") if k.strip()]
        yield {
            "phase": heading[3:].strip(),
            "key": key[1] if key else "",
            "depends": depends,
            "done": sum(mark != " " for mark, _ in boxes),
            "total": len(boxes),
            "ids": [i for _, i in boxes if i],
        }


def stage(folder, found):
    done = load_json(folder / "factory.json").get("done")
    done = done if isinstance(done, list) else []
    if not (folder / "plan.md").is_file():
        return "plan" if "clarify" in done else "clarify"
    if not (folder / "tasks.md").is_file():
        return "tasks"
    if "analyze" not in done:
        return "analyze"
    with_tasks = [p for p in found if p["total"]]
    return "build" if with_tasks and all(p["key"] for p in with_tasks) else "cards"


def status_of(spec):
    found = STATUS.search(spec)
    return found[2].strip() if found else ""


def cycle(graph):
    """One dependency loop as a list of keys, or None."""
    clear = set()

    def walk(key, trail):
        if key in trail:
            return trail[trail.index(key):] + [key]
        if key in clear:
            return None
        for other in graph.get(key, []):
            loop = walk(other, trail + [key])
            if loop:
                return loop
        clear.add(key)
        return None

    return next(filter(None, (walk(k, []) for k in graph)), None)


def lint(spec, found, at, project):
    """(file, problem) pairs that are wrong for a feature at this stage."""
    epic = re.search(rf"^\W*Epic:\W*({KEY})", spec, re.M)
    if not epic:
        yield "spec.md", "no `Epic: KEY-123` line"
    if at != "clarify" and "[NEEDS CLARIFICATION" in spec:
        yield "spec.md", "unresolved [NEEDS CLARIFICATION] marker"
    finished = bool(found) and all(p["done"] == p["total"] for p in found)
    if at != "clarify" and status_of(spec) == "Draft" and not finished:
        yield "spec.md", "still Draft after clarify (run `factory.py approve`)"

    seen = set()
    for phase in found:
        if not phase["total"]:
            yield "tasks.md", f"phase has no tasks: {phase['phase']}"
        for task in phase["ids"]:
            if task in seen:
                yield "tasks.md", f"task ID used twice: {task}"
            seen.add(task)

    carded = [p for p in found if p["key"]]
    keys = [p["key"] for p in carded]
    for key in sorted({k for k in keys if keys.count(k) > 1}):
        yield "tasks.md", f"card key on more than one phase: {key}"
    for card in carded:
        if project and card["key"].rsplit("-", 1)[0] != project:
            yield "tasks.md", f"{card['key']} is not in Jira project {project}"
        # A finished phase no longer needs placing in the order.
        if card["depends"] is None and card["done"] < card["total"]:
            yield "tasks.md", f"{card['key']} has no `Depends:` line (card keys, or `none`)"
        for other in card["depends"] or []:
            if other not in keys:
                yield "tasks.md", f"{card['key']} depends on {other}, which is not a card here"
    loop = cycle({c["key"]: c["depends"] or [] for c in carded})
    if loop:
        yield "tasks.md", "dependency cycle: " + " -> ".join(loop)


def feature(base, root, project):
    folder = feature_dir(root)
    spec = read(folder / "spec.md") if folder else None
    if spec is None:
        return None
    found = list(phases(read(folder / "tasks.md") or ""))
    at = stage(folder, found)
    epic = re.search(rf"^\W*Epic:\W*({KEY})", spec, re.M)
    where = folder.relative_to(base).as_posix() if folder.is_relative_to(base) else str(folder)
    return {
        "feature": folder.name,
        "worktree": "" if root == base else root.relative_to(base).as_posix(),
        "epic": epic[1] if epic else "",
        "stage": at,
        "status": status_of(spec),
        "cards": [{k: p[k] for k in ("key", "phase", "depends", "done", "total")} for p in found if p["key"]],
        "problems": [f"{where}/{name}: {text}" for name, text in lint(spec, found, at, project)],
    }


def factory_root(cwd):
    return next((d for d in (cwd, *cwd.parents) if (d / ".factory.json").is_file()), None)


def output(root, *argv):
    """A command's stdout, or None if it could not be run or failed."""
    try:
        ran = subprocess.run(argv, cwd=root, text=True, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return ran.stdout if ran.returncode == 0 else None


def not_last_card(root, keys):
    """Why this branch is not the last card to get a pull request, or None if it is."""
    branch = (output(root, "git", "branch", "--show-current") or "").strip()
    mine = [k for k in keys if branch.startswith(f"{k}-")]
    if not mine:
        return "not on a card branch"
    listed = output(root, "gh", "pr", "list", "--state", "all", "--limit", "100", "--json", "headRefName,state")
    if listed is None:
        return "could not list pull requests"
    heads = [p["headRefName"] for p in json.loads(listed) if p["state"] in ("OPEN", "MERGED")]
    waiting = [k for k in keys if k not in mine and not any(h.startswith(f"{k}-") for h in heads)]
    return f"cards without a pull request: {', '.join(waiting)}" if waiting else None


def set_status(root, command):
    """Moves the current feature's spec on. Doing nothing is normal, so it says why and succeeds."""
    folder = feature_dir(root)
    path = folder / "spec.md" if folder else None
    try:
        spec = path.read_bytes().decode("utf-8") if path else None
    except (OSError, UnicodeDecodeError):
        spec = None
    if spec is None or not STATUS.search(spec):
        print("No spec with a `**Status**:` line here. Nothing changed.")
        return
    now = status_of(spec)
    found = list(phases(read(folder / "tasks.md") or ""))
    new, why = "Approved", None
    if command == "approve":
        if now != "Draft":
            why = f"status is {now}"
        elif stage(folder, found) == "clarify":
            why = "clarify is not done"
    else:
        new = "Complete"
        why = "status is Complete" if now == new else not_last_card(root, [p["key"] for p in found if p["key"]])
    if why:
        print(f"Status left as {now}: {why}.")
        return
    path.write_bytes(STATUS.sub(lambda m: m[1] + new, spec, count=1).encode("utf-8"))
    print(f"{path}: {now} -> {new}")


def features(cwd):
    """From the main checkout the features live in worktrees; inside one, there are none below it."""
    base = factory_root(cwd)
    if base is None:
        return None
    project = load_json(base / ".factory.json").get("jiraProject")
    trees = sorted(d for d in (base / ".claude" / "worktrees").glob("*") if d.is_dir())
    return [f for f in (feature(base, root, project) for root in trees or [base]) if f]


def main(argv):
    if len(argv) != 1 or argv[0] not in ("stage", "lint", "approve", "complete"):
        print("usage: factory.py stage|lint|approve|complete", file=sys.stderr)
        return 2
    cwd = pathlib.Path.cwd().resolve()
    found = features(cwd)
    if found is None:
        print("No .factory.json here. Run /factory:setup.", file=sys.stderr)
        return 2
    if argv[0] in ("approve", "complete"):
        root = factory_root(cwd)
        if any((root / ".claude" / "worktrees").glob("*/")):
            print("Run this inside the feature's worktree.", file=sys.stderr)
            return 2
        set_status(root, argv[0])
        return 0
    if argv == ["stage"]:
        print(json.dumps({"features": found}, indent=2))
        return 0
    problems = [p for f in found for p in f["problems"]]
    print("\n".join(problems) or "No problems.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
