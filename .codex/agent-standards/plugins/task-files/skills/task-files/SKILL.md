---
name: task-files
description: Plan, track and record substantial work in a committed tasks/ file. Use when starting a multi-step feature, migration or investigation, when asked to plan, write up an approach, track something, or record a decision, its evidence or progress so far, and when updating, completing, deferring or deleting a task. Not for small edits a commit message can explain.
---

Use one committed task file for planned or substantial work and whenever a reasonable commit message cannot explain the problem, solution and evidence.

- Update the existing task or established tracker. Otherwise use `<slug>.md` in the nearest relevant `tasks/` folder.
- Start with the problem and why it matters. Maintain decisions, observable acceptance criteria, progress, verification, blockers and remaining work alongside implementation. Revise in place.
- Recheck design claims against source and callers. Cite stable symbols or paths. Keep temporary task references out of code and durable documentation.
- Include necessary callers, tests and migrations. Ask before creating separate tasks for important incidental findings. Standing instructions already authorise evidence-backed repair plans for required-data violations.
- Record deferrals in place or under `deferred/`. Keep deferred tasks until complete.
- Record the result and automated verification with the final implementation commit. Preserve durable decisions in `docs/` and move outstanding development into narrower tasks.
- Once implementation and automated checks are complete and the commits have landed and reached the remote default branch, delete the task in a separate commit. Manual testing belongs outside this lifecycle.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
