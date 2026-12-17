---
name: deployment
description: Deploying releases, planned service interruptions, maintenance windows, alert muting, rollback, backup and restore. Use before a manual stop, restart, live migration or push that publishes automatically. Not for ordinary Git work without a release.
---

# Deployment and recovery

Read the project's `docs/deployment.md` where present and follow its linked operations guides. For stored data follow the local backup procedure and check `docs/database.md` where present. Identify the owner, target, current state, requested change, authorised operator, verification and recovery path. If the project has no procedure for the requested operation, surface the gap before acting. Use the applicable specialist release workflow.

### Before a change

- Check whether a push, tag or pipeline already initiates delivery. Account for manual approvals. Confirm the exact revision, artifact, configuration and migration compatibility against the project’s checks. Avoid a second deployment.
- For a planned interruption, including a manual stop, rollback, migration or restore, check local monitoring rules before the first disruptive action. Where a maintenance window is required, confirm its target and owner. Have the wrapper start it as its first effect, or start it before manual work. Verify success before proceeding. Cover application alerts for the same interval. Use the expected duration plus margin and the narrowest applicable scope. Follow local access rules for automation.
- Establish what recovery can preserve. Check whether reverting code is safe with the resulting data. Identify irreversible effects before proceeding.

### Backup and restore

- Check what constitutes a consistent backup, including related files, metadata and external dependencies. Confirm capture time, integrity, access and compatibility. Preserve the original and respect data isolation and retention rules.
- Rehearse recovery in an approved isolated target before relying on a backup. Check the restored data and representative application behaviour. Report gaps if recovery cannot be demonstrated. Verify the destination and authority separately before replacing live data.

### Acceptance and failure

- Check the actual delivered identity and the local acceptance criteria, including user-visible behaviour where applicable. Close any maintenance window after health is confirmed and verify closure.
- On failure follow `docs/troubleshooting.md`, preserve evidence, identify what changed and use the documented recovery path. Allow a bounded mute to expire or end it early for immediate attention. Never extend it to conceal a failure.
- Report the resulting state, evidence, outstanding alerts and any manual steps. A successful rollback still leaves the requested release undelivered.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
