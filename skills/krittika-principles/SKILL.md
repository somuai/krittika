---
name: krittika-principles
description: >-
  L5 engineering axioms for high-signal OSS contributions: root-cause fixes,
  boundary discipline, idempotent operations, behavior tests, and scale telemetry.
---

# `/krittika-principles` — L5 Engineering Axioms

1. **Fix Root Causes, Not Symptoms:** Trace with `krittika trace` and `krittika history` before patching.
2. **Test Behavior, Not Implementation:** Assert observable outputs, state transitions, and real error propagation instead of mock call counts alone.
3. **Make Operations Idempotent & Fail-Closed:** Atomic file writes (`NamedTemporaryFile` + `os.replace`), SQLite WAL locks (`KrittikaLedger`), and rate-limit/quota guards (`krittika metrics`).
4. **Enforce at the Boundary:** Install `krittika install-hooks` so `krittika-gate` runs automatically on every `git push`.
