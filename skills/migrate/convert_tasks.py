"""Rewrites Spec Kit tasks.md files as OpenSpec ones: phases become numbered groups, T001 becomes 1.1.

    convert_tasks.py specs/001-login:login ...    writes openspec/changes/login/tasks.md for each

Checkmarks, wording and `Jira:`/`Depends:` lines are kept. Existing files are never overwritten.
"""
import pathlib
import re
import sys

TASK = re.compile(r"^(\s*)- \[([ xX])\] (T\d+)((?: \[(?:P|US\d+)\])*) ", re.M)


def convert(text):
    parts = re.split(r"^(?=## )", text, flags=re.M)
    ids, group = {}, 0
    for n, part in enumerate(parts):
        if not part.startswith("## ") or not TASK.search(part):
            continue
        group += 1
        here = {}

        def renumber(m):
            here[m[3]] = f"{group}.{len(here) + 1}"
            return f"{m[1]}- [{m[2].lower()}] {here[m[3]]} "

        part = TASK.sub(renumber, part)
        parts[n] = re.sub(r"^## (?:Phase [^:\n]*:\s*)?", f"## {group}. ", part, count=1)
        ids.update(here)
    return re.sub(r"\bT\d+\b", lambda m: ids.get(m[0], m[0]), "".join(parts))


def main(pairs):
    jobs = []
    for pair in pairs:
        old, _, name = pair.partition(":")
        source, target = pathlib.Path(old, "tasks.md"), pathlib.Path("openspec/changes", name, "tasks.md")
        if not re.fullmatch(r"[a-z][a-z0-9-]*", name) or not source.is_file() or not target.parent.is_dir():
            sys.exit(f"{pair}: needs {source} and an existing change folder {target.parent}")
        if target.exists():
            sys.exit(f"{target} already exists")
        jobs.append((source, target))
    for source, target in jobs:
        before = source.read_text(encoding="utf-8")
        after = convert(before)
        tasks = len(re.findall(r"^\s*- \[[ xX]\]", before, re.M))
        numbered = len(re.findall(r"^\s*- \[[ x]\] \d+\.\d+ ", after, re.M))
        target.write_text(after, encoding="utf-8")
        note = "" if tasks == numbered else f"; {tasks - numbered} were not numbered, fix them by hand"
        print(f"{target}: {numbered} of {tasks} tasks{note}")


if __name__ == "__main__":
    main(sys.argv[1:])
