# App Store Connect Bot — agent guidance

TypeScript CLI and library, Node >=22, with no runtime dependencies. It can change live App Store data: never make a live write to prove a change. Use the `apple-api-safety` skill for endpoint, credential, audit, confirmation and live CLI work. Read [architecture and invariants](.claude/references/architecture.md), [API boundaries](.claude/rules/apple-api-boundaries.md), and [evidence](docs/evidence.md) for the affected work.

The official API is preferred wherever it serves the capability. Private calls are gap-only: check fields against the official schema, retain only evidence-backed gaps, and migrate a capability when Apple exposes an equivalent. Keep JWT and browser-cookie credentials isolated by host and transport. Preserve the mutation audit and confirmation boundaries, stdout for data, and stderr for logs and prompts. Do not add dependencies, API conventions, abstractions, request shapes or endpoints without recording evidence.

Never read a live cookie or `.env*`; never modify captures, keys or session files. Captures can be inspected only through an extractor that emits methods, paths, query keys, status codes and response key structure without credentials or personal details. The accounts file contains paths, not credentials. Its ambient discovery is legacy: follow explicit-file configuration and migrate rather than extend fallback behaviour. Do not print account key or issuer IDs. Do not edit generated `dist/`.

Canonical commands: `npm ci`, `npm run typecheck`, `npm run build`, `npm test`, and `npm run verify`. `npm run spec:fetch` downloads Apple’s specification and documentation index to `tmp/openapi/`. Tests replace fetch and use invented fixtures; they cannot establish remote semantics. `test/gap-*.test.ts` protects retained private gaps: investigate failures before changing those tests. Live CLI usage is documented in [README.md](README.md).

<!-- agent-standards:begin -->
## Operating contract

*Managed by `npomfret/agent-standards`.*

- Load applicable skills before the decisions they govern, including code-quality guidance before editing. Use `deployment` for releases, planned service interruptions, backups and restores. Reassess as work changes.
- Deliver the request with necessary callers, tests and migrations. Read the project runbook before choosing commands (`docs/troubleshooting.md` for failures and logs). Verify commands and APIs at source. Base special failure handling on evidence. For ambiguity, proceed with the most plausible interpretation and report material assumptions.
- Read similar code, tests and helpers. Follow existing patterns unless shared standards take precedence. Explain departures in review and handoff.
- Search relevant workspaces and shared packages by purpose and name. Check callers and expand the search when ownership is unclear. Reuse or extend existing mechanisms. Duplicating one requires prior user agreement and a recorded reason backed by source. For broad work, record an inventory before editing and verify full coverage.
- Track substantial work in a committed `tasks/` file. Raise only valuable follow-ups and ask before recording them. Standing repair instructions already authorise planning.
- Validate required data at system boundaries before effects. Producers and callers guarantee it internally. Define optional cases explicitly. Allow defaults and recovery only by contract. Reject hidden failures, fabricated success and unchecked casts. Trace violations and fix those in scope.
- For each independent required-data violation encountered, record a repair task without asking. In read-only plans include the repair plan and identify the task to record.
- Construct dependencies at the entry point and inject them. No globals, singletons or hidden construction. Use immutable values by default. Use structured logs with fixed labels and preserve causes and stacks.
- Keep secrets in iCloud Drive via gitignored `secrets/` links. Never expose them in source, arguments, output, logs or Git. Configure only through explicit files, never environment, dotenv or ambient login.
- Run commands yourself unless they need user login, passwords, sudo, a device or installation. Reuse scripts. Put complex, reusable or consequential shell in `tmp/ad-hoc-scripts/`. Give the user one short command or `! tmp/ad-hoc-scripts/<purpose>.sh`. Read bounded excerpts of long output saved in `tmp/logs/`.
- Run relevant tests, builds and type checks. Use CI for full suites when available. Load, stress, performance and CPU-saturating tests require explicit authorisation. No test sleeps. Raise limits only with timings and rationale recorded beside the operation.
- Block only substantive failures. Formatting never blocks. No test or lint hooks. Autoformat changed files only.
- Significant work (behaviour, refactors, tests, configuration or tooling) requires independent review before commit. Use `review-changes` to spawn a project reviewer or `change-reviewer`. Require every reviewer to check coverage, reuse, patterns and data contracts independently. Resolve findings and report the reviewer and verdict.
- Keep repositories private and the shared checkout on its default branch. Isolate work as needed. Preserve others’ changes, including across stashes. Stage only yours.
- Load `git-delivery` before updating or landing. For updates use `git pull --rebase --autostash` and resolve both conflict stages. Commit verified, reviewed work, land with `git merge --ff-only` and push only to the remote default branch without asking. Confirm delivery and remove task branches and worktrees. Force-push permitted, prefer `--force-with-lease`.
- Read `docs/ci.md` for CI. Load only `ci-builds` for status, failures and build operations. Load `ci` only when editing pipeline configuration.

- Be concise. Explain the problem, recommend the best technical solution first regardless of cost, and summarise trade-offs.
- Challenge questionable assumptions with evidence. Explain decisions before asking one question at a time with bullet options. Answer informational questions and act on requests.
- Fail fast with the cause. Keep one implementation, migrate callers and remove superseded code without compatibility shims.
- Report decisions, verification evidence, uncertainty, blockers, blind spots and residual risk.
Also read these always-on project rules before work: [global](.claude/rules/global.md).
In Codex, use native skills and specialists for equivalent Claude invocations; referenced `.claude/` files remain canonical project knowledge.

*Edit shared agent skills and standards at their source in [agent-standards](https://github.com/npomfret/agent-standards).*
<!-- agent-standards:end -->
