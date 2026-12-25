---
name: next
description: Do the next factory stage for the current feature, explaining it and checking in with the user.
disable-model-invocation: true
---

In Codex, read `CODEX.md` first. It is in the plugin's folder, two above this file's.

## Running git, gh and openspec

Run each `git`, `gh` or `openspec` command alone: no `cd`, `-C`, `&&`, pipes or `$(...)`. The gate approves only
that shape. Stage files by name, and give commit messages as `-m` arguments (one per paragraph, no newlines).

Do exactly one stage of an existing feature, then stop. New features begin with `/factory:feature`; if the user
gave a new description here ($ARGUMENTS), tell them to use that and stop.

## Find the stage

Run this alone and read the JSON. Do not work the stage out from the files yourself.

    python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" stage

`features` lists each feature with its `worktree`, `stage`, `archived` and `problems`. If the command says there is no
`.factory.json`, pass that on and stop. If `features` is empty, tell the user to run `/factory:feature` and stop.

If the session is not in the feature's worktree, switch into it with `EnterWorktree` (`path`). If there are
several features, ask which one.

| `stage` | Run | Ask the user to check |
|---|---|---|
| propose | `openspec-propose` with the worktree's name, to finish that change or start it | scope, requirements, approach, and groups small enough to be one PR |
| cards | `factory:cards` | the card list |
| build | `factory:sync` only | tell them to run `/factory:build` if cards remain |

At `propose`, `proposal.md` also needs its `Epic: KEY-123` line under the title; `/factory:feature` says how to get the key.
If it has no `## Decisions` section yet, ask the user the open questions before writing more: read the choices the feature
leaves open, ask up to five (with `AskUserQuestion`, or else one per message), and record them under `## Decisions` and what you assumed under `## Assumptions`.

If the feature has `problems`, show them first and fix them with the user before running the stage.

## The stage

1. Before running, say in two lines which stage this is and what it produces.
2. Run it as a skill.
3. Summarize the result, including open questions and assumptions, and say what to check.
4. Ask whether to accept, revise or pause. To revise a proposal, use `openspec-update-change`.
5. On accept, commit without asking: stage only the files this stage created or changed, with a message such as
   `spec(<feature>): <stage>`. Never `git add -A`, and do not push. Report the commit.
6. End by saying which command comes next. Do not start it yourself.
