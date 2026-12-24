---
name: next
description: Do the next factory stage for the current feature, explaining it and checking in with the user.
disable-model-invocation: true
---

## Running git and gh

Run each `git` or `gh` command alone: no `cd`, `-C`, `&&`, pipes or `$(...)`. The gate approves only that
shape. Stage files by name, and give commit messages as `-m` arguments (one per paragraph, no newlines).

Do exactly one stage of an existing feature, then stop. New features begin with `/factory:feature`; if the user
gave a new description here ($ARGUMENTS), tell them to use that and stop.

## Work in the feature's worktree

Each feature has its own worktree at `.claude/worktrees/<slug>` on branch `spec/<slug>`.
If `git worktree list` shows factory worktrees but the session is in
none of them, switch into it with `EnterWorktree` (`path`). If there are several, ask which one.

## Find the stage

Run this alone and read the JSON. Do not work the stage out from the files yourself.

    python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" stage

`features` lists each feature with its `worktree`, `stage` and `problems`. If the command says there is no
`.factory.json`, pass that on and stop. If `features` is empty, tell the user to run `/factory:feature` and stop.

| `stage` | Run | Ask the user to check |
|---|---|---|
| clarify | `speckit-clarify` | the answers match what they meant |
| plan | `speckit-plan` | approach, dependencies, what it touches |
| tasks | `speckit-tasks` | nothing missing, phases small enough to be one PR |
| analyze | `speckit-analyze` | how to resolve each finding |
| cards | `factory:cards` | the card list |
| build | do not run it | tell them to run `/factory:build` |

Once in the feature's worktree, run this alone. It marks a clarified spec Approved, and otherwise does nothing.
Never ask about it. If it changes `spec.md`, commit that file without asking, then run `stage` again.

    python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" approve

If the feature has `problems`, show them first and fix them with the user before running the stage.

## Every stage

If the stage is `build`, run `factory:sync` first so merged cards are marked done.

1. Before running, say in two lines which stage this is and what it produces.
2. Run it with the Skill tool.
3. Summarize the result, including open questions and assumptions, and say what to check.
4. Ask whether to accept, revise or pause. Revise means rerun or edit this stage.
5. Only on accept, for clarify and analyze, add the stage to the feature's `factory.json`.
   After recording clarify, run `factory.py approve` as above, so `spec.md` is committed with this stage.
   If analyze findings changed the spec, plan or tasks, leave analyze unrecorded so it runs again.
6. On accept, commit without asking: stage only the files this stage created or changed (including
   `.factory.json`, `.specify/` and `factory.json` when new), with a message such as
   `spec(<feature>): <stage>`. Never `git add -A`, and do not push. Report the commit.
7. End by saying to run `/factory:next` for the following stage. Do not start it yourself.
