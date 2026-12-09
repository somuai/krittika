# Krittika (कृत्तिका)

**Proof-Driven, Anti-Slop Multi-Agent System for Open-Source PRs.**

Krittika turns open-source issue triage and PR authoring into a deterministic, evidence-backed pipeline:

1. **Pre-Flight Triage (`krittika-gate check-repo`)**: Screens repository policies (`ready`-label gates, vouch bots, competing PRs, template requirements) before cloning or writing code.
2. **The Krittika Law (`Red-on-Base -> Green-on-Patch`)**: Never author a fix without negative proof. A deterministic regression test must fail on base (`HEAD`) and pass after the patch.
3. **Zero AI Slop (`krittika-gate check-diff`)**: Deterministic AST checks ban `setTimeout`/`time.sleep` race-hiding, conversational AI comments, `TODO`/`pass` stubs, and unsafe sinks (`eval`, `exec`, `shell=True`).
4. **Proof Gate (`krittika-gate check-proof`)**: Verifies actual test failure on base and clean pass on patch before any PR is opened.
5. **Constellation Swarm (`/swarm`)**: Splits independent work across specialized workers (`Scout`, `Cartographer`, `Repro`, `Forge`, `Shuddhi`, `Pariksha`, `Sentinel`, `Ratchet`) with a mandatory `Verifier` gate.

## Ecosystem

| Repo | Role |
| :--- | :--- |
| **`somuai/krittika`** (this repo) | Agent definition, portable `SKILL.md`, `/swarm` playbook, and installer |
| [`somuai/krittika-gate`](https://github.com/somuai/krittika-gate) | Deterministic enforcement CLI (`check-repo`, `check-diff`, `check-proof`, `check-mcp-manifest`) |
| [`somuai/jev-pr-sec-bench`](https://github.com/somuai/jev-pr-sec-bench) | 192-case adversarial prompt-injection, MCP poisoning, and calibration benchmark |

## Quickstart

```bash
git clone https://github.com/somuai/krittika.git
cd krittika
./install.sh
```

This installs the `krittika` skill into `~/.agents/skills/krittika/` and `krittika-gate` CLI (via `pip`/`uv`) so any coding agent (Antigravity, Claude Code, Codex, Cursor) can run the full proof-driven PR workflow.

## License

MIT
