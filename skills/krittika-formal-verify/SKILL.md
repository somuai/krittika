---
name: krittika-formal-verify
description: >-
  Property-based, contract, and invariant verification workflow backed by
  krittika verify and deterministic proof receipts.
---

# `/krittika-formal-verify` — Contract & Invariant Verification

1. **State Formal Invariants:** Write down preconditions, postconditions, and conservation laws (e.g., atomicity, no leaked handles, monotonic state transitions, bounded retries).
2. **Adversarial & Property Tests:** Test boundary inputs, fault injection (`OSError`, `TimeoutError`, `GeneratorExit`), and concurrent contention rather than happy-path mocks.
3. **Seal the Proof:** Run `krittika verify --diff-file /tmp/pr.diff --base-log /tmp/red.log --patch-log /tmp/green.log --repo-dir .` and attach the `proof_sha256` via `krittika pr-body`.
