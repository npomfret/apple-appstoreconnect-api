---
name: auditing
description: Logging and error handling. Use when adding or changing log calls, levels, event labels, loggers, catch blocks, rethrow or error wrapping, stack traces, causes, error serialisation, source maps or log redaction, including while fixing a bug that touches an error path. Not for working out why something fails, which is investigate-failure.
---

Use structured logs to explain actions, outcomes and state changes.
### Log shape

- Each call has a fixed event label and structured fields, e.g. `logger.info('expense-created', { expenseId, amount })`. Keep runtime values in fields.
- Emit timestamp, severity, label and JSON data on one line. Use consistent fields, useful before/after state and meaningful no-change outcomes.
- Use debug for diagnostics, info for meaningful events, warn for handled surprises and error for failures.
### Logger and errors

- Inject the project logger from the composition root. Enforce structured fields, fixed labels and error objects through its interface. Child loggers carry shared request or job context.
- Write application events and script diagnostics to the audit log. Operational scripts print only its path and return an exit status. CLI help remains interface output.
- Test labels and fields. Preserve checks against bypassing the logger.
### Exception handling and stack traces

Never lose an error's original stack trace. Audit unexpected failures once at the handling boundary.

- Rethrow unchanged unless adding meaning. Chain the original cause when wrapping, using [Error cause](https://www.typescriptlang.org/docs/handbook/release-notes/typescript-4-6.html#--target-es2022) with compatible TypeScript runtimes.
- Pass error objects to the logger. Explicitly serialize type, message, stack, diagnostic fields and complete cause chains recursively, including grouped and nested errors. Handle cycles safely.
- Every error-level record includes the stack and cause chain. Recoverable failures may use warnings with full diagnostics. Only expected control flow such as routine validation rejection may omit the stack below error level.
- Preserve diagnostics through asynchronous calls, processes, browser logs and CI artifacts. Retain source maps or native debug symbols for transformed code.

When handling input failures, enforce the operating contract before effects. For application boundaries load `application-design` and trace the producer and callers.

### Application and browser evidence

- Audit meaningful user actions, API calls and state transitions. Apply the same event and error contract in browsers and on servers.
- Use `test-design` for wait timings and CI failure evidence when working on tests.
### Redaction

- Exclude secrets, credentials, cookies, signed URLs, environment values and raw request/response bodies. Minimise personal data and prefer IDs.
- Redact fields and scrub known secrets from strings and URLs. Preserve diagnostic structure, useful frames and cause relationships. Verify changed logs still explain failures.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
