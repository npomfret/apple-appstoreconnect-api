---
name: test-design
description: Writing, changing or running automated tests. Use for adding coverage, unit, integration or end-to-end tests, test data and builders, fakes and controlled clocks, drivers and page objects, async waits and polling, test timeouts and budgets, flaky or slow tests, and CI failure artifacts, including "cover this", "tests time out" and "increase the timeout". Load it for browser and iOS UI tests too, together with their platform skill. Not for UI driver specifics, which those skills add.
---

# Test design

Read `docs/testing.md` before choosing local checks, CI suites or reports.

- Cover meaningful behaviour, boundaries, construction and transitions. Reuse the nearest tests' patterns, builders, fakes and drivers. Follow shared rules where they differ.
- Exercise public behaviour through injected collaborators. Keep test-only branches, hooks, accessors, exports and constructors out of production.
- Unit tests run entirely in memory, normally well under a second. Multiple real collaborators are fine. Substitute all external capabilities, including time. Advance simulated clocks and schedulers directly.
- Integration tests cross a real boundary such as a browser, filesystem, process, network or database. Identify real and substituted dependencies. Exercising real elapsed time counts here. Runner and audit timings alone do not.
- End-to-end tests exercise a separately running production-like stack. Set up data, act and observe only through public interfaces. Exclude direct database access and private state.
- Set short explicit budgets for setup, teardown, tests, waits, suites and jobs. Use an outer watchdog where needed. Match UI limits to acceptable response times. Stop stalled work and report phase, elapsed time, limit and observed state.
- Raise a limit only on measured evidence. Investigate slowness first. Record timings from the slowest environment, the new limit and rationale beside the operation. Allow proportionate load margin and keep shared defaults unchanged.

### Test drivers and asynchronous behaviour

- Use cohesive shared drivers for non-trivial interactions and page objects for all UI tests. Tests state scenario data, actions and expectations. Drivers own setup mechanics, selectors, input, protocols, synchronisation and diagnostics.
- Fixed sleeps followed by assumed completion are forbidden. Extend the shared audited poll-until-matcher driver. Route every asynchronous wait through it, including readiness, absence, events and framework retries.
- Treat UI effects as asynchronous. Read fresh state at bounded intervals without busy-spinning. Apply a side-effect-free matcher and return immediately on success. Stop pending work at the deadline.
- Poll observations only. Never repeat the initiating action except for explicitly permitted idempotent recovery in the driver under the same deadline and audit.
- Infrastructure records each wait outcome once, including success, timeout, cancellation and unexpected failure. Use a fixed event label and single-line JSON with test and operation identity, condition, outcome, monotonic elapsed milliseconds and limit in milliseconds. Include attempts when available and safe last state on failure.

### Meaningful assertions and starting state

- Verify relevant initial state before acting, then assert the result through public behaviour. A no-op must fail a transition test. Check the exact prior value only when it matters. For idempotency, establish the state to be preserved.

### Test failure evidence

- Report operation, expectation and observation. Preserve original failures, causes and stacks even if evidence collection fails.
- Shared infrastructure captures application/server logs, browser console logs, test errors, wait timings and failed UI screenshots before cleanup. Identify the test and every participant, browser or device. Publish redacted, downloadable artifacts in CI even on failure.
- Retain successful and failed wait timings across builds. Reserve extensive diagnostics for failures. Apply the auditing contract to browser and server events.
### Test-data builders

- Construct domain objects through builders. Specify all and only scenario-defining fields. Vary incidental fields within valid domain relationships using an injected seedable generator.
- Give tests independent state. Record test identity and seed on failure. Keep in-memory construction separate from persistence and external effects.
- Construct malformed input deliberately at the boundary under test. Keep production types strict.

Unit-test UI-independent behaviour in memory. Reserve UI tests for rendering, binding and platform interaction.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
