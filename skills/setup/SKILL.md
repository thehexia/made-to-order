---
name: setup
description: Set up the software factory in the current repository (OpenSpec init if needed, Jira project, .factory.json).
disable-model-invocation: true
argument-hint: "[JIRA_PROJECT_KEY]"
---

In Codex, read `CODEX.md` first. It is in the plugin's folder, two above this file's.

## Running git, gh and openspec

Run each `git`, `gh` or `openspec` command alone: no `cd`, `-C`, `&&`, pipes or `$(...)`. The gate approves only
that shape. Stage files by name, and give commit messages as `-m` arguments (one per paragraph, no newlines).

Set up the factory in the current repository. Requested Jira project key: $ARGUMENTS

1. Check `openspec --version`. If it is missing, ask before installing it with `npm install -g @fission-ai/openspec`.
2. If `openspec/config.yaml` does not exist, initialize OpenSpec, for this project only. Read `openspec init --help`:
   if it lists `--scope`, run `openspec init --tools <agents> --scope project`, otherwise `openspec init --tools <agents>`.
   `<agents>` is `claude` in Claude Code, `codex` in Codex, or `claude,codex` if the user wants both here.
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
5. If `.factory.json` has no `verify`, propose one: the commands every card must pass before its PR, run in order from the
   repository root. Take them from what the repository already has (package scripts, Makefile, CI workflows), quick ones
   first. Each card is built in a fresh worktree, so start with the install command if the checks need one, such as
   `npm ci`. They must finish on their own and leave no uncommitted files. Show the list and ask the user to
   confirm or change it; anything runnable works, including their own script. Save it as `"verify": ["...", "..."]`,
   and run `python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" verify` once. If a check fails, show it and ask whether to
   drop it or fix the cause first. If the user wants none, leave `verify` out and say that nothing will be enforced.
6. Check `gh auth status` and `git remote -v`, and report anything missing.
7. Commit what this setup created, by name and without pushing: `.factory.json`, `openspec/`, and the OpenSpec files
   `git status` shows under `.claude/` and `.agents/`. Feature worktrees only see committed files.
8. If the repository still has Spec Kit's `.specify/` or `specs/`, leave them and tell the user to run `/factory:migrate` once.
9. If there is a `verify` list, say that it runs without asking once this commit is on GitHub's default branch.
10. Tell the user the next step: `/factory:feature <feature or EPIC-KEY>`, then `/factory:next` for the cards,
   and `/factory:build` once they exist.
