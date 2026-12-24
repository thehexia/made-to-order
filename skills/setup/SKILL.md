---
name: setup
description: Set up the software factory in the current repository (Spec Kit init if needed, Jira project, .factory.json).
disable-model-invocation: true
argument-hint: "[JIRA_PROJECT_KEY]"
---

## Running git and gh

Run each `git` or `gh` command alone: no `cd`, `-C`, `&&`, pipes or `$(...)`. The gate approves only that
shape. Stage files by name, and give commit messages as `-m` arguments (one per paragraph, no newlines).

Set up the factory in the current repository. Requested Jira project key: $ARGUMENTS

1. If `.specify/` does not exist, initialize Spec Kit. Use `specify` if installed, otherwise
   `uvx --from git+https://github.com/github/spec-kit.git specify`:
   `specify init --here --force --integration claude`
   If a flag is rejected, read `specify init --help` rather than guessing.
   If `.specify/` already exists, do not run init.
2. If `.factory.json` does not exist, create it as `{ "jiraProject": "<KEY>" }`. If no key was given,
   list the Jira projects the user can create in and ask which one. Keep an existing file unless a key was given.
3. Check `gh auth status` and `git remote -v`, and report anything missing.
4. Commit what this setup created (`.factory.json`, `.specify/`, `.claude/skills/speckit-*`), those files only,
   without pushing. Feature worktrees only see committed files.
5. Tell the user the next step: `/factory:feature <feature or EPIC-KEY>`, then `/factory:next` for each
   following stage, and `/factory:build` once the cards exist.
