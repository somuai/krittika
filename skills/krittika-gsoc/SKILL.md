---
name: krittika-gsoc
description: >-
  L6 GSoC contributor playbook for Krittika. Enforces org AI-policy verification,
  2-proposal focus cap, pre-GSoC merged-PR milestone tracking (3-5 merged PRs before March),
  human-comprehension walkthroughs, and proposal evidence receipts.
---

# `/krittika-gsoc` — L6 GSoC Contributor Playbook

GSoC selection rewards sustained, high-signal engineering in **1-2 target organizations** — never shotgunning AI-generated drive-by PRs across dozens of repos. Use `krittika gsoc` to enforce discipline before writing code or submitting a proposal.

## 1. Org AI-Policy Verification (Fail-Closed Gate)

Before touching any GSoC organization's repository:
1. Inspect `CONTRIBUTING.md`, `AGENTS.md`, `GSOC.md`, and `README.md` for AI contribution policies:
   - `allowed`: AI assistance permitted under normal review standards.
   - `disclosure_required`: AI assistance must be explicitly disclosed in PR descriptions and proposals.
   - `banned`: Zero-tolerance orgs (e.g. "no AI-generated PRs", "AI slop not allowed"). **Abort immediately** — `krittika gsoc check-readiness` and `krittika-gate gsoc-check` fail closed on `banned`.
   - `unknown`: Policy not yet verified; verify with maintainers or org docs before submitting.
2. Run deterministic checks:
   ```bash
   krittika guidelines --repo-dir . --include-snippets
   krittika-gate gsoc-check --repo-dir . --active-orgs 1
   ```

## 2. The 2-Proposal Focus Cap (`N/2` Slots)

Never dilute effort across 3+ organizations. Krittika enforces a hard cap of **2 active GSoC proposal targets** (`N/2`):
```bash
# Register a target org/repo (fails closed if 2 active targets already exist without --override)
krittika gsoc target --org <org> --repo <owner/repo> --ai-policy <allowed|disclosure_required|banned|unknown> [--gsoc-url <url>]

# Retire an old target to free a slot
krittika gsoc target --org <org> --repo <owner/repo> --ai-policy unknown --retire
```

## 3. Pre-GSoC Merged-PR Milestone (3-5 Merged PRs Before March)

- **Target:** **3 to 5 substantive merged PRs** in each chosen org before the March application window.
- **No drive-by slop:** Typo fixes, whitespace tweaks, and unrequested doc rewrites hurt credibility. Every PR must fix a real bug, add a requested feature/test, or improve a verified hot path, backed by `Red-on-Base -> Green-on-Patch` proof.
- Log every PR and mentor interaction:
  ```bash
  krittika gsoc log-pr --repo <owner/repo> --pr <num> --status <open|merged|closed> \
    --mentor "@maintainer" --notes "Fixed race condition in worker pool" --walkthrough-verified
  ```
- Inspect progress toward the 3-PR baseline and `N/2` slot usage:
  ```bash
  krittika gsoc status
  ```

## 4. Human-Comprehension Walkthrough Requirement

**Never submit AI-generated code you cannot explain line-by-line.** Before opening a PR or marking it ready:
1. Trace the exact call path (`krittika trace` / `krittika-how`) and blast radius (`krittika blast-radius`).
2. Write or verify a human-comprehension walkthrough covering:
   - Root cause in the unpatched base
   - Why this minimal patch fixes it without breaking invariants
   - Edge cases, concurrency/performance impact, and test coverage
3. Pass `--walkthrough-verified` when logging the PR, or pass `--walkthrough-file <path>` to `check-readiness`.

## 5. Proposal Evidence Receipts & Readiness Gate

Before drafting or submitting a GSoC proposal, run:
```bash
krittika gsoc check-readiness --repo <owner/repo>
```
`check-readiness` fails closed (exit `2`) if:
- The repo is not an active target
- AI policy is `banned`
- Merged PR count is `< 1`
- No human-comprehension walkthrough is verified

Attach concrete receipts to your GSoC proposal:
- Links to your **3-5 merged PRs** and issue discussions
- Summary of **mentor interactions** and review feedback incorporated
- `Red-on-Base -> Green-on-Patch` proof receipts (`.krittika/proof_receipt.json`)
- Explicit AI-policy compliance statement (and disclosure if `disclosure_required`)
