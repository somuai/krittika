---
name: krittika-intake
description: >-
  L6 Principal-Engineer yap-to-spec intake & prompt structurer for greenfield or
  brownfield apps and OSS PRs. Normalizes raw brain dumps into L6 engineering
  terms, detects repo stack/constitution, generates EARS acceptance criteria +
  traceable phased tasks.md, pins spec_sha256, and gates behind `krittika-gate check-spec`.
---

# `/krittika-intake` — L6 Yap-to-Spec, EARS & Hash-Pinned Prompt Compiler

Users ramble ("yap") when describing what they want to build. Never dump a raw
brain dump straight into a coding agent — agents silently guess auth, data
ownership, failure modes, and scope under context pressure.

Run the **Two-Pass Deterministic Intake Protocol** (`krittika intake` + `krittika-gate check-spec`):

## Pass 1 — Read Repo Context, Structure the Yap & Ask Only L6 Blockers

1. Run (passing `--repo-dir .` for brownfield repos so stack, test runner, and `AGENTS.md`/`CLAUDE.md`/`CONTRIBUTING.md` are discovered automatically):
   ```bash
   krittika intake --mode app --repo-dir . --text "<raw user brain dump>" --out-dir .krittika/spec --strict
   ```
   (Use `--mode oss` for upstream open-source PRs.)
2. Present back to the user:
   - **Brownfield Context** (`languages`, `test_runners`, `constitution_files`)
   - **Normalized Glossary** (e.g., `"don't lose data if it crashes"` → `durability / WAL / crash recovery`, `"stop people spamming"` → `rate limiting & backpressure`)
   - **Contradictions Detected** (e.g., `real-time vs. batch`, `offline-first vs. strong consistency`, `MVP vs. full enterprise`)
   - **Only the `BLOCKER` Questions** (problem/metric, explicit **Non-Goals**, data/state ownership, SLO/capacity envelope, failure modes/idempotency, AuthN/AuthZ/trust boundary, verification/rollback)

## Pass 2 — Lock Spec, Pin `spec_sha256`, Emit `tasks.md` & Gate

1. Save user answers to `.krittika/spec/answers.json` (or `Q1: ...` lines).
2. Re-compile `spec.json`, `spec.md` (with **EARS** `WHEN/IF/WHILE ... SHALL` acceptance criteria), `tasks.md` (phased `REQ -> AC -> T` traceability), and `agent_prompt.md` (with pinned `spec_sha256`):
   ```bash
   krittika intake --mode app --repo-dir . --input-file .krittika/spec/raw.txt \
     --answers-file .krittika/spec/answers.json --out-dir .krittika/spec
   ```
3. Enforce the fail-closed spec gate (including hash pin, EARS, traceability, and injection scan):
   ```bash
   krittika-gate check-spec --spec-file .krittika/spec/spec.json --require-ears --require-traceability
   ```
   - Exit `2` (`BLOCK`): fix missing sections, unresolved blockers, unquantified terms, prompt injections, EARS gaps, or traceability gaps before coding.
   - Exit `0` (`PASS`): execute tasks in `.krittika/spec/tasks.md` slice by slice using `agent_prompt.md`, verify `Red-on-Base -> Green-on-Patch`, and re-verify `--verify-hash <spec_sha256>` before merging.
