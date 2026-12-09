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

## Installation

```bash
git clone https://github.com/somuai/krittika.git
cd krittika
pip install -e .
./install.sh
```

`install.sh` installs the portable `krittika` skill into `~/.agents/skills/krittika/` and installs `krittika-gate` via `uv` or `pip`.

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
