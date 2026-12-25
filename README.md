# factory

A plugin for Claude Code and Codex that runs a software factory on top of [OpenSpec](https://github.com/Fission-AI/OpenSpec): Jira cards from `tasks.md`,
then one reviewed pull request per card.

## Set up

### 1. Once per computer, for either tool

You need `python3`, Node.js, a Jira project, and:

    gh auth login
    npm install -g @fission-ai/openspec

OpenSpec was tried with 1.9.0 and 2.4.2.

### 2a. Claude Code

Install the plugin and connect Atlassian. Skip the last line if you already use the Atlassian connector from claude.ai.

    claude plugin marketplace add thehexia/made-to-order
    claude plugin install factory@made-to-order
    claude mcp add --scope user --transport http atlassian https://mcp.atlassian.com/v2/mcp

Then start `claude` and sign in to Atlassian with `/mcp`. To share the plugin with everyone who works on a repository, run the
first two commands there with `--scope project` and commit `.claude/settings.json`.

### 2b. Codex

Tried with 0.178.0, but not yet for a whole feature with a real model.

    codex plugin marketplace add thehexia/made-to-order
    codex plugin add factory@made-to-order
    codex mcp add atlassian --url https://mcp.atlassian.com/v2/mcp
    codex mcp login atlassian

Keep `atlassian` in the server's name: the gate finds its tools by it. Then start `codex`, open `/hooks`, and review and trust
the plugin's three hooks. Do it again after each update. **Until you do, Codex skips them and nothing is gated.**

### 3. Once per repository

It needs a GitHub remote. Start the tool in the repository and run the setup with your Jira project's key:

| Claude Code | Codex |
|---|---|
| `/factory:setup NZRO` | `$factory:setup NZRO` |

It adds OpenSpec, writes `.factory.json`, asks whether you want [low input](#low-input),
proposes the [checks](#checks) each card must pass, and commits them. Push that commit to
your default branch, so those settings take effect. If you use both tools in one repository, tell it so and it sets up OpenSpec for both.

### What differs in Codex

| | Claude Code | Codex |
|---|---|---|
| Commands | `/factory:next` | `$factory:next` |
| Creating an Epic or cards, unless [turned off](#creating-cards-without-approval) | reply `approve jira`, then allow each one | reply exactly `approve jira` to the list it shows |
| Anything else the gate would ask about | asks you | blocked; run it yourself |
| Status pane | yes | no |

Both use the same skills, which name no tool as a requirement. Only the plugin manifests and the way `hooks/gate.py` words its answers
differ. The rest of this page uses Claude Code's commands.

## Use, in any repository

1. `/factory:setup <JIRA_KEY>`
2. `/factory:feature <feature or EPIC-KEY>` asks you about five questions, one at a time, about what to build, creates or adopts
   the Epic, and proposes the change: proposal, specs,
   design and tasks in one step
3. `/factory:next` creates the cards, one per task group
4. `/factory:build` for one card, or `/factory:build all` for every remaining card without stopping between

In [low input](#low-input), step 2 goes on to do 3 and 4 by itself.

Each feature gets its own worktree under `.claude/worktrees/`, named after its OpenSpec change, and its cards are built there.
Remove it with `git worktree remove` once the feature is merged.

Each stage stops for you to accept, revise or pause, except the cards when they [need no approval](#creating-cards-without-approval). The `openspec-*` skills still work on their own.

## Stage and lint

`hooks/factory.py` decides what the skills used to work out from the files, so they and the pane agree.
`factory.py stage` prints each feature's stage and cards as JSON. `factory.py lint` runs `openspec validate` and
also reports a missing Epic, a proposal that does not record your decisions and its assumptions, repeated task IDs, empty groups, tasks outside a group, and card keys or `Depends:`
lines that are missing, unknown or circular (finished groups need no `Depends:`). Nothing runs it in CI.

Each card records what it depends on under its group in `tasks.md`, as `Depends: KEY-123` or `Depends: none`.
Test it with `python3 hooks/test_factory.py`, and the migration script with `python3 hooks/test_convert_tasks.py`.

## Checks

`.factory.json` can list the commands every card must pass, run in order from the repository root:

    "verify": ["npm ci", "npm run lint", "npm test", "./scripts/smoke.sh"]

This is where a repository adds its own checks: an entry can be any command that finishes on its own and exits with
an error on failure. `/factory:setup` proposes a list. `build` runs it with `factory.py verify`, fixes what
fails and tries again, stopping after three failed runs in a row.

A pass is recorded for the exact committed code. The gate blocks pushing a card or opening its PR without one, so
any later change needs a new pass. Without a `verify` list, `build` runs the tests it finds and nothing is enforced.

The list runs without asking when it matches the one on GitHub's default branch, as last fetched; otherwise your permission
rules apply. Pushing a card that changes an existing list asks you first. Edits to the tests and scripts behind the
list are left to the reviewer and to you.

## Archiving

A finished change is archived: OpenSpec merges its requirements into `openspec/specs/` and moves it to
`openspec/changes/archive/`. The factory does this without asking, in the pull request of the card that finishes the
last task, so the main specs change when that PR merges. If cards were built side by side, as before 1.7.0, no branch has all the
work, so `/factory:sync` opens a small `<EPIC>-archive` PR once they are merged.
`openspec archive --yes` would archive unfinished changes too; `factory.py archive` refuses to.

## Moving from Spec Kit

Versions before 1.0.0 used Spec Kit, and this one does not read `specs/` or `.specify/`. For each repository:

1. Before updating, run `/factory:sync` so merged cards reach Done, and merge or close open card PRs.
2. Update, then run `/factory:setup` to add OpenSpec.
3. Run `/factory:migrate` once. Finished features become archived changes, with their requirements in
   `openspec/specs/`, on a `spec/openspec-migration` branch for you to review. Unfinished ones become active changes
   in their own worktrees and keep their cards. It asks before deleting the old files.

## Status pane

In terminals and apps that support mods, a pane shows the current feature, its Epic, where it stands in the stages, how many tasks are
ticked and cards merged, and each card with its status and pull request, or the card it waits for. A finished feature folds up. It looks at the repository every 3 seconds while it is open, and at GitHub once a minute and after each turn,
following the session into a feature's worktree. Buttons are gray while Claude, its reviewer or the checks are working, including between turns of one build, and `New feature` stays gray
until the feature you started has its proposal or its worktree is removed; `/factory-status` clears it too.
`/factory-status` reopens it. From the main checkout it lists every feature worktree. Its buttons run the
next command (`next`, `build`, `sync`, `feature`); the skills and gates work without it.

## Gates

In repositories with a `.factory.json`, `hooks/gate.py`:

- **Runs without asking:** `factory.py`, `openspec` except `init` and `archive`, reading (`status`, `diff`, `log`, `show`), `git fetch origin`, `add` by file name, `commit -m`,
  switching to `spec/` and `KEY-123-` branches, adding a feature worktree, pushing a `KEY-123-` branch,
  `gh pr create` to this repository, and `gh stack link` with PR numbers.
- **Asks:** other pushes and PRs, including `gh stack` commands that push or open them, pushing a card that changes the `verify` list, commands that discard work, and Atlassian writes
  (creating issues can be [turned off](#creating-cards-without-approval)).
- **Blocks:** `gh pr merge` and `gh stack merge`, and a card's push or PR until its [checks](#checks) have passed.
- **Leaves to your permission rules:** everything else, including any chained or substituted command.

In Codex the same rules apply through `hooks/codex.json`, with two differences. Codex ignores a hook that asks, so
whatever would ask is blocked instead, with a note to do it yourself. Creating an Epic or cards is the exception: reply
exactly `approve jira`, and issues can be created in this repository's Jira project until that turn ends. Commands that
run without asking here skip Codex's prompt too, when it has one. The Atlassian server's name must contain `atlassian`.

It reads command text, and allowed commits still run the repository's git hooks, so treat it as a guard
against mistakes, not a security boundary. Protect your default branch on GitHub.
Test it with `python3 hooks/test_gate.py`.

## Stacked pull requests

Each card gets its own branch and pull request, and a feature's cards form one
[GitHub stack](https://docs.github.com/en/pull-requests/get-started/about-stacked-prs): each builds on the one before and shows only its own
changes. `build` opens each pull request, then joins them with `gh stack link`. Install the extension once with
`gh extension install github/gh-stack`; without it they are still based on each other, but GitHub does not treat them as a stack.

Merge from the bottom up, or merge one on GitHub or with `gh stack merge` to take everything below it too. GitHub then rebases what is left,
and the next card starts from there. Merging stays yours: the gate blocks `gh stack merge` as it does `gh pr merge`.
Stacked pull requests are in public preview at GitHub.

## Low input

To take part in the spec and then walk away, set this in `.factory.json` and push it to your default branch:

    "lowInput": true

`/factory:feature` still asks its questions and has you accept the proposal. Accepting is the last thing you do: it then creates the
cards, builds every one, checks and reviews each, and opens the pull requests, without stopping in between. The Epic and cards need no
approval either, unless you also set `"jiraApproval": true`.

- A card whose code cannot be finished (its checks or review still fail after a few tries) is set aside, not pushed, and so are the cards that depend on it. The rest go on.
- Choices the spec left open are listed in the pull request under "Decided without you". Risky ones set the card aside instead.
- It never merges. Run `/factory:sync` after you have, to move the cards to Done.
- If the run is cut short, `/factory:next` picks it up.

Nobody is there to check the work, so give it good [checks](#checks). Your tool also has permission settings of its own, for
editing files and running other commands, and a prompt from those still stops the run. Before you leave, use a mode that lets it
work, such as Claude Code's auto mode, and keep the computer awake.

## Creating cards without approval

By default you approve every Epic and card before it is created. To drop only that approval and keep the other stops, set this in
`.factory.json`:

    "jiraApproval": false

`/factory:next` then creates the cards, records their keys in `tasks.md`, commits that and lists them. It works the same in both tools.
It covers only new issues in this repository's `jiraProject`; other Atlassian writes still ask.

Like the checks, it counts only once it is on GitHub's default branch, as last fetched, so an agent cannot switch off its own
approval. A feature worktree created before the change keeps asking until it has the setting too.

## Cards on the board

`build` moves a card to In Progress when it starts and to QA when its PR opens. `/factory:sync` moves merged
cards to Done, and `build` runs it first. For other column names, set them in `.factory.json`:
`"statuses": { "started": "...", "review": "...", "done": "..." }`. These status moves run without asking.

## Unattended runs

Create the cards first. Then, for one card per run:

    FACTORY_UNATTENDED=1 claude -p "/factory:build" \
      --permission-mode acceptEdits \
      --allowedTools "Skill" "Bash(git:*)" "Bash(gh pr create:*)" "Bash(gh stack link:*)"

With `FACTORY_UNATTENDED=1`, pushes and PRs outside the expected forms are blocked outright.
Merging and other Atlassian writes stay blocked; card status moves are allowed, and so is creating issues if it
[needs no approval](#creating-cards-without-approval). `Skill` lets the build
run the OpenSpec and factory skills it depends on; without it the run stops. The `verify`
list needs no entry once it is on GitHub's default branch; add entries for any other command the build needs.
