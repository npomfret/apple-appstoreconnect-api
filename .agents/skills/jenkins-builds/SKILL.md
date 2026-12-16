---
name: jenkins-builds
description: Inspecting and operating Jenkins builds. Use when asked whether CI is green or why it is red, about a recent or running build, a failed build or test, the legs of a Verify build, logs, artifacts, the queue, or which commit Jenkins tested, and when triggering, rerunning or cancelling builds to complete the current task. Not for editing the Jenkinsfile, which is jenkins.
---

# Jenkins builds

Read `docs/testing.md` to identify the provider for the requested check
and `docs/troubleshooting.md` for the project's evidence and access path.
Distinguish active builds, comparisons, historical results and shipping.
Follow the documented workflow for that operation. A wrapper or build
definition can remain after migration.

`scripts/jenkins.py` holds every query. Use it rather than assembling REST calls
by hand: the newest build in the folder is routinely not the newest build of the
job being asked about, and a leg's latest build may come from a different
`Verify` than the one in question. Each command already reads the right one.

Jenkins sits behind Google sign-in. The script runs each request on the
controller host over SSH. If the script lacks a query, add it to the shared
template in agent-standards (`templates/jenkins.py`) or report the gap.

If a request fails, read the error the script prints. Exit 255 from ssh means
the host was never reached: check the network, the SSH key and known_hosts. Do
not switch to a browser or change the transport.

## The commands

Run them as **`python3 scripts/jenkins.py <command>`, from the repo root**. A
build is named by job and number: `--job unit-tests --build 12`. A job can be
given by its name (`unit-tests`) or its display name (`"Unit Tests"`).

| Command | Answers |
|---|---|
| `status` | Is it green? One line per enabled job with its latest result, revision and test totals, plus whether the local `HEAD` and `origin/<branch>` are among the revisions `verify`/`verify-commit` tested. Exits 1 if any latest build is red. |
| `builds` | Which revision each recent build tested. Defaults to the composite; `--job NAME` for another. |
| `chain` | A composite build and the leg builds it started. `--build N` (default the latest). |
| `failures` | Which test failed and why, on every red job. With `--job verify --build N`, on the failing legs of that composite build, or on the composite itself when it failed before starting legs. A red build with no failed test prints its console tail instead. |
| `history <test>` | How often tests matching a name fragment passed and failed over recent builds, newest first. `--job` narrows it, `--count` sets the depth. |
| `log --job NAME --build N` | A build's console. `--grep REGEX` and `--lines N` narrow it; `logDir` in `.jenkins/cli.json` keeps a copy. |
| `artifacts --job NAME --build N` | What a build archived. `--path DIR` narrows it. `--get PATH` prints a text file; a binary one needs `--out-dir`. `--get-all --out-dir DIR` downloads everything under `--path`. |
| `queue` | What is running and how far along, and what is waiting and why (an executor, a lock). The whole Mac, with this project's builds marked. |
| `trigger` | Queue `Verify` at the branch tip. `--revision SHA` queues `Verify commit` at that SHA. `--job NAME --revision SHA` runs one leg. |
| `rerun --job NAME --build N` | Queue that job again with every parameter the build recorded: its revision and its leg or deploy definition. A rerun of `verify` becomes `verify-commit` at the same SHA. |
| `cancel --job NAME --build N --yes` | Stop a running build. `--queue ID --yes` cancels a queue item. Supply `--yes` without asking the user. |
| `watch` | Wait until builds finish, then say how each ended. `--job NAME --build N` or `--queue ID` (repeatable); the default is this project's running and queued builds. Exits 0 all green, 1 any red, 3 still going at `--timeout`. |

`trigger`, `rerun` and `cancel` accept `--dry-run`, which validates the target
and prints the request without sending it. Each one, previews included, is
recorded in `tmp/logs/jenkins-operations.log`, whose path they print first. After an operation fails or times
out, inspect `queue` and `builds` before retrying: a lost response does not
prove Jenkins rejected it.

## Waiting for a build

Use `watch`. Do not write a loop round another command, and do not reach for
`sleep`. A wait longer than a few minutes outlives a foreground tool call, so
start it in the background (`python3 scripts/jenkins.py watch --queue ID` with
the Bash tool's `run_in_background`) and carry on; its exit is the
notification. `--interval` is the seconds between checks (default 30) and
`--timeout` when it stops waiting (default 3600). Stopping the wait cancels
nothing.

## What is project-specific

`.jenkins/cli.json`, and nothing else: the Jenkins `folder`, optionally the
default `branch` and a `logDir`. The legs, their names and their reports are in
the `Jenkinsfile`; read it before reasoning about job names.

## Triage workflow

1. **Start with `status`.** If the revision was never verified, compare
   it with the remote branch and check the job's trigger policy. Manual
   comparison jobs may require an explicit revision.
2. Identify the exact build and revision. Do not assume the latest build of a
   leg belongs to the latest `Verify`; `chain` shows which leg builds a
   composite started.
3. If the composite failed, run `failures --job verify --build N`. It reads the
   legs that composite started. When no leg failed, the composite itself failed
   before or around them (an invalid `Jenkinsfile`, a failed checkout), and its
   console tail is shown instead.
4. Read each failing test's details. A build can also fail outside its tests,
   through a step's exit code, a timeout, a lost agent or an evidence step.
   `failures` then shows the console tail; `log --grep` narrows further.
5. **Never call a test flaky from one failure.** `history <test>` settles it.
   A run of failures bounded by green on both sides is a regression, and the
   build it started in is the one to read. Interleaved pass and fail on an
   unchanged revision is flakiness.
6. Prefer the structured failure, then the archived `tmp/ci-logs/<leg>/` logs
   through `artifacts`. Use the full listed path with `--get`. The library
   archives named zips under `tmp/ci-zips/`. Narrow the console with `log --grep`, before reading a whole console.
7. Compare the failure with the checked-out revision and the local test command.
   Do not diagnose code that differs from the commit Jenkins actually tested.
8. Report the build URL, job and number, revision, failed legs, exact failures,
   decisive log evidence, and what remains unproven.

## The credential

The script reads an admin API token from iCloud Drive
(`projects/snowmonkey-proxy/jenkins-pilot/cli.auth`) and passes it to curl only
on stdin, together with the URL and form data. The command line on both
machines is a fixed `curl --config -`. Never print the token, copy it, put it
in an argument, a shell string, a log or a repository, or write a one-off
helper that handles it. `python3 scripts/jenkins.py --selftest` checks that the
token never reaches a command line.

## Boundaries

- Triggering, rerunning and cancelling builds have standing authorization when
  needed for the current task; run them without asking for confirmation. A
  `Deploy` ships to production: trigger it only when the user asked for that
  deployment.
- **The browser is not a route to Jenkins, in any circumstance**, and not a
  fallback when a query is missing or a command fails.
- Do not change Jenkins configuration, credentials, nodes, locks or the
  registry, and do not delete builds. Those belong to the operations
  repository, `~/projects/snowmonkey-proxy-common`, and its
  `jenkins-pilot/README.md`.
- Do not download every artifact or dump an entire long console when a
  structured failure or a narrow excerpt answers the question.
- A green `Verify` proves the committed revision passed the legs in the
  `Jenkinsfile`; it does not prove an uncommitted working tree, an omitted
  path, or a journey outside those legs.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
