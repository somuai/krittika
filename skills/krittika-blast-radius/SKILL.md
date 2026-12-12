---
name: krittika-blast-radius
description: >-
  Quantitative AST caller-fanout, performance-hotpath, and diff blast-radius budget
  gate. Measures exact repository impact before and after editing and fails closed
  on budget breach.
---

# `/krittika-blast-radius` — Deterministic Impact & Hot-Path Budget

Unlike prompt-only impact checklists, `krittika-blast-radius` enforces hard numerical limits:

1. **Pre-Edit Fanout & Hot-Path Check:**
   ```bash
   krittika blast-radius --repo-dir . --symbol <target> --max-callers 20
   ```
   Inspect high-fanout callers (`caller_files`) to check whether `<target>` sits on a hot path, loop, or `async` entrypoint where extra allocations or I/O would multiply latency.
2. **Post-Edit Diff Budget:** Generate `git diff origin/main...HEAD > /tmp/pr.diff` and run:
   ```bash
   krittika blast-radius --repo-dir . --symbol <target> --diff-file /tmp/pr.diff --max-files 4 --max-added-lines 150
   ```
3. **Fail Closed:** Exit code `2` blocks oversized or high-fanout patches until split, narrowed, or explicitly approved in `krittika setup`.
