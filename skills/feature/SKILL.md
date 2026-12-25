---
name: feature
description: Start a new feature in the factory, with its Jira Epic, worktree and OpenSpec proposal.
disable-model-invocation: true
argument-hint: "<feature description | EPIC-KEY>"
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

Start a feature from: $ARGUMENTS

If `.factory.json` or `openspec/config.yaml` is missing, ask the user to run `/factory:setup` and stop.

Proposing the change is the only stage this does, except in low input, where accepting it starts the rest.

## Steps

1. Without input, ask what they want to build.
2. If the input is an issue key, read it and use its summary and description. If it is not an Epic, ask before going on.
3. Ask the user questions, as described under "Questions first". Do not draft, create or write anything before this.
4. Without an Epic yet, draft one that reflects the answers, show it, ask the user to reply
   `approve jira`, and create it in `jiraProject`. Where the rules above skip that approval, create it without asking.
   Never invent a key.
5. Pick a short kebab-case `<name>` that starts with a letter. It names both the worktree and the OpenSpec change;
   the factory finds the change by it, so they must match.
6. Create the worktree. It holds only committed files, so first commit `.factory.json`, `openspec/config.yaml` and
   the OpenSpec skills under `.claude/` and `.agents/` if any are uncommitted. Make sure `.claude/worktrees/` is listed in
   `.git/info/exclude`. Then run `git worktree add .claude/worktrees/<name> -b spec/<name> <default-branch>`
   (from the current branch instead if the setup commit is only there) and switch
   to it. If the session is already in another feature's worktree, leave that first, and keep it.
7. Run `openspec-propose` with the change name `<name>`, the description and the user's answers. It writes the
   proposal, specs, design and tasks together. If it meets another choice that would change what gets built, ask then too.
8. In `openspec/changes/<name>/proposal.md`, add `Epic: KEY-123` under the title, and these two sections at the end:
   - `## Decisions`: each question and the user's answer, or `None needed: <reason>`.
   - `## Assumptions`: everything you chose without asking, one per line, or `None`.
9. Run this alone, and fix what it reports:

       python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" lint

## Questions first

The proposal is written in one go, so a guess made there is expensive to undo. Settle the choices with the user first.

1. Read the code, specs in `openspec/specs/` and docs the feature touches. Never ask what they already answer.
2. List the choices that would change what gets built: who it is for, what it does and does not include, behavior the
   user would notice, edge cases and failures, data that is kept, and how they will know it works. Two reasonable
   people building different things from this request means there is a choice to ask about.
3. Ask the ones that matter most, one at a time and up to five in all, starting with the one that affects the others most.
   Do not ask about details of the code the user would not notice.
4. An answer can open a new choice of that size. Ask about it too, even past five, then go on.

Asking nothing is the exception. It is right only when the request already settles all of these; then say in a line
why nothing needs deciding. "I can make a reasonable assumption" is not a reason, and neither is a small feature.

## The stage

1. Before running, say in two lines which stage this is and what it produces.
2. Run it as a skill.
3. Summarize the result, including open questions and assumptions, and say what to check.
4. Ask whether to accept, revise or pause. To revise a proposal, use `openspec-update-change`.
5. On accept, commit without asking: stage only the files this stage created or changed, with a message such as
   `spec(<feature>): <stage>`. Never `git add -A`, and do not push. Report the commit.
6. When asking whether to accept, show the `## Assumptions` list in full, so the user can correct any of them.
7. End by saying to run `/factory:next` to create the cards. Do not start it yourself.

## In low input

Your questions and this proposal are the user's whole say, so ask everything that would otherwise come up during the build.
When you ask whether to accept, say that accepting creates the Jira cards, then builds, pushes and opens a pull request for each one
without asking again.

On accept, commit, then in the same turn read `${CLAUDE_PLUGIN_ROOT}/skills/cards/SKILL.md` and follow it, commit `tasks.md`
as `spec(<feature>): cards`, and read `${CLAUDE_PLUGIN_ROOT}/skills/build/SKILL.md` and follow it for `all`.
