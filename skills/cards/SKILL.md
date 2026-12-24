---
name: cards
description: Turn the current OpenSpec change's tasks.md into Jira cards, one per task group. Use after the proposal is accepted.
---

In Codex, read `CODEX.md` first. It is in the plugin's folder, two above this file's.

1. Read `.factory.json` for `jiraProject`. If it is missing, ask the user to run `/factory:setup`.
2. Read `proposal.md`, `specs/`, `design.md` (if there is one) and `tasks.md` in `openspec/changes/<name>/`, where
   `<name>` is the worktree's folder name. If there is no `tasks.md`, stop and say so.
3. Draft one card per `##` group that has tasks, not per task. Each has: summary, its task IDs,
   acceptance criteria taken from the scenarios in `specs/`, and the cards it depends on.
4. Skip any group that already has a card key recorded in `tasks.md`, so reruns do not duplicate. If such a
   group has no `Depends:` line, propose one and include it in the list for approval.
5. Show the drafted list and wait for the user's approval.
6. Create the cards as Stories with the Atlassian tools, with the `Epic:` key from `proposal.md` as their parent.
   If there is no Epic key, ask for one or create the Epic first, with approval. If those tools are unavailable, say so; never invent keys.
7. Create them in dependency order. Right after each card is created, record it under its group heading in
   `tasks.md`, as two lines:

       Jira: KEY-123
       Depends: KEY-121, KEY-122

   Write `Depends: none` for a card that depends on nothing.
8. Run this alone, and fix what it reports about `tasks.md`:

       python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/factory.py" lint
