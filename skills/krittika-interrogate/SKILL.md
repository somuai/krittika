---
name: krittika-interrogate
description: >-
  Pre-implementation edge-case, failure-mode, and contract interrogation protocol
  before writing code or opening a PR.
---

# `/krittika-interrogate` — Pre-Code Edge-Case Interrogation

Before editing any code, answer these 5 questions with `krittika trace` / `krittika history` evidence:

1. **Invariant:** What exact postcondition is violated right now, and what test proves it fails on `origin/main`?
2. **Sync/Async Symmetry:** Does the codebase have both sync and async (or streaming/non-streaming) variants that must stay in parity?
3. **Boundary Inputs:** What happens on `None`, empty collections, `<= 0`, `NaN`/`inf`, cancellation, or I/O failure during cleanup?
4. **Concurrency & Idempotency:** Can two callers or retries race on shared state or clobber existing files?
5. **Minimal Blast Radius:** What is the smallest surgical diff that fixes the root cause without touching unrelated callers?
