---
name: sync
description: Move the current feature's Jira cards to match the state of their branches and pull requests. Use after PRs are merged, and before building.
---

In Codex, read `CODEX.md` first. It is in the plugin's folder, two above this file's.

Status names come from `statuses` in `.factory.json`, defaulting to
`{ "started": "In Progress", "review": "QA", "done": "Done" }`.

1. Read the card keys and the Epic key from the feature's entry in the output of
   `python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" stage`, run alone.
2. Run `gh pr list --state all --limit 100 --json headRefName,state,url`. A card's PR is the one whose branch starts with `<KEY>-`.
3. For each card: merged PR means `done`; open PR means `review`; no PR leaves it where it is.
   A closed, unmerged PR is reported, not moved.
4. The Epic is `done` only when every card is.
5. Move with `transitionJiraIssue`, passing only `cloudId`, `issueIdOrKey` and `targetStatus: { "name": ... }`.
   Never move a card backwards from `done`, and skip cards already in the right status.
6. If a status name does not exist on the board, report the available ones and ask which to save in `.factory.json`.
7. If every card's PR is merged, the feature is not `archived`, and no PR has a branch starting with `<EPIC>-`, the
   change still needs archiving: cards built side by side never had all the work on one branch. Do it without asking,
   in the feature's worktree, each command alone: `git fetch origin`, `git switch -c <EPIC>-archive origin/<default-branch>`,
   `python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" archive`, commit exactly the paths it prints,
   `python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" verify` (if it fails, stop and report it), `git push -u origin <EPIC>-archive`, and
   `gh pr create`. If it says the change is already archived, make no PR. Never merge it.
8. Report what moved, in one line per card, and any archive PR.
