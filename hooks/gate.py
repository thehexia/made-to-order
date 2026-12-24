"""PreToolUse gate. Acts only inside repositories that have a .factory.json."""
import json
import os
import pathlib
import re
import sys

event = json.load(sys.stdin)
cwd = pathlib.Path(event.get("cwd") or ".").resolve()
if not any((d / ".factory.json").is_file() for d in (cwd, *cwd.parents)):
    sys.exit(0)


def decide(decision, reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": reason,
    }}))
    sys.exit(0)


if event.get("tool_name") != "Bash":
    decide("ask", "Factory gate: this writes to Atlassian.")

command = event.get("tool_input", {}).get("command", "")
# Set by whoever launches an unattended run; a command Claude runs cannot set it for this hook.
unattended = os.environ.get("FACTORY_UNATTENDED") == "1"
# Unattended, only these two shapes pass: one plain command, nothing chained or substituted.
CARD_PUSH = r"git push (?:(?:-u|--set-upstream) )?origin [A-Z][A-Z0-9]*-\d+[A-Za-z0-9._-]*"
PR_CREATE = r"gh pr create [^;&|`$<>\\\n]+"
if re.search(r"\bgh\b[^;&|\n]*\bpr\s+merge\b", command):
    decide("deny", "Factory gate: merging is left to a person.")
if re.search(r"\bgit\b[^;&|\n]*\bpush\b", command) or re.search(r"\bgh\b[^;&|\n]*\bpr\s+create\b", command):
    if not unattended:
        decide("ask", "Factory gate: approve before code leaves this machine.")
    if re.fullmatch(CARD_PUSH, command) or re.fullmatch(PR_CREATE, command):
        sys.exit(0)  # no opinion: the run's own permission rules still apply
    decide("deny", "Factory gate (unattended): run exactly `git push -u origin <KEY-123-slug>` or "
                   "`gh pr create ... --body-file <file>`, alone, with no chaining or substitution.")
