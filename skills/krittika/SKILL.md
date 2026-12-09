---
name: krittika
description: >-
  Project Krittika: Proof-Driven Anti-Slop Multi-Agent System for Open-Source PRs.
  Enforces krittika-gate pre-flight repo screening, Red-on-Base -> Green-on-Patch
  negative proof, AST anti-slop checks, and /swarm parallel delegation.
---

# Krittika Workflow

Follow these mandatory gates for every open-source issue, bugfix, or PR review update:

## 1. Pre-Flight Screening (`check-repo`)
Before cloning or editing a repository, run:
```bash
krittika-gate check-repo --repo <owner/name> --issue <N>
```
If exit code != `0` (`BLOCK` or `ESCALATE_MANUAL_REVIEW` due to missing `ready` label, vouch-check bots, or competing PRs), abort that target immediately.

## 2. The Krittika Law (`Red-on-Base -> Green-on-Patch`)
1. **Reproduce first:** Write or run a deterministic regression test on the unpatched base (`origin/main`) and capture the failing output (`RED`).
2. **Surgical patch:** Implement the minimal fix without touching unrelated files.
3. **Verify green:** Re-run the regression test + relevant unit suite and capture the passing output (`GREEN`).

## 3. Deterministic Gates (`check-diff` + `check-proof`)
Before committing or pushing:
```bash
git diff origin/main...HEAD > /tmp/pr.diff
krittika-gate check-diff --diff-file /tmp/pr.diff --repo-dir .
krittika-gate check-proof --base-log /tmp/red.log --patch-log /tmp/green.log
```
Zero AI slop: no `time.sleep` / `setTimeout` race masks, no conversational comments, no `TODO`/`pass` stubs, no emojis in code or commits.

## 4. `/swarm` Delegation Pattern
When fixing multiple PRs or scouting across repositories:
- Assign one worker per independent repository/PR so workspaces never collide.
- Include a dedicated `verifier` worker that audits every `git diff`, test run, and `krittika-gate` output before pushing.
- Include a `monitor` worker (`swarm_monitor`) on long-running swarms.
