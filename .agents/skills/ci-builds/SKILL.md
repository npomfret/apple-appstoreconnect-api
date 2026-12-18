---
name: ci-builds
description: Use to check whether CI is green, identify the tested commit, investigate a red build or failed test, inspect the queue, logs and artifacts, or trigger, watch, rerun or cancel a build. Not for creating or editing pipelines.
---

Read `docs/ci.md` first for the active job, permitted operations, credentials and command syntax. Use `docs/troubleshooting.md` for local evidence. Distinguish historical results, manual comparisons, verification and release jobs.

1. Check status, trigger policy and the remote revision. Match the exact run and its downstream jobs by ID and revision. A newer job result may belong to another run.
2. Inspect structured failures, then the relevant archived logs or a narrow console excerpt. Check checkout, runner, timeout and reporting failures when tests do not explain the result. Compare with the command and source at the tested commit.
3. Consult history before attributing a failure to flakiness. Compare repeated runs of unchanged inputs and identify the first bad revision where possible.
4. For an authorised action confirm the target, revision and downstream effects first. Use `deployment` and the local release procedure for anything that can ship. Never resume paused jobs as a fallback. Keep credentials in the approved tool.
5. Use the supported wait command where available. After an ambiguous response inspect the queue and recent runs before retrying. A wait timeout does not cancel the build.
6. Report the run URL or ID, revision, failed jobs, decisive evidence and coverage gaps. A green run covers only the jobs it actually executed at that revision.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
