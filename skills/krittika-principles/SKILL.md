---
name: krittika-principles
description: >-
  L5 engineering axioms for high-signal OSS contributions: root-cause fixes,
  performance/latency budgets, boundary discipline, idempotent operations, behavior
  tests, and scale telemetry.
---

# `/krittika-principles` — L5 Performance & Engineering Axioms

1. **Fix Root Causes, Not Symptoms:** Trace exact callers and invariants with `krittika trace` and `krittika history` before patching.
2. **Performance & Resource Discipline:**
   - **Time Complexity:** Avoid accidental `O(n^2)` loops over collections, repeated regex compilation inside hot loops, or full-file re-reads per item.
   - **Memory & I/O:** Stream large payloads (`iter_content` / generators) instead of buffering unbounded blobs; never call blocking I/O inside `async def` event loops.
   - **Zero Lock/Pool Contention:** Keep SQLite/DB transactions short (`BEGIN IMMEDIATE`), use `WAL` mode, and bound connection/retry pools.
3. **Make Operations Idempotent & Fail-Closed:** Atomic file writes (`NamedTemporaryFile` in target dir + `os.replace`), SQLite WAL claim locks (`KrittikaLedger`), and rate-limit/quota guards (`krittika metrics`).
4. **Test Behavior, Not Implementation:** Assert observable outputs, state transitions, error propagation, and resource cleanup — never assert mock call counts alone.
5. **Enforce at the Boundary:** Run `krittika install-hooks` so `krittika-gate check-diff` blocks slop before `git push`.
6. **Close the Feedback Loop:** Record every review outcome and lesson via `krittika feedback` and review `krittika setup --show` before the next task.
