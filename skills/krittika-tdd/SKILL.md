---
name: krittika-tdd
description: >-
  Cryptographically receipted Red-on-Base -> Green-on-Patch workflow using
  krittika prove and krittika-gate audit-bundle.
---

# `/krittika-tdd` — Proof-Receipted TDD

1. **Reproduce Red-on-Base First:** Write a deterministic failing test against `origin/main` and verify it fails for the exact reported bug.
2. **Prove & Receipt:** Run `krittika prove --base-ref origin/main --test-cmd "<test_cmd>" --repo-dir .` (or `--base-cmd` / `--patch-cmd`) to capture `/tmp/red.log`, `/tmp/green.log`, and `.krittika/proof_receipt.json`.
3. **Audit Bundle:** Confirm `krittika-gate audit-bundle` exits `0` with `has_red_proof: true`, `has_green_proof: true`, and `has_skipped_or_relaxed: false`.
