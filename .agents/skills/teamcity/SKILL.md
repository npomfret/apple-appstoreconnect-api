---
name: teamcity
description: Configuring CI on TeamCity. Use for .teamcity/settings.kts, build configurations, legs and composites, triggers and nightly schedules, test reports, Apple simulator locks, TestFlight delivery, attaching a project to the server, and "set up CI" or "add a build step". To check status, read logs, rerun or manage the queue, use teamcity-builds.
---

Every project that builds in CI builds on our own TeamCity server,
`ci.snowmonkey.co.uk`, and every build on it follows one recipe. A project does
not invent its own shape, names or triggers: read a sibling project's
`.teamcity/settings.kts` and copy it. Good references are
`~/projects/energy-stats` (Node), `~/projects/fantasy-football` (Node, several
legs, browser tests) and `~/projects/super-funmax-music` (iOS and macOS on
simulators, then delivery to TestFlight).

The full background is `~/projects/agent-standards/docs/teamcity-setup.md`, at
that path on every Mac. For Apple delivery, read
`~/projects/agent-standards/docs/apple-testflight-delivery.md` as well. Those
are the reference; this is the part every build must get right.

### Reaching the server

- **Only through `scripts/teamcity.py`**, run from the repo root as
  `python3 scripts/teamcity.py <command>`. It opens an SSH tunnel to the
  TeamCity container on `snowmonkey.co.uk` and calls the REST API from there.
  The `teamcity-builds` skill lists its commands and the triage workflow.
- Retain test-wait audit records for successful and failed waits in TeamCity
  build logs so timings and timeout frequency can be compared across builds.
- **Never through a browser,** and never with `curl` at
  `https://ci.snowmonkey.co.uk`. The UI and `/app/rest` both sit behind Google
  sign-in, and an agent has no Google session, so either way ends at a login
  page.
- The access token is a full-admin credential, in iCloud Drive under
  `projects/teamcity/`. Only the script reads it, and it travels only on curl's
  stdin: never in an argument, a remote shell string, a log or a repo.
- **Agents may trigger and rerun builds, cancel running or queued builds, and
  reorder the build queue as needed to complete the current task.** These are
  ordinary CI operations with standing authorization; do not ask the user to
  confirm them or hand them back to the user to run.
- Creating a project or attaching a repo still needs the user, as described
  under "Attaching it to the server" below.

### What may run

- **Allowed:** compiling, linting, typechecking, unit and other in-process test
  suites, browser tests against network fixtures, and iOS or macOS builds and
  tests on simulators. Docker image builds, containers, Compose and isolated
  containerized test services, including databases, are allowed in TeamCity.
- **Use Docker for containerized dependencies:** the build-agent machine can run
  Docker. Integration tests that need PostgreSQL or another containerizable test
  dependency must run that dependency in Docker. Builds that need Docker use it; do not
  skip those tests, replace their real dependencies with fakes, or use a
  host-installed database to work around an assumed Docker ban.
  The dependencies determine the need, not the suite's label: unit tests,
  compile-only builds and iOS/macOS simulator integration tests do not require
  Docker merely because they run in CI.
- **PostgreSQL backends have integration builds:** every backend using
  PostgreSQL has an `Integration Tests` configuration that exercises the real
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
- The three build agents are one shared Mac (`macstudio.local`, macOS/arm64,
  agents running as `nickpomfret`). A build brings or selects its own toolchain
  and never installs software on the host.

### Files in the repo

```
.teamcity/settings.kts   # the build, Kotlin DSL, `version = "2026.1"`
.teamcity/pom.xml        # copied from a sibling; rename name/groupId/artifactId
.teamcity/cli.json       # what scripts/teamcity.py needs to know about this project
scripts/teamcity.py      # the shared shim, byte-identical everywhere
```

- **`pom.xml`**: `groupId` is the TeamCity project id, in PascalCase from the
  repo name (`EnergyStats`). `artifactId` is that id plus `_dsl`.
- **`cli.json`**:
  ```json
  {
    "project": "EnergyStats",
    "composite": "AllChecks",
    "buildTypes": ["StaticChecks", "UnitTests", "AllChecks"],
    "testLegs": ["UnitTests"],
    "logDir": "tmp/teamcity"
  }
  ```
  The `logDir` must be gitignored.
- **`scripts/teamcity.py`**: copy it from a sibling project, or from
  `~/projects/agent-standards/templates/teamcity-shim.py`. Never edit it.
  agent-standards' `sync.py` rewrites it in every repo that has a
  `.teamcity/cli.json`.
- **Imports**: copy them exactly from a sibling `settings.kts`. Adding one that
  looks right can break a symbol that already resolves from the wildcard import.

### Names

Every build configuration's name says what kind of check it is. Its Kotlin id
is the name with spaces and brackets removed, so the REST id is the project id
plus that, for example `EnergyStats_UnitTests`. Use only these names:

| Name | Id | What it runs |
|---|---|---|
| `Compile` | `Compile` | Compile, link, type-check and bundle every maintained application, package, test target and build tool. No test execution, lint or dependency audit. |
| `Compile (<product>)` | `Compile<Product>` | Compile an independently verified product, such as an optional admin tool, without changing the application's shipping gates. |
| `Static Checks` | `StaticChecks` | Static policy checks, lint and dependency audit. No test execution. |
| `Unit Tests` | `UnitTests` | the unit suite, and nothing else |
| `Integration Tests` | `IntegrationTests` | integration suites against in-process fixtures, Docker dependencies or designated test-only external services |
| `Browser Tests` | `BrowserTests` | Playwright or browser-mode suites against fixtures |
| `UI Tests (iOS)` | `UiTestsIos` | XCUITest on a simulator, one configuration per platform: `UI Tests (macOS)`, … |
| `All Checks` | `AllChecks` | the composite. It runs nothing itself, and is the one light per commit. |
| `TestFlight Delivery` | `TestFlightDelivery` | delivery of the revision `All Checks` passed |
| `Deploy (Production)` | `DeployProduction` | a deployment configuration, one per target |

Never `Tests`, `Unit`, `Checks`, `Verify`, `Verdict` or `Build & Unit`. If a
new kind of leg is needed, choose a name consistent with the table and add it to this table
in agent-standards first.

Every project that performs compilation in any CI leg has a standalone `Compile`
configuration, runnable without starting a test or delivery build. Independently
verified products may have their own named Compile configurations; together they
cover the whole repository without changing which products gate shipping. Include each in
the verification composite, or as a snapshot dependency of the existing entry
leg when the project has no composite. Compile all maintained workspaces and
tooling, production bundles, test sources and native test bundles without running
their suites. Apple projects cover their shipped platforms and SDKs in Debug and
Release, including extensions and shared packages. Test builds may still compile
as a prerequisite, but they are not the only compiler coverage. Reuse the
project's existing build commands and preserve existing build UUIDs when renaming.

To rename an existing configuration, keep its history by putting its current
`uuid` in the DSL, read with `python3 scripts/teamcity.py settings --json`:

```kotlin
id("UnitTests")
uuid = "<the configuration's existing uuid>"
```

Without the uuid, TeamCity deletes the old configuration, creates a new one, and
the build counter restarts at #1. Update `cli.json` in the same commit.

### Shape

- **Legs plus a composite.** Each kind of check is its own configuration, so a
  red build says what broke, the legs can run at the same time on the three
  agents, and per-test history belongs to a build that only runs tests.
  `All Checks` is `type = BuildTypeSettings.Type.COMPOSITE` and takes a
  `snapshot(...) { onDependencyFailure = FailureAction.ADD_PROBLEM }` on each
  leg. A project with a single leg needs no composite.
- **The triggers go on the composite only.** It pulls its legs in, so there is
  one trigger and one place to change it.
- **CI calls the project's own commands** (`npm run test:unit`,
  `./scripts/verify.sh unit`). It never re-spells what they do, so a step added
  to the developer command reaches CI too.
- **Every leg** has:
  - `maxRunningBuilds = 1`
  - `param("env.TMPDIR", "%system.teamcity.build.tempDir%")`, because the shared
    Mac's own temp dir is used by every project on it
  - `vcs { root(DslContext.settingsRoot) }`
  - an `executionTimeoutMin`
- **No agent requirements.** The agents report no capability that honestly means
  "has Node 22", and a build that no agent accepts sits in the queue looking
  like an outage. Make the first step a toolchain check: it asserts each tool and
  version and fails in seconds, naming what is missing. Agents are daemons that
  never read a shell profile, so load nvm or corepack explicitly, and hand
  `PATH` to later steps with
  `##teamcity[setParameter name='env.PATH' value='…']`.
- **Install from the lockfile:** `npm ci`, `pnpm install --frozen-lockfile`,
  `uv sync --frozen`.
- **Cleanup:** `cleanup { baseRule { artifacts(days = 7); history(days = 30) } }`.

### Triggers

```kotlin
val onlyWhatCanChangeTheVerdict = """
    +:**
    -:tasks/**
    -:docs/**
    -:.claude/**
    -:.codex/**
    -:.idea/**
    -:**/*.md
    -:*.md
""".trimIndent()

triggers {
    vcs {
        branchFilter = "+:<default>"
        triggerRules = onlyWhatCanChangeTheVerdict
    }
    schedule {
        schedulingPolicy = daily { hour = 22; minute = 0; timezone = "Europe/London" }
        branchFilter = "+:<default>"
        triggerBuild = always()
        withPendingChangesOnly = false
        enforceCleanCheckout = true
        enforceCleanCheckoutForDependencies = true
    }
}
```

- **Both Markdown rules are required.** `**/*.md` does not match a file at the
  repository root.
- **Every TeamCity project queues a nightly at 22:00 Europe/London.** A green build proves the code passed against
  that day's dependencies, toolchain and date. Without
  `withPendingChangesOnly = false` the nightly never runs on an unchanged repo.
  Without the two `enforceCleanCheckout` lines, the composite reuses yesterday's
  legs and goes green having run nothing.
- **Queue together at 22:00.** All projects use the same 22:00 schedule.
  Builds start as agents and shared resource locks become available.
- **A delivery configuration follows the composite.** A nightly then means a
  nightly delivery. Decide that deliberately (see the Apple doc).

### Test results

Every leg that runs tests publishes JUnit XML to the Tests tab, which gives
failures by name, per-test history, flaky detection and muting:

```kotlin
artifactRules = "test-reports/junit.xml => test-reports"
features {
    feature {
        type = "xml-report-plugin"
        param("xmlReportParsing.reportType", "junit")
        param("xmlReportParsing.reportDirs", "+:test-reports/junit.xml")
        param("xmlReportParsing.verboseOutput", "true")
    }
}
```

- **Vitest and pytest** nest their output correctly and need nothing extra.
- **`node --test`** emits bare `<testcase>` elements. Wrap them with
  `wordy-gamey`'s `scripts/junit-wrap.mjs`, run with `;` rather than `&&` so a
  failing run still writes its report.
- **xcodebuild**: convert the `.xcresult` with `xcrun xcresulttool`, as
  `super-funmax-music`'s `apple/scripts/run_tests.py` does. It adds no
  dependency.
- **Prove it on the first build.** The log's
  `report processed: N suites, M tests` line must match the runner's own totals,
  not merely show that a file was parsed.

### Apple builds

- For Ship version selection, archive stamps and exact-build recovery, use the
  `apple-shipping` skill as well as the project's release instructions.
- **Each project owns its simulators.** Never share a device with another
  project, and pin the OS in the destination.
- **Isolate DerivedData and temp output** under the build's temp dir.
- **Two server-wide locks, both defined once on the server's Root project.**
  Never define either in a project, and never add a per-project Xcode lock.
  - `ios_simulator` (quota 2) caps how many simulators boot at once across
    every project. Every leg that boots a simulator takes
    `readLock("ios_simulator")`.
  - `high_cpu` (quota 1 since 2026-11-07, until the CI builds are more
    stable; it was 2) caps how many heavy legs run at once across every
    project. Every leg that boots a simulator, runs Mac UI tests or drives a
    real browser takes `readLock("high_cpu")`; nothing else does. Compiles, archives, delivery and
    Ship legs, `swift test`, Docker suites, unit suites and composites take
    neither lock unless they boot a simulator or drive a browser. A leg takes
    `writeLock("high_cpu")` only when it must run alone, with the reason in a
    comment beside it: a write lock waits for every reader and blocks all new
    ones, so it stalls the whole estate.
- **Delivery builds the revision that passed.** `TestFlight Delivery` takes a
  snapshot dependency on `All Checks` and never commits, pulls or rebases.
  Submitting for App Review stays manual.

### What green means

The header comment of `settings.kts` says what a green build proves, how that
was measured (date, test counts), and what is **deliberately not covered**, such
as production services or device performance. Docker and database suites are not
automatically excluded; describe the suites the build actually runs or omits.
Nobody should be able to read a green light as more than it is.

### Attaching it to the server

The repo side is done in the project. The server side needs the user. Hand them
these steps, filled in:

1. **Create the TeamCity project** with the id from `pom.xml`, under Root.
2. **Create a read-only GitHub deploy key** named `<repo>-ci`:
   `ssh-keygen -t ed25519 -N "" -C <repo>-ci -f /tmp/<repo>-ci` and
   `gh repo deploy-key add /tmp/<repo>-ci.pub -R npomfret/<github-repo>`.
3. **Upload the private key** to the project as SSH key `<repo>-ci`, then
   delete the local copy.
4. **Create the VCS root** `<ProjectId>_Main`:
   - URL `git@github.com:npomfret/<github-repo>.git`, branch `refs/heads/main`,
     branch spec `+:refs/heads/*`
   - auth method "uploaded key", using `<repo>-ci`
5. **Turn on Versioned Settings:**
   - format Kotlin, "use settings from VCS"
   - allow UI editing off
   - import from VCS (`importDecision: "importFromVCS"`)
6. **Check the first build's log.** Zero
   `Failed to retrieve uploaded ssh key` lines, and the
   `report processed` line agreeing with the runner. A compile error is listed
   in full by `python3 scripts/teamcity.py settings --sync-status`.

After that, the project's `scripts/teamcity.py status` is how anyone checks a
build.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
