---
name: ci
description: Use only when creating or changing a continuous integration pipeline, job definitions, build steps, triggers, schedules, runner locks, reports, artifacts or release gates. Not for checking existing builds, status, logs, failures or reruns.
---

Read `docs/ci.md` first. Identify the active provider, configuration owner, pipeline definition and supported tools for this check. A checked-in definition or historical run does not establish that a job is live.

- Map each required check in `docs/testing.md` where present to the command, runner and evidence that cover it. Reuse project entry points and shared pipeline conventions. Preserve branch filters, schedules, dependencies, resource locks and explicit release approvals.
- Pin downstream jobs to the verified revision. Isolate concurrent workspaces and clean up only resources owned by the run. Use the documented credential mechanism and keep secrets out of arguments, logs and artifacts.
- Publish reports and diagnostic evidence on failure. Preserve the original failure through cleanup. Validate the pipeline with the documented tools, then confirm the changed jobs actually ran at the intended revision. Use `deployment` before a change or push that can ship.
- Update the project runbook when ownership, triggers, commands or evidence change.

What a CI build on the estate's build machine may run, whichever CI server
schedules it.

### What may run

- **Allowed:** compiling, linting, typechecking, unit and other in-process test
  suites, browser tests against network fixtures, and iOS or macOS builds and
  tests on simulators. Docker image builds, containers, Compose and isolated
  containerized test services, including databases, are allowed in CI.
- **Use Docker for containerized dependencies:** the build-agent machine can run
  Docker. Integration tests that need PostgreSQL or another containerizable test
  dependency must run that dependency in Docker. Builds that need Docker use it; do not
  skip those tests, replace their real dependencies with fakes, or use a
  host-installed database to work around an assumed Docker ban.
  The dependencies determine the need, not the suite's label: unit tests,
  compile-only builds and iOS/macOS simulator integration tests do not require
  Docker merely because they run in CI.
- **PostgreSQL backends have integration builds:** every backend using
  PostgreSQL has an `Integration Tests` leg that exercises the real
  database in Docker. Isolate each build's containers, database state, ports and
  volumes so concurrent projects and builds cannot interfere. Clean up only the
  build's own resources when it finishes.
- **Authenticated external compatibility tests are allowed** against explicitly
  designated test-only projects, accounts or deployed test environments. Use
  controlled test credentials through the shared secret-storage policy and
  verify the target identity before making changes. Docker or an emulator is
  not a substitute when the test must establish the real provider's behaviour.
  Each suite owns its test resources and cleans them up on success and failure;
  report cleanup failures without hiding the original test failure.
  If forced termination prevents teardown, recover abandoned suite-owned state
  at the next startup before seeding or running tests; fail if recovery fails.
  A suite may exclusively own a whole test project when it needs global fixtures:
  serialize its CI builds and prohibit concurrent local runs against that project.
  Keep production, personal and other suites' data out of that project.
  This does not authorize production data access or mutations against production
  services; keep those outside ordinary CI verification.
- A build brings or selects its own toolchain and never installs software on
  the build machine.

### Test report checks

Trace each test step through the project's runner to the JUnit files
the provider imports. Use its existing reporter or converter. Check the
actual output paths and case names, including parameterised cases.

- For native JUnit reporters such as Vitest and pytest, configure the XML
  output and verify the published counts.
- If Node emits cases outside a suite, use the project's normalisation
  step even after a failing run. Preserve the runner's failure status and
  fail if conversion fails. A successful converter cannot clear a test failure.
- For Xcode result bundles, check how the project converts `.xcresult`
  cases to JUnit, for example via `xcrun xcresulttool`. Keep the original
  evidence available for diagnosis according to the project's retention rules.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
