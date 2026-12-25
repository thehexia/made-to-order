---
name: build
description: Implement Jira cards from the current feature, one branch and one reviewed pull request per card.
disable-model-invocation: true
argument-hint: "[CARD-KEY | all]"
---

## Working rules

- Run each `git`, `gh` or `openspec` command alone: no `cd`, `-C`, `&&`, pipes or `$(...)`. The gate approves only that shape.
  Stage files by name, and give commit messages as `-m` arguments (one per paragraph, no newlines).
- `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder, two above this file's. Always write it as an absolute path, because the gate accepts no
  variables. A placeholder where the user's input belongs stands for what they wrote after this skill's name.
- To work in a feature's worktree, move the session into it if you have a tool for that, such as `EnterWorktree` (`path`). Otherwise
  stay where you are, set the working directory of every command to the worktree, and edit its files by absolute path.
- Ask the user one question at a time, and use each answer to choose the next: drop questions it settles, change those it affects.
  Put your recommended option first and say what each leads to. If the user answers several at once or leaves it to you, go along with that.
  - Prefer an interactive question tool that blocks until the user answers, with one question per call.
  - If the tool is unavailable in the current mode, refuses the request, or returns without waiting for an answer, ask the
    question as a normal chat message with lettered options and end the turn. Do the same for the questions after it.
  - Never finish a turn with an unanswered interactive dialog, and never take a missing or empty answer as a choice.
- `approve jira` is the exception: the user has to type it as a message of its own, because the gate does not see answers given in a
  question tool. Ask for it in a message and end your turn. It lasts until the turn it starts ends.
- With `"jiraApproval": false` in `.factory.json`, or low input without a `jiraApproval`, skip `approve jira`: create the Epic or cards
  without asking, then list them with their keys. If the gate stops one anyway, ask as above, and say that the setting counts once it is
  on GitHub's default branch.
- `"lowInput": true` in `.factory.json` is low input: the user takes part until they accept the proposal, then is away until every card has
  a pull request. After that acceptance, do not ask, offer a choice or end the turn between stages, cards or steps. Where these
  steps say to ask, take the option you would recommend and note it for the final report. Where they say to stop, first see whether
  other work can go on. Merging is still left to the user, and the gate's rules still hold.
- Never add or change either setting unless the user asks.
- If the gate refuses a command, do what its message says and do not look for a way around it. If a sandbox blocks a command these
  steps call for, run the same command again with a request to run outside it.
- Commands are written as `/factory:<name>`. When you tell the user to run one, write it the way this tool starts skills.

## This skill

Build: $ARGUMENTS

- A card key builds that card. Nothing builds the next card in dependency order that has no PR.
- In low input, nothing means `all`, and "In low input" below changes some of the steps.
- `all` is the user's approval for every card with no PR: list them in dependency order, then build each one
  with the steps below without asking in between.

Work in the feature's worktree (`.claude/worktrees/<slug>`, see `git worktree list`). If the session is
not in it, switch to it; if there are several, ask which feature. Never remove a worktree.

Keep Jira current with `transitionJiraIssue`, as `factory:sync` describes. A failed move is reported, not a
reason to stop building. Run `factory:sync` once before picking the first card.

1. Run this alone and use its JSON for the feature's cards, their order and `depends`:

       python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" stage

   If the feature's `stage` is not `build`, run nothing and say to use `/factory:next`. If it has `problems`,
   show them and stop until they are fixed. A missing `Depends:` line is filled in with the user's approval.
   Take the card's task IDs from its group in `tasks.md`.
2. If the factory's own files (`openspec/`, `.factory.json`) have uncommitted changes, commit them without asking.
   If there are other uncommitted changes, leave them out of every commit, and stop to ask only if they overlap this card.
3. Create a branch named `<KEY>-<short-slug>`. A feature's cards form one stack, each on top of the one before. Run
   `git fetch origin` and `gh pr list --state all --limit 100 --json number,state,headRefName,baseRefName`, and base the branch on:
   - `origin/<branch>` of the feature's top open card PR, the one no other open card PR has as its base. Use the `origin/`
     copy, because GitHub rebases the rest of a stack when its lower PRs merge;
   - with no open card PR, `origin/<default-branch>` if any card has merged, otherwise the feature's `spec/` branch.

   If the card depends on one that has neither merged nor an open PR, that one comes first.
4. Move the card, and the Epic if it has not started, to `started`. Then run `openspec-apply-change` for this
   change, limited to this card's task IDs: stop after them even though other tasks remain. Commit, then verify as described below.
5. Have a fresh subagent review the diff against the card's base branch: `factory:reviewer` if it is there, otherwise a new one
   told to follow `${CLAUDE_PLUGIN_ROOT}/agents/reviewer.md`. Give it the base branch, the card and its criteria.
   Without subagents, ask the user to get the diff reviewed and tell you the result.
   Fix real findings, commit and verify again. Stop after two review rounds and report what remains.
6. Run `python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" archive` alone. It archives the change, updating the
   main specs, only when every task is done on this branch, which is normally the last card. If it archives, stage
   and commit exactly the paths it prints. Never ask about it, and never archive any other way.
   Verify once more; it returns at once if nothing changed. Then push and open a PR with `gh pr create`, titled `<KEY>: <summary>`, with the base set to the card branch used in step 3 (without `origin/`), or else
   the default branch (never the local `spec/` branch; its commits ride along in the PR).
   Never merge. Run the push and the PR command each on its own, as
   `git push -u origin <branch>` and `gh pr create --title "..." --base <base> --body-file <file>`.
7. If its base is another card's branch, make them a stack on GitHub: run `gh stack link <number> <number> ...` alone, with the numbers of
   the feature's open card PRs from bottom to top, this one last. Give PR numbers only, never branches, which it would push itself. Use no
   other `gh stack` command that changes GitHub. If it is missing or fails, leave the PRs as they are, since their bases already
   chain them, and report why.
8. Move the card to `review`, then report the PR link.

## Verify

Run this alone, with the longest timeout your shell tool allows, or in the background if the checks take longer than that:

    python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" verify

It runs the `verify` commands in `.factory.json`, and the gate blocks a card's push and PR until its last line starts
with `VERIFIED` for the committed code.

- `FAILED`: find the cause, fix it, commit and run it again. After three failed runs in a row, stop and report
  what still fails, what you tried and what you think is wrong. Do not push.
- `PASSED, BUT NOT RECORDED`: commit this card's files and run it again. If what is left is not this card's, or
  the checks themselves leave files behind, stop and ask. If it cannot save the record, it needs to run outside the sandbox.
- No `verify` commands: run the repository's tests yourself, show their output, and say with the PR link that no
  checks are enforced here and `/factory:setup` can add them.

Fix the code, never the check: do not edit `verify`, a check's script or its settings, or skip or loosen a test, to
get a pass. If a check is wrong, or fails without this card's changes too, stop and say so.

## After a card

- With `all`, go on to the next card. Each still gets its own branch, review and PR.
  Stop the whole run, and say why and which cards remain, if the checks still fail, the reviewer's findings are
  unresolved after two rounds, a push or PR fails,
  or the work needs a decision the spec does not answer. Never build on top of a card that failed.
  End with a table of cards, PR links and each PR's base.
- Otherwise stop. If more cards remain, ask once whether to build all of them; if yes, continue as `all`.

## In low input

The user is away, so finish as many cards as can be finished well. These replace what is said above:

- **A card whose code cannot be finished:** its checks still fail after three runs, findings remain after two review rounds, or its push
  or PR fails. Commit what there is on its branch, do not push it, and set it aside with every card that depends on it. Go on with the
  others, on top of the last card that was finished. Stop only when no card is left or the cause would stop them all, such as no
  access to GitHub.
- **A decision the spec does not answer:** take the simplest choice that fits the spec, and list it in the PR under
  `## Decided without you`. Set the card aside instead if the choice could lose data, weaken security, cost money or be hard to undo.
- **No subagents:** review the diff yourself against `agents/reviewer.md`, and say in the PR that nobody else reviewed it.
- **Commands:** use only the forms these steps give, because anything else may wait for an approval nobody is there to give.

If the run is cut short, `/factory:next` continues it. End with one report: a table of cards with their PR links and bases, in the
order to merge them; the cards set aside, why, and what each needs from the user; everything decided without them; and that
`/factory:sync` moves the cards to Done after merging.
