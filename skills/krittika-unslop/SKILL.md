---
name: krittika-unslop
description: >-
  Deterministic AST and regex anti-slop gate for diffs and PRs. Eliminates sleep
  hacks, dead stubs, conversational comments, and bloated diffs via krittika-gate.
---

# `/krittika-unslop` — Zero-Slop Diff Enforcement

1. **Audit Every Diff Deterministically:**
   ```bash
   git diff origin/main...HEAD > /tmp/pr.diff
   krittika-gate check-diff --diff-file /tmp/pr.diff --repo-dir .
   ```
2. **Enforce Before Push:** Run `krittika install-hooks --repo-dir .` so `.git/hooks/pre-push` blocks any unverified push automatically.
3. **Zero-Tolerance Rules:** No `time.sleep`/`setTimeout` race masks, no `TODO`/`pass` stubs, no speculative fallback branches without a failing test, and no unrelated edits.
