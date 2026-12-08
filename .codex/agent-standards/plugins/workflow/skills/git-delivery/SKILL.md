---
name: git-delivery
description: Updating repositories and delivering work through Git. Use when asked to pull the latest changes, update Git, commit, ship, land, push, merge, finish up or wrap up, including as the last step of a larger request ("...then commit it"), when work is done and must reach the default branch, or for worktrees, stashing, rebasing, conflicts, commit messages, branch questions, stale worktrees or other agents' changes in the checkout. Not for reading history or explaining Git.
---

# Git delivery

Applies to every owned project. Before committing significant work, confirm a spawned reviewer has reviewed it (see review-changes); if not, spawn `change-reviewer` first (Codex: `spawn_agent`; Claude Code: the Agent tool). Reviewing your own diff does not count. The operating contract already states the rules that matter before any commit; this skill carries the full worktree, temporary-file and landing procedure.

This workflow applies to every owned project. It supersedes older instructions requiring feature branches or reserving
ordinary fast-forward landing and pushing for a human. Here `main` means the
repository's actual default branch when it has a legacy name such as `master`;
never create a branch merely to satisfy the name.

Work on `main` or use local branches and worktrees as needed. Push work only to the remote default branch, never to a remote feature or work branch. Work is complete only when its verified, reviewed commits have landed on `main` and been pushed to GitHub. CI checks only the remote default branch. A local commit, local branch, worktree result or open PR is not completion. Report any landing or push blocker explicitly.

Protect other agents' work. The shared checkout stays on its default branch; isolated work may use detached worktrees or local branches in worktrees.

- GitHub repositories must be private unless the user explicitly instructs otherwise.
- Write an appropriate commit message that identifies the change and its purpose. Substantial work must have an accompanying, updated task file following the task-file workflow. That task file can carry detailed rationale, decisions and verification in place of a lengthy commit message.

- When the user asks to update Git or pull the latest changes, inspect the checkout's status and identify its remote and actual default branch, then run `git pull --rebase --autostash <remote> <default-branch>`. Use rebase rather than a merge when pulling.
- Land rebased worktrees with `git merge --ff-only`. Agents are responsible for landing their own work.
- Preserve other agents' changes when stashing and restoring work. Do not discard or commit someone else's changes.
- Commit, land and push scoped, verified work after required review without asking again, unless the user requests otherwise for the task.
- Force-pushing is permitted. Prefer `git push --force-with-lease`, and check that you are not discarding commits other agents have pushed.

### Updating a checkout

Resolve conflicts rather than stopping at the first conflict. Inspect the common base, incoming commits and local commits or uncommitted changes to understand the intent on both sides. Reconcile that intent instead of blindly choosing ours or theirs. Resolve rebase conflicts commit by commit and continue the rebase, then resolve any conflicts when Git restores the autostash.

Verify that the update finished, the intended local work is restored, and no conflicts remain. Run checks appropriate to the resolved changes. An update can succeed while leaving restored local work uncommitted; do not commit someone else's work merely to finish a pull. Keep any recovery stash until its contents are accounted for in the restored checkout; never drop unrelated stash entries. Autostash does not include untracked files, so preserve any that obstruct the update before retrying. If intent cannot be established, preserve the work and report the specific unresolved conflict.

### Worktrees

Use a worktree when the checkout contains others' changes or the work needs more than one commit. Otherwise work directly on the default branch and stage only your files.

Create detached worktrees with `git worktree add --detach tmp/worktrees/<name> <default-branch>`, where `<default-branch>` is the repository's actual default (`main`, or a legacy name such as `master`). Local branches in worktrees are also allowed; keep them local. Use the shared checkout's root `tmp/` directory for worktree isolation, and keep the shared checkout on its default branch.

Build, test and commit inside the worktree. A subagent commits there and returns the commit ID; its parent remains responsible for landing and pushing it.

### Temporary files

Every project must have a `tmp/` directory at its root, excluded from Git by its root `.gitignore`. Put task-generated files that are not intended for version control there, including scratch files, temporary scripts, logs, captures, reports and detached worktrees. Keep committed source, documentation and task files in their maintained project locations.

### Landing

1. Commit the worktree's changes.
2. Confirm the shared checkout is on the default branch; otherwise leave it alone and land from the worktree with `git push <remote> HEAD:<default>`. Update the default branch with `git pull --rebase --autostash <remote> <default>` and resolve rebase or autostash conflicts as above.
3. Rebase the worktree onto the updated default branch. Get its new commit ID with `git rev-parse HEAD`, then land that ID from the shared checkout with `git merge --ff-only <commit-id>`. Rebase again if the default branch moved.
4. Push the default branch and confirm the remote contains the landed commits. If the push is rejected, reconcile with the remote using rebase and retry; do not report completion while delivery is blocked.
5. Clean up the task's local work branches and worktrees once its commits have landed and been pushed, or the work has been deliberately dropped. Inventory those branches and worktrees before cleanup, confirm no needed commits or uncommitted work would be lost, leave any worktree being removed, then remove the task's worktrees and local work branches. Verify none of the task's temporary branches or worktrees remain before reporting completion. Keep the default branch and other agents' active branches and worktrees; report other apparently stale artifacts whose ownership is unclear. At every session start the workflow plugin removes worktrees inside the checkout that are clean, landed on the remote's default branch and idle for a day, deleting their ignored files (build output, `tmp/`) with them. It keeps any worktree with uncommitted, untracked or unlanded work, including work in a git checkout nested in its ignored files (a clean package-manager clone does not count), and reports one with such work once it has been idle for a week. Raise a reported worktree with the user.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
