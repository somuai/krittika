---
name: krittika
description: >-
  Project Krittika: Proof-Driven Anti-Slop Multi-Agent System for Open-Source PRs.
  Enforces krittika-gate pre-flight repo screening, Red-on-Base -> Green-on-Patch
  negative proof, AST anti-slop checks, and /swarm parallel delegation.
---

# Krittika Workflow

Follow these mandatory gates for every open-source issue, bugfix, or PR review update:

## 0. First-Run System Check (`krittika doctor`)
Ensure both `krittika` and `krittika-gate` are installed and healthy:
```bash
krittika doctor || uv tool install --force git+https://github.com/somuai/krittika.git
```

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

## 3. Deterministic Gates (`audit-bundle` / `krittika verify`)
Before committing, pushing, or posting `[done]`:
```bash
git diff origin/main...HEAD > /tmp/pr.diff
krittika-gate audit-bundle --diff-file /tmp/pr.diff --repo-dir . --red-log /tmp/red.log --green-log /tmp/green.log
# Or via the harness (writes deterministic .krittika/proof_receipt.json):
krittika verify --diff-file /tmp/pr.diff --repo-dir . --base-log /tmp/red.log --patch-log /tmp/green.log
```
Zero AI slop: no `time.sleep` / `setTimeout` race masks, no conversational comments, no `TODO`/`pass` stubs, no emojis in code or commits.

## 4. `/swarm` Delegation Pattern
When fixing multiple PRs or scouting across repositories:
- Assign one worker per independent repository/PR so workspaces never collide.
- Every `/swarm` worker MUST run `krittika-gate audit-bundle` (or `krittika verify`) and confirm exit code `0` before posting `[done]`.
- Include a dedicated `verifier` worker that audits every `git diff`, test run, `proof_receipt.json`, and `krittika-gate` output before pushing.
- Include a `monitor` worker (`swarm_monitor`) on long-running swarms.
