# factory

A Claude Code plugin that runs a software factory on top of Spec Kit: Jira cards from `tasks.md`,
then one reviewed pull request per card.

## Install

    claude plugin marketplace add thehexia/claudeflow
    claude plugin install factory@claudeflow

Needs `gh` (logged in), the Atlassian connector, `python3`, and `specify` or `uvx`.

## Use, in any repository

1. `/factory:setup <JIRA_KEY>`
2. `/factory:feature <feature or EPIC-KEY>` creates or adopts the Epic and writes the spec
3. `/factory:next`, once per stage: clarify, plan, tasks, analyze, cards
4. `/factory:build` for one card, or `/factory:build all` for every remaining card without stopping between

Each feature gets its own worktree under `.claude/worktrees/`, and its cards are built there.
Remove it with `git worktree remove` once the feature is merged.

Each stage stops for you to accept, revise or pause. The `/speckit-*` commands still work on their own.

## Stage and lint

`hooks/factory.py` decides what the skills used to work out from the files, so they and the pane agree.
`factory.py stage` prints each feature's stage and cards as JSON. `factory.py lint` reports a missing Epic,
leftover `[NEEDS CLARIFICATION]` markers, repeated task IDs, empty phases, and card keys or `Depends:` lines
that are missing, unknown or circular (finished phases need no `Depends:`). It runs only inside Claude Code here; nothing runs it in CI.

Each card records what it depends on under its phase in `tasks.md`, as `Depends: KEY-123` or `Depends: none`.
Test it with `python3 hooks/test_factory.py`.

## Spec status

Spec Kit writes `**Status**: Draft` and never changes it. The factory does, without asking:

- **Approved** once clarify is accepted (`factory.py approve`).
- **Complete** in the pull request of the last card (`factory.py complete`), so it reaches the default branch
  when that PR merges. If an earlier card's PR is still open then, the spec can read Complete before it merges.

Features whose cards were all built before this keep their old status.

## Status pane

In terminals and apps that support mods, a pane shows the current feature, its Epic, every stage with where the feature stands, and each
card with its pull request. It reads the repository and `gh`, and refreshes after each turn.
`/factory-status` reopens it. From the main checkout it lists every feature worktree. Its buttons run the
next command (`next`, `build`, `sync`, `feature`); the skills and gates work without it.

## Gates

In repositories with a `.factory.json`, `hooks/gate.py`:

- **Runs without asking:** `factory.py`, reading (`status`, `diff`, `log`, `show`), `add` by file name, `commit -m`,
  switching to `spec/` and `KEY-123-` branches, adding a feature worktree, pushing a `KEY-123-` branch,
  and `gh pr create` to this repository.
- **Asks:** other pushes and PRs, commands that discard work, and Atlassian writes.
- **Blocks:** `gh pr merge`.
- **Leaves to your permission rules:** everything else, including any chained or substituted command.

It reads command text, and allowed commits still run the repository's git hooks, so treat it as a guard
against mistakes, not a security boundary. Protect your default branch on GitHub.
Test it with `python3 hooks/test_gate.py`.

## Cards on the board

`build` moves a card to In Progress when it starts and to QA when its PR opens. `/factory:sync` moves merged
cards to Done, and `build` runs it first. For other column names, set them in `.factory.json`:
`"statuses": { "started": "...", "review": "...", "done": "..." }`. These status moves run without asking.

## Unattended runs

Create the cards interactively first. Then, for one card per run:

    FACTORY_UNATTENDED=1 claude -p "/factory:build" \
      --permission-mode acceptEdits \
      --allowedTools "Bash(git:*)" "Bash(gh pr create:*)"

With `FACTORY_UNATTENDED=1`, pushes and PRs outside the expected forms are blocked outright.
Merging and other Atlassian writes stay blocked; card status moves are allowed. Add `--allowedTools`
entries for your test commands.
