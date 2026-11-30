# App Store Connect CLI and library

A reusable TypeScript client for App Store Connect across many apps. It uses Apple's
official API for storefront availability and TestFlight group builds, and private browser
APIs only for capabilities Apple does not expose, including Resolution Center, App Privacy
and Xcode Cloud gaps. Official API keys and private browser cookies use separate transports.
Private APIs are undocumented and can change; [evidence and limits](docs/evidence.md)
describes what is known about each operation.

## Quick start

Requires Node.js 22 or later. Create an App Store Connect API key, then set the three values
described in [credentials](docs/reading.md#credentials). For a read-only availability check:

```sh
npm ci
npm run build
node dist/cli.js availability --bundle-id com.example.app
```

Private commands need a separate browser session capture. See [credentials](docs/reading.md#credentials)
for capture instructions and [accounts](docs/reading.md#accounts-which-app-store-connect-account-a-command-is-about)
for selecting among accounts. Treat captures as live credentials.

## Documentation

- [Reading](docs/reading.md) — credentials, accounts, read commands and endpoints
- [Writing](docs/writing.md) — TestFlight and app creation, previews and confirmations
- [Replying to App Review](docs/replying.md) — drafts, attachments and sending
- [Logging and the audit trail](docs/logging.md) — structured logs and write auditing
- [As a library](docs/library.md) — importing the client
- [Evidence and limits](docs/evidence.md) — confirmed calls, uncertainty and capture guidance
- [Official API references](docs/evidence.md#further-official-api-capabilities)

## Tests

Run `npm test`. The `node:test` suite replaces fetch and uses invented fixtures, so it does
not need a session or contact Apple. It checks local behaviour and boundaries; a passing
suite does not establish how Apple will respond.
