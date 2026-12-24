---
name: build
description: Implement Jira cards from the current feature, one branch and one reviewed pull request per card.
disable-model-invocation: true
argument-hint: "[CARD-KEY]"
---

## Running git and gh

Run each `git` or `gh` command alone: no `cd`, `-C`, `&&`, pipes or `$(...)`. The gate approves only that
shape. Stage files by name, and give commit messages as `-m` arguments (one per paragraph, no newlines).

Implement the card $ARGUMENTS. If no key is given, take the next card in dependency order that has no PR.

Work in the feature's worktree (`.claude/worktrees/<slug>`, see `git worktree list`). If the session is
not in it, switch with `EnterWorktree` (`path`); if there are several, ask which feature. Never remove a worktree.

1. Read the card keys and task IDs from the current feature's `tasks.md`. If there are none, run nothing and say to use `/factory:cards`.
2. If the factory's own files (the feature folder under `specs/`, `.specify/`, `.factory.json`) have
   uncommitted changes, commit them without asking. If there are other uncommitted changes, leave them
   out of every commit, and stop to ask only if they overlap this card.
3. Create a branch named `<KEY>-<short-slug>`. Base it on the branch of an unmerged card it depends on;
   otherwise on the feature's `spec/` branch if it has commits not yet in the default branch; otherwise on
   the default branch.
4. Run `/speckit-implement` limited to this card's task IDs. Run the tests and show their output.
5. Commit, then have the `factory:reviewer` subagent review the diff against the card's base branch.
   Fix real findings and rerun the tests. Stop after two review rounds and report what remains.
6. Push and open a PR with `gh pr create`, titled `<KEY>: <summary>`, with the base set to the card branch used in step 3, or else
   the default branch (never the local `spec/` branch; its commits ride along in the PR).
   Never merge. Run the push and the PR command each on its own, as
   `git push -u origin <branch>` and `gh pr create --title "..." --base <base> --body-file <file>`.
7. Report the PR link and stop. Do one card per run.
