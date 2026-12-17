---
name: verification-gates
description: Select checks for changed behaviour and verify readiness before commit. Use for builds, type checks, lint, formatting, static analysis and deciding what blocks CI. Not for diagnosing failed checks.
---

Read `docs/testing.md` for the affected packages, gate commands and CI reports. Check the underlying scripts before changing what blocks a build.

### Verify a change

- Inspect staged and unstaged changes separately, including relevant new files. Trace affected behaviour through callers, generated outputs and targets. Match each claim to the evidence the project requires.
- Start with the narrowest meaningful check. For a fix, verify the original reproducer and show that the regression test detects the defect where safe. Widen coverage according to affected consumers and risk. Check generated outputs through their producer.
- Distinguish compilation, behaviour, rendered appearance and physical measurements. For hardware-dependent claims use the local device procedure. Record the build, device, conditions and observed result. Mark unmeasured claims unverified.
- Check that results belong to the intended revision or working tree. If the tree moved, isolate and repeat affected checks before attributing failures. Report commands, outcomes, what they establish, skips and residual risk. Identify pending or failed required checks.

### Verification and formatting

- Block commits and CI for broken behaviour, type errors and agreed engineering rule violations. Use static analysis for enforceable contracts and defects. Ignore cosmetic preferences in gates and reviews.
- Run tests, builds and type checks deliberately. No test or lint hooks. Limit automatic formatting and formatting hooks to changed files.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
