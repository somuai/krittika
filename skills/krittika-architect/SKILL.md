---
name: krittika-architect
description: >-
  Upfront system designer with deterministic blast-radius budgets. Compares two
  structural designs, assigns single state ownership, and defines the Red-on-Base test first.
---

# `/krittika-architect` — Upfront System Designer

Design the cleanest minimal change **before** writing production code:

1. **Two Structural Shapes:** Sketch two concrete designs (interfaces, types, module seams, state owner).
2. **Pick Single-Owner Cleanest Option:** Choose the option with shallow nesting, zero duplicated logic, and minimal caller complexity.
3. **Set Blast-Radius Budget & PR Body:** Define `--max-files` and `--max-added-lines` (enforced later by `krittika-gate check-diff`), and generate the compliant PR body with `krittika pr-body --diff-file <path> [--receipt <path>] --repo-dir .`.
4. **Specify the Negative Proof:** Define the exact deterministic test that will fail on base (`RED`) and pass on patch (`GREEN`) before editing.
