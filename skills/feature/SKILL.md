---
name: feature
description: Start a new feature in the factory, with its Jira Epic, worktree and OpenSpec proposal.
disable-model-invocation: true
argument-hint: "<feature description | EPIC-KEY>"
---

Start a feature from: $ARGUMENTS

If `.factory.json` or `openspec/config.yaml` is missing, ask the user to run `/factory:setup` and stop.

## Running git, gh and openspec

Run each `git`, `gh` or `openspec` command alone: no `cd`, `-C`, `&&`, pipes or `$(...)`. The gate approves only
that shape. Stage files by name, and give commit messages as `-m` arguments (one per paragraph, no newlines).

Proposing the change is the only stage this does.

## Steps

1. Without input, ask what they want to build.
2. If the input is an issue key, read it and use its summary and description. If it is not an Epic, ask before going on.
   Otherwise draft an Epic, show it, wait for approval, and create it in `jiraProject`. Never invent a key.
3. Pick a short kebab-case `<name>` that starts with a letter. It names both the worktree and the OpenSpec change;
   the factory finds the change by it, so they must match.
4. Create the worktree. It holds only committed files, so first commit `.factory.json`, `openspec/config.yaml` and
   the OpenSpec skills under `.claude/` and `.agents/` if any are uncommitted. Make sure `.claude/worktrees/` is listed in
   `.git/info/exclude`. Then run `git worktree add .claude/worktrees/<name> -b spec/<name> <default-branch>`
   (from the current branch instead if the setup commit is only there) and switch into it with
   `EnterWorktree` (`path`). If the session is already in another feature's worktree, leave it first with
   `ExitWorktree` (`keep`).
5. Run `openspec-propose` with the change name `<name>` and the description. It writes the proposal, specs, design
   and tasks together. Then add `Epic: KEY-123` under the title of `openspec/changes/<name>/proposal.md`.
6. Run this alone, and fix what it reports:

       python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" lint

## The stage

1. Before running, say in two lines which stage this is and what it produces.
2. Run it with the Skill tool.
3. Summarize the result, including open questions and assumptions, and say what to check.
4. Ask whether to accept, revise or pause. To revise a proposal, use `openspec-update-change`.
5. On accept, commit without asking: stage only the files this stage created or changed, with a message such as
   `spec(<feature>): <stage>`. Never `git add -A`, and do not push. Report the commit.
6. End by saying to run `/factory:next` to create the cards. Do not start it yourself.
