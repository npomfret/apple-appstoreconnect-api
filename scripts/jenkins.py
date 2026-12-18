#!/usr/bin/env python3
"""Inspect and operate a project's builds on the estate Jenkins.

Delivered byte-identical to `scripts/jenkins.py` by npomfret/agent-standards
(`templates/jenkins.py`); edit it there. The project supplies `.jenkins/cli.json`:

    {
      "folder": "energy-stats",   # required: the project's Jenkins folder
      "branch": "main",           # optional: the default branch, default main
      "logDir": "tmp/jenkins"     # optional: where `log` saves consoles (gitignored)
    }

Jenkins sits behind Google sign-in, so every request runs on the controller host
over SSH and reaches Jenkins on its loopback port. The credential is an admin API
token kept in iCloud Drive. It travels only inside curl's stdin config, together
with the URL and form data, so the command line on both machines is a fixed
`curl --config -` that carries nothing secret.

A build is named by its job and number: `--job unit-tests --build 12`. A job is
given by its name (`unit-tests`) or display name (`"Unit Tests"`). `verify` is
the composite that tracks the branch; `verify-commit` verifies one SHA.

Triggering, rerunning and cancelling builds are authorized agent operations.
`--dry-run` previews one; cancelling also needs --yes, which agents supply
without asking.

Usage:
    jenkins.py status                     # every job: result, revision, tests
    jenkins.py builds [--job verify]      # which revision each recent build tested
    jenkins.py chain [--build 12]         # a composite build and its legs
    jenkins.py failures                   # failing tests on every red job
    jenkins.py failures --job unit-tests --build 12
    jenkins.py history someTestName       # how often one test failed lately
    jenkins.py log --job unit-tests --build 12 --grep 'error'
    jenkins.py artifacts --job unit-tests --build 12 [--get PATH | --get-all --out-dir DIR]
    jenkins.py queue                      # what is running and what waits, and why
    jenkins.py trigger                    # queue Verify on the branch tip
    jenkins.py trigger --revision SHA     # queue Verify commit at one SHA
    jenkins.py rerun --job unit-tests --build 12
    jenkins.py cancel --job verify --build 12 --yes
    jenkins.py watch [--job verify --build 12] [--queue 345]
    jenkins.py --selftest
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import io
import json
import re
import subprocess
import sys
import time
import traceback
import urllib.parse
import zipfile
from pathlib import Path, PurePosixPath
from typing import Callable

CONFIG_PATH = Path(".jenkins") / "cli.json"
DEFAULT_HOST = "root@ci.snowmonkey.co.uk"
DEFAULT_BASE_URL = "http://127.0.0.1:18088/jenkins/"
# The operations repository's file-auth token (`user:token`), under either home for
# iCloud Drive: a Mac syncing Desktop & Documents, and one that does not.
DEFAULT_TOKEN_FILES = (
    "~/Library/Mobile Documents/com~apple~CloudDocs/projects/snowmonkey-proxy/jenkins-pilot/cli.auth",
    "~/Documents/projects/snowmonkey-proxy/jenkins-pilot/cli.auth",
)
COMPOSITES = ("verify", "verify-commit")
SHA = re.compile(r"[0-9a-f]{40}")
SEGMENT = re.compile(r"[A-Za-z0-9._-]+")
# Seconds curl may take for one request; the SSH connect has its own 10 s bound. Measured
# 2026-12-03 over SSH from a laptop: the largest reads (a 10,609-case test report, 2.8 MB;
# a 1.5 MB console) took 1.7 s at most, and a 6.8 MB artifact zip 2.4 s. The largest
# per-build artifact set recorded on the estate is about 35 MB, so downloads get more room.
REQUEST_SECONDS = 20
DOWNLOAD_SECONDS = 90
# watch's exit status when builds are still running at --timeout (2 is invalid usage).
STILL_RUNNING = 3
STATUS_LINE = re.compile(r"^HTTP (\d{3}) ?(.*)$")
BUILD_FIELDS = ("number,result,building,timestamp,duration,url,description,"
                "actions[parameters[name,value],causes[upstreamProject,upstreamBuild],"
                "totalCount,failCount,skipCount]")


class Failure(Exception):
    """A request or argument the CLI cannot act on; main prints it and exits 1."""


@dataclasses.dataclass(frozen=True)
class Settings:
    root: Path
    folder: str
    branch: str
    log_dir: Path | None
    host: str
    base_url: str
    token_files: tuple[Path, ...]


def load_settings(start: Path) -> Settings:
    """The nearest `.jenkins/cli.json` at or above `start`."""
    for folder in (start, *start.parents):
        candidate = folder / CONFIG_PATH
        if candidate.is_file():
            break
    else:
        raise Failure(f"No {CONFIG_PATH} at or above {start}; a Jenkins project commits one.")
    try:
        raw = json.loads(candidate.read_text())
    except json.JSONDecodeError as error:
        raise Failure(f"{candidate} is not valid JSON: {error}") from error
    if not isinstance(raw, dict):
        raise Failure(f"{candidate} must contain an object")
    for key in ("branch", "logDir", "host", "baseUrl"):
        if key in raw and (not isinstance(raw[key], str) or not raw[key].strip()):
            raise Failure(f"{candidate} needs a non-empty string for {key}")
    if "tokenFiles" in raw:
        files = raw["tokenFiles"]
        if not isinstance(files, list) or not files or not all(isinstance(p, str) and p.strip() for p in files):
            raise Failure(f"{candidate} needs a non-empty list of paths for tokenFiles")
    unknown = set(raw) - {"folder", "branch", "logDir", "host", "baseUrl", "tokenFiles"}
    if unknown:
        raise Failure(f"{candidate} has unknown keys {sorted(unknown)}")
    if not isinstance(raw.get("folder"), str) or not SEGMENT.fullmatch(raw["folder"]):
        raise Failure(f"{candidate} needs folder, the project's Jenkins folder name")
    root = candidate.parent.parent
    return Settings(
        root=root,
        folder=raw["folder"],
        branch=raw.get("branch", "main"),
        log_dir=root / raw["logDir"] if raw.get("logDir") else None,
        host=raw.get("host", DEFAULT_HOST),
        base_url=raw.get("baseUrl", DEFAULT_BASE_URL).rstrip("/") + "/",
        token_files=tuple(Path(p).expanduser() for p in raw.get("tokenFiles", DEFAULT_TOKEN_FILES)),
    )


def read_token(paths: tuple[Path, ...]) -> str:
    found = next((path for path in paths if path.is_file()), None)
    if found is None:
        raise Failure("Jenkins API token is not readable at:\n  " + "\n  ".join(map(str, paths)))
    token = found.read_text().strip()
    if ":" not in token or "\n" in token:
        raise Failure(f"{found} is not one user:token line")
    return token


def config_string(value: str) -> str:
    """A curl config-file quoted string. curl unescapes \\\\, \\", \\n, \\r and \\t."""
    escaped = (value.replace("\\", "\\\\").replace('"', '\\"')
               .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))
    return f'"{escaped}"'


@dataclasses.dataclass(frozen=True)
class Response:
    status: int
    location: str
    body: bytes

    def json(self) -> dict:
        try:
            return json.loads(self.body)
        except ValueError:
            raise Failure(f"Jenkins returned no JSON (HTTP {self.status}): {self.body[:300]!r}") from None


def path_of(*segments: str) -> str:
    return "/".join(urllib.parse.quote(segment, safe="") for segment in segments)


class Transport:
    """One curl request run on the controller host; everything but `curl --config -` is on stdin."""

    def __init__(self, host: str, base_url: str, token: Callable[[], str], run: Callable[..., subprocess.CompletedProcess]):
        self.host, self.base_url, self.token, self.run = host, base_url, token, run

    def argv(self) -> list[str]:
        # LogLevel=ERROR rather than -q: -q also hides ssh's own fatal errors.
        return ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "LogLevel=ERROR",
                self.host, "curl --config -"]

    def config(self, path: str, method: str, form: tuple[tuple[str, str], ...], seconds: int) -> str:
        lines = [
            f"url = {config_string(self.base_url + path)}",
            f"user = {config_string(self.token())}",
            "globoff", "silent", "show-error",
            f"max-time = {seconds}",
            # The status and Location follow the body, on stderr, so a binary body stays intact.
            'write-out = "%{stderr}\\nHTTP %{http_code} %header{location}\\n"',
        ]
        if method != "GET":
            lines.append(f"request = {config_string(method)}")
        lines += [f"data-urlencode = {config_string(name + '=' + value)}" for name, value in form]
        return "\n".join(lines) + "\n"

    def __call__(self, path: str, method: str = "GET", form: tuple[tuple[str, str], ...] = (),
                 seconds: int = REQUEST_SECONDS) -> Response:
        done = self.run(self.argv(), input=self.config(path, method, form, seconds).encode(),
                        capture_output=True, check=False, timeout=seconds + 15)
        stderr = done.stderr.decode(errors="replace").strip()
        status = next((STATUS_LINE.match(line) for line in reversed(stderr.splitlines())
                       if STATUS_LINE.match(line)), None)
        if done.returncode != 0 or status is None or status.group(1) == "000":
            raise Failure(f"Jenkins request {method} {path} failed (exit {done.returncode}): "
                          f"{stderr or 'no output'}\n{hint(done.returncode)}")
        return Response(int(status.group(1)), status.group(2).strip(), done.stdout)


def hint(returncode: int) -> str:
    """ssh reserves 255 for its own failures: the server was never reached."""
    if returncode == 255:
        return ("ssh never reached the controller host. Check the network, your SSH key and that "
                "the host is in known_hosts (it is the TeamCity host, ci.snowmonkey.co.uk).")
    return "ssh reached the controller host, so curl or Jenkins rejected this request."


class Jenkins:
    """The REST reads and writes this CLI needs, for one project folder."""

    def __init__(self, request: Callable[..., Response], folder: str):
        self.request, self.folder = request, folder

    def job_path(self, job: str) -> str:
        return f"job/{path_of(self.folder)}/job/{path_of(job)}/"

    def build_path(self, job: str, number: int) -> str:
        return f"{self.job_path(job)}{number}/"

    def get(self, path: str, missing_ok: bool = False) -> dict | None:
        response = self.request(path)
        if response.status == 404 and missing_ok:
            return None
        if response.status != 200:
            raise Failure(f"Jenkins answered HTTP {response.status} for {path}: {response.body[:300]!r}")
        return response.json()

    def get_bytes(self, path: str, seconds: int = REQUEST_SECONDS) -> bytes:
        response = self.request(path, seconds=seconds)
        if response.status != 200:
            raise Failure(f"Jenkins answered HTTP {response.status} for {path}: {response.body[:300]!r}")
        return response.body

    def jobs(self) -> list[dict]:
        tree = f"jobs[name,displayName,color,buildable,lastBuild[{BUILD_FIELDS}],lastCompletedBuild[{BUILD_FIELDS}]]"
        found = self.get(f"job/{path_of(self.folder)}/api/json?tree={tree}", missing_ok=True)
        if found is None:
            raise Failure(f"Jenkins has no folder {self.folder!r}; check .jenkins/cli.json")
        return found.get("jobs") or []

    def builds(self, job: str, count: int) -> list[dict]:
        found = self.get(f"{self.job_path(job)}api/json?tree=builds[{BUILD_FIELDS}]{{0,{count}}}")
        return found.get("builds") or []

    def build(self, job: str, number: int) -> dict:
        found = self.get(f"{self.build_path(job, number)}api/json?tree={BUILD_FIELDS}", missing_ok=True)
        if found is None:
            raise Failure(f"{job} has no build #{number}")
        return found

    def parameters(self, job: str) -> list[str]:
        found = self.get(f"{self.job_path(job)}api/json?tree=property[parameterDefinitions[name]]")
        return [p["name"] for prop in found.get("property") or [] for p in prop.get("parameterDefinitions") or []]

    def test_report(self, job: str, number: int, fields: str) -> dict | None:
        """The build's JUnit report, or None when it published none."""
        return self.get(f"{self.build_path(job, number)}testReport/api/json?tree={fields}", missing_ok=True)

    def console(self, job: str, number: int) -> str:
        return self.get_bytes(f"{self.build_path(job, number)}consoleText").decode(errors="replace")


def parameter(build: dict, name: str) -> str:
    for action in build.get("actions") or []:
        for item in action.get("parameters") or []:
            if item.get("name") == name:
                return str(item.get("value") or "")
    return ""


def revision(build: dict) -> str:
    """The SHA a build ran: its SOURCE_REVISION, or Verify's description, which starts with it."""
    given = parameter(build, "SOURCE_REVISION")
    if SHA.fullmatch(given):
        return given
    head = (build.get("description") or "")[:40]
    return head if SHA.fullmatch(head) else ""


def tests_of(build: dict) -> tuple[int, int, int] | None:
    for action in build.get("actions") or []:
        if "totalCount" in action:
            return action.get("totalCount", 0), action.get("failCount", 0), action.get("skipCount", 0)
    return None


def upstream(build: dict) -> set[tuple[str, int]]:
    return {(cause.get("upstreamProject"), cause.get("upstreamBuild"))
            for action in build.get("actions") or [] for cause in action.get("causes") or []
            if cause.get("upstreamProject")}


def outcome(build: dict | None) -> str:
    if build is None:
        return "never built"
    return "RUNNING" if build.get("building") else (build.get("result") or "UNKNOWN")


def line_for(build: dict | None) -> str:
    if build is None:
        return "never built"
    parts = [f"#{build['number']}", outcome(build)]
    if revision(build):
        parts.append(revision(build)[:10])
    tests = tests_of(build)
    if tests:
        total, failed, skipped = tests
        parts.append(f"{total} tests, {failed} failed" + (f", {skipped} skipped" if skipped else ""))
    return "  ".join(parts)


def queue_item_id(location: str) -> int | None:
    match = re.search(r"/queue/item/(\d+)/?$", location)
    return int(match.group(1)) if match else None


def tail(text: str, lines: int) -> str:
    return "\n".join(text.splitlines()[-lines:])


def extract_archive(body: bytes, out_dir: Path) -> list[Path]:
    """Unpack a Jenkins `*zip*` download under out_dir, dropping its top folder and refusing escapes."""
    root = out_dir.resolve()
    try:
        archive = zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile:
        raise Failure(f"Jenkins did not return a zip ({len(body)} bytes): {body[:200]!r}") from None
    with archive:
        members = []
        for member in archive.infolist():
            name = PurePosixPath(member.filename)
            if name.is_absolute() or ".." in name.parts or "\\" in member.filename:
                raise Failure(f"The archive entry {member.filename!r} would land outside {root}; nothing written")
            if not member.is_dir() and len(name.parts) >= 2:
                members.append((member, root / PurePosixPath(*name.parts[1:])))
        for member, target in members:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))
    return [target for _, target in members]


class Cli:
    """Each command prints its answer through `out` and returns the exit status."""

    def __init__(self, jenkins: Jenkins, settings: Settings, out: Callable[[str], object],
                 git: Callable[[str], str | None], clock: Callable[[], float], sleep: Callable[[float], object],
                 audit: Callable[[str, dict], object]):
        self.jenkins, self.settings, self.out = jenkins, settings, out
        self.git, self.clock, self.sleep, self.audit = git, clock, sleep, audit

    # Jobs -------------------------------------------------------------------------

    def resolve(self, given: str, jobs: list[dict] | None = None) -> dict:
        jobs = self.jenkins.jobs() if jobs is None else jobs
        wanted = given.strip().lower()
        matches = [job for job in jobs if wanted in (job["name"].lower(), (job.get("displayName") or "").lower())]
        if len(matches) != 1:
            names = ", ".join(f"{job['name']} ({job.get('displayName')})" for job in jobs)
            raise Failure(f"No job {given!r} in folder {self.settings.folder}. Jobs: {names}")
        return matches[0]

    @staticmethod
    def enabled(job: dict) -> bool:
        return job.get("color") != "disabled" and job.get("buildable", True)

    def composite(self, jobs: list[dict]) -> dict:
        """Verify once the project has cut over, otherwise Verify commit."""
        for name in COMPOSITES:
            match = [job for job in jobs if job["name"] == name and self.enabled(job)]
            if match:
                return match[0]
        raise Failure(f"Folder {self.settings.folder} has no enabled verify or verify-commit job; name one with --job")

    def target_build(self, job: str, number: int | None, completed: bool = False) -> dict:
        if number is not None:
            return self.jenkins.build(job, number)
        found = self.jenkins.builds(job, 10)
        for build in found:
            if not completed or not build.get("building"):
                return build
        raise Failure(f"{job} has no {'completed ' if completed else ''}builds")

    # Reading ----------------------------------------------------------------------

    def status(self, count: int) -> int:
        jobs = [job for job in self.jenkins.jobs() if self.enabled(job)]
        if not jobs:
            self.out(f"Folder {self.settings.folder} has no enabled jobs")
            return 1
        width = max(len(job.get("displayName") or job["name"]) for job in jobs)
        red = False
        for job in jobs:
            last, running = job.get("lastCompletedBuild"), job.get("lastBuild")
            note = f"   (running #{running['number']})" if running and running.get("building") else ""
            self.out(f"{(job.get('displayName') or job['name']).ljust(width)}  {line_for(last)}{note}")
            red = red or (last is not None and last.get("result") != "SUCCESS")
        tested = {}
        for name in COMPOSITES:
            if any(job["name"] == name for job in jobs):
                for build in reversed(self.jenkins.builds(name, count)):
                    if revision(build):
                        tested[revision(build)] = f"{name} #{build['number']} {outcome(build)}"
        for label in ("HEAD", f"origin/{self.settings.branch}"):
            sha = self.git(label)
            if sha:
                self.out(f"{label} {sha[:10]}: " + (f"verified by {tested[sha]}" if sha in tested else
                         f"not among the last {count} verify/verify-commit builds"))
        return 1 if red else 0

    def builds(self, job: str | None, count: int) -> int:
        jobs = self.jenkins.jobs()
        chosen = self.resolve(job, jobs) if job else self.composite(jobs)
        self.out(f"{chosen.get('displayName') or chosen['name']}:")
        for build in self.jenkins.builds(chosen["name"], count):
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(build.get("timestamp", 0) / 1000))
            self.out(f"  {stamp}  {line_for(build)}  {build.get('url', '')}")
        return 0

    def chain_of(self, composite: str, number: int, jobs: list[dict], count: int) -> list[tuple[dict, dict | None]]:
        origin = (f"{self.settings.folder}/{composite}", number)
        legs = []
        for job in jobs:
            if job["name"] in COMPOSITES:
                continue
            started = [b for b in self.jenkins.builds(job["name"], count) if origin in upstream(b)]
            if started or self.enabled(job):
                legs.append((job, started[0] if started else None))
        return legs

    def chain(self, job: str | None, number: int | None, count: int) -> int:
        jobs = self.jenkins.jobs()
        composite = self.resolve(job, jobs) if job else self.composite(jobs)
        if composite["name"] not in COMPOSITES:
            raise Failure("chain reads a composite: verify or verify-commit")
        top = self.target_build(composite["name"], number)
        self.out(f"{composite.get('displayName')} {line_for(top)}  {top.get('url', '')}")
        red = top.get("result") not in ("SUCCESS", None)
        for leg, build in self.chain_of(composite["name"], top["number"], jobs, count):
            name = leg.get("displayName") or leg["name"]
            self.out(f"  {name}: {line_for(build) if build else 'not started by this build'}")
            red = red or (build is not None and outcome(build) not in ("SUCCESS", "RUNNING"))
        return 1 if red else 0

    def failures(self, job: str | None, number: int | None, count: int) -> int:
        jobs = self.jenkins.jobs()
        if job:
            chosen = self.resolve(job, jobs)
            build = self.target_build(chosen["name"], number, completed=True)
            targets = (self.composite_failures(chosen, build, jobs, count) if chosen["name"] in COMPOSITES
                       else [(chosen, build)])
        else:
            targets = [(j, j["lastCompletedBuild"]) for j in jobs
                       if j["name"] not in COMPOSITES and self.enabled(j) and j.get("lastCompletedBuild")
                       and j["lastCompletedBuild"].get("result") != "SUCCESS"]
            for composite in (j for j in jobs if j["name"] in COMPOSITES and self.enabled(j)):
                last = composite.get("lastCompletedBuild")
                if last and last.get("result") != "SUCCESS":
                    targets += [t for t in self.composite_failures(composite, last, jobs, count)
                                if t[0]["name"] in COMPOSITES]
        if not targets:
            self.out("No red builds" + (f" under {job} #{number}" if job else " among the latest builds"))
            return 0
        for leg, build in targets:
            self.report_failure(leg, build)
        return 1 if any(build.get("result") != "SUCCESS" for _, build in targets) else 0

    def composite_failures(self, composite: dict, build: dict, jobs: list[dict], count: int) -> list[tuple[dict, dict]]:
        """The red legs a composite build started, or the composite itself when it failed on its own
        (an invalid Jenkinsfile, a failed source checkout) or ran its tests itself."""
        if build.get("result") == "SUCCESS":
            return []
        legs = [(leg, b) for leg, b in self.chain_of(composite["name"], build["number"], jobs, count)
                if b is not None and outcome(b) not in ("SUCCESS", "RUNNING")]
        return legs or [(composite, build)]

    def report_failure(self, job: dict, build: dict) -> None:
        name = job.get("displayName") or job["name"]
        self.out(f"== {name} {line_for(build)}  {build.get('url', '')}")
        fields = "suites[cases[className,name,status,age,failedSince,errorDetails,errorStackTrace]]"
        report = self.jenkins.test_report(job["name"], build["number"], fields)
        failed = [case for suite in (report or {}).get("suites") or [] for case in suite.get("cases") or []
                  if case.get("status") in ("FAILED", "REGRESSION")]
        for case in failed:
            self.out(f"-- {case.get('className')}.{case.get('name')}  "
                     f"(failing {case.get('age')} builds, since #{case.get('failedSince')})")
            for text in (case.get("errorDetails"), case.get("errorStackTrace")):
                if text:
                    self.out("   " + "\n   ".join(text.strip().splitlines()[:20]))
        if not failed:
            self.out("No failing test recorded; the build failed elsewhere. Console tail:")
            self.out(tail(self.jenkins.console(job["name"], build["number"]), 40))

    def history(self, fragment: str, job: str | None, count: int) -> int:
        jobs = self.jenkins.jobs()
        candidates = [self.resolve(job, jobs)] if job else [j for j in jobs if self.enabled(j)]
        needle = fragment.lower()
        fields = "suites[cases[className,name,status]]"
        found = False
        for candidate in candidates:
            results: dict[str, list[str]] = {}
            unreported = 0
            for build in self.jenkins.builds(candidate["name"], count):
                if build.get("building"):
                    continue
                report = self.jenkins.test_report(candidate["name"], build["number"], fields)
                if report is None:
                    # A build that failed before its tests published no report; look further back,
                    # but stop on a job that publishes none at all.
                    unreported += 1
                    if not results and unreported >= 3:
                        break
                    continue
                cases = [c for s in report.get("suites") or [] for c in s.get("cases") or []
                         if needle in f"{c.get('className')}.{c.get('name')}".lower()]
                if not cases and not results:
                    break  # Absent from the newest report: not this job's test.
                for case in cases:
                    results.setdefault(f"{case.get('className')}.{case.get('name')}", []).append(
                        f"#{build['number']} {case.get('status')}")
            for test, runs in list(results.items())[:10]:
                found = True
                failed = sum(1 for run in runs if run.split()[1] in ("FAILED", "REGRESSION"))
                self.out(f"{candidate.get('displayName')}: {test}\n  failed {failed} of {len(runs)}, "
                         f"newest first: {', '.join(runs)}")
        if not found:
            self.out(f"No test matching {fragment!r} in the newest report of the jobs "
                     + ", ".join(c["name"] for c in candidates))
            return 1
        return 0

    def log(self, job: str, number: int | None, grep: str | None, lines: int) -> int:
        chosen = self.resolve(job)
        build = self.target_build(chosen["name"], number)
        text = self.jenkins.console(chosen["name"], build["number"])
        if self.settings.log_dir:
            saved = self.settings.log_dir / f"{chosen['name']}-{build['number']}.log"
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_text(text)
            self.out(f"saved {saved}")
        if grep:
            pattern = re.compile(grep)
            hits = [f"{i}: {line}" for i, line in enumerate(text.splitlines(), 1) if pattern.search(line)]
            self.out("\n".join(hits[-lines:]) if hits else f"No line matches {grep!r}")
        else:
            self.out(tail(text, lines))
        return 0

    def artifacts(self, job: str, number: int | None, path: str, get: str | None,
                  get_all: bool, out_dir: str | None) -> int:
        chosen = self.resolve(job)
        build = self.target_build(chosen["name"], number)
        base = self.jenkins.build_path(chosen["name"], build["number"])
        prefix = path.strip("/")
        if get:
            body = self.jenkins.get_bytes(base + "artifact/" + path_of(*PurePosixPath(get).parts), DOWNLOAD_SECONDS)
            binary = b"\0" in body
            try:
                text = None if binary else body.decode("utf-8")
            except UnicodeDecodeError:
                text = None
            if text is not None and not out_dir:
                self.out(text)
                return 0
            if not out_dir:
                raise Failure(f"{get} is binary ({len(body)} bytes); give --out-dir to write it")
            target = Path(out_dir) / PurePosixPath(get).name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
            self.out(f"wrote {target}")
            return 0
        if get_all:
            if not out_dir:
                raise Failure("--get-all needs --out-dir")
            where = (path_of(*PurePosixPath(prefix).parts) + "/") if prefix else ""
            written = extract_archive(self.jenkins.get_bytes(f"{base}artifact/{where}*zip*/archive.zip", DOWNLOAD_SECONDS),
                                      Path(out_dir))
            self.out(f"wrote {len(written)} files under {Path(out_dir).resolve()}")
            return 0
        found = self.jenkins.get(f"{base}api/json?tree=artifacts[relativePath]")
        names = [a["relativePath"] for a in found.get("artifacts") or []
                 if not prefix or a["relativePath"] == prefix or a["relativePath"].startswith(prefix + "/")]
        self.out("\n".join(names) if names else f"No artifacts{' under ' + prefix if prefix else ''}")
        return 0

    def queue(self) -> int:
        mine = f"/job/{path_of(self.settings.folder)}/"
        items = self.jenkins.get("queue/api/json?tree=items[id,why,inQueueSince,task[name,url]]").get("items") or []
        computers = self.jenkins.get(
            "computer/api/json?tree=computer[displayName,"
            "executors[currentExecutable[number,url,fullDisplayName,timestamp,estimatedDuration]],"
            "oneOffExecutors[currentExecutable[number,url,fullDisplayName,timestamp,estimatedDuration]]]"
        ).get("computer") or []
        running, seen = [], set()
        for computer in computers:
            for executor in (computer.get("executors") or []) + (computer.get("oneOffExecutors") or []):
                build = executor.get("currentExecutable") or {}
                if build.get("url") and build["url"] not in seen:
                    seen.add(build["url"])
                    running.append(build)
        now = self.clock()
        self.out(f"Running ({len(running)}):" if running else "Running: nothing")
        for build in running:
            elapsed = int(now - build.get("timestamp", 0) / 1000) // 60
            estimate = build.get("estimatedDuration", -1)
            expected = f" of ~{estimate // 60000} min" if estimate and estimate > 0 else ""
            flag = "*" if mine in build["url"] else " "
            self.out(f" {flag} {build.get('fullDisplayName')}  {elapsed} min{expected}  {build['url']}")
        self.out(f"Queued ({len(items)}):" if items else "Queued: nothing")
        for item in items:
            task = item.get("task") or {}
            flag = "*" if mine in (task.get("url") or "") else " "
            waited = int(now - item.get("inQueueSince", 0) / 1000) // 60
            self.out(f" {flag} queue item {item['id']}  {task.get('name')}  waiting {waited} min: {item.get('why')}")
        if any(mine in b["url"] for b in running) or any(mine in ((i.get("task") or {}).get("url") or "") for i in items):
            self.out(f"* = this project ({self.settings.folder})")
        return 0

    # Operations -------------------------------------------------------------------

    def send(self, description: str, path: str, form: tuple[tuple[str, str], ...], dry_run: bool) -> int | None:
        """POST one operation, recording it in the operations audit log; a dry run sends nothing."""
        shown = {k: (v if not k.endswith("_DEFINITION") else "<recorded definition>") for k, v in form}
        request = {"description": description, "folder": self.settings.folder, "path": path, "form": shown}
        if dry_run:
            self.audit("jenkins.operation.preview", request)
            fields = ", ".join(f"{k}={v}" for k, v in shown.items())
            self.out(f"dry run, nothing sent: {description}\n  POST {path}" + (f"  [{fields}]" if fields else ""))
            return None
        self.audit("jenkins.operation.started", request)
        started = self.clock()
        try:
            response = self.jenkins.request(path, "POST", form)
        except Exception as error:
            self.audit("jenkins.operation.failed", {**request, "error": repr(error),
                                                    "stack": "".join(traceback.format_exception(type(error), error, error.__traceback__)),
                                                    "durationSeconds": round(self.clock() - started, 3)})
            raise
        item = queue_item_id(response.location)
        self.audit("jenkins.operation.finished", {**request, "status": response.status, "queueItem": item,
                                                  "durationSeconds": round(self.clock() - started, 3)})
        if response.status not in (200, 201, 204, 302):
            raise Failure(f"Jenkins refused {description}: HTTP {response.status} {response.body[:300]!r}")
        return item

    def queue_job(self, job: str, form: tuple[tuple[str, str], ...], description: str, dry_run: bool) -> int:
        endpoint = "buildWithParameters" if form else "build"
        item = self.send(description, self.jenkins.job_path(job) + endpoint, form, dry_run)
        if not dry_run:
            self.out(f"queued {description}" + (f" as queue item {item}; follow it with `watch --queue {item}`"
                                                 if item else "; Jenkins returned no queue item, check `queue`"))
        return 0

    def trigger(self, job: str | None, sha: str | None, dry_run: bool) -> int:
        if sha is not None and not SHA.fullmatch(sha):
            raise Failure("--revision needs a full 40-character lower-case commit SHA")
        jobs = self.jenkins.jobs()
        if job:
            chosen = self.resolve(job, jobs)
        else:
            name = "verify-commit" if sha else "verify"
            match = [j for j in jobs if j["name"] == name and self.enabled(j)]
            if not match:
                raise Failure("This project has no enabled Verify yet (not cut over to Jenkins); "
                              "give --revision SHA to run Verify commit")
            chosen = match[0]
        if not self.enabled(chosen):
            raise Failure(f"{chosen['name']} is disabled")
        takes_revision = "SOURCE_REVISION" in self.jenkins.parameters(chosen["name"])
        if sha and not takes_revision:
            raise Failure(f"{chosen['name']} builds the branch tip and takes no revision; "
                          "use --revision without --job to run Verify commit")
        if takes_revision and not sha and chosen["name"] != "deploy":
            raise Failure(f"{chosen['name']} runs one exact revision; give --revision SHA")
        form = (("SOURCE_REVISION", sha or ""),) if takes_revision else ()
        what = f"{chosen['name']}" + (f" at {sha[:10]}" if sha else " (branch tip)" if not takes_revision else "")
        return self.queue_job(chosen["name"], form, what, dry_run)

    def rerun(self, job: str, number: int, dry_run: bool) -> int:
        chosen = self.resolve(job)
        build = self.jenkins.build(chosen["name"], number)
        sha = revision(build)
        if not sha:
            raise Failure(f"{chosen['name']} #{number} recorded no revision; use trigger for the branch tip")
        if chosen["name"] == "verify":
            # Verify always takes the tip; the same revision again is a Verify commit.
            return self.queue_job("verify-commit", (("SOURCE_REVISION", sha),),
                                  f"verify-commit at {sha[:10]} (rerun of verify #{number})", dry_run)
        # Every recorded parameter, so a leg keeps its LEG_DEFINITION and a deploy its
        # DEPLOY_DEFINITION rather than reading the branch tip's Jenkinsfile.
        # SOURCE_REVISION is replaced by the resolved SHA: a deploy queued with an empty one
        # recorded the revision it shipped only in its description, and an empty value would
        # ship whatever Verify built last.
        form = (("SOURCE_REVISION", sha),) + tuple(
            (item["name"], str(item.get("value") or "")) for action in build.get("actions") or []
            for item in action.get("parameters") or [] if item["name"] != "SOURCE_REVISION")
        return self.queue_job(chosen["name"], form,
                              f"{chosen['name']} at {sha[:10]} (rerun of #{number})", dry_run)

    def cancel(self, job: str | None, number: int | None, item: int | None, yes: bool, dry_run: bool) -> int:
        if not (yes or dry_run):
            raise Failure("cancel needs --yes (agents supply it without asking) or --dry-run")
        if item is not None:
            found = self.jenkins.get(f"queue/item/{item}/api/json?tree=id,cancelled,task[url],executable[number]",
                                     missing_ok=True)
            if found is None or f"/job/{path_of(self.settings.folder)}/" not in ((found.get("task") or {}).get("url") or ""):
                raise Failure(f"Queue item {item} is not waiting for this project; read `queue`")
            if found.get("executable"):
                raise Failure(f"Queue item {item} already started as #{found['executable']['number']}; cancel that build")
            self.send(f"cancel queue item {item}", f"queue/cancelItem?id={item}", (), dry_run)
            if not dry_run:
                after = self.jenkins.get(f"queue/item/{item}/api/json?tree=cancelled", missing_ok=True)
                self.out(f"queue item {item}: " + ("cancelled" if after and after.get("cancelled")
                                                   else "cancel sent; not confirmed, read `queue`"))
            return 0
        if not job or number is None:
            raise Failure("cancel needs --job and --build, or --queue ID")
        chosen = self.resolve(job)
        build = self.jenkins.build(chosen["name"], number)
        if not build.get("building"):
            raise Failure(f"{chosen['name']} #{number} already finished: {outcome(build)}")
        self.send(f"stop {chosen['name']} #{number}", self.jenkins.build_path(chosen["name"], number) + "stop", (), dry_run)
        if not dry_run:
            self.out(f"stop sent to {chosen['name']} #{number}; `watch --job {chosen['name']} --build {number}` "
                     "shows when it ends")
        return 0

    def watch(self, job: str | None, number: int | None, items: list[int], interval: int, timeout: int) -> int:
        targets: dict[str, dict] = {}
        if job:
            chosen = self.resolve(job)
            build = self.target_build(chosen["name"], number)
            targets[f"{chosen['name']} #{build['number']}"] = {"job": chosen["name"], "number": build["number"]}
        for item in items:
            targets[f"queue item {item}"] = {"item": item}
        if not targets:
            for found in self.jenkins.jobs():
                last = found.get("lastBuild")
                if last and last.get("building"):
                    targets[f"{found['name']} #{last['number']}"] = {"job": found["name"], "number": last["number"]}
            mine = f"/job/{path_of(self.settings.folder)}/"
            for queued in self.jenkins.get("queue/api/json?tree=items[id,task[url]]").get("items") or []:
                if mine in ((queued.get("task") or {}).get("url") or ""):
                    targets[f"queue item {queued['id']}"] = {"item": queued["id"]}
        if not targets:
            self.out("Nothing running or queued for this project")
            return 0
        deadline = self.clock() + timeout
        last_state: dict[str, str] = {}
        while True:
            for label, target in targets.items():
                if "result" in target:
                    continue
                if "item" in target:
                    found = self.jenkins.get(f"queue/item/{target['item']}/api/json?tree=cancelled,why,"
                                             "task[name],executable[number]", missing_ok=True)
                    if found is None:
                        target["result"], target["url"] = "GONE", "queue item expired before it was seen to start"
                        state = "GONE"
                    elif found.get("cancelled"):
                        target["result"], target["url"] = "CANCELLED", "cancelled in the queue"
                        state = "CANCELLED"
                    elif found.get("executable"):
                        # Started: read its build in this same pass.
                        target["job"] = found["task"]["name"]
                        target["number"] = found["executable"]["number"]
                        del target["item"]
                    else:
                        state = f"queued: {found.get('why')}"
                if "number" in target:
                    build = self.jenkins.build(target["job"], target["number"])
                    state = outcome(build)
                    if not build.get("building"):
                        target["result"], target["url"] = state, build.get("url", "")
                if last_state.get(label) != state:
                    last_state[label] = state
                    self.out(f"{label}: {state}" + (f" ({target['job']} #{target['number']})"
                                                     if "number" in target and "#" not in label else ""))
            if all("result" in t for t in targets.values()):
                break
            if self.clock() >= deadline:
                self.out(f"still going after {timeout}s; stopping the wait (nothing was cancelled)")
                return STILL_RUNNING
            self.sleep(interval)
        for label, target in targets.items():
            self.out(f"{label}: {target['result']}  {target.get('url', '')}")
        return 0 if all(t["result"] == "SUCCESS" for t in targets.values()) else 1


def audit_log(path: Path) -> Callable[[str, dict], None]:
    """One JSON line per event, appended to the project's operations log (auditing contract)."""
    def write(event: str, fields: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {"timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  "severity": "ERROR" if event.endswith(".failed") else "INFO", "event": event, **fields}
        with path.open("a") as log:
            log.write(json.dumps(record) + "\n")
    return write


def git_revision(root: Path) -> Callable[[str], str | None]:
    def read(ref: str) -> str | None:
        done = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "--quiet", ref],
                              capture_output=True, text=True, check=False)
        return done.stdout.strip() if done.returncode == 0 else None
    return read


def selftest() -> int:
    """The credential and request content never reach argv; config strings cannot break out."""
    seen = {}

    def run(argv, **kwargs):
        seen["argv"], seen["input"] = argv, kwargs["input"].decode()
        return subprocess.CompletedProcess(argv, 0, b"{}", b"\nHTTP 200 \n")

    secret = "agent:0123456789abcdef"
    transport = Transport("root@host", DEFAULT_BASE_URL, lambda: secret, run)
    transport("job/a%22b/api/json", "POST", (("LEG_DEFINITION", 'x"\nurl = "http://evil'),))
    joined = " ".join(seen["argv"])
    checks = {
        "token absent from argv": secret not in joined and "0123456789abcdef" not in joined,
        "argv is fixed": seen["argv"][-1] == "curl --config -",
        "token sent on stdin": f'user = "{secret}"' in seen["input"],
        "injected newline stays inside its string": '\nurl = "http://evil' not in seen["input"],
        "one url line": seen["input"].count("\nurl = ") + seen["input"].startswith("url = ") == 1,
    }
    for name, ok in checks.items():
        print(("ok    " if ok else "FAIL  ") + name)
    return 0 if all(checks.values()) else 1


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="jenkins.py", description=__doc__.split("\n\n")[0],
                                  epilog=__doc__.split("Usage:")[1], formatter_class=argparse.RawDescriptionHelpFormatter)
    top.add_argument("--selftest", action="store_true", help="check credential handling offline and exit")
    sub = top.add_subparsers(dest="command")

    def build_ref(command, required_job=False):
        command.add_argument("--job", required=required_job, help="job name or display name")
        command.add_argument("--build", type=int, help="build number (default: the latest)")

    p = sub.add_parser("status", help="every job's latest result, revision and tests")
    p.add_argument("--count", type=int, default=20, help="composite builds searched for local revisions (20)")
    p = sub.add_parser("builds", help="recent builds of one job (default: the composite)")
    p.add_argument("--job")
    p.add_argument("--count", type=int, default=10)
    p = sub.add_parser("chain", help="a composite build and the leg builds it started")
    build_ref(p)
    p.add_argument("--count", type=int, default=30, help="leg builds searched per job (30)")
    p = sub.add_parser("failures", help="failing tests and build problems on red builds")
    build_ref(p)
    p.add_argument("--count", type=int, default=30)
    p = sub.add_parser("history", help="recent results of tests matching a name fragment")
    p.add_argument("test")
    p.add_argument("--job")
    p.add_argument("--count", type=int, default=10, help="builds per job (10)")
    p = sub.add_parser("log", help="a build's console; saved under logDir when set")
    build_ref(p, required_job=True)
    p.add_argument("--grep")
    p.add_argument("--lines", type=int, default=200)
    p = sub.add_parser("artifacts", help="list, print or download a build's artifacts")
    build_ref(p, required_job=True)
    p.add_argument("--path", default="", help="list or download under this folder")
    p.add_argument("--get", help="print a text artifact, or write a binary one to --out-dir")
    p.add_argument("--get-all", action="store_true", help="download everything under --path into --out-dir")
    p.add_argument("--out-dir")
    sub.add_parser("queue", help="running builds and the queue, with wait reasons")
    p = sub.add_parser("trigger", help="queue Verify, Verify commit (--revision) or one job")
    p.add_argument("--job")
    p.add_argument("--revision")
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("rerun", help="queue a build's job again at its recorded revision")
    build_ref(p, required_job=True)
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("cancel", help="stop a running build or cancel a queue item")
    build_ref(p)
    p.add_argument("--queue", type=int, help="queue item ID")
    p.add_argument("--yes", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("watch", help="wait for builds to finish and report how each ended")
    build_ref(p)
    p.add_argument("--queue", type=int, action="append", default=[], help="queue item ID; repeatable")
    p.add_argument("--interval", type=int, default=30)
    p.add_argument("--timeout", type=int, default=3600)
    return top


def dispatch(cli: Cli, args: argparse.Namespace) -> int:
    c = args.command
    if c == "status":
        return cli.status(args.count)
    if c == "builds":
        return cli.builds(args.job, args.count)
    if c == "chain":
        return cli.chain(args.job, args.build, args.count)
    if c == "failures":
        return cli.failures(args.job, args.build, args.count)
    if c == "history":
        return cli.history(args.test, args.job, args.count)
    if c == "log":
        return cli.log(args.job, args.build, args.grep, args.lines)
    if c == "artifacts":
        return cli.artifacts(args.job, args.build, args.path, args.get, args.get_all, args.out_dir)
    if c == "queue":
        return cli.queue()
    if c == "trigger":
        return cli.trigger(args.job, args.revision, args.dry_run)
    if c == "rerun":
        if args.build is None:
            raise Failure("rerun needs --build")
        return cli.rerun(args.job, args.build, args.dry_run)
    if c == "cancel":
        return cli.cancel(args.job, args.build, args.queue, args.yes, args.dry_run)
    if c == "watch":
        if args.build is not None and not args.job:
            raise Failure("watch --build needs --job")
        return cli.watch(args.job, args.build, args.queue, args.interval, args.timeout)
    raise AssertionError(c)


def main(argv: list[str]) -> int:
    top = parser()
    args = top.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.command:
        top.print_usage(sys.stderr)
        return 2
    try:
        settings = load_settings(Path.cwd().resolve())
        transport = Transport(settings.host, settings.base_url, lambda: read_token(settings.token_files), subprocess.run)
        operations_log = settings.root / "tmp" / "logs" / "jenkins-operations.log"
        if args.command in ("trigger", "rerun", "cancel"):
            print(f"Log: {operations_log}")
        cli = Cli(Jenkins(transport, settings.folder), settings, print, git_revision(settings.root), time.time,
                  time.sleep, audit_log(operations_log))
        return dispatch(cli, args)
    except Failure as error:
        print(error, file=sys.stderr)
        return 1
    except subprocess.TimeoutExpired as error:
        print(f"Jenkins request timed out after {error.timeout}s", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
