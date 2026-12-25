---
name: next
description: Do the next factory stage for the current feature, explaining it and checking in with the user.
disable-model-invocation: true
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

Do exactly one stage of an existing feature, then stop (in low input, see the end). New features begin with `/factory:feature`; if the user
gave a new description here ($ARGUMENTS), tell them to use that and stop.

## Find the stage

Run this alone and read the JSON. Do not work the stage out from the files yourself.

    python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" stage

`features` lists each feature with its `worktree`, `stage`, `archived` and `problems`. If the command says there is no
`.factory.json`, pass that on and stop. If `features` is empty, tell the user to run `/factory:feature` and stop.

If the session is not in the feature's worktree, switch to it. If there are
several features, ask which one.

| `stage` | Run | Ask the user to check |
|---|---|---|
| propose | `openspec-propose` with the worktree's name, to finish that change or start it | scope, requirements, approach, and groups small enough to be one PR |
| cards | `factory:cards` | the card list |
| build | `factory:sync` only | tell them to run `/factory:build` if cards remain |

At `propose`, `proposal.md` also needs its `Epic: KEY-123` line under the title; `/factory:feature` says how to get the key.
If it has no `## Decisions` section yet, ask the user the open questions before writing more: read the choices the feature
leaves open, ask up to five, one at a time, and record them under `## Decisions` and what you assumed under `## Assumptions`.

If the feature has `problems`, show them first and fix them with the user before running the stage.

## The stage

1. Before running, say in two lines which stage this is and what it produces.
2. Run it as a skill.
3. Summarize the result, including open questions and assumptions, and say what to check.
4. At `cards`, where the rules above skip approval, count it as accepted and go to step 5. Otherwise ask whether to accept, revise or pause. To revise a proposal, use `openspec-update-change`.
5. On accept, commit without asking: stage only the files this stage created or changed, with a message such as
   `spec(<feature>): <stage>`. Never `git add -A`, and do not push. Report the commit.
6. End by saying which command comes next. Do not start it yourself.

## In low input

This picks the feature up where it stands and takes it to the end. At `propose`, run the stage as above, and when you ask whether to
accept, say that accepting creates the cards, then builds, pushes and opens a pull request for each one without asking again.
After that, or if the feature is already past it, do not stop: create the cards if they are missing, commit them, then read
`${CLAUDE_PLUGIN_ROOT}/skills/build/SKILL.md` and follow it for `all`. If every card already has a pull request, only run `factory:sync`.
Fix `problems` yourself where the files settle the answer.
