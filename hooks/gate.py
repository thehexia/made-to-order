"""PreToolUse gate. Acts only inside repositories that have a .factory.json.

Expected git, gh and openspec commands, and factory.py, are approved outright. Anything else gets no opinion (your normal permission
rules apply), except merges (blocked), and pushes, PRs and destructive commands (held for approval).
"""
import json
import os
import pathlib
import re
import shlex
import sys

# Outside quotes only these characters pass, so nothing can chain, redirect, substitute or glob.
PLAIN = re.compile(r"[A-Za-z0-9 ._/:@,=+\-]*")
QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
CARD = r"[A-Z][A-Z0-9]*-\d+[A-Za-z0-9._-]*"
SPEC = r"spec/[A-Za-z0-9._-]+"


def words(command):
    """The argv of one simple command, or None if the shell could do anything more with it."""
    if any(c in command for c in "$`\\\n\r") or not PLAIN.fullmatch(QUOTED.sub("", command)):
        return None
    return shlex.split(command)


def inside(path):
    """A path or revision that cannot reach outside the repository."""
    return not path.startswith(("-", "/", "~")) and ".." not in path.split("/")


def secret(path):
    name = path.rsplit("/", 1)[-1]
    return name.startswith(".env") or name.endswith((".pem", ".key"))


def work_branch(name):
    return re.fullmatch(f"{SPEC}|{CARD}", name) is not None


def options(args, flags=(), valued=()):
    """Positional arguments, or None if any option is not on the list."""
    rest, it = [], iter(args)
    for a in it:
        if a in flags or (a.split("=", 1)[0] in valued and "=" in a):
            continue
        if a in valued:
            if next(it, None) is None:
                return None
        elif a.startswith("-"):
            return None
        else:
            rest.append(a)
    return rest


def expected_git(sub, args):
    def reads(flags, valued=()):
        rest = options(args, flags, valued)
        return rest is not None and all(map(inside, rest))

    if sub == "status":
        return reads(("-s", "-sb", "--short", "--porcelain", "-b", "--branch"))
    if sub == "diff":
        return reads(("--stat", "--name-only", "--name-status", "--cached", "--staged", "--"))
    if sub == "log":
        return reads(("--oneline", "--stat", "--graph", "--name-only", *(f"-{n}" for n in range(1, 101))), ("-n",))
    if sub == "show":
        return reads(("--stat", "--name-only", "--oneline"))
    if sub == "rev-parse":
        return reads(("--abbrev-ref", "--show-toplevel", "--verify", "--short"))
    if sub == "branch":
        return options(args, ("--show-current", "-a", "-v", "-vv", "--list")) == []
    if sub == "fetch":
        return args == ["origin"]
    if sub == "remote":
        return args == ["-v"]
    if sub == "add":
        rest = options(args, ("--",))
        return bool(rest) and all(inside(p) and p not in (".", "./") and not secret(p) for p in rest)
    if sub == "commit":
        return options(args, ("-q",), ("-m", "--message")) == [] and any(a.startswith(("-m", "--message")) for a in args)
    if sub in ("switch", "checkout"):
        new = "-c" if sub == "switch" else "-b"
        if args[:1] == [new]:
            return len(args) in (2, 3) and work_branch(args[1]) and all(map(inside, args[2:]))
        return len(args) == 1 and (work_branch(args[0]) or args[0] in ("main", "master"))
    if sub == "worktree":
        if args[:1] == ["list"]:
            return args[1:] in ([], ["--porcelain"])
        return (len(args) == 5 and args[0] == "add" and args[2] == "-b"
                and re.fullmatch(r"\.claude/worktrees/[A-Za-z0-9_-][A-Za-z0-9._-]*", args[1]) is not None
                and re.fullmatch(SPEC, args[3]) is not None and inside(args[4]))
    if sub == "push":
        if args[:1] in (["-u"], ["--set-upstream"]):
            args = args[1:]
        return len(args) == 2 and args[0] == "origin" and re.fullmatch(CARD, args[1]) is not None
    return False


def expected_gh(args):
    if args == ["auth", "status"]:
        return True
    group, verb, rest = (args + ["", ""])[0], (args + ["", ""])[1], args[2:]
    if group == "repo" and verb == "view":
        return options(rest, (), ("--json",)) == []
    if group == "pr" and verb in ("list", "view"):
        return options(rest, (), ("--json", "--state", "--limit", "--head")) is not None
    if group == "pr" and verb == "create":
        if options(rest, ("--draft",), ("--title", "--body", "--body-file", "--base", "--head")) != []:
            return False
        for flag, value in zip(rest, rest[1:] + [""]):
            name, eq, joined = flag.partition("=")
            value = joined if eq else value
            # A body file is published: keep it to the repository or a temp folder.
            if name == "--body-file" and (secret(value) or not (inside(value) or re.match(r"(/private)?/tmp/", value))
                                          or ".." in value.split("/")):
                return False
        return True
    return False


def expected_script(args):
    """This plugin's own helper, and no other script."""
    return (len(args) == 3 and args[0] == "-I" and args[2] in ("stage", "lint", "archive")
            and pathlib.Path(args[1]).is_absolute()
            and pathlib.Path(args[1]).resolve() == pathlib.Path(__file__).resolve().with_name("factory.py"))


def expected_openspec(args):
    """Reading, and starting a change, in this repository. Archiving goes through factory.py."""
    known = args[0] in ("status", "instructions", "validate", "list", "show", "schemas", "context") or args[:2] == ["new", "change"]
    return known and all(inside(a) if not a.startswith("-") else not a.startswith("--store") for a in args)


def expected(argv):
    if not argv or len(argv) < 2:
        return False
    if argv[0] == "python3":
        return expected_script(argv[1:])
    if argv[0] == "openspec":
        return expected_openspec(argv[1:])
    if argv[0] == "git":
        return expected_git(argv[1], argv[2:])
    return argv[0] == "gh" and expected_gh(argv[1:])


def card_move(config, tool_input):
    """A bare status change, on an issue of this repo's project, to one of the factory's statuses."""
    try:
        settings = json.loads(config.read_text())
        project = settings["jiraProject"]
        statuses = {"started": "In Progress", "review": "QA", "done": "Done", **settings.get("statuses", {})}
        return (bool(project)
                and set(tool_input) <= {"cloudId", "issueIdOrKey", "targetStatus"}
                and re.fullmatch(re.escape(project) + r"-\d+", tool_input["issueIdOrKey"]) is not None
                and set(tool_input["targetStatus"]) == {"name"}
                and tool_input["targetStatus"]["name"] in statuses.values())
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def main():
    event = json.load(sys.stdin)
    cwd = pathlib.Path(event.get("cwd") or ".").resolve()
    config = next((d / ".factory.json" for d in (cwd, *cwd.parents) if (d / ".factory.json").is_file()), None)
    if config is None:
        return None

    if event.get("tool_name", "").endswith("__transitionJiraIssue"):
        if card_move(config, event.get("tool_input", {})):
            return "allow", "Factory gate: moving a factory card."
        return None
    if event.get("tool_name") != "Bash":
        return "ask", "Factory gate: this writes to Atlassian."

    command = event.get("tool_input", {}).get("command", "")
    if re.search(r"\bgh\b[^;&|\n]*\bpr\s+merge\b", command):
        return "deny", "Factory gate: merging is left to a person."
    if expected(words(command)):
        return "allow", "Factory gate: expected factory command."

    outward = re.search(r"\bgit\b[^;&|\n]*\bpush\b|\bgh\b[^;&|\n]*\bpr\s+create\b", command)
    # Set by whoever launches an unattended run; a command Claude runs cannot set it for this hook.
    if outward and os.environ.get("FACTORY_UNATTENDED") == "1":
        return "deny", ("Factory gate (unattended): run exactly `git push -u origin <KEY-123-slug>` or "
                        "`gh pr create ... --body-file <file>`, alone, with no chaining or substitution.")
    if outward:
        return "ask", "Factory gate: this push or PR is not one of the expected forms."
    if re.search(r"\bgit\b[^;&|\n]*(\breset\b.*--hard|\bclean\b|\bbranch\b.*\s-D\b|\bworktree\s+remove\b)", command):
        return "ask", "Factory gate: this discards work."
    return None


verdict = main()
if verdict:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": verdict[0],
        "permissionDecisionReason": verdict[1],
    }}))
