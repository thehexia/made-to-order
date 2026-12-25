---
name: feature
description: Start a new feature in the factory, with its Jira Epic, worktree and OpenSpec proposal.
disable-model-invocation: true
argument-hint: "<feature description | EPIC-KEY>"
---

In Codex, read `CODEX.md` first. It is in the plugin's folder, two above this file's.

Start a feature from: $ARGUMENTS

If `.factory.json` or `openspec/config.yaml` is missing, ask the user to run `/factory:setup` and stop.

## Running git, gh and openspec

Run each `git`, `gh` or `openspec` command alone: no `cd`, `-C`, `&&`, pipes or `$(...)`. The gate approves only
that shape. Stage files by name, and give commit messages as `-m` arguments (one per paragraph, no newlines).

Proposing the change is the only stage this does.

## Steps

1. Without input, ask what they want to build.
2. If the input is an issue key, read it and use its summary and description. If it is not an Epic, ask before going on.
3. Ask the user questions, as described under "Questions first". Do not draft, create or write anything before this.
4. Without an Epic yet, draft one that reflects the answers, show it, wait for approval, and create it in `jiraProject`.
   Never invent a key.
5. Pick a short kebab-case `<name>` that starts with a letter. It names both the worktree and the OpenSpec change;
   the factory finds the change by it, so they must match.
6. Create the worktree. It holds only committed files, so first commit `.factory.json`, `openspec/config.yaml` and
   the OpenSpec skills under `.claude/` and `.agents/` if any are uncommitted. Make sure `.claude/worktrees/` is listed in
   `.git/info/exclude`. Then run `git worktree add .claude/worktrees/<name> -b spec/<name> <default-branch>`
   (from the current branch instead if the setup commit is only there) and switch into it with
   `EnterWorktree` (`path`). If the session is already in another feature's worktree, leave it first with
   `ExitWorktree` (`keep`).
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
3. Ask the ones that matter most, up to five, with `AskUserQuestion` (four at most per call). Put your recommended
   answer first and say what each option leads to. Without that tool, ask one question per message and wait for each reply.
   Do not ask about details of the code the user would not notice.
4. If an answer opens a new choice of that size, ask one more round. Then go on.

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
