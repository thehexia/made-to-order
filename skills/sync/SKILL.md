---
name: sync
description: Move the current feature's Jira cards to match the state of their branches and pull requests. Use after PRs are merged, and before building.
---

## Working rules

- Run each `git`, `gh` or `openspec` command alone: no `cd`, `-C`, `&&`, pipes or `$(...)`. The gate approves only that shape.
  Stage files by name, and give commit messages as `-m` arguments (one per paragraph, no newlines).
- `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder, two above this file's. Always write it as an absolute path, because the gate accepts no
  variables. A placeholder where the user's input belongs stands for what they wrote after this skill's name.
- To work in a feature's worktree, move the session into it if you have a tool for that, such as `EnterWorktree` (`path`). Otherwise
  stay where you are, set the working directory of every command to the worktree, and edit its files by absolute path.
- Ask the user one question at a time, and use each answer to choose the next: drop questions it settles, change those it affects.
  Put your recommended option first and say what each leads to. If the user answers several at once or leaves it to you, go along with that.
  - Prefer an interactive question tool that blocks until the user answers, with one question per call.
  - If the tool is unavailable in the current mode, refuses the request, or returns without waiting for an answer, ask the
    question as a normal chat message with lettered options and end the turn. Do the same for the questions after it.
  - Never finish a turn with an unanswered interactive dialog, and never take a missing or empty answer as a choice.
- `approve jira` is the exception: the user has to type it as a message of its own, because the gate does not see answers given in a
  question tool. Ask for it in a message and end your turn. It lasts until the turn it starts ends.
- With `"jiraApproval": false` in `.factory.json`, or low input without a `jiraApproval`, skip `approve jira`: create the Epic or cards
  without asking, then list them with their keys. If the gate stops one anyway, ask as above, and say that the setting counts once it is
  on GitHub's default branch.
- `"lowInput": true` in `.factory.json` is low input: the user takes part until they accept the proposal, then is away until every card has
  a pull request. After that acceptance, do not ask, offer a choice or end the turn between stages, cards or steps. Where these
  steps say to ask, take the option you would recommend and note it for the final report. Where they say to stop, first see whether
  other work can go on. Merging is still left to the user, and the gate's rules still hold.
- Never add or change either setting unless the user asks.
- If the gate refuses a command, do what its message says and do not look for a way around it. If a sandbox blocks a command these
  steps call for, run the same command again with a request to run outside it.
- Commands are written as `/factory:<name>`. When you tell the user to run one, write it the way this tool starts skills.

## This skill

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
