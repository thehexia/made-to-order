---
name: build
description: Implement Jira cards from the current feature, one branch and one reviewed pull request per card.
disable-model-invocation: true
argument-hint: "[CARD-KEY]"
---

Implement the card $ARGUMENTS. If no key is given, take the next card in dependency order that has no PR.

1. Read the card keys and task IDs from the current feature's `tasks.md`. If there are none, run nothing and say to use `/factory:cards`.
2. Make sure the spec, plan and tasks files are committed, and the working tree has no unrelated changes.
3. Create a branch named `<KEY>-<short-slug>`. Base it on the default branch, or on the branch of an
   unmerged card it depends on.
4. Run `/speckit-implement` limited to this card's task IDs. Run the tests and show their output.
5. Commit, then have the `factory:reviewer` subagent review the diff against the card's base branch.
   Fix real findings and rerun the tests. Stop after two review rounds and report what remains.
6. Push and open a PR with `gh pr create`, titled `<KEY>: <summary>`, with the base set to the branch used in step 3.
   Never merge. Run the push and the PR command each on its own, as
   `git push -u origin <branch>` and `gh pr create --title "..." --base <base> --body-file <file>`.
7. Report the PR link and stop. Do one card per run.
