# Testing

Run `npm run verify:checks` for static checks and `npm run verify:tests`
for unit tests. [Jenkins](../Jenkinsfile) also compiles the CLI, library and
test sources. Inspect `out-tsc/junit.xml` from Unit Tests or the
[failed build log](troubleshooting.md).
