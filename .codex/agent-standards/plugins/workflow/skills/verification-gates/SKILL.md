---
name: verification-gates
description: Automated quality gates. Use when adding or changing lint rules, type checks, static analysis, architecture or dependency-boundary checks, formatters or CI checks, or deciding what blocks a commit or build, including "add a lint rule", "make CI fail when", "turn on strict mode" and "run the formatter only on changed files". Substantive failures block; cosmetic style never does. Not for diagnosing why a check fails.
---

Read `docs/testing.md` for the affected packages, gate commands and CI reports. Check the underlying scripts before changing what blocks a build.

### Verification and formatting

- Block commits and CI for broken behaviour, type errors and agreed engineering rule violations. Use static analysis for enforceable contracts and defects. Ignore cosmetic preferences in gates and reviews.
- Run tests, builds and type checks deliberately. No test or lint hooks. Limit automatic formatting and formatting hooks to changed files.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
