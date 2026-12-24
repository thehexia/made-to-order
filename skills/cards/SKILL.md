---
name: cards
description: Turn the current Spec Kit feature's tasks.md into Jira cards, one per phase or user story. Use after tasks are generated and analyzed.
---

1. Read `.factory.json` for `jiraProject`. If it is missing, ask the user to run `/factory:setup`.
2. Read the current feature's `spec.md`, `plan.md` and `tasks.md` under `specs/`. If there is no `tasks.md`, stop and say so.
3. Draft one card per phase or user story, not per task. Each has: summary, its task IDs,
   acceptance criteria taken from the spec, and the cards it depends on.
4. Skip any phase that already has a card key recorded in `tasks.md`, so reruns do not duplicate.
5. Show the drafted list and wait for the user's approval.
6. Create the cards as Stories with the Atlassian tools, with the `Epic:` key from `spec.md` as their parent.
   If `spec.md` has no Epic key, ask for one or create the Epic first, with approval. If those tools are unavailable, say so; never invent keys.
7. Record each key in `tasks.md` as `Jira: KEY-123` under its phase heading, right after that card is created.
