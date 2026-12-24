---
name: next
description: Do the next factory stage for the current feature, explaining it and checking in with the user.
disable-model-invocation: true
argument-hint: "[feature description | EPIC-KEY]"
---

Do exactly one stage, then stop. Input: $ARGUMENTS

## Find the stage

If `.factory.json` is missing, ask the user to run `/factory:setup` and stop.
The current feature folder is `feature_directory` in `.specify/feature.json`. Its `factory.json`
lists finished stages that leave no file: `{ "done": ["clarify", "analyze"] }`.

If the input describes a new feature or names an issue key that is not the current feature's Epic,
the stage is **start**. Otherwise take the first that applies:

| Condition | Stage | Run | Ask the user to check |
|---|---|---|---|
| no current `spec.md` | start | see below | |
| no `plan.md`, `clarify` not done | clarify | `speckit-clarify` | the answers match what they meant |
| no `plan.md` | plan | `speckit-plan` | approach, dependencies, what it touches |
| no `tasks.md` | tasks | `speckit-tasks` | nothing missing, phases small enough to be one PR |
| `analyze` not done | analyze | `speckit-analyze` | how to resolve each finding |
| a phase has no `Jira:` key | cards | `factory:cards` | the card list |
| otherwise | build | do not run it | tell them to run `/factory:build` |

## Start

1. Without input, ask what they want to build.
2. If the input is an issue key, read it and use its summary and description. If it is not an Epic, ask before going on.
   Otherwise draft an Epic, show it, wait for approval, and create it in `jiraProject`. Never invent a key.
3. Run `speckit-specify` with the description, then add `Epic: KEY-123` near the top of `spec.md`.

## Every stage

1. Before running, say in two lines which stage this is and what it produces.
2. Run it with the Skill tool.
3. Summarize the result, including open questions and assumptions, and say what to check.
4. Ask whether to accept, revise or pause. Revise means rerun or edit this stage.
5. Only on accept, for clarify and analyze, add the stage to the feature's `factory.json`.
   If analyze findings changed the spec, plan or tasks, leave analyze unrecorded so it runs again.
6. End by saying to run `/factory:next` for the following stage. Do not start it yourself.
