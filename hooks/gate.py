"""PreToolUse gate. Acts only inside repositories that have a .factory.json.

Expected git, gh and openspec commands, and factory.py, are approved outright. Anything else gets no opinion (your normal permission
rules apply), except merges (blocked), and pushes, PRs and destructive commands (held for approval).
A card's push and PR are also blocked until the repository's `verify` commands have passed for that code.

`decide` holds the rules and knows nothing about vendors. `answer` puts its verdict in the words of the agent that
called: `gate.py` for Claude Code (hooks.json), `gate.py codex` for Codex (codex.json).
"""
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys

APPROVAL = "approve jira"  # What the user replies to let issues be created, where the tool cannot ask them.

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
    if group == "stack" and verb == "link":
        # By PR number only: given a branch, it would push it and open a PR without the checks.
        return len(rest) > 1 and all(re.fullmatch(r"[1-9]\d*", a) for a in rest)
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
    return (len(args) == 3 and args[0] == "-I" and args[2] in ("stage", "lint", "archive", "verify")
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


def git(root, *args):
    try:
        ran = subprocess.run(["git", *args], cwd=root, text=True, capture_output=True, timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return ran.stdout.strip() if ran.returncode == 0 else None


def checks(text):
    """The `verify` value in the text of a .factory.json, or None without one."""
    try:
        return json.loads(text or "").get("verify") or None
    except (ValueError, AttributeError):
        return None


def default_branch(root):
    """GitHub's default branch as last fetched, which only a person can change, or None."""
    refs = ("refs/remotes/origin/HEAD", "refs/remotes/origin/main", "refs/remotes/origin/master")
    return next((ref for ref in refs if git(root, "rev-parse", "--verify", "--quiet", ref)), None)


def agreed_checks(root, commit):
    """The checks as they were where `commit` left GitHub's default branch."""
    ref = default_branch(root)
    base = git(root, "merge-base", commit, ref) if ref else None
    return checks(git(root, "show", f"{base}:./.factory.json")) if base else None


def held(config, argv):
    """A verdict against an otherwise expected push or PR, or against running the checks unasked."""
    root = config.parent
    if argv[0] == "python3":
        ours = checks(config.read_text()) if argv[-1] == "verify" else None
        # Approving this approves whatever the list says, so only the list a person merged runs unasked.
        return (None, "") if ours is not None and ours != agreed_checks(root, "HEAD") else None
    if argv[:2] == ["git", "push"]:
        branch = argv[-1]
    elif argv[:3] == ["gh", "pr", "create"]:
        branch = git(root, "branch", "--show-current") or ""
        for flag, value in zip(argv, argv[1:] + [""]):
            if flag.split("=", 1)[0] == "--head":
                branch = (flag.split("=", 1)[1] if "=" in flag else value).rsplit(":", 1)[-1]
    else:
        return None
    if not re.fullmatch(CARD, branch):
        return None
    commit = f"refs/heads/{branch}"
    # The committed list, so that an uncommitted edit cannot switch the checks off.
    text = git(root, "show", f"{commit}:./.factory.json")
    ours = checks(config.read_text() if text is None else text)
    if ours is not None:
        tree = git(root, "rev-parse", "--verify", "--quiet", commit + "^{tree}")
        place = git(root, "rev-parse", "--git-path", "factory-verified")
        try:
            passed = (root / place).read_text().strip() if place else None
        except OSError:
            passed = None
        if not tree or tree != passed:
            return "deny", (f"Factory gate: the checks have not passed for the code on {branch}. "
                            "Commit everything, run `factory.py verify`, and try again.")
    agreed = agreed_checks(root, commit)
    if argv[0] == "git" and agreed is not None and agreed != ours:
        return "ask", f"Factory gate: {branch} changes the `verify` checks in .factory.json. Before: {agreed}. Now: {ours or 'none'}."
    return None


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


def approval_off(settings):
    """Low input turns approval off unless `jiraApproval` says otherwise."""
    return settings.get("jiraApproval", settings.get("lowInput") is not True) is False


def unasked_creation(config, tool_input):
    """An issue in this repo's project, where both this checkout and GitHub's default branch turn approval off."""
    try:
        ref = default_branch(config.parent)
        agreed = json.loads(git(config.parent, "show", f"{ref}:./.factory.json") or "") if ref else {}
        return (approval_off(json.loads(config.read_text())) and approval_off(agreed)
                and bool(agreed.get("jiraProject")) and tool_input["projectKey"] == agreed["jiraProject"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def find_config(event):
    cwd = pathlib.Path(event.get("cwd") or ".").resolve()
    return next((d / ".factory.json" for d in (cwd, *cwd.parents) if (d / ".factory.json").is_file()), None)


def decide(event):
    """The verdict on one tool call: None, or allow, ask or deny with the reason."""
    config = find_config(event)
    if config is None:
        return None

    if event.get("tool_name", "").endswith("__transitionJiraIssue"):
        if card_move(config, event.get("tool_input", {})):
            return "allow", "Factory gate: moving a factory card."
        return None
    if event.get("tool_name", "").endswith("__createJiraIssue") and unasked_creation(config, event.get("tool_input", {})):
        return "allow", "Factory gate: this repository creates its Jira issues without approval."
    if event.get("tool_name") != "Bash":
        return "ask", "Factory gate: this writes to Atlassian."

    command = event.get("tool_input", {}).get("command", "")
    if re.search(r"\bgh\b[^;&|\n]*\bpr\s+merge\b|\bgh\s+stack\s+merge\b", command):
        return "deny", "Factory gate: merging is left to a person."
    argv = words(command)
    if expected(argv):
        verdict = held(config, argv)
        if verdict:
            return verdict if verdict[0] else None
        return "allow", "Factory gate: expected factory command."

    outward = re.search(r"\bgit\b[^;&|\n]*\bpush\b|\bgh\b[^;&|\n]*\bpr\s+create\b|\bgh\s+stack\s+(link|push|submit|sync)\b", command)
    # Set by whoever launches an unattended run; a command Claude runs cannot set it for this hook.
    if outward and os.environ.get("FACTORY_UNATTENDED") == "1":
        return "deny", ("Factory gate (unattended): run exactly `git push -u origin <KEY-123-slug>`, "
                        "`gh pr create ... --body-file <file>` or `gh stack link <PR numbers>`, alone, with no chaining or substitution.")
    if outward:
        return "ask", "Factory gate: this push or PR is not one of the expected forms."
    if re.search(r"\bgit\b[^;&|\n]*(\breset\b.*--hard|\bclean\b|\bbranch\b.*\s-D\b|\bworktree\s+remove\b)", command):
        return "ask", "Factory gate: this discards work."
    return None


def codex_turn(event):
    """This turn of this session, or None if Codex did not say."""
    turn = [event.get("session_id"), event.get("turn_id")]
    return turn if all(turn) else None


def approval_file():
    data = os.environ.get("PLUGIN_DATA")
    return pathlib.Path(data, "jira-approval.json") if data else None


def note_approval(event):
    """Codex cannot ask, so the user's own message is the approval. Only Codex calls this hook, and only with what they sent."""
    turn, place = codex_turn(event), approval_file()
    if event.get("prompt", "").strip().lower() != APPROVAL or not (turn and place and find_config(event)):
        return None
    place.parent.mkdir(parents=True, exist_ok=True)
    place.write_text(json.dumps(turn))
    return {"hookEventName": "UserPromptSubmit",
            "additionalContext": "Factory gate: until this turn ends, you may create the Jira issues you just showed the user."}


def codex_creation(event):
    """Creating an issue in this repository's project: allowed in the turn the user approved."""
    try:
        project = json.loads(find_config(event).read_text())["jiraProject"]
        if not project or event["tool_input"]["projectKey"] != project:
            return "deny", "Factory gate: this is not the Jira project in .factory.json."
        turn = codex_turn(event)
        if turn and json.loads(approval_file().read_text()) == turn:
            return "allow", "Factory gate: the user approved creating issues."
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return "deny", (f"Factory gate: show the user everything you will create, ask them to reply with exactly `{APPROVAL}`, "
                    "and end your turn.")


def answer(vendor, hook, verdict):
    """The verdict as this vendor's hook output, or None to leave the call to its normal permission rules."""
    if verdict is None:
        return None
    decision, reason = verdict
    if vendor == "claude":
        return {"hookEventName": hook, "permissionDecision": decision, "permissionDecisionReason": reason}
    if hook == "PermissionRequest":
        # Codex is about to ask the person, which is all an "ask" wants.
        if decision == "ask":
            return None
        return {"hookEventName": hook, "decision": {"behavior": "allow"} if decision == "allow"
                else {"behavior": "deny", "message": reason}}
    if decision == "allow":
        return None  # PermissionRequest approves it, if Codex asks at all.
    if decision == "ask":
        # Codex runs the call anyway when a hook answers "ask", so refuse and hand it to the person.
        reason += " It cannot be approved here. Stop, and tell the user exactly what to run or do themselves."
    return {"hookEventName": hook, "permissionDecision": "deny", "permissionDecisionReason": reason}


if __name__ == "__main__":
    event = json.load(sys.stdin)
    vendor = sys.argv[1] if len(sys.argv) > 1 else "claude"
    hook = event.get("hook_event_name", "PreToolUse")
    if vendor == "codex" and hook == "UserPromptSubmit":
        output = note_approval(event)
    else:
        verdict = decide(event)
        if vendor == "codex" and verdict and verdict[0] == "ask" and event.get("tool_name", "").endswith("__createJiraIssue"):
            verdict = codex_creation(event)
        output = answer(vendor, hook, verdict)
    if output:
        print(json.dumps({"hookSpecificOutput": output}))
