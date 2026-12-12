---
name: krittika-statechart
description: >-
  Explicit state-machine modeling for concurrent, async, retry, and lifecycle code.
  Eliminates implicit boolean flags and verifies every transition via krittika verify.
---

# `/krittika-statechart` — Explicit State-Machine Discipline

1. **Enumerate States & Events:** Replace ad-hoc boolean combinations (`is_closing`, `has_retried`, `pending`) with explicit states and allowed `(state, event) -> next_state` transitions.
2. **Single State Owner:** Assign exactly one owner responsible for state transitions and rollback/cleanup on cancellation or `GeneratorExit`.
3. **Verify Invariants:** Write transition tests covering illegal transitions, duplicate events (idempotency), and teardown unwind, then receipt them via `krittika verify`.
