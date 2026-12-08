#!/usr/bin/env python3
"""Remove a repository's finished git worktrees and report abandoned ones.

A worktree is finished when nothing in it is uncommitted or untracked (files
marked assume-unchanged or skip-worktree count as uncommitted), its commit is on
the live default branch of one of its remotes (read with `git ls-remote`, so a
stale remote-tracking ref does not count), it has been idle for --idle-hours, it
is not locked, no other worktree sits inside it and no process works inside it.
Finished worktrees go through `git worktree remove`, which also deletes their
ignored files (build output, tmp/); the log lists them. A branch of theirs is
deleted only while it still points at the removed worktree's commit.

Only worktrees inside the checkout, or inside its .claude/worktrees or
tmp/worktrees folders wherever those resolve to, are considered; others belong
to other tools. Folders in those two worktree folders that git no longer lists
are deleted once idle: they are what an interrupted removal leaves. One whose
.git points into this repository, such as a moved worktree, is kept; another
repository's checkout there is left alone.

A git checkout nested in a worktree's ignored files or in a leftover folder
blocks deletion only when it holds work of its own: changes, a stash, or commits
on none of its remotes; another repository's linked worktree or a submodule
always blocks it. A package manager's clone, such as Xcode's
SourcePackages/checkouts in a build folder, does not. Anything kept for work is
reported as abandoned once idle for --stale-days.

Claude Code (2.1.334 on) also removes stale worktrees at startup
(cleanupStaleAgentWorktrees), but only its own agent-* worktrees on
worktree-agent-* branches, only when the repository root is trusted, and never
locked ones. It did not clear the 92 found in super-funmax-music on 2026-12-07,
for reasons its logs do not record, and it does not cover tmp/worktrees, Codex
sessions or worktrees made with `git worktree add`. The two run side by side:
this prune honours the locks Claude Code puts on worktrees in use, and one the
built-in removes first simply stops being listed.

The workflow plugin is enabled user-wide, so its hook runs this in every git
checkout whose root tmp/ is ignored, the convention managed projects follow.

A time budget bounds each run: a finished worktree is removed as soon as it is
judged, and past the budget nothing more is examined or removed, so every run
makes progress and the rest wait for the next run. Each run
writes its own audit log under the repository's tmp/logs and prints only its
path. Exits 1 when anything could not be removed or the run failed, and 2 on
invalid usage. The workflow plugin runs it with --yes at every session start.

Example:
  python3 prune_worktrees.py --repo ~/projects/example --dry-run
  python3 prune_worktrees.py --repo ~/projects/example --yes
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator

# `git worktree remove` deletes the tree: a 3.5 GB, 40k-file Xcode worktree took 1.8 s (measured 2026-12-08).
GIT_TIMEOUT = 30
# `git ls-remote --heads origin` to GitHub took 0.52-0.57 s (measured 2026-12-08).
LS_REMOTE_TIMEOUT = 15
# Bounds the whole run, inventory included: past it nothing new starts, so a run ends within it plus one 30 s removal.
RUN_BUDGET_SECONDS = 20
LEFTOVER_ROOTS = (Path(".claude") / "worktrees", Path("tmp") / "worktrees")
EDITOR_LITTER = {".DS_Store", ".idea"}
REMOVABLE = ("remove", "remnant")


class GitError(RuntimeError):
    pass


@dataclass(frozen=True)
class Listed:
    path: Path
    branch: str | None
    locked: bool


@dataclass(frozen=True)
class Worktree:
    path: Path
    verdict: str
    reason: str
    branch: str | None = None


NO_PROMPTS = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "SSH_ASKPASS_REQUIRE": "never"}


def quiet_run(command: list[str], timeout: float = GIT_TIMEOUT, check: bool = False) -> subprocess.CompletedProcess[str]:
    """Run without a terminal, so neither git nor ssh can stop to ask for a password."""
    return subprocess.run(
        command, capture_output=True, text=True, check=check, timeout=timeout,
        stdin=subprocess.DEVNULL, start_new_session=True, env=NO_PROMPTS,
    )


def git(repo: Path, *args: str, timeout: float = GIT_TIMEOUT) -> str:
    try:
        return quiet_run(["git", "--no-optional-locks", "-C", str(repo), *args], timeout, check=True).stdout
    except subprocess.CalledProcessError as error:
        raise GitError(f"git {' '.join(args)} in {repo} exited {error.returncode}: {error.stderr.strip()}") from error


def within(path: Path, folder: Path) -> bool:
    return path == folder or folder in path.parents


def holds(tree: Path, paths: set[Path]) -> bool:
    return any(within(path, tree) for path in paths)


def registered(repo: Path) -> list[Listed]:
    """Every worktree but the main checkout, at its resolved path."""
    found: list[Listed] = []
    fields: dict[str, str] = {}
    for line in [*git(repo, "worktree", "list", "--porcelain").splitlines(), ""]:
        if line:
            key, _, value = line.partition(" ")
            fields[key] = value
        elif "worktree" in fields:
            branch = fields.get("branch")
            found.append(Listed(
                Path(fields["worktree"]).resolve(), branch.removeprefix("refs/heads/") if branch else None, "locked" in fields
            ))
            fields = {}
    return [entry for entry in found if entry.path != repo]


class RemoteBranches:
    """Whether a commit is on a remote's live default branch, listing each remote once per run."""

    def __init__(self, repo: Path, logger: logging.Logger, deadline: float = float("inf"),
                 clock: Callable[[], float] = time.monotonic):
        self.repo = repo
        self.logger = logger
        self.deadline = deadline
        self.clock = clock
        self.names = git(repo, "remote").split()
        self.listed: dict[str, tuple[str, str] | None] = {}

    def default(self, remote: str) -> tuple[str, str] | None:
        """The remote's default branch and its live tip, ('', '') for an empty remote, None when it cannot be listed."""
        left = self.deadline - self.clock()
        if remote not in self.listed and left <= 0:
            return None
        if remote not in self.listed:
            try:
                out = git(self.repo, "ls-remote", "--symref", remote, "HEAD", timeout=max(1.0, min(LS_REMOTE_TIMEOUT, left)))
                branch = tip = ""
                for line in out.splitlines():
                    value, _, name = line.partition("\t")
                    if name == "HEAD" and value.startswith("ref: "):
                        branch = value.removeprefix("ref: refs/heads/")
                    elif name == "HEAD":
                        tip = value
                self.listed[remote] = (branch, tip)
            except (GitError, subprocess.TimeoutExpired) as error:
                self.logger.warning("remote-list-failed", extra=data(
                    remote=remote, error=repr(error), traceback=traceback.format_exc()))
                self.listed[remote] = None
        return self.listed[remote]

    @staticmethod
    def succeeds(tree: Path, *check: str) -> bool:
        return quiet_run(["git", "-C", str(tree), *check]).returncode == 0

    def landing(self, tree: Path) -> tuple[str, str, str]:
        """('landed' | 'unlanded' | 'unknown', why, HEAD's commit)."""
        head = git(tree, "rev-parse", "HEAD").strip()
        refs = git(tree, "for-each-ref", "--format=%(refname)", "--contains", "HEAD", "refs/remotes").split()
        unsure: list[str] = []
        for remote in self.names:
            tracked = any(ref.startswith(f"refs/remotes/{remote}/") for ref in refs)
            found = self.default(remote)
            if found is None:
                if tracked:
                    unsure.append(f"could not list {remote}")
                continue
            branch, tip = found
            if not tip:
                continue
            if not self.succeeds(tree, "cat-file", "-e", f"{tip}^{{commit}}"):
                if tracked:
                    unsure.append(f"{remote}/{branch} moved on since the last fetch")
            elif self.succeeds(tree, "merge-base", "--is-ancestor", head, tip):
                return "landed", f"on {remote}/{branch}", head
        if unsure:
            return "unknown", "; ".join(unsure), head
        return "unlanded", "commit on no remote's default branch", head


def last_touched(tree: Path) -> float:
    """The newest change to a listed worktree's top level, git index and HEAD, ignoring editor litter."""
    admin = Path(git(tree, "rev-parse", "--absolute-git-dir").strip())
    marks = [entry for entry in tree.iterdir() if entry.name not in EDITOR_LITTER]
    marks += [admin / name for name in ("index", "HEAD", "logs/HEAD")]
    times = [mark.lstat().st_mtime for mark in marks if mark.exists() or mark.is_symlink()]
    return max(times) if times else tree.lstat().st_mtime


def raise_error(error: OSError) -> None:
    raise error


def survey(folder: Path) -> tuple[list[Path], float]:
    """Every folder under `folder`, itself included, that holds a .git entry, and the newest change, ignoring editor litter."""
    newest = folder.lstat().st_mtime
    checkouts: list[Path] = []
    for root, dirs, files in os.walk(folder, onerror=raise_error):
        for name in [*dirs, *files]:
            if name not in EDITOR_LITTER:
                newest = max(newest, (Path(root) / name).lstat().st_mtime)
        if ".git" in dirs or ".git" in files:
            checkouts.append(Path(root))
        if ".git" in dirs:
            dirs.remove(".git")
    return checkouts, newest


def checkout_work(checkout: Path) -> str | None:
    """What a nested git checkout holds that is on none of its remotes, or None.

    A package manager's clone, such as Xcode's SourcePackages/checkouts, is clean with every commit on its remote.
    A .git file marks another repository's linked worktree or a submodule, whose registration lives elsewhere."""
    if (checkout / ".git").is_file() or (checkout / ".git").is_symlink():
        return "another repository's linked worktree or submodule"
    try:
        changes = uncommitted(checkout)
        unpushed = git(checkout, "rev-list", "--max-count=1", "HEAD", "--branches", "--not", "--remotes").strip()
        stashed = quiet_run(["git", "-C", str(checkout), "rev-parse", "-q", "--verify", "refs/stash"]).returncode == 0
    except (GitError, subprocess.TimeoutExpired) as error:
        return f"cannot be read: {error}"
    return ", ".join(part for part in (
        changes,
        "commits on none of its remotes" if unpushed else "",
        "a stash" if stashed else "",
    ) if part) or None


def nested_work(folder: Path, checkouts: list[Path]) -> str | None:
    for checkout in checkouts:
        work = checkout_work(checkout)
        if work:
            return f"the git checkout {checkout.relative_to(folder)} holds {work}"
    return None


def uncommitted(tree: Path) -> str:
    """The worktree's uncommitted work, untracked files counted whatever status.showUntrackedFiles says, or ''."""
    changes = [line for line in git(
        tree, "status", "--porcelain", "--untracked-files=all", "--ignore-submodules=none").splitlines() if line]
    hidden = [line for line in git(tree, "ls-files", "-v").splitlines() if line[:1].islower() or line[:1] == "S"]
    return ", ".join(part for part in (
        f"{len(changes)} uncommitted or untracked" if changes else "",
        f"{len(hidden)} marked assume-unchanged or skip-worktree" if hidden else "",
    ) if part)


def ignored_paths(tree: Path) -> list[str]:
    return git(tree, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory").splitlines()


def checkout_in(tree: Path) -> str | None:
    """Work in a git checkout among the worktree's ignored files, which `git worktree remove` would delete, or None."""
    for relative in ignored_paths(tree):
        path = tree / relative.rstrip("/")
        if path.is_dir() and not path.is_symlink():
            try:
                work = nested_work(tree, survey(path)[0])
            except OSError as error:
                return f"its ignored {relative} cannot be read: {error!r}"
            if work:
                return work
    return None


def owner(folder: Path, common: Path) -> str:
    """Who an unlisted folder with a top-level .git belongs to: 'this repository' or 'another repository'."""
    dot_git = folder / ".git"
    if dot_git.is_file() and not dot_git.is_symlink():
        pointer = dot_git.read_text().strip().removeprefix("gitdir:").strip()
        if within((folder / pointer).resolve(), common):
            return "this repository"
    return "another repository"


def inventory(
    repo: Path, now: float, idle_hours: float, stale_days: float, busy: set[Path], branches: RemoteBranches,
    deadline: float = float("inf"), clock: Callable[[], float] = time.monotonic,
) -> Iterator[Worktree]:
    """Each worktree's verdict, one at a time, so a caller can act on it before the next is examined."""
    common = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()).resolve()
    roots = sorted({(repo / root).resolve() for root in LEFTOVER_ROOTS})
    listed = registered(repo)
    listed_paths = {entry.path for entry in listed}
    for entry in listed:
        tree, branch = entry.path, entry.branch
        if not tree.exists():
            continue
        if clock() >= deadline:
            yield Worktree(tree, "deferred", "time budget spent", branch)
            continue
        if not any(within(tree, place) for place in [repo, *roots]):
            yield Worktree(tree, "kept", "outside the checkout, so another tool's", branch)
            continue
        if holds(tree, busy):
            yield Worktree(tree, "kept", "a process works inside it", branch)
            continue
        if entry.locked:
            yield Worktree(tree, "kept", "locked", branch)
            continue
        if holds(tree, listed_paths - {tree}):
            yield Worktree(tree, "kept", "another worktree sits inside it", branch)
            continue
        idle = now - last_touched(tree)
        state, why, _ = branches.landing(tree)
        work = ", ".join(part for part in (uncommitted(tree), why if state == "unlanded" else "") if part)
        if not work and idle >= idle_hours * 3600:
            work = checkout_in(tree) or ""
        if work:
            yield Worktree(tree, "abandoned" if idle >= stale_days * 86400 else "kept", work, branch)
        elif state == "unknown":
            yield Worktree(tree, "kept", why, branch)
        elif idle < idle_hours * 3600:
            yield Worktree(tree, "kept", f"idle {idle / 3600:.1f}h", branch)
        else:
            yield Worktree(tree, "remove", f"{why}, idle {idle / 3600:.0f}h", branch)
    for folder in sorted(entry for root in roots if root.is_dir() for entry in root.iterdir()):
        if folder in listed_paths:
            continue
        if clock() >= deadline:
            yield Worktree(folder, "deferred", "time budget spent")
            continue
        if folder.is_symlink():
            yield Worktree(folder, "kept", "a symlink")
            continue
        if not folder.is_dir():
            continue
        if holds(folder, busy):
            yield Worktree(folder, "kept", "a process works inside it")
            continue
        if holds(folder, listed_paths):
            yield Worktree(folder, "kept", "a worktree sits inside it")
            continue
        try:
            checkouts, newest = survey(folder)
            work = nested_work(folder, checkouts) if folder not in checkouts else None
        except OSError as error:
            yield Worktree(folder, "kept", f"could not read it: {error!r}")
            continue
        idle = now - newest
        stale = "abandoned" if idle >= stale_days * 86400 else "kept"
        if folder in checkouts:
            if owner(folder, common) == "this repository":
                yield Worktree(folder, stale, "a worktree of this repository that git no longer lists, such as a moved one")
            else:
                yield Worktree(folder, "kept", "another repository's checkout")
        elif work:
            yield Worktree(folder, stale, work)
        elif idle >= idle_hours * 3600:
            yield Worktree(folder, "remnant", "no longer a git worktree")
        else:
            yield Worktree(folder, "kept", f"remnant idle {idle / 3600:.1f}h")


def data(**fields: object) -> dict[str, str]:
    return {"data": json.dumps(fields, default=str)}


def remove(repo: Path, entry: Worktree, branches: RemoteBranches, logger: logging.Logger) -> bool:
    if entry.verdict == "remnant":
        shutil.rmtree(entry.path)
        logger.info("worktree-remnant-deleted", extra=data(path=entry.path))
        return True
    state, why, head = branches.landing(entry.path)
    work = why if state != "landed" else uncommitted(entry.path) or checkout_in(entry.path)
    if work:
        logger.warning("worktree-kept", extra=data(path=entry.path, reason=work))
        return True
    ignored = ignored_paths(entry.path)
    result = quiet_run(["git", "-c", "status.showUntrackedFiles=all", "-C", str(repo), "worktree", "remove", str(entry.path)])
    if result.returncode and entry.path in {listed.path for listed in registered(repo)}:
        logger.error("worktree-remove-refused", extra=data(
            path=entry.path, exit=result.returncode, stderr=result.stderr.strip()))
        return False
    if entry.path.exists():
        shutil.rmtree(entry.path)
    logger.info("worktree-removed", extra=data(
        path=entry.path, reason=entry.reason, ignored_deleted=len(ignored), ignored=ignored[:20]))
    if entry.branch:
        deleted = quiet_run(["git", "-C", str(repo), "update-ref", "-d", f"refs/heads/{entry.branch}", head])
        if deleted.returncode == 0:
            logger.info("worktree-branch-deleted", extra=data(branch=entry.branch))
        else:
            logger.warning("worktree-branch-kept", extra=data(branch=entry.branch, stderr=deleted.stderr.strip()))
    return True


def prune(
    repo: Path, apply: bool, idle_hours: float, stale_days: float, logger: logging.Logger,
    busy: Callable[[], set[Path]], now: Callable[[], float], budget: float = RUN_BUDGET_SECONDS,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[list[Worktree], int]:
    """Every worktree's verdict, and how many removals failed."""
    started = time.monotonic()
    deadline = clock() + budget
    branches = RemoteBranches(repo, logger, deadline, clock)
    entries: list[Worktree] = []
    failed = deferred = 0
    for entry in inventory(repo, now(), idle_hours, stale_days, busy(), branches, deadline, clock):
        entries.append(entry)
        if entry.verdict == "deferred" or (entry.verdict in REMOVABLE and apply and clock() >= deadline):
            deferred += 1
            logger.info("worktree-deferred", extra=data(path=entry.path, reason="time budget spent", budget=budget))
            continue
        if entry.verdict in REMOVABLE and apply:
            try:
                failed += not remove(repo, entry, branches, logger)
            except (OSError, subprocess.SubprocessError, GitError) as error:
                failed += 1
                logger.error("worktree-remove-failed", extra=data(
                    path=entry.path, error=repr(error), traceback=traceback.format_exc()))
            continue
        label = f"worktree-{entry.verdict}" if apply or entry.verdict not in REMOVABLE else f"worktree-{entry.verdict}-dry-run"
        logger.log(
            logging.WARNING if entry.verdict == "abandoned" else logging.INFO,
            label, extra=data(path=entry.path, reason=entry.reason, branch=entry.branch),
        )
    logger.info("prune-finished", extra=data(
        apply=apply, seconds=round(time.monotonic() - started, 2), failed=failed, deferred=deferred,
        **{verdict: sum(e.verdict == verdict for e in entries) for verdict in ("remove", "remnant", "abandoned", "kept")},
    ))
    return entries, failed


@contextlib.contextmanager
def held(lock_path: Path) -> Iterator[bool]:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


def open_log(log_dir: Path) -> tuple[logging.Logger, Path]:
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = log_dir / f"prune-worktrees-{stamp}-{os.getpid()}-{time.monotonic_ns()}.log"
    logger = logging.Logger(path.stem, level=logging.INFO)
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s %(data)s"))
    logger.addHandler(handler)
    return logger, path


def run(
    repo: Path, apply: bool, idle_hours: float, stale_days: float, log_dir: Path,
    busy: Callable[[], set[Path]] | None = None, now: Callable[[], float] = time.time,
    budget: float = RUN_BUDGET_SECONDS, clock: Callable[[], float] = time.monotonic,
) -> tuple[int, Path]:
    """The exit status and the run's audit log."""
    logger, log_path = open_log(log_dir)
    try:
        with held(log_dir / "prune-worktrees.lock") as mine:
            if not mine:
                logger.info("prune-skipped", extra=data(reason="another prune holds the lock"))
                return 0, log_path
            _, failed = prune(repo, apply, idle_hours, stale_days, logger, busy or busy_folders, now, budget, clock)
    except Exception as error:
        logger.error("prune-failed", extra=data(error=repr(error), traceback=traceback.format_exc()))
        return 1, log_path
    return (1 if failed else 0), log_path


def busy_folders() -> set[Path]:
    """The working directories of every process this user can see."""
    listing = quiet_run(["lsof", "-Fn", "-d", "cwd"])
    if listing.returncode != 0 or not listing.stdout:
        raise RuntimeError(f"lsof could not list working directories (exit {listing.returncode}): {listing.stderr.strip()}")
    return {Path(line[1:]) for line in listing.stdout.splitlines() if line.startswith("n/")}


def selftest() -> int:
    failures: list[str] = []
    with tempfile.TemporaryDirectory() as scratch:
        base = Path(scratch).resolve()
        quiet = {"capture_output": True, "check": True, "timeout": GIT_TIMEOUT}
        ident = ["-c", "user.name=t", "-c", "user.email=t@t"]

        def sh(where: Path, *args: str) -> None:
            subprocess.run(["git", "-C", str(where), *ident, *args], **quiet)

        sh(base, "init", "-q", "--bare", "-b", "main", str(base / "origin.git"))
        repo = base / "repo"
        sh(base, "clone", "-q", str(base / "origin.git"), str(repo))
        (repo / ".gitignore").write_text("build/\ntmp/\n")
        (repo / "readme.txt").write_text("tracked\n")
        sh(repo, "add", ".")
        sh(repo, "commit", "-q", "-m", "a")
        sh(repo, "push", "-q", "origin", "HEAD:main")
        sh(repo, "config", "status.showUntrackedFiles", "no")
        sh(base, "init", "-q", "--bare", "-b", "main", str(base / "mirror.git"))
        sh(repo, "remote", "add", "mirror", str(base / "mirror.git"))
        sh(repo, "push", "-q", "mirror", "HEAD:main")
        sh(base, "init", "-q", "-b", "main", str(base / "other"))
        sh(base / "other", "commit", "-q", "--allow-empty", "-m", "o")
        (base / "shared-tmp").mkdir()
        (repo / "tmp").symlink_to(base / "shared-tmp")
        agents = repo / ".claude" / "worktrees"
        shared = base / "shared-tmp" / "worktrees"

        def add(tree: Path, *extra: str) -> None:
            sh(repo, "worktree", "add", "-q", *(extra or ("--detach",)), str(tree), "main")

        for name in ("landed", "fresh", "dirty", "unlanded", "busy", "locked", "outer", "moving", "broken", "stale", "offline",
                     "behind", "assumed", "skipped", "holder", "built", "tagged", "linked", "race-dirty", "race-unlanded",
                     "race-locked", "race-hidden"):
            add(agents / name)
        add(agents / "branched", "-b", "worktree-branched")
        add(agents / "pushed", "-b", "worktree-pushed")
        add(agents / "race-branch", "-b", "worktree-race")
        add(base / "outside")
        add(repo / "tmp" / "worktrees" / "via-link")
        add(agents / "outer" / "build" / "inner")
        sh(base / "other", "worktree", "add", "-q", "--detach", str(shared / "foreign"), "main")
        sh(base / "other", "worktree", "add", "-q", "--detach", str(shared / "batch" / "nested"), "main")
        (shared / "batch" / "nested" / "work.txt").write_text("another repository's work in progress")
        (agents / "outer" / "build" / "inner" / "work.txt").write_text("nested work in progress")
        (agents / "landed" / "build").mkdir()
        (agents / "landed" / "build" / "product").write_text("ignored output")
        (agents / "dirty" / "notes.txt").write_text("work in progress")
        (agents / "moving" / "notes.txt").write_text("work in a moved worktree")
        sh(agents / "unlanded", "commit", "-q", "--allow-empty", "-m", "b")
        sh(agents / "stale", "commit", "-q", "--allow-empty", "-m", "s")
        sh(agents / "stale", "push", "-q", "origin", "HEAD:refs/heads/feature")
        sh(repo, "fetch", "-q")
        sh(base / "origin.git", "branch", "-D", "feature")
        sh(agents / "pushed", "commit", "-q", "--allow-empty", "-m", "u")
        sh(agents / "pushed", "push", "-q", "-u", "origin", "HEAD:refs/heads/feature-u")
        sh(agents / "behind", "commit", "-q", "--allow-empty", "-m", "h")
        sh(agents / "behind", "push", "-q", "mirror", "HEAD:main")
        sh(repo, "fetch", "-q", "--all")
        sh(base, "clone", "-q", str(base / "mirror.git"), str(base / "peer"))
        sh(base / "peer", "commit", "-q", "--allow-empty", "-m", "p")
        sh(base / "peer", "push", "-q", "origin", "main")
        (agents / "assumed" / "readme.txt").write_text("edited, hidden by assume-unchanged\n")
        sh(agents / "assumed", "update-index", "--assume-unchanged", "readme.txt")
        (agents / "skipped" / "readme.txt").write_text("edited, hidden by skip-worktree\n")
        sh(agents / "skipped", "update-index", "--skip-worktree", "readme.txt")
        sh(base, "init", "-q", str(agents / "holder" / "build" / "clone"))
        sh(agents / "holder" / "build" / "clone", "commit", "-q", "--allow-empty", "-m", "unpushed")
        sh(base, "init", "-q", "--bare", "-b", "main", str(base / "pkg.git"))
        sh(base, "clone", "-q", str(base / "pkg.git"), str(base / "pkg-src"))
        (base / "pkg-src" / "Package.swift").write_text("// package\n")
        sh(base / "pkg-src", "add", ".")
        sh(base / "pkg-src", "commit", "-q", "-m", "release")
        sh(base / "pkg-src", "push", "-q", "origin", "HEAD:main")
        package = Path("build") / "DerivedData" / "SourcePackages" / "checkouts" / "Pkg"
        sh(base, "clone", "-q", str(base / "pkg.git"), str(agents / "built" / package))
        sh(base, "clone", "-q", str(base / "pkg.git"), str(agents / "built-remnant" / package))
        sh(base, "clone", "-q", str(base / "pkg.git"), str(agents / "stash-remnant" / package))
        (agents / "stash-remnant" / package / "Package.swift").write_text("// stashed edit\n")
        sh(agents / "stash-remnant" / package, "stash", "-q")
        sh(base, "clone", "-q", str(base / "pkg.git"), str(agents / "tagged" / package))
        sh(agents / "tagged" / package, "commit", "-q", "--allow-empty", "-m", "release work, never pushed")
        sh(agents / "tagged" / package, "tag", "v2")
        sh(agents / "tagged" / package, "checkout", "-q", "--detach", "origin/main")
        sh(base / "pkg-src", "worktree", "add", "-q", "--detach", str(agents / "linked" / "tmp" / "other-wt"), "main")
        sh(base / "pkg-src", "worktree", "lock", str(agents / "linked" / "tmp" / "other-wt"))
        sh(base, "clone", "-q", str(base / "pkg.git"), str(agents / "edit-remnant" / package))
        (agents / "edit-remnant" / package / "Package.swift").write_text("// uncommitted edit\n")
        sh(agents / "offline", "commit", "-q", "--allow-empty", "-m", "f")
        sh(repo, "remote", "add", "gone", str(base / "missing.git"))
        sh(agents / "offline", "update-ref", "refs/remotes/gone/work", "HEAD")
        sh(repo, "worktree", "lock", str(agents / "locked"))
        (agents / "moving").rename(agents / "moved")
        sh(repo, "worktree", "prune")
        (agents / "busy-remnant").mkdir()
        (agents / "busy-remnant" / "left.txt").write_text("a process still works here")
        (agents / "remnant").mkdir()
        (agents / "remnant" / "left.txt").write_text("left behind")
        (agents / "sealed-remnant" / "sealed").mkdir(parents=True)
        (agents / "sealed-remnant" / "sealed" / "f").write_text("x")
        (agents / "broken" / "build" / "sealed").mkdir(parents=True)
        (agents / "broken" / "build" / "sealed" / "f").write_text("x")
        (shared / "tmp-remnant").mkdir(parents=True)
        (shared / "tmp-remnant" / "left.txt").write_text("left behind")
        (agents / "new-remnant" / "deep").mkdir(parents=True)
        (agents / "new-remnant" / "deep" / "left.txt").write_text("being deleted right now")
        (base / "elsewhere").mkdir()
        (base / "elsewhere" / "kept.txt").write_text("not the prune's to delete")
        (agents / "link").symlink_to(base / "elsewhere")
        long_ago = time.time() - 30 * 86400
        for root, dirs, files in os.walk(base):
            for name in [*dirs, *files]:
                os.utime(Path(root) / name, (long_ago, long_ago), follow_symlinks=False)
        os.utime(Path(git(agents / "fresh", "rev-parse", "--absolute-git-dir").strip()) / "index")
        os.utime(agents / "new-remnant" / "deep" / "left.txt")
        logs = base / "logs"

        def busy() -> set[Path]:
            return {agents / "busy" / "sub", agents / "busy-remnant"}

        dry, _ = prune(repo, False, 24, 7, open_log(logs)[0], busy, time.time)
        verdicts = {entry.path.name: entry.verdict for entry in dry}
        expected = {
            "landed": "remove", "branched": "remove", "fresh": "kept", "dirty": "abandoned",
            "unlanded": "abandoned", "busy": "kept", "locked": "kept", "outer": "kept", "inner": "abandoned",
            "moved": "abandoned", "broken": "remove", "stale": "abandoned", "offline": "kept", "behind": "kept", "pushed": "abandoned",
            "assumed": "abandoned", "skipped": "abandoned", "holder": "abandoned", "built": "remove",
            "built-remnant": "remnant", "stash-remnant": "abandoned", "edit-remnant": "abandoned", "tagged": "abandoned", "linked": "abandoned",
            "race-dirty": "remove", "race-unlanded": "remove", "race-locked": "remove", "race-hidden": "remove", "race-branch": "remove", "busy-remnant": "kept",
            "remnant": "remnant", "sealed-remnant": "remnant", "new-remnant": "kept", "link": "kept",
            "tmp-remnant": "remnant", "outside": "kept", "via-link": "remove", "foreign": "kept", "batch": "abandoned",
        }
        if verdicts != expected:
            failures.append(f"verdicts {verdicts} != {expected}")
        if not (agents / "landed").exists():
            failures.append("a dry run removed a worktree")

        chosen = {entry.path.name: entry for entry in dry}
        race_logger, race_log = open_log(logs)
        (agents / "race-dirty" / "late.txt").write_text("written after the worktree was chosen")
        kept = remove(repo, chosen["race-dirty"], RemoteBranches(repo, race_logger), race_logger)
        if not kept or not (agents / "race-dirty" / "late.txt").exists() or "1 uncommitted or untracked" not in race_log.read_text():
            failures.append("an untracked file written after the worktree was chosen was not found by the re-check")
        (agents / "race-hidden" / "late.txt").write_text("missed by a broken re-check")
        recheck = globals()["uncommitted"]
        globals()["uncommitted"] = lambda tree: ""
        try:
            refused = not remove(repo, chosen["race-hidden"], RemoteBranches(repo, race_logger), race_logger)
        finally:
            globals()["uncommitted"] = recheck
        if not refused or not (agents / "race-hidden" / "late.txt").exists():
            failures.append("git worktree remove deleted an untracked file that status.showUntrackedFiles=no hid")
        sh(repo, "worktree", "lock", str(agents / "race-locked"))
        if remove(repo, chosen["race-locked"], RemoteBranches(repo, race_logger), race_logger) \
                or not (agents / "race-locked").exists() or " worktree-remove-refused " not in race_log.read_text():
            failures.append("a worktree git refused to remove was deleted anyway, or not counted as a failure")
        sh(agents / "race-unlanded", "commit", "-q", "--allow-empty", "-m", "committed after the worktree was chosen")
        remove(repo, chosen["race-unlanded"], RemoteBranches(repo, race_logger), race_logger)
        if not (agents / "race-unlanded").exists():
            failures.append("a worktree whose commit stopped being landed was removed")

        class Moved(RemoteBranches):
            def landing(self, tree: Path) -> tuple[str, str, str]:
                state, why, _ = super().landing(tree)
                return state, why, "1" * 40

        remove(repo, chosen["race-branch"], Moved(repo, race_logger), race_logger)
        if not git(repo, "branch", "--list", "worktree-race").strip():
            failures.append("a branch that no longer pointed at the removed commit was deleted")

        late_logger, late_log = open_log(logs)
        late = RemoteBranches(repo, late_logger, deadline=time.monotonic() - 1)
        if late.default("gone") is not None or late.default("origin") is not None or " remote-list-failed " in late_log.read_text():
            failures.append("a remote was listed after the time budget was spent")

        status, deferred = run(repo, True, 24, 7, logs, busy=busy, budget=0)
        spent = deferred.read_text()
        if status != 0 or " worktree-deferred " not in spent or not (agents / "landed").exists() \
                or " worktree-abandoned " in spent or " remote-list-failed " in spent:
            failures.append("a spent time budget still examined, listed remotes for or removed a worktree")

        sealed = [agents / "broken" / "build" / "sealed", agents / "sealed-remnant" / "sealed"]
        for folder in sealed:
            folder.chmod(0o500)
        status, log_path = run(repo, True, 24, 7, logs, busy=busy)
        for folder in sealed:
            folder.chmod(0o700)
        log = log_path.read_text()
        left = sorted(p.name for p in agents.iterdir())
        if left != ["assumed", "behind", "broken", "busy", "busy-remnant", "dirty", "edit-remnant", "fresh", "holder", "link",
                    "linked", "locked", "moved", "new-remnant",
                    "offline", "outer", "pushed", "race-dirty", "race-hidden", "race-locked", "race-unlanded", "sealed-remnant", "skipped", "stale", "stash-remnant",
                    "tagged", "unlanded"]:
            failures.append(f"after pruning, left {left}")
        if sorted(p.name for p in shared.iterdir()) != ["batch", "foreign"]:
            failures.append(f"in the symlinked tmp/worktrees, left {sorted(p.name for p in shared.iterdir())}")
        if not (shared / "batch" / "nested" / "work.txt").exists():
            failures.append("another repository's work nested in a leftover folder was lost")
        if not (agents / "outer" / "build" / "inner" / "work.txt").exists():
            failures.append("work in a nested worktree was lost")
        if not (base / "outside").exists():
            failures.append("a worktree outside the checkout was removed")
        if not (base / "elsewhere" / "kept.txt").exists():
            failures.append("a folder reached through a symlink was deleted")
        if not (agents / "moved" / "notes.txt").exists():
            failures.append("work in a moved worktree was lost")
        if git(repo, "branch", "--list", "worktree-branched").strip():
            failures.append("the removed worktree's branch was kept")
        if '"ignored": ["build/"]' not in log:
            failures.append("the ignored files a removal deleted were not logged")
        if " remote-list-failed " not in log or "missing.git" not in log:
            failures.append("an unreachable remote was not logged with git's error")
        if log.count(" worktree-abandoned ") != 14:
            failures.append(f"{log.count(' worktree-abandoned ')} abandoned worktrees logged, expected 14")
        if not git(repo, "branch", "--list", "worktree-pushed").strip():
            failures.append("a pushed but unmerged worktree's branch was deleted")
        if status != 1 or log.count(" worktree-remove-failed ") != 2 or "PermissionError" not in log or "Traceback" not in log:
            failures.append(f"two failed removals exited {status} without both errors and tracebacks in the log")

        with held(logs / "prune-worktrees.lock"):
            status, skipped = run(repo, True, 24, 7, logs, busy=set)
        if status != 0 or " prune-skipped " not in skipped.read_text() or log_path.read_text() != log:
            failures.append("a prune ran, or overwrote another's log, while the lock was held")

        backlog_repo = base / "backlog"
        sh(base, "init", "-q", "--bare", "-b", "main", str(base / "backlog.git"))
        sh(base, "clone", "-q", str(base / "backlog.git"), str(backlog_repo))
        (backlog_repo / ".gitignore").write_text("tmp/\n")
        sh(backlog_repo, "add", ".")
        sh(backlog_repo, "commit", "-q", "-m", "a")
        sh(backlog_repo, "push", "-q", "origin", "HEAD:main")
        backlog = backlog_repo / ".claude" / "worktrees"
        for number in range(3):
            sh(backlog_repo, "worktree", "add", "-q", "--detach", str(backlog / f"w{number}"), "main")
        for root, dirs, files in os.walk(backlog_repo):
            for name in [*dirs, *files]:
                os.utime(Path(root) / name, (long_ago, long_ago), follow_symlinks=False)

        def stepping() -> Callable[[], float]:
            ticks = iter(range(1, 1000))
            return lambda: next(ticks) * 0.25

        progress = []
        for _ in range(4):
            before = len(list(backlog.iterdir()))
            if not before:
                break
            run(backlog_repo, True, 24, 7, logs, busy=set, budget=1.0, clock=stepping())
            progress.append(before - len(list(backlog.iterdir())))
        if any(backlog.iterdir()) or 0 in progress:
            failures.append(f"runs that outlast their budget made no progress: removed {progress} per run")

        (base / "not-a-repo").mkdir()
        status, crashed = run(base / "not-a-repo", True, 24, 7, logs, busy=set)
        if status != 1 or " prune-failed " not in crashed.read_text() or "not a git repository" not in crashed.read_text():
            failures.append(f"a failed run exited {status} without git's error in the log")
    for failure in failures:
        print(f"FAIL {failure}", file=sys.stderr)
    print(f"prune_worktrees selftest: {len(failures)} failure(s)", file=sys.stderr)
    return 1 if failures else 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="log what would be removed, removing nothing")
    mode.add_argument("--yes", action="store_true", help="remove finished worktrees and remnants")
    mode.add_argument("--selftest", action="store_true", help="exercise the rules on a scratch repository")
    parser.add_argument("--repo", type=Path, help="any folder of the repository (required unless --selftest)")
    parser.add_argument("--idle-hours", type=float, default=24, help="hours untouched before removal (default 24)")
    parser.add_argument("--stale-days", type=float, default=7, help="days untouched before work is reported abandoned (default 7)")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.repo is None:
        parser.error("--repo is required")
    try:
        common = git(args.repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    except (GitError, OSError) as error:
        parser.error(f"--repo is not a git checkout: {error}")
    repo = Path(common).resolve().parent
    status, log_path = run(repo, args.yes, args.idle_hours, args.stale_days, repo / "tmp" / "logs")
    print(log_path)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
