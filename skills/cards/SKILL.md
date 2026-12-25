---
name: cards
description: Turn the current OpenSpec change's tasks.md into Jira cards, one per task group. Use after the proposal is accepted.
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

1. Read `.factory.json` for `jiraProject`. If it is missing, ask the user to run `/factory:setup`.
2. Read `proposal.md`, `specs/`, `design.md` (if there is one) and `tasks.md` in `openspec/changes/<name>/`, where
   `<name>` is the worktree's folder name. If there is no `tasks.md`, stop and say so.
3. Draft one card per `##` group that has tasks, not per task. Each has: summary, its task IDs,
   acceptance criteria taken from the scenarios in `specs/`, and the cards it depends on.
4. Skip any group that already has a card key recorded in `tasks.md`, so reruns do not duplicate. If such a
   group has no `Depends:` line, propose one and include it in the list.
5. Show the whole drafted list and ask the user to reply `approve jira`. Create the cards in the turn that reply starts.
   Where the rules above skip that approval, go straight on instead.
6. Create the cards as Stories with the Atlassian tools, with the `Epic:` key from `proposal.md` as their parent.
   If there is no Epic key, ask for one or create the Epic first, with the same approval as the cards.
   If those tools are unavailable, say so; never invent keys.
7. Create them in dependency order. Right after each card is created, record it under its group heading in
   `tasks.md`, as two lines:

       Jira: KEY-123
       Depends: KEY-121, KEY-122

   Write `Depends: none` for a card that depends on nothing.
8. Run this alone, and fix what it reports about `tasks.md`:

       python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" lint
