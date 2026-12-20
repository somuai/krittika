"""Tests for L6 yap-to-spec intake and agent prompt compiler (`krittika.intake`)."""

from __future__ import annotations

import json
from pathlib import Path

from krittika.cli import main as krittika_main
from krittika.intake import (
    parse_answers,
    render_agent_prompt,
    render_spec_markdown,
    structure_user_yap,
)


def test_structure_user_yap_normalizes_terms_and_flags_contradictions() -> None:
    yap = (
        "Um, basically I want to build a really fast MVP app with login with google "
        "and you know don't lose data if it crashes, stop people spamming it, and "
        "handle everything in real-time plus a nightly batch job."
    )
    spec = structure_user_yap(yap, mode="app")
    canonical = {g.canonical_term for g in spec.glossary}
    assert "p95/p99 latency SLO" in canonical
    assert "OAuth 2.0 / OIDC authentication & session lifecycle" in canonical
    assert "durability / WAL / crash recovery" in canonical
    assert "rate limiting & backpressure" in canonical
    assert "real-time vs. batch processing" in spec.contradictions
    assert "minimal MVP vs. full enterprise scope" in spec.contradictions
    assert any(q.severity == "blocker" for q in spec.open_questions)
    assert "STOP: Unresolved BLOCKER questions remain" in render_agent_prompt(spec)


def test_pass_two_answers_lock_spec_and_emit_execute_prompt() -> None:
    yap = "I want to build a small invoice tracker for freelancers with Postgres tables."
    answers = {
        "problem_and_outcome": "Freelancers send invoices in under 60s and track paid status.",
        "non_goals": "No multi-currency, no payroll, no mobile native app in v1.",
        "data_and_contracts": "PostgreSQL tables: users, invoices(id, user_id, amount_cents, status).",
        "non_functional_slos": "Under 20 RPS, p95 latency under 200ms, single Postgres instance.",
        "failure_modes": "Idempotency key on invoice creation; fail closed with 503 on DB timeout.",
        "security_auth": "OIDC session cookie with server-side user_id scoping on every query.",
        "verification_rollout": "pytest + ruff + krittika-gate check-diff; revert migration to roll back.",
    }
    spec = structure_user_yap(yap, mode="app", answers=answers)
    assert not any(q.severity == "blocker" for q in spec.open_questions)
    prompt = render_agent_prompt(spec)
    assert "EXECUTE: Specification is locked." in prompt
    md = render_spec_markdown(spec)
    assert "## 8. Out of Scope (Non-Goals)" in md
    assert "No multi-currency" in md


def test_parse_answers_supports_text_and_json() -> None:
    parsed_txt = parse_answers("Q1: Cut deploy time in half\nQ2: No billing in v1\n  still same line")
    assert parsed_txt["Q1"] == "Cut deploy time in half"
    assert parsed_txt["Q2"] == "No billing in v1 still same line"
    parsed_json = parse_answers('{"Q1": "Ship CLI first"}')
    assert parsed_json == {"Q1": "Ship CLI first"}


def test_cli_intake_strict_exit_codes_and_output_files(tmp_path: Path, capsys) -> None:
    out_dir = tmp_path / "spec"
    code = krittika_main(["intake", "--text", "Make a fast tool", "--out-dir", str(out_dir), "--strict"])
    assert code == 2
    assert (out_dir / "spec.json").is_file()
    assert (out_dir / "spec.md").is_file()
    assert (out_dir / "tasks.md").is_file()
    assert (out_dir / "agent_prompt.md").is_file()
    payload = json.loads(capsys.readouterr().out)
    assert payload["mode"] == "app"
    assert len(payload["open_questions"]) >= 5
    assert len(payload["spec_sha256"]) == 64
    assert any("SHALL" in ac for ac in payload["acceptance_criteria"])
    assert len(payload["tasks"]) == 4

    answers_file = tmp_path / "answers.json"
    answers_file.write_text(
        json.dumps(
            {
                "problem_and_outcome": "CLI parses logs in under 100ms for local devs.",
                "non_goals": "No web UI or cloud sync in v1.",
                "data_and_contracts": "Reads NDJSON lines from stdin, emits summary JSON.",
                "non_functional_slos": "Processes 100k lines in under 1s using O(1) memory.",
                "failure_modes": "Skip malformed JSON lines and increment error counter.",
                "security_auth": "Local CLI only; no network calls or secret storage.",
                "verification_rollout": "pytest tests/test_cli.py + krittika-gate check-diff.",
                "quantify_ambiguity": "fast means p95 under 100ms per 10k lines.",
            }
        ),
        encoding="utf-8",
    )
    code2 = krittika_main(
        [
            "intake",
            "--text",
            "Make a fast tool",
            "--answers-file",
            str(answers_file),
            "--out-dir",
            str(out_dir),
            "--repo-dir",
            str(tmp_path),
            "--strict",
        ]
    )
    assert code2 == 0
    locked = json.loads(capsys.readouterr().out)
    assert locked["repo_context"]["change_mode"] == "brownfield"
    assert locked["requirement_ids"]


def test_brownfield_repo_context_detection(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("Follow strict typing.\n", encoding="utf-8")
    (tmp_path / "src").mkdir()
    spec = structure_user_yap("Add CSV export endpoint.", repo_dir=tmp_path)
    assert spec.repo_context is not None
    assert spec.repo_context.change_mode == "brownfield"
    assert "python" in spec.repo_context.languages
    assert "pytest" in spec.repo_context.test_runners
    assert "AGENTS.md" in spec.repo_context.constitution_files
    assert "Brownfield Repository Context" in render_agent_prompt(spec)
