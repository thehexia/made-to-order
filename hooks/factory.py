"""The factory's deterministic parts, shared by the skills and the status pane. Reads files, writes nothing.

    factory.py stage   every feature, where it stands, and its cards, as JSON
    factory.py lint    what is wrong with each feature's files; exit status 1 if anything
"""
import json
import pathlib
import re
import sys

KEY = r"[A-Z][A-Z0-9]*-\d+"
TASK = re.compile(r"^\s*- \[([ xX])\]\s*(T\d+)?", re.M)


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
        "cards": [{k: p[k] for k in ("key", "phase", "depends", "done", "total")} for p in found if p["key"]],
        "problems": [f"{where}/{name}: {text}" for name, text in lint(spec, found, at, project)],
    }


def features(cwd):
    """From the main checkout the features live in worktrees; inside one, there are none below it."""
    base = next((d for d in (cwd, *cwd.parents) if (d / ".factory.json").is_file()), None)
    if base is None:
        return None
    project = load_json(base / ".factory.json").get("jiraProject")
    trees = sorted(d for d in (base / ".claude" / "worktrees").glob("*") if d.is_dir())
    return [f for f in (feature(base, root, project) for root in trees or [base]) if f]


def main(argv):
    if argv not in (["stage"], ["lint"]):
        print("usage: factory.py stage|lint", file=sys.stderr)
        return 2
    found = features(pathlib.Path.cwd().resolve())
    if found is None:
        print("No .factory.json here. Run /factory:setup.", file=sys.stderr)
        return 2
    if argv == ["stage"]:
        print(json.dumps({"features": found}, indent=2))
        return 0
    problems = [p for f in found for p in f["problems"]]
    print("\n".join(problems) or "No problems.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
