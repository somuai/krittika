# Krittika (कृत्तिका)

**Proof-Driven, Anti-Slop Multi-Agent Harness for Open-Source PRs.**

Krittika enforces deterministic, evidence-backed engineering gates across the entire PR lifecycle — from pre-flight issue screening to negative proof (`Red-on-Base -> Green-on-Patch`) and CI diff auditing.

## L5 Architecture

Krittika separates orchestration (`somuai/krittika`), deterministic enforcement (`somuai/krittika-gate`), and adversarial security evaluation (`somuai/jev-pr-sec-bench`):

![Krittika L5 Architecture](docs/assets/krittika-architecture.png)

### Ecosystem

| Repo | Role |
| :--- | :--- |
| **`somuai/krittika`** (this repo) | Runnable `krittika` CLI (`prove`, `verify`), reusable GitHub Action (`action.yml`), `SKILL.md`, and `/swarm` playbook |
| [`somuai/krittika-gate`](https://github.com/somuai/krittika-gate) | Deterministic enforcement CLI (`check-repo`, `check-diff`, `check-proof`, `check-mcp-manifest`) |
| [`somuai/jev-pr-sec-bench`](https://github.com/somuai/jev-pr-sec-bench) | 192-case adversarial prompt-injection, MCP poisoning, and calibration benchmark |

## Krittika vs. pstack (Prose Playbooks vs. Deterministic Gates)

![Krittika vs. pstack](docs/assets/krittika-vs-pstack.png)

| Dimension | Prose Playbooks (`pstack`-style) | Krittika (`somuai/krittika`) |
| :--- | :--- | :--- |
| **Enforcement Model** | Advisory markdown instructions; agents can skip or rationalize around steps | Fail-closed deterministic CLI (`krittika`, `krittika-gate`) + AST/diff gates |
| **Proof of Fix** | Self-reported test output | `krittika prove` (`Red-on-Base -> Green-on-Patch` in isolated `git worktree` + `.krittika/proof_receipt.json`) |
| **AST & Slop Detection** | Naive regex or prompt reminders (`0.4615` FPR on `45`-case ablation) | AST + context-aware deterministic gate (`1.00 F1 / 0.00 FPR` on `45`-case ablation) |
| **Adversarial Security** | No built-in prompt-injection or MCP-poisoning benchmark | `0.0000 FAR` across `192`-case `jev-pr-sec-bench` (`check-mcp-manifest`, `audit-bundle`) |
| **CI Integration** | Manual / ad-hoc | `somuai/krittika@v1` GitHub Marketplace Action (`action.yml`) |
| **Multi-Harness Support** | Single-harness prose | Native `.claude-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `AGENTS.md`, `SKILL.md` |
| **Interactive Modes** | `/how`, `/why`, `/architect`, `/arena` (LLM prose) | `krittika-how` (AST `file:line`), `krittika-why` (`git blame`), `krittika-architect` (blast-radius budget), `krittika-arena` (`audit-bundle` scored `/swarm`) |

## Interactive Constellation Modes

Krittika pairs deterministic enforcement with four grounded exploration and design modes (installed to `~/.agents/skills/` and exposed in `.claude-plugin` / `.cursor-plugin`):

- **`krittika-how`**: Traces exact `file:line -> file:line` execution paths via AST/symbol lookup instead of guessing runtime behavior.
- **`krittika-why`**: Runs `git log -L` / `git blame` archaeology to surface invariants and historical regressions before editing.
- **`krittika-architect`**: Compares two structural designs, assigns single state ownership, sets `--max-files` / `--max-added-lines`, and specifies the `Red-on-Base` test upfront.
- **`krittika-arena`**: Spawns parallel `/swarm` candidate branches and selects the winner objectively via `krittika verify` / `krittika-gate audit-bundle` and smallest blast radius.

## Installation

```bash
git clone https://github.com/somuai/krittika.git
cd krittika
./install.sh
```

`install.sh` installs the portable `krittika` skill into `~/.agents/skills/krittika/SKILL.md`, plus both the `krittika` and `krittika-gate` CLIs via `uv` or `pip`. Native plugin manifests are included for Claude Code (`.claude-plugin/plugin.json`), Cursor (`.cursor-plugin/plugin.json`), Codex, and Antigravity (`AGENTS.md`).

## CLI Usage

### 1. Capture & Verify Negative Proof (`krittika prove`)

Run your regression test against an unpatched base ref (via an isolated temporary `git worktree`) and against your patched working tree:

```bash
krittika prove --base-ref origin/main --test-cmd "pytest tests/test_regression.py"
```

Or provide explicit base and patch commands:

```bash
krittika prove \
  --base-cmd "pytest tests/test_bug.py" \
  --patch-cmd "pytest tests/test_bug.py" \
  --base-log .krittika/red.log \
  --patch-log .krittika/green.log
```

`krittika prove` fails closed (exit `2`) if the base command exits `0`, if the patch command fails, or if `krittika-gate check-proof` rejects the transcripts.

### 2. Verify Diff + Proof (`krittika verify`)

Run both `krittika-gate check-diff` and `krittika-gate check-proof` in one deterministic command:

```bash
git diff origin/main...HEAD > /tmp/pr.diff
krittika verify \
  --diff-file /tmp/pr.diff \
  --base-log .krittika/red.log \
  --patch-log .krittika/green.log \
  --repo-dir . \
  --protect-workflows
```

### 3. Scout, Explore, Compete & Format PRs (`scout`, `trace`, `history`, `arena`, `pr-body`)

```bash
krittika scout --repos agno-agi/agno PrefectHQ/prefect --author somuai --limit 10
krittika trace src/pkg/module.py TargetFunc --repo-dir .
krittika history src/pkg/module.py --symbol TargetFunc --limit 10
krittika arena --base-ref origin/main --test-cmd "pytest tests/test_fix.py" --branches cand-a cand-b
krittika pr-body --diff-file /tmp/pr.diff --receipt .krittika/proof_receipt.json --repo-dir .
```

## Reusable GitHub Action

Drop `somuai/krittika@main` into `.github/workflows/krittika-gate.yml` to audit every PR diff in CI:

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
      - uses: somuai/krittika@main
        with:
          protect-workflows: "true"
          max-files: "15"
```

## `/swarm` Playbook

When scaling across multiple issues or modules with `/swarm`:

1. **Pre-Flight First**: Screen every candidate issue with `krittika-gate check-repo --repo <owner/name> --issue <N>` before spawning workers.
2. **Constellation Roles**:
   - `Scout`: Issue discovery + `check-repo` eligibility screening.
   - `Cartographer`: Blast-radius isolation before edits begin.
   - `Repro`: Captures deterministic `Red-on-Base` failure logs.
   - `Forge`: Implements the minimal surgical fix in an isolated workspace.
   - `Shuddhi`: Runs `krittika-gate check-diff --repo-dir .` for AST & template compliance.
   - `Pariksha`: Runs regression & edge-case tests (`Green-on-Patch`).
   - `Sentinel`: Tracks PR CI checks and review comments.
   - `Ratchet`: Converts maintainer feedback into permanent `krittika-gate` rules.
3. **Mandatory `Verifier` Gate**: Never merge or open a PR until an independent `verifier` worker confirms `pytest`, `ruff`, and `krittika verify` all exit `0`.

## Development

```bash
pip install -e ".[dev]"
pytest -v
ruff check .
```

## License

MIT
