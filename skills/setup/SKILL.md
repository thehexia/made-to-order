---
name: setup
description: Set up the software factory in the current repository (OpenSpec init if needed, Jira project, .factory.json).
disable-model-invocation: true
argument-hint: "[JIRA_PROJECT_KEY]"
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

Set up the factory in the current repository. Requested Jira project key: $ARGUMENTS

1. Check `openspec --version`. If it is missing, ask before installing it with `npm install -g @fission-ai/openspec`.
2. If `openspec/config.yaml` does not exist, initialize OpenSpec, for this project only. Read `openspec init --help`:
   if it lists `--scope`, run `openspec init --tools <agents> --scope project`, otherwise `openspec init --tools <agents>`.
   `<agents>` is the name on its list for the tool you are running in, plus any other the user wants to use here, joined by commas.
   Without `--scope` newer versions install skills for every project on the machine. If the file exists, run init only
   if this agent has no `openspec-propose` skill here, and only for this agent.
3. Give OpenSpec the factory's rules. In `openspec/config.yaml`, add these under `rules:`, keeping what is there:

   ```yaml
   rules:
     tasks:
       - Each `##` group becomes one Jira card and one pull request, so make it reviewable on its own and leave the build and tests passing.
       - Use as few groups as the work allows. Fold setup, tests and docs into the group that needs them.
   ```
4. If `.factory.json` does not exist, create it as `{ "jiraProject": "<KEY>" }`. If no key was given,
   list the Jira projects the user can create in and ask which one. Keep an existing file unless a key was given.
   If it has neither `lowInput` nor `jiraApproval`, ask how much to be involved, and save the answer:
   - approve each stage, the Jira issues and each card's build: `"lowInput": false`;
   - low input: answer questions and accept the proposal, then be away while the cards are created and built into pull requests:
     `"lowInput": true`. Say that it relies on good `verify` checks.
5. If `.factory.json` has no `verify`, propose one: the commands every card must pass before its PR, run in order from the
   repository root. Take them from what the repository already has (package scripts, Makefile, CI workflows), quick ones
   first. Each card is built in a fresh worktree, so start with the install command if the checks need one, such as
   `npm ci`. They must finish on their own and leave no uncommitted files. Show the list and ask the user to
   confirm or change it; anything runnable works, including their own script. Save it as `"verify": ["...", "..."]`,
   and run `python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" verify` once. If a check fails, show it and ask whether to
   drop it or fix the cause first. If the user wants none, leave `verify` out and say that nothing will be enforced.
6. Check `gh auth status` and `git remote -v`, and report anything missing. If `gh stack --help` fails, ask whether to install GitHub's
   extension for stacked pull requests with `gh extension install github/gh-stack`. Without it the pull requests still build on each other,
   but GitHub does not show or merge them as a stack.
7. Commit what this setup created, by name and without pushing: `.factory.json`, `openspec/`, and the OpenSpec files
   `git status` shows in the folders for each tool, such as `.claude/` and `.agents/`. Feature worktrees only see committed files.
8. If the repository still has Spec Kit's `.specify/` or `specs/`, leave them and tell the user to run `/factory:migrate` once.
9. If there is a `verify` list, or `lowInput` is `true`, or `jiraApproval` is `false`, say that it takes effect without asking once this commit is on
   GitHub's default branch.
10. Tell the user the next step: `/factory:feature <feature or EPIC-KEY>`, then, unless it is low input, `/factory:next` for the
   cards and `/factory:build` once they exist.
