---
name: krittika-onboard
description: >-
  Critical startup question-answering & continuous feedback loop. Asks 6 high-signal
  questions before starting work, persists budgets/constraints via `krittika setup`,
  and captures post-task lessons via `krittika feedback`.
---

# `/krittika-onboard` — Critical Startup Q&A & Feedback Loop

Never guess user intent, performance budgets, or repo policy. On first run — or at the start of a new task when `krittika setup --show` is unset or stale — ask these **6 critical questions** (using `ask_question` in interactive harnesses or `krittika setup` flags):

## The 6 Critical Startup Questions

1. **Identity & Repo Policy:** Which GitHub handle owns this PR (`--author`), and are there repo-specific rules (`AGENTS.md`, `CONTRIBUTING.md`, max open PRs per repo)?
2. **Blast-Radius Budget:** Which change ceiling applies (`--max-files`, `--max-added-lines`, `--max-callers`)?
   - *Surgical Bugfix (Recommended):* `<= 4 files`, `<= 150 added lines`, `<= 20 callers`
   - *Scoped Feature:* `<= 8 files`, `<= 400 added lines`, `<= 40 callers`
3. **Performance & Resource Budget (`--perf-budget`):** What is the non-negotiable runtime constraint?
   - No blocking I/O or extra network/DB round-trips in async/hot paths
   - Bounded memory / streaming (no unbounded in-memory buffers or `O(n^2)` scans)
   - Zero sleep-based retry/poll loops
4. **Proof & Verification Standard (`--test-cmd`):** What exact test command proves `Red-on-Base -> Green-on-Patch`, and should `--protect-workflows` / `--protect-lockfiles` be enforced?
5. **Environment & Network Constraints:** Are there local proxy overrides (`NO_PROXY=127.0.0.1,localhost`), Python/Node version pins, or mandatory `.git/hooks/pre-push` (`krittika install-hooks`)?
6. **Post-Task Feedback Loop (`krittika feedback`):** After delivering the PR/fix, ask the user for a `1-5` rating, outcome (`accepted` / `revised` / `rejected`), and one concrete lesson, then persist it:
   ```bash
   krittika feedback --rating 5 --outcome accepted --lesson "<lesson>" --repo owner/name --pr-number 123
   ```
   On every future run, `krittika setup --show` surfaces recent `feedback_events` so past mistakes are never repeated.
