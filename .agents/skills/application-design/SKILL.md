---
name: application-design
description: Structure of application code. Use when adding or changing behaviour in classes, modules, services or functions, refactoring, introducing an external dependency (network, storage, clock, randomness), deciding where logic lives, or making code unit-testable, even if design is not mentioned. Covers injection, composition root, immutability, encapsulation, domain types and globals. Not for UI markup, SQL, scripts or async workflow design.
---

# Application design

For a feature, check the local workflow and domain rules in `AGENTS.md` and linked guides. Define the observable result and failure cases, trace the existing path from input to consumers, and identify the smallest complete change. Use `docs/testing.md` and `verification-gates` to select evidence for affected paths.

Use with `stateful-workflows` when behaviour changes over time, `runtime-configuration` when settings are read, and `ui-implementation` for screens.

Construct dependencies at the program's entry point and inject them. Static application state is not allowed.
### Encapsulate state and behaviour

- Give state and its invariants one cohesive owner. Expose intent-based operations and immutable observations. Keep workflow steps, mutable collections and intermediate state private.
- Prefer meaningful queries over fields or generic accessors. Immutable values and boundary records may expose data directly.
- Judge helpers and abstractions by what callers no longer need to know. Move behaviour to its natural owner and split unrelated responsibilities.
- Check shared packages, relevant workspaces and callers before adding a mechanism. Extend existing implementations. A duplicate needs prior agreement with evidence.
### Immutability by default

Immutability is mandatory by default. Initialise readonly fields during construction. Keep injected references and configuration fixed throughout the consumer's lifetime.

- Protect nested values and collections from mutation through inputs, aliases and return values. Use immutable representations or defensive copies.
- Derive values where possible. Each mutable field needs a behavioural reason, private owner, lifetime and valid transitions. Preserve consistency through failures, cancellation and concurrent work. Reject stale results.
### Use strong domain types at boundaries

- Give identifiers, quantities, states and other domain concepts distinct validated types. Encode valid combinations and preserve these types across internal calls.
- Keep raw transport and storage primitives at their boundaries. Convert to external representations on output and reconstruct domain values on input.
- In TypeScript use the strictest compiler settings. Narrow `unknown` at runtime. Never use `any`, suppression comments or assertions to silence missing evidence.
### Required inputs and system boundaries

- Trace incoming data through producers and callers. Validate at each owning edge, including UI, files, configuration, persistence, messages and API responses. Check required fields, types, ranges, allowed values and relationships before dependent effects. Typed senders, deserialisation and success statuses provide no runtime guarantee.
- Reject missing, malformed or inconsistent data with a precise contract error. Fail the affected operation, including startup for invalid startup data. Preserve causes and redacted context. Never silently skip records or fabricate success.
- Establish guarantees at source and carry them through required internal types and ready-to-use objects. A downstream throw alone leaves the producer broken.
- Permit absence, defaults, optional operations, coercion, partial acceptance and recovery only by contract. Check `null`/`undefined`, default arguments, optional chaining (`?.`), null coalescing (`??`), non-null assertions and forced unwraps against that contract. Distinguish valid zero, false and empty values from absence. Never substitute placeholders, sentinels or unchecked casts for required data.
- Fix relevant violations with their callers and boundary tests. For independent violations, record a repair task without further approval. Cite checked source, broken guarantee, owning edge, producer and caller changes and verification. Keep unrelated implementation separate.
- Verify rejection before effects, valid internal guarantees and defined optional cases. Reject concealed violations even when tests pass.
### Separate construction from behaviour

- The composition root validates supplied files, selects implementations, constructs collaborators and owns their lifetimes. Pass only needed settings and collaborators through required constructor or function arguments.
- Pass request data to methods. Where construction depends on later data, inject a narrow factory that returns a ready instance.
- Keep external capabilities, including platform globals, behind narrow application-owned interfaces. Adapters own provider details, policy and invariants.
- Exclude singletons, global services or configuration, service locators, general containers, default dependencies, property injection and import-time configuration. Report missing construction boundaries. Ordinary local values, deterministic value construction, stateless functions and immutable constants are fine.
### Design for fast, reliable unit tests

- Make behaviour directly constructible without startup, production configuration or real external systems. Independent instances must coexist.
- Supply isolated in-memory substitutes through production interfaces. Preserve ordering, failure and cancellation semantics. Control time through injected clocks and schedulers.
- Test public behaviour without exposing internals, patching modules, changing the environment or resetting globals. Verify adapter mappings with integration tests.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
