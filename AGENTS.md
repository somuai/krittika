# Krittika Agent Instructions

Follow these deterministic gates for every open-source issue, bugfix, or PR update:

1. **Pre-Flight Issue Screening (`check-repo`)**
   Run before cloning or editing:
   ```bash
   krittika-gate check-repo --repo <owner/name> --issue <N>
   ```
   Abort immediately if exit code is non-zero.

2. **Negative Proof (`krittika prove`)**
   Enforce `Red-on-Base -> Green-on-Patch` in an isolated worktree:
   ```bash
   krittika prove --base-ref origin/main --test-cmd "<regression test command>"
   ```
   Logs are captured to `.krittika/red.log` and `.krittika/green.log`.

3. **Deterministic Diff & Proof Audit (`krittika-gate audit-bundle`)**
   Before committing, pushing, or reporting completion:
   ```bash
   git diff origin/main...HEAD > /tmp/pr.diff
   krittika-gate audit-bundle \
     --diff-file /tmp/pr.diff \
     --repo-dir . \
     --red-log .krittika/red.log \
     --green-log .krittika/green.log
   ```
   Or run `krittika verify --diff-file /tmp/pr.diff --base-log .krittika/red.log --patch-log .krittika/green.log --repo-dir .` to emit `.krittika/proof_receipt.json`.

4. **Parallel Delegation (`/swarm`)**
   - Assign one worker per independent repository or PR with isolated workspaces.
   - Require every worker to pass `krittika-gate audit-bundle` (or `krittika verify`) before posting `[done]`.
   - Gate every merge/PR on an independent `verifier` worker confirming `pytest`, `ruff`, and `krittika verify` exit `0`.

5. **Zero-Slop Constraints**
   No `time.sleep` / `setTimeout` race masks, no conversational comments, no unimplemented stubs or placeholder blocks, and no emojis in code or commit messages.
