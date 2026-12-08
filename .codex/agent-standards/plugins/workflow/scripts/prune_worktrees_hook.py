#!/usr/bin/env python3
"""SessionStart hook: prune the project's finished git worktrees and tell the session about abandoned ones.

Does nothing, silently, outside a git checkout or in one whose root tmp/ is not
ignored: prune_worktrees.py writes its audit logs under tmp/logs, and a project
that does not ignore tmp/ is not one the standards manage. Otherwise it runs
prune_worktrees.py --yes and gives the session context only when work needs the
user (worktrees idle a week with uncommitted or unlanded work) or the prune
failed.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# prune_worktrees.py starts nothing after its 20 s budget, so it ends within one more 30 s removal; 80 s leaves margin under the 90 s hook timeout.
PRUNE_TIMEOUT = 80


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL
    )


def managed_checkout(project):
    """The main checkout of a repository whose root tmp/ is ignored, or None."""
    found = git(project, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if found.returncode != 0:
        return None
    root = Path(found.stdout.strip()).parent
    # `tmp/` cannot be asked about when tmp is a symlink; `tmp` misses a dir-only pattern when tmp is absent.
    if git(root, "check-ignore", "-q", "tmp").returncode == 0 or git(root, "check-ignore", "-q", "tmp/").returncode == 0:
        return root
    return None


def context():
    root = managed_checkout(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    if root is None:
        return None
    try:
        done = subprocess.run(
            [sys.executable, str(HERE / "prune_worktrees.py"), "--yes", "--repo", str(root)],
            capture_output=True, text=True, timeout=PRUNE_TIMEOUT, stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired as error:
        return f"prune_worktrees.py was stopped after {error.timeout:.0f} s at session start. Tell the user; its audit log is the newest prune-worktrees-*.log in {root / 'tmp' / 'logs'}."
    output = (done.stdout + done.stderr).strip()
    if done.returncode != 0:
        tail = "\n".join(output.splitlines()[-20:])
        return (f"prune_worktrees.py exited {done.returncode} at session start. Tell the user. Its output, "
                f"whose first line is its audit log when it got far enough to write one:\n{tail}")
    log = Path(done.stdout.strip())
    lines = log.read_text().splitlines()
    abandoned = sum(" worktree-abandoned " in line for line in lines)
    deferred = sum(" worktree-deferred " in line for line in lines)
    notes = []
    if abandoned:
        notes.append(f"{abandoned} git worktree(s) hold uncommitted or unlanded work and have been idle for a week; their "
                     f"paths are on the worktree-abandoned lines of {log}. Tell the user, and land or delete them only "
                     "with their agreement.")
    if deferred:
        notes.append(f"The worktree prune ran out of its time budget and left {deferred} worktree(s) for the next session "
                     f"(worktree-deferred lines of {log}). Tell the user, so a backlog that never clears is noticed.")
    return "\n\n".join(notes) or None


def main():
    message = context()
    if message:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": message}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
