# Continuous integration

## Operating the pipeline

Jenkins tracks `appstoreconnect-bot/verify`. Check the [pipeline](../Jenkinsfile)
and [test coverage](testing.md) for the jobs, commands and reports.
The [local CLI configuration](../.jenkins/cli.json) selects the folder.
From the repository root with controller SSH access use
`python3 scripts/jenkins.py status`, then
`python3 scripts/jenkins.py chain --job verify --build N` and
`python3 scripts/jenkins.py failures --job verify --build N`
with the exact Verify number. See [troubleshooting](troubleshooting.md)
for evidence. Use the CLI over SSH only, never the browser or public API.
Keep the admin token in curl stdin config.

Use the [CLI guide](https://github.com/npomfret/agent-standards/blob/main/docs/jenkins-builds.md)
for queue, watch, rerun and cancellation syntax. Routine verification operations
are authorised for the task. Check release effects before pushing or queuing.
The [operations repository](https://github.com/npomfret/snowmonkey-proxy-common/blob/main/jenkins-pilot/README.md)
owns the registry, controller and shared library. Follow the
[pipeline conventions](https://github.com/npomfret/agent-standards/blob/main/docs/jenkins-reference.md).
