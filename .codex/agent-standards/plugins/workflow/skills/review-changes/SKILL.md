---
name: review-changes
description: Independent review of finished work before it is committed. Use for "review this", "look over this branch for bugs or missed requirements", "check my changes", "is this ready", a second opinion on a diff, branch or PR, and before committing any behaviour, refactor, test, configuration or tooling change. Not for typo, formatting or task-file edits, and not a substitute for running tests.
---

# Review changes

Implementers wait for the verdict. Assigned reviewers perform the checks themselves without spawning another reviewer.

Have significant work independently reviewed before commit. This covers behaviour, refactors, tests, configuration and tooling. Trivial wording, formatting and task-only edits are exempt.

- Before naming a reviewer, check `AGENTS.md` for required project reviews and verify which agents are available in this harness (Codex project definitions in `.codex/agents/`, Claude project agents and enabled plugins). Include all required project reviews.
- Implementers spawn an independent reviewer (Codex `spawn_agent`, Claude Agent tool). Use `database-change-reviewer` for schema, SQL or migrations and `ui-change-reviewer` for screens, components or copy when configured. If no specialist matches, select `change-reviewer`. Name only available agents.
- Supply the diff, files or revision range, success criteria, relevant patterns, reuse evidence and reasons for departures. Flag unverified assumptions.
- Reviewers independently check scope coverage, comparable code and tests, and any duplicated or bypassed mechanisms. Search relevant workspaces and shared packages by purpose and name, inspect callers and widen uncertain searches. Report searches, relevant callers and pattern comparisons. Require prior agreement for duplication. Shared standards override conflicting precedent.
- Trace required inputs from validation through producers and callers. Reject effects before validation, undocumented defaults or absence, unchecked casts and concealed failures even when tests pass. Require repairs in scope and concrete plans for independent violations.
- Report substantive findings with evidence. Skip cosmetic preferences. Tests and review are both required.
- Resolve each finding or explain why it is incorrect before committing. Report the verdict and resolution.

## Rule sources by change type

The reviewer loads the applicable skills available in the project before judging. Check project guidance for local equivalents. Select by what the diff touches: tests (`test-design`, plus `browser-testing` or `ios-ui-testing`), UI (`ui-implementation`, `web-factoring`), SQL or schema (`database`), logging or error paths (`auditing`), scripts (`scripting`), configuration or secrets (`runtime-configuration`), HTTP (`http-boundaries`), async or cached state (`stateful-workflows`), application contracts, structure and dependencies (`application-design`), CI (the project’s applicable build-configuration skill), gates and lint (`verification-gates`).

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
