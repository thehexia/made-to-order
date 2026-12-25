# Running the factory's skills in Codex

The skills are written for Claude Code. In Codex, read them with these replacements.

| In a skill | In Codex |
|---|---|
| `/factory:<name>` | `$factory:<name>`, also when you tell the user what to run |
| `$ARGUMENTS`, left as is | what the user wrote along with the skill's name |
| The plugin's folder: `${...PLUGIN_ROOT}`, left as is | the absolute path of the folder holding this file. The gate accepts no variables, so write it out |
| `AskUserQuestion` | ask in messages, one question at a time, as described under "Questions" |
| Running a skill as a skill | open that skill's `SKILL.md` and follow it |
| The `factory:reviewer` subagent | a new subagent told to follow `agents/reviewer.md`, given the diff's base branch, the card and its criteria. If you cannot start one, ask the user to run `/review` and tell you the result |
| `transitionJiraIssue` and other Atlassian tools | the same tools, from an MCP server whose name contains `atlassian` |

## Questions

Ask one question per message, then end your turn and wait for the answer. Never list the questions together, even when
you already know them all, and do not say what the later ones are. Lay each one out like this:

    Question 1 of about 4: Who can see a shared list?

    A. Only people with the link (recommended): simplest, but anyone they forward it to can see it
    B. Only people you invite: needs accounts
    C. Everyone

    Reply with a letter, or in your own words.

Use each answer to choose the next question: drop those it settles, and change those it affects. If the user answers several at
once or says to decide for them, go along with that. Write nothing until the last one is answered.

## Worktrees

A Codex session cannot move to another folder, so where a skill switches into a feature's worktree, stay in the session
and work there from outside: set the working directory of every command to the worktree, and edit its files by absolute path.
The gate judges each command by its working directory, so one run without it acts on the main checkout. Leaving a
worktree needs nothing.

## Approvals

- The gate blocks what it would ask about in Claude Code. Do not look for another way: tell the user what to run.
- To create an Epic or cards, show the full list first and ask the user to reply with exactly `approve jira`. That reply
  allows creating issues in this repository's Jira project until your turn ends, so create them all in that turn.
  Never write the reply for them. Other Atlassian writes stay blocked.
- Git keeps a worktree's data outside its folder. If the sandbox blocks a `git` command, or `factory.py verify` says it
  cannot save its record, run that same command again with a request to run outside the sandbox. The gate approves the expected ones.
