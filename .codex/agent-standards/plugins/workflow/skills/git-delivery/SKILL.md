---
name: git-delivery
description: Update Git or land work. Use for pulls, rebases, conflicts, branches, worktrees, stashes, commits, merges, pushes or finishing a task, including protecting other changes. Not for reading history or explaining Git.
---

# Git delivery

Before pushing, check the project instructions and `docs/deployment.md` where present for automatic delivery and release restrictions. Use `deployment` before triggering a release, including by push.

Before committing significant work, use `review-changes` and confirm an independent reviewer returned a verdict.

Protect other agents' changes, including staged, untracked and stashed work. Keep the shared checkout on its actual default branch. Only that remote branch receives pushes and CI checks.

- GitHub repositories must be private unless the user explicitly instructs otherwise.
- Write an appropriate commit message identifying the change and purpose. Record substantial work and verification in the task file.
- Commit, land and push scoped, verified work after independent review without asking, unless instructed otherwise.
- Force-pushing is permitted. Prefer `git push --force-with-lease` and check for others' commits before replacing history.

### Updating a checkout

- Inspect status and identify the remote and default branch. Preserve obstructing untracked files separately.
- For user-requested updates run `git pull --rebase --autostash <remote> <default>`.
- Reconcile both sides against the common base, commit by commit, then resolve any restored-work conflicts. Check local work and rerun affected checks.
- Keep recovery stashes until restoration is verified. Leave unrelated stashes alone. Preserve work and report specific conflicts when intent remains unclear.

### Worktrees

- Use a worktree for multiple commits or when others have changes. Otherwise stage only your files directly on the default branch.
- Use `git worktree add --detach tmp/worktrees/<name> <default>` or a local branch in a worktree. Build, test and commit there. Subagents return commit IDs to the parent for landing.

### Temporary files

Keep scratch files, logs and worktrees under the checkout's root `tmp/`, ignored by the root `.gitignore`.

### Landing

Agents are responsible for landing their own work.

1. Confirm the shared checkout is on the default branch and update it as above. If someone switched it, leave it alone and rebase on the fetched remote default in isolation.
2. Rebase the worktree onto the updated branch. Land the new commit ID with `git merge --ff-only <commit-id>` from the shared checkout. If isolated by a branch switch, push `HEAD:refs/heads/<default>` directly.
3. Push the default branch. Rebase and retry if it moved. Confirm the remote contains the landed commits before reporting completion. Report blockers explicitly.
4. After delivery or deliberate abandonment, inventory task worktrees and local branches. Check for needed work, exit and remove only your own, then verify cleanup. Preserve other agents' work and report uncertain ownership.
5. Session startup prunes clean, remotely landed worktrees idle for a day, including ignored build output. Raise warnings about retained worktrees with the user.

*Generated from `npomfret/agent-standards`. Edit the standard there, not this copy.*
