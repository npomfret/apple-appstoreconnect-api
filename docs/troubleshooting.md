# Troubleshooting

For the CLI, separate the JSON lines on stderr from report data on stdout.
For a requested operation, create a fresh ignored directory with
`mkdir -p tmp/logs/asc-01` and append `2>tmp/logs/asc-01/events.jsonl` to
the selected command. Never repeat a write for evidence.

Inspect event names and phases only with
`jq -c 'select(.audit) | {event,phase}' tmp/logs/asc-01/events.jsonl | tail -30`.
Match the outer action to its transport events in the [audit guide](logging.md).
If a start has no outcome, confirm the remote state before retrying. Keep
identifiers, attachments and payloads private.

## Jenkins

Use controller SSH access and `python3 scripts/jenkins.py status` for the
`appstoreconnect-bot` folder. Match the revision with `python3 scripts/jenkins.py chain --build N`
using the Verify number. For a failed [leg](../Jenkinsfile), substitute its own
job and number in `python3 scripts/jenkins.py log --job JOB --build N --lines 80`
(copy in `tmp/jenkins/`). List reports with `python3 scripts/jenkins.py artifacts --job JOB --build N`.
