# Krittika (कृत्तिका)

**Proof-driven, anti-slop multi-agent harness for open-source PRs.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![GitHub Action](https://img.shields.io/badge/GitHub%20Marketplace-somuai%2Fkrittika%40v1-bf4520.svg)](action.yml)

Krittika replaces advisory markdown checklists with **fail-closed deterministic gates** across the entire PR lifecycle — from zero-competition issue scouting and AST call-graph tracing to isolated `git worktree` negative proof (`Red-on-Base -> Green-on-Patch`), multi-branch `/swarm` scoring, and CI diff auditing.

---

## Why Krittika?

AI coding agents routinely skip steps in prose playbooks, fake test passes, introduce `time.sleep` / `setTimeout` race masks, or open PRs against issues that already have competing PRs. Krittika enforces every step in code:

- **Deterministic Pre-Flight Triage (`krittika scout` + `check-repo`)**: Filters out issues with competing PRs, open-PR author caps, or hardware/OS blockers before cloning.
- **Cryptographic Proof of Fix (`krittika prove`)**: Runs your regression test against an unpatched `git worktree` (`Red-on-Base`) and your patched checkout (`Green-on-Patch`), emitting a SHA-256-bound `.krittika/proof_receipt.json`.
- **Full-File AST & Security Gate (`krittika-gate`)**: Inspects full post-patch files on disk (Python AST + JS/TS/YAML/MCP manifest checks) instead of brittle regexes on diff hunks.
- **Multi-Harness Native**: Ships ready-to-use manifests for **Claude Code**, **Cursor**, **Codex**, **Antigravity**, and **GitHub Actions**.

---

## End-to-End Pipeline

![Krittika + Krittika Gate End-to-End Pipeline](docs/assets/krittika-end-to-end-flow.png)

1. **`krittika scout`** — Discovers open issues, checks timelines, enforces per-repo open-PR caps, and runs `krittika-gate check-repo`.
2. **`krittika trace` / `history`** — Maps Python AST call-graphs (`file:line`) and `git log` / `git blame` invariants before editing.
3. **`krittika prove`** — Executes the regression test in a detached `git worktree` at `base-ref` (must fail) and on `HEAD` (must pass), writing `.krittika/proof_receipt.json`.
4. **`krittika arena`** — Evaluates parallel `/swarm` candidate branches with `prove` + `audit-bundle` and selects the winner by smallest blast radius.
5. **`krittika-gate audit-bundle`** — Combines `check-diff`, `check-proof`, and optional `check-mcp-manifest` into one fail-closed JSON verdict.
6. **`krittika pr-body`** — Generates a compliant PR description embedding `Red-on-Base -> Green-on-Patch` evidence and `proof_sha256`.
7. **`somuai/krittika@v1`** — Reusable GitHub Marketplace Action that enforces `krittika-gate check-diff` on every pull request in CI.

---

## 60-Second Quickstart

### 1. Local CLI & Agent Skills (`./install.sh`)

```bash
git clone https://github.com/somuai/krittika.git
cd krittika
./install.sh
```

`install.sh` installs:
- Portable skills (`krittika`, `krittika-how`, `krittika-why`, `krittika-architect`, `krittika-arena`, `krittika-scout`) into `~/.agents/skills/<name>/SKILL.md`
- Both `krittika` and `krittika-gate` CLIs via `uv tool install` (or `pip`)

Verify installation:

```bash
krittika --help
krittika-gate --help
```

### 2. Editor & Agent Harness Integration

| Harness | Integration File | How It Works |
| :--- | :--- | :--- |
| **Claude Code** | [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json) | Native plugin manifest registering all 6 Krittika skills |
| **Cursor** | [`.cursor-plugin/plugin.json`](.cursor-plugin/plugin.json) | Native Cursor plugin manifest registering all 6 Krittika skills |
| **Codex / Antigravity** | [`AGENTS.md`](AGENTS.md) + `~/.agents/skills/` | Standing instructions + portable `SKILL.md` constellation |

### 3. GitHub Marketplace Action (`somuai/krittika@v1`)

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

## Architecture & Ecosystem

![Krittika L5 Architecture](docs/assets/krittika-architecture.png)

| Repo | Role |
| :--- | :--- |
| **`somuai/krittika`** (this repo) | `krittika` CLI (`scout`, `trace`, `history`, `prove`, `verify`, `arena`, `pr-body`), GitHub Action (`action.yml`), plugin manifests, and `/swarm` constellation |
| [`somuai/krittika-gate`](https://github.com/somuai/krittika-gate) | Fail-closed deterministic enforcement CLI (`check-repo`, `check-diff`, `check-proof`, `check-mcp-manifest`, `audit-bundle`) |
| [`somuai/jev-pr-sec-bench`](https://github.com/somuai/jev-pr-sec-bench) | 192-case adversarial prompt-injection, MCP poisoning, and calibration benchmark |

---

## Krittika vs. Prose Playbooks (`pstack`)

![Krittika vs. pstack](docs/assets/krittika-vs-pstack.png)

| Dimension | Prose Playbooks (`pstack`-style) | Krittika (`somuai/krittika`) |
| :--- | :--- | :--- |
| **Enforcement Model** | Advisory markdown instructions; agents can skip or rationalize steps | Fail-closed deterministic CLI (`krittika`, `krittika-gate`) + AST/diff gates |
| **Proof of Fix** | Self-reported test output | `krittika prove` (`Red-on-Base -> Green-on-Patch` in isolated `git worktree` + `.krittika/proof_receipt.json`) |
| **AST & Slop Detection** | Naive regex or prompt reminders (`0.4615` FPR on `45`-case ablation) | Full-file AST + context-aware deterministic gate (`1.00 F1 / 0.00 FPR` on `45`-case ablation) |
| **Adversarial Security** | No built-in prompt-injection or MCP-poisoning benchmark | `0.0000 FAR` / `0.0628 ECE` across `192`-case `jev-pr-sec-bench` |
| **CI Integration** | Manual / ad-hoc | `somuai/krittika@v1` GitHub Marketplace Action (`action.yml`) |
| **Multi-Harness Support** | Single-harness prose | `.claude-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `AGENTS.md`, `SKILL.md` |
| **Interactive Modes** | `/how`, `/why`, `/architect`, `/arena` (LLM prose) | `krittika-how`, `krittika-why`, `krittika-architect`, `krittika-arena` |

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
| `krittika scout` | Discover, filter, and rank unassigned 0-competition OSS issues via `check-repo` | `krittika scout --repos agno-agi/agno PrefectHQ/prefect --author somuai --limit 10` |
| `krittika trace` | Trace Python AST call-graph and repository references for a symbol | `krittika trace src/pkg/module.py TargetFunc --repo-dir .` |
| `krittika history` | Extract deterministic `git log` and PR history for a file or symbol | `krittika history src/pkg/module.py --symbol TargetFunc --limit 10` |
| `krittika prove` | Capture `Red-on-Base` (worktree) and `Green-on-Patch` logs, audit via `krittika-gate`, and write receipt | `krittika prove --base-ref origin/main --test-cmd "pytest tests/test_regression.py"` |
| `krittika verify` | Run `krittika-gate audit-bundle` (or `check-diff` + `check-proof` fallback) and write receipt | `krittika verify --diff-file /tmp/pr.diff --base-log .krittika/red.log --patch-log .krittika/green.log --repo-dir . --protect-workflows` |
| `krittika arena` | Evaluate parallel `/swarm` candidate branches via `prove` + `audit-bundle` and select deterministic winner | `krittika arena --base-ref origin/main --test-cmd "pytest tests/test_fix.py" --branches cand-a cand-b` |
| `krittika pr-body` | Generate a compliant PR markdown body with `Red-on-Base -> Green-on-Patch` and `proof_sha256` | `krittika pr-body --diff-file /tmp/pr.diff --receipt .krittika/proof_receipt.json --repo-dir .` |

### `krittika-gate` (Deterministic Gate CLI)

| Command | Purpose | Example |
| :--- | :--- | :--- |
| `krittika-gate check-repo` | Evaluate repo triage and issue eligibility before cloning | `krittika-gate check-repo --repo owner/name --issue 123` |
| `krittika-gate check-diff` | Run AST anti-slop, security, blast-radius, and template verification | `krittika-gate check-diff --diff-file /tmp/pr.diff --repo-dir . --protect-workflows` |
| `krittika-gate check-proof` | Verify `Red-on-Base -> Green-on-Patch` transcripts | `krittika-gate check-proof --red-log .krittika/red.log --green-log .krittika/green.log --diff-file /tmp/pr.diff` |
| `krittika-gate check-mcp-manifest` | Screen MCP `tools/list` metadata for poisoning and verify SHA-256 TOFU pins | `krittika-gate check-mcp-manifest --manifest-file tools.json --lockfile mcp.lock.json` |
| `krittika-gate audit-bundle` | Combine `check-diff`, `check-proof`, and optional `check-mcp-manifest` into one JSON verdict | `krittika-gate audit-bundle --diff-file /tmp/pr.diff --repo-dir . --red-log .krittika/red.log --green-log .krittika/green.log` |

---

## Interactive Constellation & `/swarm` Playbook

Krittika ships four grounded exploration/design modes plus a multi-agent `/swarm` workflow:

- **`krittika-how`**: Traces exact `file:line -> file:line` execution paths via `krittika trace`.
- **`krittika-why`**: Runs `krittika history` (`git log` / `git blame`) archaeology to surface invariants before editing.
- **`krittika-architect`**: Compares two structural designs, assigns single state ownership, sets `--max-files` / `--max-added-lines`, and defines the `Red-on-Base` test upfront.
- **`krittika-arena`**: Spawns parallel `/swarm` candidate branches and selects the winner objectively via `krittika-gate audit-bundle` and smallest blast radius.

When scaling across multiple issues with `/swarm`:
1. **Pre-Flight First**: Screen every candidate issue with `krittika scout` / `krittika-gate check-repo` before spawning workers.
2. **Isolated Workspaces**: Assign one worker per independent repository or PR (`workspace: "share"` or `"branch"`).
3. **Mandatory `Verifier` Gate**: Never merge or open a PR until an independent `verifier` worker confirms `pytest`, `ruff`, and `krittika verify` all exit `0`.

---

## Development

```bash
pip install -e ".[dev]"
pytest -v
ruff check .
```

## License

MIT
