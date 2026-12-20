# Krittika Community Launch Kit

## 1. Hacker News (`Show HN`)
**Title:** `Show HN: Krittika – Deterministic AST gates and git-worktree Red->Green proofs for AI coding agents`
**URL:** `https://github.com/somuai/krittika`
**Body (for comment):**
Hi HN — coding agents are great at generating patches quickly, but prompt-only playbooks (`SKILL.md` checklists) still let agents skip tests, mask concurrency races with `time.sleep()` / `setTimeout()`, or open PRs that fail CI formatting/template bots.

We built **Krittika** (`somuai/krittika`, MIT) + **Krittika Gate** (`somuai/krittika-gate`, zero third-party deps) to replace prose promises with deterministic, fail-closed CLI gates:
- **`krittika prove --base-ref origin/main --test-cmd "..."`**: Checks out the unpatched base into an isolated `git worktree`, asserts the regression test FAILS (`RED`), asserts it PASSES on your working tree (`GREEN`), and writes a tamper-evident `.krittika/proof_receipt.json` (`base_sha`, `head_sha`, `diff_sha256`, `proof_sha256`).
- **`krittika-gate check-diff --repo-dir .`**: Runs full-file Python AST checks, JS/TS anti-slop/security sink checks (`eval`, `: any`, `setTimeout`, empty `catch`), and GitHub Actions YAML `${{ github.event.* }}` `run:` injection checks (`1.00 F1 / 0.00 FPR` vs. `0.4615 FPR` for naive regexes on our 45-case ablation).
- **Grounded modes (`trace`, `history`, `arena`, `pr-body`)**: AST call-graph tracer, `git log`/`blame` archaeology, multi-branch `audit-bundle` arena scorer, and `.github/PULL_REQUEST_TEMPLATE.md` + `.changelog/` formatter.
- **GitHub Marketplace Action:** `uses: somuai/krittika@v1`

Would love feedback from anyone running Claude Code, Cursor, Codex, or Antigravity on production OSS repos.

---

## 2. Reddit (`r/ClaudeAI` / `r/cursor`)
**Title:** `I built Krittika to enforce deterministic AST gates & git-worktree Red->Green proofs for Claude Code / Cursor / Codex (inspired by pstack)`
**Attach:** `docs/assets/krittika-vs-pstack.png`
**Body:**
Prose playbooks like `pstack` proved that AI coding agents need structure—but markdown checklists still rely on the model obeying them.

I built **Krittika** (`somuai/krittika`) + **Krittika Gate** (`somuai/krittika-gate`) as a drop-in plugin (`.claude-plugin`, `.cursor-plugin`, `AGENTS.md`, `SKILL.md`) that enforces the rules in code:
1. `krittika prove` runs your regression test in an isolated `git worktree` on `base` (must FAIL) and on `HEAD` (must PASS), emitting a SHA-256 `proof_receipt.json`.
2. `krittika-gate check-diff` catches `time.sleep()`/`setTimeout()` race masks, `TODO`/`pass` stubs, `eval`/`shell=True`, TS `: any`, and GitHub Actions `${{ github.event.* }}` injection (`1.00 F1 / 0.00 FPR` across 45 ablation cases vs `0.4615` FPR for naive regexes).
3. `krittika trace`, `history`, `arena`, and `pr-body` back `/how`, `/why`, `/architect`, and `/arena`-style workflows with real AST, `git blame`, and PR template tooling.

Repo: https://github.com/somuai/krittika
GitHub Marketplace Action: https://github.com/marketplace/actions/krittika-gate-diff-audit
