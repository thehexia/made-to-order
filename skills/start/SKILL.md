---
name: start
description: Start a feature in the factory, creating or adopting its Jira Epic and then writing the spec with Spec Kit.
disable-model-invocation: true
argument-hint: "<feature description | EPIC-KEY>"
---

Start a feature from: $ARGUMENTS

1. Read `.factory.json` for `jiraProject`. If it is missing, ask the user to run `/factory:setup`.
2. If the argument is an existing issue key, read that issue and use its summary and description as the
   feature description. If it is not an Epic, say so and ask before going on.
3. Otherwise draft an Epic (summary and a short description of the goal), show it, wait for approval,
   and create it in `jiraProject` with the Atlassian tools. If those tools are unavailable, say so; never invent a key.
4. Run `/speckit-specify` with the feature description.
5. Add `Epic: KEY-123` near the top of the new feature's `spec.md`.
6. Tell the user the next steps: `/speckit-clarify`, `/speckit-plan`, `/speckit-tasks`, `/speckit-analyze`, `/factory:cards`.
