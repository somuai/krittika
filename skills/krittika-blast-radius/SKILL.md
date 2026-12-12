---
name: krittika-blast-radius
description: >-
  Quantitative AST caller-fanout and diff blast-radius budget gate. Measures
  exact repository impact before and after editing and fails closed on budget breach.
---

# `/krittika-blast-radius` — Deterministic Impact Budget

Unlike prompt-only impact checklists, `krittika-blast-radius` enforces hard numerical limits:

1. **Pre-Edit Fanout Check:** Run `krittika blast-radius --repo-dir . --symbol <target> --max-callers 20` before touching a shared API.
2. **Post-Edit Diff Budget:** Generate `git diff origin/main...HEAD > /tmp/pr.diff` and run:
   ```bash
   krittika blast-radius --repo-dir . --symbol <target> --diff-file /tmp/pr.diff --max-files 4 --max-added-lines 150
   ```
3. **Fail Closed:** Exit code `2` blocks oversized or high-fanout patches until split or narrowed.
