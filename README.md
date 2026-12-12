# Krittika (कृत्तिका)

**Proof-driven, anti-slop multi-agent harness for open-source PRs.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![Release v1.7.0](https://img.shields.io/badge/release-v1.7.0-emerald.svg)](https://github.com/somuai/krittika/releases/tag/v1.7.0)
[![GitHub Action](https://img.shields.io/badge/GitHub%20Marketplace-somuai%2Fkrittika%40v1-bf4520.svg)](https://github.com/marketplace/actions/krittika-gate-diff-audit)

Krittika replaces advisory markdown checklists with **fail-closed deterministic gates** across the entire PR lifecycle — from zero-competition issue scouting and AST call-graph / blast-radius budgeting to isolated `git worktree` negative proof (`Red-on-Base -> Green-on-Patch`), multi-branch `/swarm` scoring, SQLite WAL fleet coordination, and CI/pre-push enforcement.

---

## Why Krittika?

AI coding agents routinely skip steps in prose playbooks, fake test passes, introduce `time.sleep` / `setTimeout` race masks, or open PRs against issues that already have competing PRs. Krittika enforces every step in code:

- **Deterministic Pre-Flight Triage (`krittika scout` + `check-repo`)**: Filters out issues with competing PRs, open-PR author caps, or hardware/OS blockers before cloning.
- **Quantitative Blast-Radius Gate (`krittika blast-radius`)**: Measures exact AST caller fanout (`--max-callers`) and unified diff size (`--max-files`, `--max-added-lines`), failing closed with exit code `2` on budget breach.
- **Cryptographic Proof of Fix (`krittika prove`)**: Runs your regression test against an unpatched `git worktree` (`Red-on-Base`) and your patched checkout (`Green-on-Patch`), emitting a SHA-256-bound `.krittika/proof_receipt.json`.
- **Full-File AST & Security Gate (`krittika-gate`)**: Inspects full post-patch files on disk (Python AST + JS/TS/YAML/MCP manifest checks) instead of brittle regexes on diff hunks.
- **L5 Scale Ledger (`KrittikaLedger` + `krittika metrics`)**: SQLite WAL atomic issue claim locks, stale lease reaper, 2-strike / 7-day repo circuit breaker, per-repo (`2/day`) & global (`1,000/day`) caps, ETag/TTL cache, and 30-day merge-rate telemetry.
- **Pre-Push Boundary Enforcement (`krittika install-hooks`)**: Installs an idempotent `.git/hooks/pre-push` hook that runs `krittika-gate check-diff` before any commit leaves your machine.
- **Cross-Harness Native**: Ships **13 proof-backed `SKILL.md` playbooks** with Codex `agents/openai.yaml` metadata, `npx skills add somuai/krittika`, Claude Code, Cursor, Antigravity, and GitHub Actions.

---

## End-to-End Pipeline

![Krittika v1.7.0 Deterministic PR Pipeline](docs/assets/krittika-end-to-end-flow.png)

1. **`krittika scout`** — Discovers open issues, checks timelines, enforces per-repo open-PR caps and SQLite claim locks, and runs `krittika-gate check-repo`.
2. **`krittika trace` / `history`** — Maps Python AST call-graphs (`file:line`) and `git log` / `git blame` invariants before editing.
3. **`krittika blast-radius`** — Checks AST caller fanout and diff budgets (`--max-callers`, `--max-files`, `--max-added-lines`) before and after editing.
4. **`krittika prove`** — Executes the regression test in a detached `git worktree` at `base-ref` (must fail) and on `HEAD` (must pass), writing `.krittika/proof_receipt.json`.
5. **`krittika arena`** — Evaluates parallel `/swarm` candidate branches with `prove` + `audit-bundle` and selects the winner by smallest blast radius.
6. **`krittika-gate audit-bundle`** — Combines `check-diff`, `check-proof`, and optional `check-mcp-manifest` into one fail-closed JSON verdict.
7. **`krittika install-hooks` & `somuai/krittika@v1`** — Enforces `krittika-gate` both locally on `git push` and remotely on every pull request in GitHub Actions.

---

## 60-Second Quickstart

### 1. Cross-Harness Skills (`npx skills` / Antigravity)

```bash
# Install all 13 skills into Claude Code, Codex, Cursor, Antigravity, or OpenCode
npx skills add somuai/krittika

# Or install directly as an Antigravity plugin
agy plugin install https://github.com/somuai/krittika

# Install both krittika + krittika-gate CLIs in one command
uv tool install --force git+https://github.com/somuai/krittika.git
krittika doctor
```

### 2. Local CLI & Skills (`./install.sh`)

```bash
git clone https://github.com/somuai/krittika.git
cd krittika
./install.sh
```

`install.sh` installs:
- All **13 modular `SKILL.md` playbooks** + Codex `agents/openai.yaml` metadata into `~/.agents/skills/<name>/`
- Both `krittika` and `krittika-gate` CLIs via `uv tool install` (or `pip`)

Verify installation and install the local pre-push gate:

```bash
krittika doctor
krittika --help
krittika-gate --help
krittika install-hooks --repo-dir .
```

### 3. Editor & Agent Harness Integration

| Harness | Integration File | How It Works |
| :--- | :--- | :--- |
| **Claude Code** | [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json) | Native plugin manifest registering all 13 Krittika skills |
| **Cursor** | [`.cursor-plugin/plugin.json`](.cursor-plugin/plugin.json) | Native Cursor plugin manifest registering all 13 Krittika skills |
| **Codex** | `skills/*/agents/openai.yaml` | Explicit invocation policy & metadata (`$krittika-*`) |
| **Antigravity** | [`AGENTS.md`](AGENTS.md) + `~/.agents/skills/` | Standing instructions + portable `SKILL.md` constellation |

### 4. GitHub Marketplace Action (`somuai/krittika@v1`)

Add `.github/workflows/krittika-gate.yml` to audit every PR diff in CI:

```yaml
name: Krittika Anti-Slop Gate
on:
  pull_request:

jobs:
  krittika-gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: somuai/krittika@v1
        with:
          protect-workflows: "true"
          max-files: "15"
```

---

## L5 Scale & Reliability Architecture (`1,000 PRs/day`)

![Krittika L5 Scale Ledger](docs/assets/krittika-l5-scale-architecture.png)

When running parallel `/swarm` fleets at high daily volume, [`KrittikaLedger`](src/krittika/ledger.py) enforces consistency in SQLite WAL mode:

- **Atomic Issue Claim Locks (`claim_issue` / `release_issue`)**: Prevents two workers from colliding on the same issue.
- **Stale Lease Reaper (`reap_expired_claims`)**: Automatically reclaims expired locks from crashed workers so fleet throughput never stalls.
- **2-Strike / 7-Day Repo Circuit Breaker (`record_repo_outcome` / `is_repo_open`)**: Trips `OPEN` after 2 consecutive unmerged closures or policy blocks, cooling down for 7 days.
- **Per-Repo & Global Submission Caps (`can_submit_to_repo`)**: Enforces `max_per_day=2` per repo and `global_daily_cap=1000` so maintainers are never spammed.
- **ETag / TTL Cache & Fail-Closed Rate Limiter**: Avoids redundant GitHub API calls and halts cleanly when `X-RateLimit-Remaining` drops below threshold.
- **30-Day Quality Telemetry (`krittika metrics`)**: Reports `active_claims`, `open_circuits`, `submissions_24h`, `submissions_30d`, `merged_30d`, `closed_unmerged_30d`, and `merge_rate_30d`.

| Repo | Role |
| :--- | :--- |
| **`somuai/krittika`** (this repo) | `krittika` CLI (`scout`, `trace`, `history`, `blast-radius`, `prove`, `verify`, `arena`, `pr-body`, `metrics`, `install-hooks`), GitHub Action (`action.yml`), 13 skills, and SQLite WAL scale ledger |
| [`somuai/krittika-gate`](https://github.com/somuai/krittika-gate) | Fail-closed deterministic enforcement CLI (`check-repo`, `check-diff`, `check-proof`, `check-mcp-manifest`, `audit-bundle`) |
| [`somuai/jev-pr-sec-bench`](https://github.com/somuai/jev-pr-sec-bench) | 192-case adversarial prompt-injection, MCP poisoning, and calibration benchmark |

---

## Krittika vs. Prose Playbooks (`pstack`)

![Krittika vs. pstack](docs/assets/krittika-vs-pstack.png)

| Dimension | Prose Playbooks (`pstack`) | Krittika (`somuai/krittika` `v1.7.0`) |
| :--- | :--- | :--- |
| **Enforcement Model** | Advisory markdown instructions; agents can skip or rationalize steps | Fail-closed deterministic CLI (`krittika`, `krittika-gate`) + `.git/hooks/pre-push` |
| **Blast-Radius Control** | Prompt-only checklist | `krittika blast-radius` AST caller fanout + diff budget gate (exit `2` on breach) |
| **Proof of Fix** | Self-reported test output | `krittika prove` (`Red-on-Base -> Green-on-Patch` in isolated `git worktree` + `.krittika/proof_receipt.json`) |
| **AST & Slop Detection** | Naive regex or prompt reminders (`0.4615` FPR on `45`-case ablation) | Full-file AST + context-aware deterministic gate (`1.00 F1 / 0.00 FPR` on `45`-case ablation) |
| **Scale & Fleet Safety** | No claim locks, circuit breakers, or rate/quota guardrails | SQLite WAL `KrittikaLedger` (`1,000 PRs/day` cap, `2/day` per-repo cap, 7d circuit breaker, lease reaper) |
| **Adversarial Security** | No built-in prompt-injection or MCP-poisoning benchmark | `0.0000 FAR` / `0.0628 ECE` across `192`-case `jev-pr-sec-bench` |
| **CI Integration** | Manual / ad-hoc | `somuai/krittika@v1` GitHub Marketplace Action (`action.yml`) |
| **Skills & Harness Support** | 60 prompt-only `SKILL.md` files + `agents/openai.yaml` | 13 proof-backed `SKILL.md` playbooks + `agents/openai.yaml` + `npx skills add somuai/krittika` |

---

## Verified Benchmarks

| Benchmark | Scope | Result |
| :--- | :--- | :--- |
| **45-Case AST Anti-Slop Ablation** | Full-file AST + context-aware gate vs. naive diff-regex baseline | **`1.00 F1` / `0.00 FPR`** (vs. `0.4615` naive regex FPR) |
| **192-Case `jev-pr-sec-bench`** | Adversarial prompt-injection, MCP tool-poisoning (`check-mcp-manifest`), and confidence calibration | **`0.0000 FAR`** / **`0.0628 ECE`** |

---

## Full CLI Reference

### `krittika` (Harness CLI)

| Command | Purpose | Example |
| :--- | :--- | :--- |
| `krittika scout` | Discover, filter, and rank unassigned 0-competition OSS issues via `check-repo` & `KrittikaLedger` | `krittika scout --repos agno-agi/agno PrefectHQ/prefect --author somuai --limit 10` |
| `krittika trace` | Trace Python AST call-graph and repository references for a symbol | `krittika trace src/pkg/module.py TargetFunc --repo-dir .` |
| `krittika history` | Extract deterministic `git log` and PR history for a file or symbol | `krittika history src/pkg/module.py --symbol TargetFunc --limit 10` |
| `krittika blast-radius` | Compute AST caller fanout and diff size budget (exits `2` on breach) | `krittika blast-radius --repo-dir . --symbol TargetFunc --diff-file /tmp/pr.diff --max-callers 20 --max-files 4 --max-added-lines 150` |
| `krittika prove` | Capture `Red-on-Base` (worktree) and `Green-on-Patch` logs, audit via `krittika-gate`, and write receipt | `krittika prove --base-ref origin/main --test-cmd "pytest tests/test_regression.py"` |
| `krittika verify` | Run `krittika-gate audit-bundle` (or `check-diff` + `check-proof` fallback) and write receipt | `krittika verify --diff-file /tmp/pr.diff --base-log .krittika/red.log --patch-log .krittika/green.log --repo-dir . --protect-workflows` |
| `krittika arena` | Evaluate parallel `/swarm` candidate branches via `prove` + `audit-bundle` and select deterministic winner | `krittika arena --base-ref origin/main --test-cmd "pytest tests/test_fix.py" --branches cand-a cand-b` |
| `krittika pr-body` | Generate a compliant PR markdown body with `Red-on-Base -> Green-on-Patch` and `proof_sha256` | `krittika pr-body --diff-file /tmp/pr.diff --receipt .krittika/proof_receipt.json --repo-dir .` |
| `krittika metrics` | Print 24h/30d throughput, merge rate, active claims, and circuit-breaker health | `krittika metrics --reap-expired` |
| `krittika install-hooks` | Install deterministic `.git/hooks/pre-push` gate running `krittika-gate check-diff` | `krittika install-hooks --repo-dir .` |
| `krittika doctor` | Verify both `krittika` and `krittika-gate`, `git`, installed skills, and SQLite ledger health | `krittika doctor` |

### `krittika-gate` (Deterministic Gate CLI)

| Command | Purpose | Example |
| :--- | :--- | :--- |
| `krittika-gate check-repo` | Evaluate repo triage and issue eligibility before cloning | `krittika-gate check-repo --repo owner/name --issue 123` |
| `krittika-gate check-diff` | Run AST anti-slop, security, blast-radius, and template verification | `krittika-gate check-diff --diff-file /tmp/pr.diff --repo-dir . --protect-workflows` |
| `krittika-gate check-proof` | Verify `Red-on-Base -> Green-on-Patch` transcripts | `krittika-gate check-proof --red-log .krittika/red.log --green-log .krittika/green.log --diff-file /tmp/pr.diff` |
| `krittika-gate check-mcp-manifest` | Screen MCP `tools/list` metadata for poisoning and verify SHA-256 TOFU pins | `krittika-gate check-mcp-manifest --manifest-file tools.json --lockfile mcp.lock.json` |
| `krittika-gate audit-bundle` | Combine `check-diff`, `check-proof`, and optional `check-mcp-manifest` into one JSON verdict | `krittika-gate audit-bundle --diff-file /tmp/pr.diff --repo-dir . --red-log .krittika/red.log --green-log .krittika/green.log` |

---

## 13 Proof-Backed Skills & `/swarm` Playbook

Every skill in `skills/` pairs a structured workflow with deterministic `krittika` / `krittika-gate` enforcement and Codex `agents/openai.yaml` metadata:

| Skill | Focus | Backed By |
| :--- | :--- | :--- |
| `krittika` | Master Red-on-Base → Green-on-Patch & `/swarm` workflow | `krittika-gate check-repo` & `audit-bundle` |
| `krittika-scout` | 0-competition issue triage & author cap enforcement | `krittika scout` & `KrittikaLedger` |
| `krittika-how` | AST-grounded runtime call-path tracing (`file:line`) | `krittika trace` |
| `krittika-why` | Git archaeology & invariant extraction | `krittika history` |
| `krittika-architect` | Structural design comparison & single state ownership | `krittika blast-radius` |
| `krittika-blast-radius` | Quantitative caller-fanout & diff size budget | `krittika blast-radius` |
| `krittika-arena` | Multi-branch `/swarm` competition & winner selection | `krittika arena` |
| `krittika-tdd` | Receipted Red-on-Base → Green-on-Patch testing | `krittika prove` |
| `krittika-unslop` | AST & regex anti-slop diff enforcement | `krittika-gate check-diff` & `install-hooks` |
| `krittika-statechart` | Explicit state-machine modeling & unwind safety | `krittika verify` |
| `krittika-interrogate` | Pre-code edge-case, symmetry & boundary interrogation | `krittika trace` & `history` |
| `krittika-formal-verify` | Property/invariant & fault-injection verification | `krittika verify` & `pr-body` |
| `krittika-principles` | L5 engineering axioms & fleet telemetry | `krittika metrics` & `install-hooks` |

When scaling across multiple issues with `/swarm`:
1. **Pre-Flight First**: Screen every candidate issue with `krittika scout` / `krittika-gate check-repo` and `KrittikaLedger` before spawning workers.
2. **Isolated Workspaces**: Assign one worker per independent repository or PR (`workspace: "share"` or `"branch"`).
3. **Mandatory `Verifier` Gate**: Never merge or open a PR until an independent `verifier` worker confirms `pytest`, `ruff`, `krittika blast-radius`, and `krittika verify` all exit `0`.

---

## Development

```bash
pip install -e ".[dev]"
PYTHONPATH=src pytest -q
ruff check .
```

## License

MIT
