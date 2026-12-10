---
name: krittika-arena
description: >-
  Proof-backed multi-candidate /swarm arena. Spawns parallel candidate patches in
  isolated branches and picks the winner using krittika-gate audit-bundle and minimal blast radius.
---

# `/krittika-arena` — Proof-Backed Multi-Candidate Arena

For high-risk fixes or refactors, compete 2–3 candidate implementations instead of trusting a single first-try patch:

1. **Spawn Candidates:** Run 2–3 `/swarm` workers in isolated `branch` workspaces with the same Red-on-Base reproduction test.
2. **Objective Scoring (No Vibes):** Run `krittika arena --base-ref <ref> --test-cmd <cmd> --branches <b1> <b2> ...` to score every candidate deterministically using `krittika prove` + `krittika-gate audit-bundle`:
   - Must pass `audit-bundle` (`exit 0`, `findings: []`, valid `proof_sha256` & `bundle_sha256`).
   - Prefer lowest `files_changed + added_lines`, cleanest types/lint, and strongest edge-case coverage.
3. **Graft & Verify:** Merge the winning candidate (grafting any extra edge-case test from runner-up) and re-run `krittika verify`.
