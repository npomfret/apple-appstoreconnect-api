---
name: task-files
description: Plan, track and record substantial work in a committed tasks/ file. Use when starting a multi-step feature, migration or investigation, when asked to plan, write up an approach, track something, or record a decision, its evidence or progress so far, and when updating, completing, deferring or deleting a task. Not for small edits a commit message can explain.
---

Use one committed task file for planned work, and for unplanned work whose problem, solution and evidence need more than a reasonable commit message. Update an existing task when it already owns the work.

Substantial work must have an accompanying, updated task file. An appropriate concise commit message identifies the change and its purpose. The task file can replace a detailed commit message by carrying the rationale, decisions, progress and verification evidence.

Keep optional work out of the current task and its acceptance criteria. Do not invent low-value work: just-in-case tasks, pedantic nits and fixes for problems that may never happen do not create tasks. Surface follow-up work well worth doing, such as verified important incidental bugs, missing meaningful tests and security flaws, prominently, and create a separate task file for it only when the user agrees. Required callers, tests and migrations remain in scope.

An explicit standing instruction to plan repairs is already authorisation: do not ask again. In particular, encountered required-data contract violations follow the standing required-data policy: record an evidence-backed repair plan when the repair is independent of the current implementation. This does not authorise unrelated implementation work or speculative tasks.

- A task file records intent and evidence, not a decided design. Whoever implements it re-checks its claims about existing code, and treats any claim that justifies new code as a hypothesis to verify, before relying on them. Support such a claim with the checked source and callers.
- Place `<slug>.md` in the nearest relevant `tasks/` folder, usually at the project root. More complex projects may also have `tasks/` folders in relevant subdirectories, such as `client/tasks/` and `server/tasks/`. Keep existing useful naming/grouping conventions; other documentation belongs in `docs/`.
- Start with the issue and why it matters. Add approaches, decisions, a plan, observable success criteria, evidence and remaining work as they become useful. Avoid empty headings and chronological diaries; revise the current account in place.
- Update the task alongside its implementation. Work is dev-complete when the implementation is finished, required automated verification passes, and its commits have landed on the default branch and been pushed; otherwise record the exact blocker. Manual testing by the user does not belong in the task file and does not delay dev-completion or task deletion.
- Reference code by file, class, method or other stable symbol name. Do not use line numbers in task files because they drift as code changes.
- Keep references to task files out of code, comments and durable docs: completed task files are deleted. Commit messages may name them.
- Delete the task when its work is dev-complete. Record the result and automated verification in the accompanying task file, preserve any durable product/architecture conclusion in `docs/`, then delete the completed task in a separate follow-up commit. Move genuine remaining development work to a narrower task first; do not keep a completed task open for manual testing.
- Deferred work is not dev-complete. Record the deferral in the task file or move it into a `deferred/` subdirectory of the relevant `tasks/` folder. Keep the task until the work is dev-complete; deferral is never a reason to delete it.

An established project tracker, folder or template may serve the same purpose. Record that convention once rather than adding another tracking system.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
