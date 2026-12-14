---
name: auditing
description: Logging, error handling and input contracts. Use when validating boundary data or changing logs, failures, stacks, causes, source maps or redaction. Not for investigating an unknown failure.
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

### Required inputs and system boundaries

- Trace incoming data through producers and callers. Validate at each owning edge, including UI, files, configuration, persistence, messages and API responses. Check required fields, types, ranges, allowed values and relationships before dependent effects. Typed senders, deserialisation and success statuses provide no runtime guarantee.
- Reject missing, malformed or inconsistent data with a precise contract error. Fail the affected operation, including startup for invalid startup data. Preserve causes and redacted context. Never silently skip records or fabricate success.
- Establish guarantees at source and carry them through required internal types and ready-to-use objects. A downstream throw alone leaves the producer broken.
- Permit absence, defaults, optional operations, coercion, partial acceptance and recovery only by contract. Check `null`/`undefined`, default arguments, optional chaining (`?.`), null coalescing (`??`), non-null assertions and forced unwraps against that contract. Distinguish valid zero, false and empty values from absence. Never substitute placeholders, sentinels or unchecked casts for required data.
- Fix relevant violations with their callers and boundary tests. For independent violations, record a repair task without further approval. Cite checked source, broken guarantee, owning edge, producer and caller changes and verification. Keep unrelated implementation separate.
- Verify rejection before effects, valid internal guarantees and defined optional cases. Reject concealed violations even when tests pass.

### Application and browser evidence

- Audit meaningful user actions, API calls and state transitions. Apply the same event and error contract in browsers and on servers.
- Use `test-design` for wait timings and CI failure evidence when working on tests.
### Redaction

- Exclude secrets, credentials, cookies, signed URLs, environment values and raw request/response bodies. Minimise personal data and prefer IDs.
- Redact fields and scrub known secrets from strings and URLs. Preserve diagnostic structure, useful frames and cause relationships. Verify changed logs still explain failures.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
