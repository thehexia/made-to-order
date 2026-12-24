"""The factory's deterministic parts, shared by the skills and the status pane.

    factory.py stage     every feature, where it stands, and its cards, as JSON
    factory.py lint      what is wrong with each feature's files; exit status 1 if anything
    factory.py archive   archive this worktree's change, once every task in it is done
    factory.py verify    run the repository's own checks, and record a pass for the committed code

A feature is an OpenSpec change. In a worktree at .claude/worktrees/<name> it is the change called <name>.
"""
import json
import pathlib
import re
import subprocess
import sys

KEY = r"[A-Z][A-Z0-9]*-\d+"
TASK = re.compile(r"^\s*[-*] \[([^\]\n]*)\]\s*(\d+(?:\.\d+)+)?", re.M)
EPIC = re.compile(rf"^\W*Epic:\W*({KEY})", re.M)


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


def is_done(box):
    return box.strip().lower() == "x"


def groups(tasks):
    """Each `## ` section of tasks.md that holds tasks, or is numbered like a task group."""
    for section in re.split(r"^(?=## )", tasks, flags=re.M):
        heading = section.split("\n", 1)[0]
        boxes = TASK.findall(section)
        if not heading.startswith("## ") or not (boxes or re.match(r"## \d+\.", heading)):
            continue
        key = re.search(rf"^\s*Jira:\s*({KEY})", section, re.M)
        depends = re.search(r"^[ \t]*Depends:[ \t]*(.*)$", section, re.M)
        if depends:
            text = depends[1].strip()
            depends = [] if text.lower() == "none" else [k.strip() for k in text.split(",") if k.strip()]
        yield {
            "group": heading[3:].strip(),
            "key": key[1] if key else "",
            "depends": depends,
            "done": sum(is_done(box) for box, _ in boxes),
            "total": len(boxes),
            "ids": [i for _, i in boxes if i],
        }


def stage(folder, found):
    has_specs = any((folder / "specs").glob("**/*.md"))
    skips_specs = re.search(r"^skip_specs:\s*true\b", read(folder / ".openspec.yaml") or "", re.M)
    if not (folder / "proposal.md").is_file() or not (has_specs or skips_specs) or not (folder / "tasks.md").is_file():
        return "propose"
    with_tasks = [g for g in found if g["total"]]
    return "build" if with_tasks and all(g["key"] for g in with_tasks) else "cards"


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


def lint(proposal, tasks, found, at, project):
    """(file, problem) pairs for what OpenSpec's own validation does not cover."""
    if at != "propose" and not EPIC.search(proposal):
        yield "proposal.md", "no `Epic: KEY-123` line"
    # Checked until there are cards, so features already under way are not held up.
    if at == "cards" and not any(g["key"] for g in found):
        for section in ("Decisions", "Assumptions"):
            if not re.search(rf"^## {section}\s*\n\s*[^\s#]", proposal, re.M):
                yield "proposal.md", f"no `## {section}` section; were the user's questions asked?"
    if TASK.search(re.split(r"^## ", tasks, maxsplit=1, flags=re.M)[0]):
        yield "tasks.md", "tasks outside any `## ` group, so no card would include them"

    seen = set()
    for group in found:
        if not group["total"]:
            yield "tasks.md", f"group has no tasks: {group['group']}"
        for task in group["ids"]:
            if task in seen:
                yield "tasks.md", f"task ID used twice: {task}"
            seen.add(task)

    carded = [g for g in found if g["key"]]
    keys = [g["key"] for g in carded]
    for key in sorted({k for k in keys if keys.count(k) > 1}):
        yield "tasks.md", f"card key on more than one group: {key}"
    for card in carded:
        if project and card["key"].rsplit("-", 1)[0] != project:
            yield "tasks.md", f"{card['key']} is not in Jira project {project}"
        # A finished group no longer needs placing in the order.
        if card["depends"] is None and card["done"] < card["total"]:
            yield "tasks.md", f"{card['key']} has no `Depends:` line (card keys, or `none`)"
        for other in card["depends"] or []:
            if other not in keys:
                yield "tasks.md", f"{card['key']} depends on {other}, which is not a card here"
    loop = cycle({c["key"]: c["depends"] or [] for c in carded})
    if loop:
        yield "tasks.md", "dependency cycle: " + " -> ".join(loop)


def is_worktree(root):
    return root.parent.name == "worktrees" and root.parent.parent.name == ".claude"


def written(folder):
    """The planning files that exist so far, in the order OpenSpec writes them."""
    has = {"proposal": (folder / "proposal.md").is_file(), "specs": any((folder / "specs").glob("**/*.md")),
           "design": (folder / "design.md").is_file(), "tasks": (folder / "tasks.md").is_file()}
    return [name for name, there in has.items() if there]


def changes(root):
    """(name, folder, archived) for the worktree's own change, or for every active one outside a worktree."""
    home = root / "openspec" / "changes"
    if is_worktree(root):
        if (home / root.name).is_dir():
            return [(root.name, home / root.name, False)]
        old = sorted(d for d in (home / "archive").glob("*") if re.fullmatch(rf"\d{{4}}-\d\d-\d\d-{re.escape(root.name)}", d.name))
        return [(root.name, old[-1], True)] if old else []
    return [(d.name, d, False) for d in sorted(home.glob("*")) if d.is_dir() and d.name != "archive"]


def features_in(base, root, project):
    branch = run(root, "git", "branch", "--show-current")[1].strip()
    where = "" if root == base else root.relative_to(base).as_posix()
    known = changes(root)
    # /factory:feature makes the worktree before OpenSpec makes the change.
    if not known and is_worktree(root) and branch == f"spec/{root.name}" and (root / "openspec" / "config.yaml").is_file():
        yield {"feature": root.name, "worktree": where, "branch": branch, "epic": "", "stage": "propose", "written": [],
               "archived": False, "cards": [], "problems": []}
    for name, folder, archived in known:
        proposal, tasks = read(folder / "proposal.md") or "", read(folder / "tasks.md") or ""
        found = list(groups(tasks))
        epic = EPIC.search(proposal)
        at = stage(folder, found)
        path = folder.relative_to(base).as_posix()
        yield {
            "feature": name,
            "worktree": where,
            "branch": branch,
            "epic": epic[1] if epic else "",
            "stage": at,
            "written": written(folder),
            "archived": archived,
            "cards": [{k: g[k] for k in ("key", "group", "depends", "done", "total")} for g in found if g["key"]],
            "problems": [f"{path}/{file}: {text}" for file, text in lint(proposal, tasks, found, at, project)],
        }


def factory_root(cwd):
    return next((d for d in (cwd, *cwd.parents) if (d / ".factory.json").is_file()), None)


def run(root, *argv):
    """(exit status, stdout) of a command; the status is None if it could not be run."""
    try:
        ran = subprocess.run(argv, cwd=root, text=True, capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None, ""
    return ran.returncode, ran.stdout


def validate(root, name):
    """Problems OpenSpec itself finds in an active change."""
    code, out = run(root, "openspec", "validate", name, "--type", "change", "--json", "--no-interactive")
    if code is None:
        return ["could not run `openspec`; is it installed?"]
    try:
        issues = [i for item in json.loads(out)["items"] for i in item["issues"] if i.get("level") == "ERROR"]
    except (ValueError, KeyError, TypeError, AttributeError):
        return [f"{name}: `openspec validate` gave no usable result"]
    found = [f"{name}: {i.get('path', '')}: {i.get('message', '')}" for i in issues]
    return found or ([f"{name}: `openspec validate` failed"] if code else [])


def archive(root):
    """Archives the change when its work is finished here. Not being ready is normal, so it says why and succeeds."""
    found = list(features_in(root, root, None))
    if len(found) != 1:
        print("Run this inside the feature's worktree.", file=sys.stderr)
        return 2
    (feature,) = found
    name = feature["feature"]
    branch = run(root, "git", "branch", "--show-current")[1].strip()
    # OpenSpec archives unfinished changes too when told not to ask, so the check is here.
    tasks = list(groups(read(root / "openspec" / "changes" / name / "tasks.md") or ""))
    why = None
    if feature["archived"]:
        why = "it already is"
    elif feature["stage"] != "build":
        why = f"it is still at {feature['stage']}"
    elif any(g["done"] < g["total"] for g in tasks):
        why = "tasks are unfinished on this branch"
    elif not any(k and branch.startswith(f"{k}-") for k in [feature["epic"], *(c["key"] for c in feature["cards"])]):
        why = "this is not a card or Epic branch"
    if why:
        print(f"Not archiving {name}: {why}.")
        return 0
    code, out = run(root, "openspec", "archive", name, "--yes", "--json")
    try:
        result = json.loads(out)["archive"]
        done = result["archivedAs"]
    except (ValueError, KeyError, TypeError):
        print(f"`openspec archive` failed ({code}):\n{out}", file=sys.stderr)
        return 1
    print(f"Archived {name}. Stage and commit exactly these:\n"
          f"openspec/changes/{name} openspec/changes/archive/{done}{' openspec/specs' if result.get('specsUpdated') else ''}")
    return 0


def git(root, *argv):
    code, out = run(root, "git", *argv)
    return out.strip() if code == 0 else None


def verify(root):
    """Runs the `verify` commands in order, up to the first failure. gate.py wants a recorded pass before a push or PR."""
    if not load_json(root / ".factory.json"):
        print(".factory.json is not a JSON object.", file=sys.stderr)
        return 2
    checks = load_json(root / ".factory.json").get("verify") or []
    if not isinstance(checks, list) or not all(isinstance(c, str) and c.strip() for c in checks):
        print('`verify` in .factory.json must be a list of commands, such as ["npm test"].', file=sys.stderr)
        return 2
    if not checks:
        print("No `verify` commands in .factory.json, so nothing was checked.")
        return 0

    def committed():
        """The tree of HEAD, or None while the files differ from it."""
        return git(root, "rev-parse", "HEAD^{tree}") if git(root, "status", "--porcelain") == "" else None

    before = committed()
    place = git(root, "rev-parse", "--git-path", "factory-verified")
    record = root / place if place else None
    if before and record and (read(record) or "").strip() == before:
        print("VERIFIED: these checks already passed for exactly this code.")
        return 0
    for n, command in enumerate(checks, 1):
        print(f"== {n}/{len(checks)}: {command}", flush=True)
        code = subprocess.run(command, shell=True, cwd=root, stdin=subprocess.DEVNULL, stderr=subprocess.STDOUT).returncode
        if code:
            print(f"FAILED: `{command}` exited with {code}." + (" Later checks did not run." if n < len(checks) else ""))
            return 1
    if not before or not record:
        print("PASSED, BUT NOT RECORDED: there are uncommitted changes. Commit them, then run this again before pushing.")
    elif committed() != before:
        print("PASSED, BUT NOT RECORDED: the code changed while the checks ran. See `git status`.")
    else:
        try:
            record.write_text(before + "\n", encoding="utf-8")
        except OSError as error:
            print(f"PASSED, BUT NOT RECORDED: cannot save the record, perhaps because of a sandbox ({error}).")
            return 0
        print("VERIFIED: all checks passed for the committed code.")
    return 0


def features(cwd):
    """From the main checkout the features live in worktrees; inside one, there are none below it."""
    base = factory_root(cwd)
    if base is None:
        return None
    project = load_json(base / ".factory.json").get("jiraProject")
    trees = sorted(d for d in (base / ".claude" / "worktrees").glob("*") if d.is_dir())
    return [f for root in trees or [base] for f in features_in(base, root, project)]


def main(argv):
    if len(argv) != 1 or argv[0] not in ("stage", "lint", "archive", "verify"):
        print("usage: factory.py stage|lint|archive|verify", file=sys.stderr)
        return 2
    cwd = pathlib.Path.cwd().resolve()
    base = factory_root(cwd)
    if base is None:
        print("No .factory.json here. Run /factory:setup.", file=sys.stderr)
        return 2
    if argv == ["archive"]:
        return archive(base)
    if argv == ["verify"]:
        return verify(base)
    found = features(cwd)
    if argv == ["stage"]:
        print(json.dumps({"features": found}, indent=2))
        return 0
    problems = [p for f in found for p in f["problems"]]
    for f in found:
        if not f["archived"] and f["stage"] != "propose":
            problems += validate(base / f["worktree"], f["feature"])
    print("\n".join(problems) or "No problems.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
