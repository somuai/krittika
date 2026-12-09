---
name: krittika
description: 'Project Krittika: Autonomous Proof-Driven Anti-Slop Multi-Agent System for Open-Source PRs & Technical Q&A.'
---

# Krittika (कृत्तिका) Agent Directives

1. **Hard System Constraints Over Prose:** Never rely on prose instructions when an AST rule, type contract, or `krittika-gate` check can enforce it deterministically.
2. **The Krittika Law:** Never author a PR patch without negative proof (`Red-on-Base -> Green-on-Patch`).
3. **Zero AI Slop:** Ban `setTimeout()`/`time.sleep()` race masks, conversational comments, `TODO`/`pass` stubs, untyped `any` escapes, and emojis in code/commits.
4. **Constellation Swarm Roles:**
   - `Krittika-Scout`: Issue discovery + `krittika-gate check-repo` screening.
   - `Krittika-Cartographer`: Minimal blast-radius isolation.
   - `Krittika-Repro`: Negative-proof failing test on base.
   - `Krittika-Forge`: Surgical patch implementation.
   - `Krittika-Shuddhi`: `krittika-gate audit-bundle` / `krittika verify` AST, proof, and template compliance.
   - `Krittika-Pariksha`: Adversarial edge-case & regression testing.
   - `Krittika-Sentinel`: PR status, CI checks, and review follow-up.
   - `Krittika-Ratchet`: Codifying maintainer feedback into permanent machine checks.
5. **Swarm Completion Gate:** Every `/swarm` worker MUST run `krittika-gate audit-bundle` (or `krittika verify`) before posting `[done]`.
