---
name: krittika
description: >-
  Project Krittika: Proof-Driven Anti-Slop Multi-Agent System for Open-Source PRs.
  Enforces startup Q&A (`krittika-onboard`), `krittika-gate` pre-flight screening,
  Red-on-Base -> Green-on-Patch negative proof, AST blast-radius & anti-slop checks,
  and `/swarm` parallel delegation.
---

# Krittika Workflow

Follow these mandatory gates for every open-source issue, bugfix, or PR review update:

## 0. First-Run System Check & Critical Startup Q&A
1. Ensure both `krittika` and `krittika-gate` are installed and healthy:
   ```bash
   krittika doctor || uv tool install --force git+https://github.com/somuai/krittika.git
   ```
2. Load saved profile and past user feedback (`krittika setup --show`). If unset or starting a new repo/task, run **`/krittika-onboard`** to ask the 6 critical questions (identity/policy, blast-radius budget, performance/latency budget, verification command, environment constraints, feedback preference) and persist them via `krittika setup`.

## 1. Pre-Flight Screening (`check-repo`)
Before cloning or editing a repository, run:
```bash
krittika-gate check-repo --repo <owner/name> --issue <N>
```
If exit code != `0` (`BLOCK` or `ESCALATE_MANUAL_REVIEW`), abort that target immediately.

## 2. Blast-Radius & Performance Gate
Measure AST caller fanout before and after editing:
```bash
krittika blast-radius --repo-dir . --symbol <target> --max-callers 20
```
Verify zero `O(n^2)` regressions, zero blocking I/O in async/hot paths, and zero unnecessary copies/allocations.

## 3. The Krittika Law (`Red-on-Base -> Green-on-Patch`)
1. **Reproduce first:** Write or run a deterministic regression test on the unpatched base (`origin/main`) and capture the failing output (`RED`).
2. **Surgical patch:** Implement the minimal fix without touching unrelated files.
3. **Verify green:** Re-run the regression test + relevant unit suite and capture the passing output (`GREEN`).

## 4. Deterministic Gates & Continuous Feedback
Before committing, pushing, or posting `[done]`:
```bash
git diff origin/main...HEAD > /tmp/pr.diff
krittika blast-radius --repo-dir . --diff-file /tmp/pr.diff --max-files 4 --max-added-lines 150
krittika-gate audit-bundle --diff-file /tmp/pr.diff --repo-dir . --red-log /tmp/red.log --green-log /tmp/green.log
```
After task completion, capture user feedback via `krittika feedback` so future runs continuously improve.
