---
name: build
description: Implement Jira cards from the current feature, one branch and one reviewed pull request per card.
disable-model-invocation: true
argument-hint: "[CARD-KEY | all]"
---

## Running git and gh

Run each `git` or `gh` command alone: no `cd`, `-C`, `&&`, pipes or `$(...)`. The gate approves only that
shape. Stage files by name, and give commit messages as `-m` arguments (one per paragraph, no newlines).

Build: $ARGUMENTS

- A card key builds that card. Nothing builds the next card in dependency order that has no PR.
- `all` is the user's approval for every card with no PR: list them in dependency order, then build each one
  with the steps below without asking in between.

Work in the feature's worktree (`.claude/worktrees/<slug>`, see `git worktree list`). If the session is
not in it, switch with `EnterWorktree` (`path`); if there are several, ask which feature. Never remove a worktree.

Keep Jira current with `transitionJiraIssue`, as `factory:sync` describes. A failed move is reported, not a
reason to stop building. Run `factory:sync` once before picking the first card.

1. First run `python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" approve` alone (step 2 commits any change
   it makes), without asking about it. Then run this alone and use its JSON for the feature's cards, their order and `depends`:

       python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" stage

   If the feature's `stage` is not `build`, run nothing and say to use `/factory:next`. If it has `problems`,
   show them and stop until they are fixed. A missing `Depends:` line is filled in with the user's approval.
   Take the card's task IDs from its phase in `tasks.md`.
2. If the factory's own files (the feature folder under `specs/`, `.specify/`, `.factory.json`) have
   uncommitted changes, commit them without asking. If there are other uncommitted changes, leave them
   out of every commit, and stop to ask only if they overlap this card.
3. Create a branch named `<KEY>-<short-slug>`. Base it on the branch of an unmerged card listed in its `depends`;
   otherwise on the feature's `spec/` branch if it has commits not yet in the default branch; otherwise on
   the default branch.
4. Move the card, and the Epic if it has not started, to `started`. Then run `/speckit-implement` limited to this card's task IDs. Run the tests and show their output.
5. Commit, then have the `factory:reviewer` subagent review the diff against the card's base branch.
   Fix real findings and rerun the tests. Stop after two review rounds and report what remains.
6. Run `python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" complete` alone. It marks the spec Complete only when
   every other card already has a PR. If it changes `spec.md`, add and commit that file on this branch. Never ask
   about it, and never edit the Status line yourself.
   Then push and open a PR with `gh pr create`, titled `<KEY>: <summary>`, with the base set to the card branch used in step 3, or else
   the default branch (never the local `spec/` branch; its commits ride along in the PR).
   Never merge. Run the push and the PR command each on its own, as
   `git push -u origin <branch>` and `gh pr create --title "..." --base <base> --body-file <file>`.
7. Move the card to `review`, then report the PR link.

## After a card

- With `all`, go on to the next card. Each still gets its own branch, review and PR.
  Stop the whole run, and say why and which cards remain, if tests still fail, the reviewer's findings are
  unresolved after two rounds, a push or PR fails, a card depends on two or more unmerged branches,
  or the work needs a decision the spec does not answer. Never build on top of a card that failed.
  End with a table of cards, PR links and each PR's base.
- Otherwise stop. If more cards remain, ask once whether to build all of them; if yes, continue as `all`.
