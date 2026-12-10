---
name: auditing
description: Logging and error handling. Use when adding or changing log calls, levels, event labels, loggers, catch blocks, rethrow or error wrapping, stack traces, causes, error serialisation, source maps or log redaction, including while fixing a bug that touches an error path. Not for working out why something fails, which is investigate-failure.
---

Use structured logs that explain events, actions and state changes to both people and machines.
### Log shape

- Each call has a fixed event label and structured fields: `logger.info('expense-created', { expenseId, amount, currency })`. Runtime values belong in fields, not interpolated or concatenated into the label.
- Emit one line per call, with timestamp, normal log level, label and JSON data. Use consistent field names and include before/after state when useful.
- Record outcomes, including meaningful no-change outcomes. Avoid empty narration such as "about to start".
- Use debug for diagnostic detail, info for meaningful events, warn for handled surprises, and error for failures.
### Logger and errors

- Construct the project-owned logger at the composition root and inject it. Its interface enforces fixed labels, structured fields and error objects where the language permits. Child loggers carry shared request/job context.
- Application events and script diagnostics use that logger and an audit-log file. Operational scripts print only the audit-log path to stdout and return an exit status. Progress, results and diagnostics belong in the audit log. Explicit CLI help remains interface output under the scripting standard.
- Log an error once where it is handled, preserving its type, stack, cause and other useful properties. Expected validation rejections may be warnings without a stack. Let unhandled errors reach the boundary that deals with them.
- Tests assert event labels and fields, not formatted output. Preserve checks that prevent application code bypassing the logger.
### Exception handling and stack traces

Never lose an error's original stack trace. Every unexpected failure must be audited once at the boundary responsible for handling or reporting it, with the original error type, message, stack and complete cause chain. Diagnostics must retain the source locations needed to identify the application's failing code. For transformed, compiled or minified code, retain the platform's source-location metadata needed to resolve those locations, such as source maps or native debug symbols and symbolication information.

Choose severity according to how the application handles the outcome. An exception representing entirely expected normal control flow may omit its stack from the audit log. A recoverable failure, including one handled by an established retry policy, may be audited at warning or another appropriate level while retaining its stack and cause chain. Every error-level failure record must itself include the stack and cause chain so its source locations are available with the reported error. A warning level alone does not justify discarding a failure's stack.

- Rethrow the original error when adding no new meaning. When translating or adding context, preserve the original error as the cause. In TypeScript with the appropriate runtime and ES2022 library support, use the standard Error cause mechanism. Each wrapper and its cause retain their own stacks.
- Pass error objects through the structured logger. Its serializer must explicitly preserve stacks and recursively preserve causes. Serializing an Error as an ordinary JSON object can discard these properties. Logging only a message, a stringified error or an empty object is insufficient.
- Encourage chained errors where supported. Errors may carry structured diagnostic fields describing relevant inputs, operation identity and state at the point of failure. Preserve those fields through translation and into the audit log alongside the original stack.
- Serialize enriched fields and nested error objects recursively, including their own stacks, causes and diagnostic fields, into the audit log record. The same rule applies to errors grouped together by the platform. Handle cyclic references safely so serialization cannot lose the original failure. Redact sensitive values while retaining the diagnostic structure.
- Preserve these diagnostics through asynchronous boundaries, browser logs, process reporting and CI artifacts. Redaction must retain useful stack frames and cause relationships while removing sensitive values.

The TypeScript ES2022 support for Error causes is documented in the [TypeScript 4.6 release notes](https://www.typescriptlang.org/docs/handbook/release-notes/typescript-4-6.html#--target-es2022).
### Required inputs and system boundaries

Establish required preconditions instead of making consumers tolerate their absence. A missing required value is a broken contract, not an optional case. Apply this strictly when implementing, investigating and reviewing code.

- Trace required values from their source through producers, construction and callers. Make the owning path establish their presence and validity before invoking dependent behaviour. Replacing a fallback with a downstream exception alone does not repair the broken guarantee.
- Identify the system edges relevant to the change: user input, API requests and responses, files and configuration, persisted data, messages, third-party services and process/platform interfaces. These are examples, not a substitute for inspecting the actual data flow. Validate incoming data at its owning boundary before admitting it to application behaviour or performing effects that depend on it. Check the contract's required fields, types, allowed values, ranges and relationships. Do not trust a static annotation, deserialisation, an HTTP success status, or a typed sender as runtime validation.
- Reject absent, malformed or inconsistent input immediately with a precise contract error. Fail the affected request, job or operation; fail startup when required startup data is invalid. Preserve error causes and useful redacted context under the auditing standard. Do not log and continue, silently drop invalid records, or turn failure into a successful empty result.
- Treat `null`, `undefined`, missing fields, optionals and language equivalents as legitimate states only where the contract explicitly allows absence. Empty strings, zero, false, empty collections, sentinel identifiers and placeholders must not stand in for missing required data. Those values may be valid domain values; check their meaning rather than using truthiness as validation.
- Defaults, default arguments, optional parameters, optional chaining, null coalescing and fallback lookups must implement explicit contract semantics. Do not introduce or retain them to conceal a missing requirement. Do not use casts, non-null assertions, forced unwraps or suppression comments as proof that a value exists or is valid. Establish runtime validity at the edge and carry the guarantee through required, precise internal types and ready-to-use objects.
- Normalisation, partial acceptance, recovery and alternative providers require defined contract behaviour. Do not silently coerce invalid input or invent a recovery policy. Represent genuinely optional data explicitly and define what absence means to the operation.
- When existing code violates these rules, inspect the producer and callers and plan the repair. Fix violations required by the current work, including the affected callers and meaningful boundary tests. For independent violations, create or update a task with the checked source, broken guarantee, owning edge, proposed producer/caller changes and verification needed. The user's standing instruction authorises these repair plans without another approval; do not broaden the current implementation into unrelated cleanup.
- Verify that invalid boundary input is rejected before dependent effects, valid input establishes the internal guarantee, and legitimately optional cases follow their defined semantics. Review each missing-value branch and default against that contract; reject concealed contract violations even when existing tests pass.
### Application and browser evidence

Audit meaningful user actions, API calls and state transitions so failures can be reconstructed. Browser application logs follow the same contract as server logs, with timestamp, severity, fixed event label and structured JSON data on one line. Preserve errors and diagnostic context.

Shared test infrastructure collects application/server logs, browser console logs, test errors and wait timing records when tests fail, publishing downloadable CI artifacts where CI is available. UI failures include screenshots, and multi-participant tests include logs and screenshots for each user, browser, context or device with clear participant identity. Publish available evidence even when the test step fails and capture it before cleanup. Preserve the original test failure if artifact collection also fails.

Retain timing records from successful and failed waits across builds. Routine screenshots and extensive diagnostic artifacts are unnecessary for successful tests. Apply the redaction rules to all published evidence.
### Redaction

Keep secrets, credentials, cookies, signed URLs, environment values and whole raw request/response bodies out of logs. Include only necessary personal data, usually an ID rather than an email. Redact fields in the logger and scrub known secret values from strings, including URLs.

Verify that changed logs explain what happened and retain the evidence needed to diagnose failures.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
