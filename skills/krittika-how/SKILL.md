---
name: krittika-how
description: >-
  AST-grounded runtime behavior explorer. Traces exact call paths, state mutations,
  and entrypoints using verified file:line citations before editing code.
---

# `/krittika-how` — Grounded Behavior Explorer

Trace how a system or function executes **without guessing**:

1. **Locate Entrypoints & AST Trace:** Run `krittika trace <file> <symbol> --repo-dir .` to extract exact `definition`, `calls`, and repository `references` with verified `file:line` locations.
2. **Trace Call Chain:** Inspect each callee in the execution path and map `caller (file:line) -> callee (file:line) -> state mutation / I/O`.
3. **Verify Assumptions:** Check test fixtures and edge-case branches (timeouts, cancellations, retries, `None`/empty inputs).
4. **Report:** Return a concise step-by-step trace where every symbol, file path, and line number was directly observed.
