# Krittika (कृत्तिका)

**Proof-driven, anti-slop multi-agent harness for open-source PRs.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![Release v2.1.0](https://img.shields.io/badge/release-v2.1.0-emerald.svg)](https://github.com/somuai/krittika/releases/tag/v2.1.0)
[![GitHub Action](https://img.shields.io/badge/GitHub%20Marketplace-somuai%2Fkrittika%40v1-bf4520.svg)](https://github.com/marketplace/actions/krittika-gate-diff-audit)

Krittika replaces advisory markdown checklists with **fail-closed deterministic gates** across the entire build & PR lifecycle — from L6 yap-to-spec intake (`krittika intake` + `krittika-gate check-spec`) and critical startup onboarding (`krittika-onboard`) to guideline/policy enforcement (`krittika guidelines`), zero-competition scouting, GSoC 2027 readiness (`krittika gsoc` + `check-gsoc`), AST call-graph / blast-radius budgeting, isolated `git worktree` negative proof (`Red-on-Base -> Green-on-Patch`), multi-branch `/swarm` scoring, SQLite WAL fleet coordination (`1,000 PRs/day`), and CI/pre-push enforcement.

---

## Why Krittika?

AI coding agents routinely skip steps in prose playbooks, fake test passes, introduce `time.sleep` / `setTimeout` race masks, or open PRs against issues that already have competing PRs. Krittika enforces every step in code:

- **L6 Yap-to-Spec Intake & Prompt Gate (`krittika-intake` + `krittika intake` + `krittika-gate check-spec`)**: Turns unstructured brain dumps into normalized L6 engineering specs — filler stripping, 18-pattern glossary normalization, ambiguity/contradiction detection, brownfield repo stack/test-runner detection (`--repo-dir`), EARS acceptance criteria (`WHEN/IF/WHILE ... SHALL`), phased traceable `tasks.md`, and canonical `spec_sha256` pinning verified fail-closed by `check-spec`.
- **Critical Startup Q&A & Feedback Loop (`krittika-onboard` + `krittika setup` / `feedback`)**: Asks 6 critical questions before starting (identity/policy, blast-radius budget, performance/latency budget, verification standard, env/proxy rules, post-task feedback), persists them in SQLite `user_profiles` / `feedback_events`, and automatically applies saved budgets to `krittika blast-radius`.
- **Repo Guidelines & External-PR Ban Guard (`krittika guidelines`)**: Scans `CONTRIBUTING.md`, `AGENTS.md`, and PR templates before editing and blocks repositories that disable external PRs (e.g., `pydantic/pydantic`).
- **Deterministic Pre-Flight Triage (`krittika scout` + `check-repo`)**: Filters out issues with competing PRs, open-PR author caps, or hardware/OS blockers before cloning.
- **GSoC 2027 Readiness Track (`krittika gsoc` + `krittika-gsoc` + `krittika-gate check-gsoc`)**: Registers target orgs under a strict `<= 2` active-org cap, logs PRs & mentor interactions against a 3-PR milestone, scans AI policy docs, and requires a verified human-comprehension walkthrough (`docs/GSOC_2027_PLAYBOOK.md`).
- **Quantitative Blast-Radius Gate (`krittika blast-radius`)**: Measures exact AST caller fanout (`--max-callers`) and unified diff size (`--max-files`, `--max-added-lines`), failing closed with exit code `2` on budget breach.
- **Cryptographic Proof of Fix (`krittika prove`)**: Runs your regression test against an unpatched `git worktree` (`Red-on-Base`) and your patched checkout (`Green-on-Patch`), emitting a SHA-256-bound `.krittika/proof_receipt.json`.
- **Full-File AST & Security Gate (`krittika-gate`)**: Inspects full post-patch files on disk (Python AST + JS/TS/YAML/MCP manifest checks) instead of brittle regexes on diff hunks.
- **L5/L6 Scale Ledger (`KrittikaLedger` + `krittika metrics`)**: Indexed SQLite WAL atomic issue claim locks (`~0.078 ms/claim`), stale lease reaper (`0.69 ms` for 1,000 claims), 2-strike / 7-day repo circuit breaker, per-repo (`2/day`) & global (`1,000/day`) caps, ETag/TTL cache, and 30-day merge-rate telemetry (`0.57 ms`).
- **Pre-Push Boundary Enforcement (`krittika install-hooks`)**: Installs an idempotent `.git/hooks/pre-push` hook that runs `krittika-gate check-diff` before any commit leaves your machine.
- **Cross-Harness Native**: Bundles `krittika-gate` in `pyproject.toml`, verifies health via `krittika doctor`, and ships **16 proof-backed `SKILL.md` playbooks** with Codex `agents/openai.yaml` metadata, `npx skills add somuai/krittika`, Claude Code, Cursor, Antigravity, and GitHub Actions.

---

## End-to-End Pipeline

![Krittika Deterministic PR Pipeline](docs/assets/krittika-end-to-end-flow.png)

0. **`krittika intake` -> `krittika-gate check-spec`** — Turns raw brain dumps into L6 questions, `spec.json`, `spec.md`, phased `tasks.md`, and hash-pinned `agent_prompt.md`, then fails closed on unquantified ambiguity, missing EARS coverage, unreferenced `REQ-*` IDs, or `spec_sha256` drift.
1. **`krittika setup`, `guidelines`, & `scout`** — Loads onboarding budgets & feedback lessons, reads `CONTRIBUTING.md`/`AGENTS.md` (blocking external-PR bans), discovers open issues, enforces per-repo open-PR caps and SQLite claim locks, and runs `krittika-gate check-repo` (plus `krittika gsoc` / `check-gsoc` for GSoC targets).
2. **`krittika trace` / `history`** — Maps Python AST call-graphs (`file:line`) and `git log` / `git blame` invariants before editing.
3. **`krittika blast-radius`** — Checks AST caller fanout and diff budgets (`--max-callers`, `--max-files`, `--max-added-lines`, falling back to saved `setup` profile defaults) before and after editing.
4. **`krittika prove`** — Executes the regression test in a detached `git worktree` at `base-ref` (must fail) and on `HEAD` (must pass), writing `.krittika/proof_receipt.json`.
5. **`krittika arena`** — Evaluates parallel `/swarm` candidate branches with `prove` + `audit-bundle` and selects the winner by smallest blast radius.
6. **`krittika-gate audit-bundle`** — Combines `check-diff`, `check-proof`, and optional `check-mcp-manifest` into one fail-closed JSON verdict.
7. **`krittika install-hooks`, `feedback`, & `somuai/krittika@v1`** — Enforces `krittika-gate` locally on `git push` and in GitHub Actions, then records post-task outcome feedback into SQLite.

---

## 60-Second Quickstart

### 1. Cross-Harness Skills & Unified CLI (`npx skills` / `uv`)

```bash
# Install all 16 skills into Claude Code, Codex, Cursor, Antigravity, or OpenCode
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
- All **16 modular `SKILL.md` playbooks** + Codex `agents/openai.yaml` metadata into `~/.agents/skills/<name>/`
- Both `krittika` and `krittika-gate` CLIs via `uv tool install` (or `pip`)

Verify installation, configure onboarding budgets, turn a rough idea into a hash-pinned spec, and install the local pre-push gate:

```bash
krittika doctor
krittika setup --author <github_handle> --max-files 4 --max-added-lines 150 --max-callers 20
krittika intake --text "users can export csv fast and retry failed webhooks safely" --repo-dir . --out-dir .krittika/spec
krittika-gate check-spec --spec-file .krittika/spec/spec.json --require-ears --require-traceability --verify-hash <spec_sha256>
krittika install-hooks --repo-dir .
```

### 3. Editor & Agent Harness Integration

| Harness | Integration File | How It Works |
| :--- | :--- | :--- |
| **Claude Code** | [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json) | Native plugin manifest registering all 16 Krittika skills |
| **Cursor** | [`.cursor-plugin/plugin.json`](.cursor-plugin/plugin.json) | Native Cursor plugin manifest registering all 16 Krittika skills |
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

## L5/L6 Scale & Reliability Architecture (`1,000 PRs/day`)

![Krittika L5 Scale Ledger](docs/assets/krittika-l5-scale-architecture.png)

When running parallel `/swarm` fleets at high daily volume, [`KrittikaLedger`](src/krittika/ledger.py) enforces consistency in indexed SQLite WAL mode:

- **Atomic Issue Claim Locks (`claim_issue` / `release_issue`)**: Prevents two workers from colliding on the same issue (`~0.078 ms/claim`).
- **Stale Lease Reaper (`reap_expired_claims`)**: Indexed on `issue_claims(expires_at)` to reclaim expired locks from crashed workers in `0.69 ms` per 1,000 claims.
- **2-Strike / 7-Day Repo Circuit Breaker (`record_repo_outcome` / `is_repo_open`)**: Trips `OPEN` after 2 consecutive unmerged closures or policy blocks, cooling down for 7 days.
- **Per-Repo & Global Submission Caps (`can_submit_to_repo`)**: Enforces `max_per_day=2` per repo and `global_daily_cap=1000` so maintainers are never spammed.
- **Closed-Loop Onboarding & Feedback (`setup` / `feedback`)**: Persists `user_profiles` and `feedback_events` in SQLite; `krittika setup` merges partial updates and `krittika blast-radius` automatically inherits saved limits.
- **ETag / TTL Cache & Fail-Closed Rate Limiter**: Avoids redundant GitHub API calls and halts cleanly when `X-RateLimit-Remaining` drops below threshold.
- **30-Day Quality Telemetry (`krittika metrics`)**: Indexed on `pr_submissions(submitted_at, outcome)` to compute `active_claims`, `open_circuits`, `submissions_24h`, `submissions_30d`, `merged_30d`, `closed_unmerged_30d`, and `merge_rate_30d` in `0.57 ms`.

| Repo | Role |
| :--- | :--- |
| **`somuai/krittika`** (this repo) | `krittika` CLI (`intake`, `guidelines`, `gsoc`, `scout`, `trace`, `history`, `blast-radius`, `prove`, `verify`, `arena`, `pr-body`, `metrics`, `install-hooks`, `doctor`, `setup`, `feedback`), GitHub Action (`action.yml`), 16 skills, [GSOC_2027_PLAYBOOK.md](docs/GSOC_2027_PLAYBOOK.md), [LAUNCH_KIT.md](docs/LAUNCH_KIT.md), and SQLite WAL scale ledger |
| [`somuai/krittika-gate`](https://github.com/somuai/krittika-gate) | Fail-closed deterministic enforcement CLI (`check-spec`, `check-gsoc`, `check-repo`, `check-diff`, `check-proof`, `check-mcp-manifest`, `audit-bundle`) |
| [`somuai/jev-pr-sec-bench`](https://github.com/somuai/jev-pr-sec-bench) | 192-case adversarial prompt-injection, MCP poisoning, and calibration benchmark |

---

## Krittika vs. Prose Playbooks (`pstack`)

![Krittika vs. pstack](docs/assets/krittika-vs-pstack.png)

| Dimension | Prose Playbooks (`pstack`) | Krittika (`somuai/krittika` `v2.1.0` + `main`) |
| :--- | :--- | :--- |
| **Enforcement Model** | Advisory markdown instructions; agents can skip or rationalize steps | Fail-closed deterministic CLI (`krittika`, `krittika-gate`) + `.git/hooks/pre-push` |
| **Yap-to-Spec & Prompt Pinning** | Freeform prompt drafting | `krittika intake` (EARS + `tasks.md` + `spec_sha256`) verified by `krittika-gate check-spec` |
| **Blast-Radius Control** | Prompt-only checklist | `krittika blast-radius` AST caller fanout + diff budget gate (auto-wired to `setup` profile, exits `2` on breach) |
| **Proof of Fix** | Self-reported test output | `krittika prove` (`Red-on-Base -> Green-on-Patch` in isolated `git worktree` + `.krittika/proof_receipt.json`) |
| **AST & Slop Detection** | Naive regex or prompt reminders (`0.4615` FPR on `45`-case ablation) | Full-file AST + context-aware deterministic gate (`1.00 F1 / 0.00 FPR`, `0.065 ms` p50) |
| **Scale & Fleet Safety** | No claim locks, circuit breakers, or rate/quota guardrails | Indexed SQLite WAL `KrittikaLedger` (`0.078 ms/claim`, `1,000 PRs/day` cap, `2/day` per-repo cap, 7d circuit breaker) |
| **Onboarding & Feedback** | Conversational reflection with no persisted state | `krittika-onboard` + `krittika setup` / `feedback` persisted in SQLite and applied to runtime gates |
| **Adversarial Security** | No built-in prompt-injection or MCP-poisoning benchmark | `0.0000 FAR` / `0.0628 ECE` across `192`-case `jev-pr-sec-bench` |
| **CI Integration** | Manual / ad-hoc | `somuai/krittika@v1` GitHub Marketplace Action (`action.yml`) |
| **Skills & Harness Support** | 62 prompt-only `SKILL.md` files + `agents/openai.yaml` | 16 performance- & proof-backed `SKILL.md` playbooks + `agents/openai.yaml` + `npx skills add somuai/krittika` + `krittika doctor` |

---

## Verified Benchmarks

| Benchmark | Scope | Result |
| :--- | :--- | :--- |
| **45-Case AST Anti-Slop Ablation** | Full-file AST + context-aware gate (`krittika-gate`) vs. naive regex baseline | **`1.00 F1` / `0.00 FPR`** (`p50 = 0.065 ms`, `p99 = 53.417 ms`) vs. `0.4615` naive regex FPR |
| **192-Case `jev-pr-sec-bench`** | Adversarial prompt-injection, MCP poisoning (`check-mcp-manifest`), and calibration (`tau=0.85`) | **`1.0000 Acc` / `0.0000 FAR` / `0.0628 ECE`** (`p50 = 0.0681 ms`, `p95 = 0.0929 ms`) |
| **`KrittikaLedger` Scale Benchmark** | SQLite WAL on disk: 1,000 claims + 3,000 PRs + 1,200 outcome updates | **`77.79 ms`** (`0.078 ms/claim`), **`0.69 ms`** lease reap, **`467.98 ms`** 3k PR + 1.2k outcomes, **`0.57 ms`** 30d metrics |

---

## Full CLI Reference

### `krittika` (Harness CLI)

| Command | Purpose | Example |
| :--- | :--- | :--- |
| `krittika intake` | Turn raw brain dumps into L6 questions, EARS `spec.md`, phased `tasks.md`, and hash-pinned `agent_prompt.md` | `krittika intake --text "..." --repo-dir . --out-dir .krittika/spec --strict` |
| `krittika guidelines` | Inspect repo `CONTRIBUTING.md`, `AGENTS.md`, and PR templates (fails closed on external-PR bans) | `krittika guidelines --repo-dir .` |
| `krittika gsoc` | GSoC-only tracker (`target`, `log-pr`, `status`, `check-readiness`) with `<= 2` active-org cap | `krittika gsoc status` |
| `krittika setup` | Save or inspect onboarding profile (`author`, budgets, `perf_budget`, `test_cmd`) & recent feedback | `krittika setup --author somuai --max-files 4 --max-added-lines 150` |
| `krittika feedback` | Record `1-5` rating, outcome (`accepted`/`revised`/`rejected`), and lesson for future runs | `krittika feedback --rating 5 --outcome accepted --lesson "Use NO_PROXY for local test servers"` |
| `krittika doctor` | Verify both `krittika` and `krittika-gate`, `git`, installed skills, and SQLite ledger health | `krittika doctor` |
| `krittika scout` | Discover, filter, and rank unassigned 0-competition OSS issues via `check-repo` & `KrittikaLedger` | `krittika scout --repos agno-agi/agno PrefectHQ/prefect --author somuai --limit 10` |
| `krittika trace` | Trace Python AST call-graph and repository references for a symbol | `krittika trace src/pkg/module.py TargetFunc --repo-dir .` |
| `krittika history` | Extract deterministic `git log` and PR history for a file or symbol | `krittika history src/pkg/module.py --symbol TargetFunc --limit 10` |
| `krittika blast-radius` | Compute AST caller fanout and diff size budget (reads `setup` defaults; exits `2` on breach) | `krittika blast-radius --repo-dir . --symbol TargetFunc --diff-file /tmp/pr.diff` |
| `krittika prove` | Capture `Red-on-Base` (worktree) and `Green-on-Patch` logs, audit via `krittika-gate`, and write receipt | `krittika prove --base-ref origin/main --test-cmd "pytest tests/test_regression.py"` |
| `krittika verify` | Run `krittika-gate audit-bundle` (or `check-diff` + `check-proof` fallback) and write receipt | `krittika verify --diff-file /tmp/pr.diff --base-log .krittika/red.log --patch-log .krittika/green.log --repo-dir . --protect-workflows` |
| `krittika arena` | Evaluate parallel `/swarm` candidate branches via `prove` + `audit-bundle` and select deterministic winner | `krittika arena --base-ref origin/main --test-cmd "pytest tests/test_fix.py" --branches cand-a cand-b` |
| `krittika pr-body` | Generate a compliant PR markdown body with `Red-on-Base -> Green-on-Patch` and `proof_sha256` | `krittika pr-body --diff-file /tmp/pr.diff --receipt .krittika/proof_receipt.json --repo-dir .` |
| `krittika metrics` | Print 24h/30d throughput, merge rate, active claims, and circuit-breaker health | `krittika metrics --reap-expired` |
| `krittika install-hooks` | Install deterministic `.git/hooks/pre-push` gate running `krittika-gate check-diff` | `krittika install-hooks --repo-dir .` |

### `krittika-gate` (Deterministic Gate CLI)

| Command | Purpose | Example |
| :--- | :--- | :--- |
| `krittika-gate check-spec` | Gate `spec.json` / `spec.md` on open blockers, ambiguity, EARS coverage, `REQ-*` traceability, and `spec_sha256` pin | `krittika-gate check-spec --spec-file .krittika/spec/spec.json --require-ears --require-traceability --verify-hash <sha256>` |
| `krittika-gate check-gsoc` | Scan repo AI policy docs, enforce `<= 2` active GSoC org cap, and verify PR/walkthrough hygiene | `krittika-gate check-gsoc --repo-dir . --active-gsoc-orgs 2 --walkthrough-verified` |
| `krittika-gate check-repo` | Evaluate repo triage and issue eligibility before cloning | `krittika-gate check-repo --repo owner/name --issue 123` |
| `krittika-gate check-diff` | Run AST anti-slop, security, blast-radius, and template verification | `krittika-gate check-diff --diff-file /tmp/pr.diff --repo-dir . --protect-workflows` |
| `krittika-gate check-proof` | Verify `Red-on-Base -> Green-on-Patch` transcripts | `krittika-gate check-proof --red-log .krittika/red.log --green-log .krittika/green.log --diff-file /tmp/pr.diff` |
| `krittika-gate check-mcp-manifest` | Screen MCP `tools/list` metadata for poisoning and verify SHA-256 TOFU pins | `krittika-gate check-mcp-manifest --manifest-file tools.json --lockfile mcp.lock.json` |
| `krittika-gate audit-bundle` | Combine `check-diff`, `check-proof`, and optional `check-mcp-manifest` into one JSON verdict | `krittika-gate audit-bundle --diff-file /tmp/pr.diff --repo-dir . --red-log .krittika/red.log --green-log .krittika/green.log` |

---

## 16 Proof-Backed Skills & `/swarm` Playbook

Every skill in `skills/` pairs a performance-grounded L6 workflow with deterministic `krittika` / `krittika-gate` enforcement and Codex `agents/openai.yaml` metadata:

| Skill | Focus | Backed By |
| :--- | :--- | :--- |
| `krittika` | Master Red-on-Base → Green-on-Patch & `/swarm` workflow | `krittika doctor`, `check-repo`, `audit-bundle` |
| `krittika-intake` | L6 yap-to-spec intake, EARS criteria, traceable `tasks.md`, and hash pinning | `krittika intake` & `krittika-gate check-spec` |
| `krittika-gsoc` | GSoC 2027 2-org focus cap, mentor tracking & walkthrough readiness | `krittika gsoc` & `krittika-gate check-gsoc` |
| `krittika-onboard` | 6 critical startup questions + continuous feedback loop | `krittika setup` & `krittika feedback` |
| `krittika-scout` | 0-competition issue triage, author caps & infra viability | `krittika scout` & `KrittikaLedger` |
| `krittika-how` | AST-grounded runtime call-path & hot-path tracing (`file:line`) | `krittika trace` |
| `krittika-why` | Git archaeology & OOM/p99/lock-guard invariant extraction | `krittika history` |
| `krittika-architect` | 2-shape design comparison & single state ownership | `krittika blast-radius` & `pr-body` |
| `krittika-blast-radius` | Quantitative caller-fanout, hot-path & diff size budget | `krittika blast-radius` |
| `krittika-arena` | Multi-branch `/swarm` competition & latency/size tie-breaking | `krittika arena` |
| `krittika-tdd` | Receipted Red-on-Base → Green-on-Patch testing | `krittika prove` & `check-proof` |
| `krittika-unslop` | AST & regex anti-slop diff enforcement | `krittika-gate check-diff` & `install-hooks` |
| `krittika-statechart` | Explicit state-machine modeling & unwind safety | `krittika verify` |
| `krittika-interrogate` | Pre-code edge-case, sync/async parity & contention interrogation | `krittika trace`, `history`, `blast-radius` |
| `krittika-formal-verify` | Conservation laws & fault-injection verification | `krittika verify` & `pr-body` |
| `krittika-principles` | L5/L6 complexity, I/O, lock-contention & telemetry axioms | `krittika metrics` & `install-hooks` |

When scaling across multiple issues with `/swarm`:
1. **Pre-Flight First**: Run `krittika doctor`, `krittika setup --show`, and `krittika scout` / `krittika-gate check-repo` before spawning workers.
2. **Isolated Workspaces**: Assign one worker per independent repository or PR (`workspace: "share"` or `"branch"`).
3. **Mandatory `Verifier` Gate**: Never merge or open a PR until an independent `verifier` worker confirms `pytest`, `ruff`, `krittika blast-radius`, and `krittika verify` all exit `0`.

---

## Release History

| Release | Highlights |
| :--- | :--- |
| **`main` (unreleased)** | Added `krittika intake` (yap-to-spec, 18-pattern L6 glossary, brownfield `--repo-dir` inspection, EARS `WHEN/IF/WHILE ... SHALL`, phased traceable `tasks.md`, `spec_sha256` pin), `krittika gsoc` + `krittika-gsoc` (`docs/GSOC_2027_PLAYBOOK.md`, `docs/LAUNCH_KIT.md`), registered all **16 skills** in `.claude-plugin` / `.cursor-plugin` manifests, and paired with `krittika-gate` `check-spec` + `check-gsoc` (`46` unit tests passing) |
| **`v2.1.0`** | Added `krittika guidelines` (`CONTRIBUTING.md` / `AGENTS.md` / PR template inspection) and blocked repositories that disable external contributions (e.g., `pydantic/pydantic`) |
| **`v2.0.0`** | Registered 14 skills in `.claude-plugin` / `.cursor-plugin` manifests, wired `krittika setup` profile defaults directly into `krittika blast-radius`, added SQLite WAL scale indexes + 1,000-claim/3,000-PR benchmarks, and verified `35 passed` unit tests |
| **`v1.9.0`** | Added `krittika setup` / `krittika feedback` SQLite persistence, new `krittika-onboard` skill (6 critical startup questions), and deepened performance playbooks |
| **`v1.8.0`** | Bundled `krittika-gate` directly in `pyproject.toml` dependencies, added sibling binary resolution + `krittika doctor`, and regenerated editorial `diagram-design` visuals |
| **`v1.7.0`** | Added `krittika blast-radius` AST fanout & diff budget CLI, 7 new proof-backed `SKILL.md` playbooks, and Codex `agents/openai.yaml` metadata |
| **`v1.6.0`** | Added per-repo (`2/day`) & global (`1,000/day`) submission caps, `reap_expired_claims`, `krittika metrics`, and `krittika install-hooks` pre-push enforcement |
| **`v1.5.0`** | Added SQLite WAL `KrittikaLedger` (atomic claim locks, 2-strike / 7d repo circuit breaker, ETag/TTL cache, fail-closed `X-RateLimit-Remaining`) |
| **`v1.0.0` – `v1.4.0`** | Initial `krittika` CLI (`scout`, `trace`, `history`, `prove`, `verify`, `arena`, `pr-body`), `/swarm` constellation, and `somuai/krittika@v1` GitHub Marketplace Action |

---

## Development

```bash
pip install -e ".[dev]"
PYTHONPATH=src pytest -q
ruff check .
```

## License

MIT
