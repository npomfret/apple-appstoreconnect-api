---
name: jenkins
description: Configuring CI on Jenkins. Use for the Jenkinsfile, the shared snowmonkey pipeline library, legs, steps, locks, timeouts, JUnit reports, artifacts and zips, secrets, deploy jobs, .jenkins/cli.json, registering a project with the estate Jenkins, and "set up CI" or "add a build step". To check status, read logs, rerun or cancel builds, use jenkins-builds.
---

Read `docs/testing.md` before choosing a pipeline. Identify the checks,
platforms and reports this project owns and which jobs verify, compare or
ship a revision. For a central pilot use the operations registry and its
runbook. The following workflow covers repository jobs on the estate
Jenkins at `https://tc.snowmonkey.co.uk/jenkins/`. The project's
`Jenkinsfile` names its legs and calls the shared `snowmonkey` library.
Use the library's job, trigger and cleanup conventions.

The operations repository `npomfret/snowmonkey-proxy-common` owns the server,
the library and the registry. The library's header comment
(`jenkins-pilot/library/vars/snowmonkeyPipeline.groovy`) is the reference for
every leg setting. The runbook (`jenkins-pilot/README.md`) covers registration,
credentials and cutover. Read both from `~/projects/snowmonkey-proxy-common`;
this section is the part every build must get right.

### Reaching the server

- **Only through `scripts/jenkins.py`**, run from the repo root as
  `python3 scripts/jenkins.py <command>`. The `jenkins-builds` skill lists its
  commands and the triage workflow.
- **Never through a browser,** and never with `curl` at the public URL. The UI
  and API both sit behind Google sign-in, which an agent cannot pass.
- **Agents may trigger and rerun builds, and cancel running or queued builds,
  as needed to complete the current task.** These are ordinary CI operations
  with standing authorization; do not ask the user to confirm them. A `Deploy`
  ships to production: run it only when the user asked for that deployment.
- Retain test-wait audit records for successful and failed waits in the leg's
  logs so timings and timeout frequency can be compared across builds.

### Files in the repo

```
Jenkinsfile          # the legs, calling the shared library
.jenkins/cli.json    # what scripts/jenkins.py needs: {"folder": "<jenkins folder>"}
scripts/jenkins.py   # the shared CLI, delivered by agent-standards; never edit it
```

- **`.jenkins/cli.json`**: `folder` is the project's Jenkins folder, the key of
  its entry in the operations registry, which can differ from the repository
  name. Add `"branch"` when the
  default branch is not `main`, and `"logDir"` (gitignored) to keep the
  consoles that `log` reads.
- **`scripts/jenkins.py`**: agent-standards' `sync.py` writes it in every
  Jenkins project. A missing command belongs in the shared template, not in a
  local copy.

### Jobs

Each repository is a Jenkins folder. The library creates its jobs from the
`Jenkinsfile`; nothing is configured by hand:

- `Verify` (`verify`) runs the configured legs at the branch tip for
  tracked jobs. The library polls every five minutes and schedules a
  clean nightly even for unchanged revisions. Read the folder's `nightly`
  slot in `jenkins-pilot/repositories.json` (Europe/London).
  Verification and shipping can move independently. A manual comparison
  alone does not establish cutover.
- `Verify commit` (`verify-commit`) runs the same legs at one exact SHA, on
  request only.
- One job per leg (`Unit Tests` is `unit-tests`) runs that leg alone at the
  revision it is given. A leg that leaves the `Jenkinsfile` has its job
  disabled, its history kept. Renaming a leg therefore starts a new job: keep
  existing names unless the history can go.
- `Deploy` (`deploy`) exists when the `Jenkinsfile` has a `deploy` block.

Polling builds the newest commit and has no path filter, so a docs-only push
also builds. The triggers belong to the library; a `Jenkinsfile` never adds
its own.

### Names

A new leg's name says what kind of check it is. Use these names:

| Name | What it runs |
|---|---|
| `Compile` | Compile, link, type-check and bundle every maintained application, package, test target and build tool. No tests, lint or audit. |
| `Static Checks` | Static policy checks, lint and dependency audit. No tests. |
| `Unit Tests` | the unit suite, and nothing else |
| `Integration Tests` | integration suites against in-process fixtures, Docker dependencies or designated test-only external services |
| `Browser Tests` | Playwright or browser-mode suites against fixtures |
| `UI Tests (iOS)` | XCUITest on a simulator, one leg per platform: `UI Tests (macOS)`, … |

Every project that compiles in any leg has a standalone `Compile` leg that
covers the whole repository without running suites, so a red compile is never
hidden inside a test leg.

### Legs

```groovy
@Library('snowmonkey') _
def toolchain = [name: 'toolchain', command: '''…assert each tool and version…''']
snowmonkeyPipeline(legs: [
    [name: 'Unit Tests', timeoutMinutes: 20, junit: 'test-reports/junit.xml',
     environment: ['npm_config_logs_dir={logs}/npm'],
     steps: [toolchain, [name: 'install', command: 'npm ci'],
             [name: 'unit', command: 'npm run test:unit']]],
])
```

- **Legs run in parallel**, each on its own executor in an empty workspace
  checked out at the exact revision and deleted afterwards. The library sets
  `TMPDIR`, `PATH` and `SOURCE_REVISION`; a leg never overrides them.
- **CI calls the project's own commands** (`npm run test:unit`,
  `./scripts/verify.sh unit`). It never re-spells what they do, so a step added
  to the developer command reaches CI too.
- **The first step asserts the toolchain**: each tool and version, failing in
  seconds with what is missing. The agent reads no shell profile.
- **Install from the lockfile:** `npm ci`, `pnpm install --frozen-lockfile`,
  `uv sync --frozen`.
- **Every leg has a `timeoutMinutes`**, measured from real builds plus a margin
  for a busy Mac.
- Steps stop at the first failure. `always: true` runs a step after an earlier
  one failed, for example a dependency audit after a type error. A `cleanup`
  step runs after everything, after a timeout too.
- **Evidence:** anything written under `{logs}` (`tmp/ci-logs/<leg>/`) is
  archived. Small files go in `artifacts`; bulky text evidence (Playwright
  reports, per-test logs, stack logs) goes in `zips`. Every job keeps a month
  of history and a week of artifacts.
- **Secrets:** `secrets: [[variable: 'API_KEY', credential: '<folder>-<name>']]`
  exposes a folder-scoped credential to the leg. Never put one in
  `environment`, and never print it: archived step logs are not masked. The
  operations repository installs credentials.
- **Docker** is the build account's Colima engine; the agent already sets
  `DOCKER_CONTEXT`.

### Locks

`high_cpu` is an estate-wide lock: legs holding it run one at a time across
every project. A leg that boots a simulator, runs Mac UI tests or drives a real
browser takes `locks: ['high_cpu']`; nothing else does. Compiles, unit suites,
`swift test` and Docker suites run unlocked unless they boot a simulator or
drive a browser. Locks are created by the operations repository; a new lock
name is added there first. Never add a per-project Xcode lock.

### Test results

Every leg that runs tests names its JUnit XML in `junit`, which gives failures
by name, per-test history and the totals `status` prints.

Use the shared report checks below.
- **Prove it on the first build.** The leg's test total in
  `python3 scripts/jenkins.py status` must match the runner's own totals.

### Delivery

`deploy: [timeoutMinutes: …, after: 'manual' | 'push', sshKey: '<folder>-production', steps: […]]`
ships only a revision a green `Verify` or `Verify commit` passed, and only from
the job's branch. `after: 'push'` deploys after each green push-started
`Verify`, never after the nightly. The SSH key reaches only the deploy's own
ssh-agent. The first production deploy from Jenkins needs the owner's
go-ahead. For Apple Ship versions and archive identity, use the
`apple-shipping` skill as well.

### What green means

The header comment of the `Jenkinsfile` says what a green build proves, how
that was measured (date, test counts), and what is **deliberately not
covered**, such as production services or device performance. Describe the
suites the build actually runs or omits. Nobody should be able to read a green
light as more than it is.

### Registering a project

The repo side (`Jenkinsfile`, `.jenkins/cli.json`) is done in the project. The
server side belongs to the operations repository: its
`jenkins-pilot/repositories.json` entry, a read-only deploy key for a private
repository, folder secrets, and the cutover that enables `Verify`. Never edit
that repository from a project. Hand the request to the user or to an agent
working in `~/projects/snowmonkey-proxy-common`, naming the folder, repository,
branch and any secrets the legs need. At cutover, the project's entry in
`agent-standards/project-guidance.json` gains the `jenkins` feature in place of
the previous CI server's, which delivers this skill and `scripts/jenkins.py` to
the project.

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
