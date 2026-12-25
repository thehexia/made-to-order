---
name: migrate
description: One-time conversion of a repository's Spec Kit features (specs/, .specify/) to OpenSpec.
disable-model-invocation: true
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

Convert this repository's Spec Kit features to OpenSpec. It runs once per repository. $ARGUMENTS

Run it from the main checkout, not a feature worktree.

## Decide what to convert

1. Stop if `openspec/config.yaml` is missing (`/factory:setup` first), if there are no `specs/*/spec.md` files, or
   if there are uncommitted changes.
2. List every Spec Kit feature on the default branch and in each worktree under `.claude/worktrees/`.
   Use `gh pr list --state all --limit 100 --json headRefName,state` for card PRs: a card's branch starts with its key.
   - **Finished:** every task is checked and every card's PR is merged.
   - **In flight:** some card has an open PR. Leave it alone and say to merge or close those PRs, then run this again.
   - **Unfinished:** anything else.
   If a feature's state is unclear, for example it has no cards or `gh` fails, ask.
3. Show one table: feature, state, new change name, and what will happen. The change name is the folder name without
   its number. For an unfinished feature it must be its worktree's folder name, which is how the factory finds it.
   Ask once for approval, and whether to delete the old `specs/`, `.specify/` and `.claude/skills/speckit-*`
   afterwards (git history keeps them). Anything the user already answered above needs no question.

## Convert one feature

1. `openspec new change <name>`.
2. Convert the task lists with the script. It takes several features at once:

       python3 -I "${CLAUDE_PLUGIN_ROOT}/skills/migrate/convert_tasks.py" specs/<old>:<name> ...

   Do not rewrite `tasks.md` yourself, except for tasks it says it could not number.
3. Run `openspec instructions proposal --change <name> --json`, and the same for `specs` and `design`, and follow their
   formats. Only restate what the old files say. Do not add, drop or improve requirements; if something has
   no place, put it in `design.md` and mention it.

   | Spec Kit | OpenSpec |
   |---|---|
   | `spec.md` input, story goals, scope, assumptions | `proposal.md`: why, what changes, capabilities, impact |
   | `Epic: KEY-123` | the same line, under the title of `proposal.md` |
   | `FR-001` requirements, and measurable `SC-001` criteria that describe behavior | `### Requirement:` in `specs/<capability>/spec.md`, using SHALL or MUST |
   | acceptance scenarios and edge cases | `#### Scenario:` with WHEN and THEN, under the requirement they prove |
   | clarifications, and anything assumed | the requirement they settled, and `## Decisions` and `## Assumptions` in `proposal.md` (`None recorded` if empty) |
   | `plan.md`, `research.md`, `data-model.md`, `contracts/` | `design.md`: context, decisions with alternatives, risks |
   | `quickstart.md` | a `## Manual checks` section in `design.md` |
   | `checklists/` | not carried over |

   Every requirement needs a scenario. If the old spec has none for it, write the plainest one its text supports, and
   list those requirements in the report. Where a later feature changed an earlier requirement, use MODIFIED with the full new text.
4. Check that every `FR-` number is covered, then run `openspec validate <name> --type change --strict` and fix what it reports.

## Project principles

If `.specify/memory/constitution.md` has been filled in (no `[PRINCIPLE_1_NAME]` placeholders), add its rules to
`context:` in `openspec/config.yaml`, which OpenSpec gives to every later proposal. Commit it with the converted features.

## Finished features

1. `git switch -c spec/openspec-migration <default-branch>` in the main checkout.
2. Convert them in number order. Archive each before starting the next, because later ones build on its specs:
   `openspec archive <name> --yes`. It does not check for unfinished tasks, so use it only on finished features.
   The archive folder gets today's date.
3. Run `openspec validate --specs`, then commit `openspec/`.
4. If the user agreed to delete the old files, find mentions of the old paths outside them (such as in the README or
   CLAUDE.md), point those at the new ones, remove the old files with `git rm -r`, and commit that separately.
   Keep the old folder of any feature that was not converted, and `.specify/` while one remains.

## Unfinished features

Work in the feature's worktree, on its `spec/` branch. If it has no worktree, create one as `/factory:feature` does.
It needs the OpenSpec setup, so if `openspec/config.yaml` is missing there, merge the default branch into it first.
Convert it, but never archive it, and leave its Jira cards as they are. Then run this, fix what it reports, and commit:

    python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" lint

## Finish

Report a table of features, their new location, how many requirements each had before and after, and the requirements
whose scenarios you had to write. Offer to push the migration branch and open its PR. Never merge it.
