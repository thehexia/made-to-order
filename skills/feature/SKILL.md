---
name: feature
description: Start a new feature in the factory, with its Jira Epic, worktree and spec.
disable-model-invocation: true
argument-hint: "<feature description | EPIC-KEY>"
---

Start a feature from: $ARGUMENTS

If `.factory.json` is missing, ask the user to run `/factory:setup` and stop.

## Running git and gh

Run each `git` or `gh` command alone: no `cd`, `-C`, `&&`, pipes or `$(...)`. The gate approves only that
shape. Stage files by name, and give commit messages as `-m` arguments (one per paragraph, no newlines).

Writing the spec is the only stage this does.

## Steps

1. Without input, ask what they want to build.
2. If the input is an issue key, read it and use its summary and description. If it is not an Epic, ask before going on.
   Otherwise draft an Epic, show it, wait for approval, and create it in `jiraProject`. Never invent a key.
3. Create the worktree. A worktree holds only committed files, so first commit `.factory.json`, `.specify/`
   and `.claude/skills/speckit-*` if any are uncommitted. Make sure `.claude/worktrees/` is listed in
   `.git/info/exclude`. Then run `git worktree add .claude/worktrees/<slug> -b spec/<slug> <default-branch>`
   (from the current branch instead if the setup commit is only there) and switch into it with
   `EnterWorktree` (`path`). If the session is already in another feature's worktree, leave it first with
   `ExitWorktree` (`keep`).
4. Run `speckit-specify` with the description, then add `Epic: KEY-123` near the top of `spec.md`.

## Every stage

1. Before running, say in two lines which stage this is and what it produces.
2. Run it with the Skill tool.
3. Summarize the result, including open questions and assumptions, and say what to check.
4. Ask whether to accept, revise or pause. Revise means rerun or edit this stage.
5. Only on accept, for clarify and analyze, add the stage to the feature's `factory.json`.
   If analyze findings changed the spec, plan or tasks, leave analyze unrecorded so it runs again.
6. On accept, commit without asking: stage only the files this stage created or changed (including
   `.factory.json`, `.specify/` and `factory.json` when new), with a message such as
   `spec(<feature>): <stage>`. Never `git add -A`, and do not push. Report the commit.
7. End by saying to run `/factory:next` for the following stage. Do not start it yourself.
