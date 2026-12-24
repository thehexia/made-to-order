---
name: sync
description: Move the current feature's Jira cards to match the state of their branches and pull requests. Use after PRs are merged, and before building.
---

Status names come from `statuses` in `.factory.json`, defaulting to
`{ "started": "In Progress", "review": "QA", "done": "Done" }`.

1. Read the card keys from the feature's `tasks.md` and the Epic key from `spec.md`.
2. Run `gh pr list --state all --limit 100 --json headRefName,state,url`. A card's PR is the one whose branch starts with `<KEY>-`.
3. For each card: merged PR means `done`; open PR means `review`; no PR leaves it where it is.
   A closed, unmerged PR is reported, not moved.
4. The Epic is `done` only when every card is.
5. Move with `transitionJiraIssue`, passing only `cloudId`, `issueIdOrKey` and `targetStatus: { "name": ... }`.
   Never move a card backwards from `done`, and skip cards already in the right status.
6. If a status name does not exist on the board, report the available ones and ask which to save in `.factory.json`.
7. Report what moved, in one line per card.
