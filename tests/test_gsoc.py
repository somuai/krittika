"""Unit tests for the GSoC-only `krittika gsoc` subcommands and store."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from krittika.cli import main


def test_gsoc_target_enforces_two_slot_cap_and_allows_retire_or_override(tmp_path: Path, capsys) -> None:
    db_path = tmp_path / ".krittika" / "gsoc.db"

    rc1 = main(
        [
            "gsoc",
            "target",
            "--org",
            "python",
            "--repo",
            "python/cpython",
            "--ai-policy",
            "disclosure_required",
            "--gsoc-url",
            "https://summerofcode.withgoogle.com/programs/2027/organizations/python",
            "--gsoc-db",
            str(db_path),
        ]
    )
    assert rc1 == 0
    out1 = json.loads(capsys.readouterr().out)
    assert out1["saved"] is True
    assert out1["slot_usage"] == "1/2"

    # Updating an existing active target must not consume an extra slot.
    rc1_upd = main(
        [
            "gsoc",
            "target",
            "--org",
            "python",
            "--repo",
            "python/cpython",
            "--ai-policy",
            "allowed",
            "--gsoc-db",
            str(db_path),
        ]
    )
    assert rc1_upd == 0
    out1_upd = json.loads(capsys.readouterr().out)
    assert out1_upd["slot_usage"] == "1/2"
    assert out1_upd["target"]["ai_policy"] == "allowed"

    rc2 = main(
        [
            "gsoc",
            "target",
            "--org",
            "sympy",
            "--repo",
            "sympy/sympy",
            "--ai-policy",
            "allowed",
            "--gsoc-db",
            str(db_path),
        ]
    )
    assert rc2 == 0
    out2 = json.loads(capsys.readouterr().out)
    assert out2["slot_usage"] == "2/2"

    # 3rd active target fails closed without --override.
    rc3 = main(
        [
            "gsoc",
            "target",
            "--org",
            "llvm",
            "--repo",
            "llvm/llvm-project",
            "--ai-policy",
            "allowed",
            "--gsoc-db",
            str(db_path),
        ]
    )
    assert rc3 == 2
    out3 = json.loads(capsys.readouterr().out)
    assert out3["error"] == "gsoc_slot_cap_exceeded"

    # Retiring sympy/sympy frees slot 2/2 -> 1/2.
    rc_retire = main(
        [
            "gsoc",
            "target",
            "--org",
            "sympy",
            "--repo",
            "sympy/sympy",
            "--ai-policy",
            "allowed",
            "--retire",
            "--gsoc-db",
            str(db_path),
        ]
    )
    assert rc_retire == 0
    assert json.loads(capsys.readouterr().out)["slot_usage"] == "1/2"

    # Now llvm/llvm-project fits into 2/2.
    rc3_ok = main(
        [
            "gsoc",
            "target",
            "--org",
            "llvm",
            "--repo",
            "llvm/llvm-project",
            "--ai-policy",
            "allowed",
            "--gsoc-db",
            str(db_path),
        ]
    )
    assert rc3_ok == 0
    assert json.loads(capsys.readouterr().out)["slot_usage"] == "2/2"

    # --override allows a 3rd active target explicitly.
    rc_override = main(
        [
            "gsoc",
            "target",
            "--org",
            "godot",
            "--repo",
            "godotengine/godot",
            "--ai-policy",
            "allowed",
            "--override",
            "--gsoc-db",
            str(db_path),
        ]
    )
    assert rc_override == 0
    assert json.loads(capsys.readouterr().out)["slot_usage"] == "3/2"

    # Verify SQLite WAL mode is enabled.
    conn = sqlite3.connect(str(db_path))
    mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    conn.close()
    assert str(mode).lower() == "wal"


def test_gsoc_log_pr_and_status_readiness_score(tmp_path: Path, capsys) -> None:
    db_path = tmp_path / "gsoc.db"

    assert (
        main(
            [
                "gsoc",
                "target",
                "--org",
                "zulip",
                "--repo",
                "zulip/zulip",
                "--ai-policy",
                "disclosure_required",
                "--gsoc-db",
                str(db_path),
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert (
        main(
            [
                "gsoc",
                "log-pr",
                "--repo",
                "zulip/zulip",
                "--pr",
                "101",
                "--status",
                "open",
                "--mentor",
                "@timabbott",
                "--notes",
                "Initial draft",
                "--gsoc-db",
                str(db_path),
            ]
        )
        == 0
    )
    capsys.readouterr()

    # Transition PR 101 to merged with walkthrough verified.
    assert (
        main(
            [
                "gsoc",
                "log-pr",
                "--repo",
                "zulip/zulip",
                "--pr",
                "101",
                "--status",
                "merged",
                "--walkthrough-verified",
                "--gsoc-db",
                str(db_path),
            ]
        )
        == 0
    )
    log_out = json.loads(capsys.readouterr().out)
    assert log_out["logged"] is True
    assert log_out["pr"]["status"] == "merged"
    assert log_out["pr"]["mentor"] == "@timabbott"
    assert log_out["pr"]["walkthrough_verified"] is True

    # Log 2 more merged PRs to hit the 3-PR milestone.
    for pr_num in (102, 103):
        assert (
            main(
                [
                    "gsoc",
                    "log-pr",
                    "--repo",
                    "zulip/zulip",
                    "--pr",
                    str(pr_num),
                    "--status",
                    "merged",
                    "--gsoc-db",
                    str(db_path),
                ]
            )
            == 0
        )
        capsys.readouterr()

    assert main(["gsoc", "status", "--gsoc-db", str(db_path)]) == 0
    status_out = json.loads(capsys.readouterr().out)
    assert status_out["slot_usage"] == "1/2"
    assert len(status_out["targets"]) == 1
    t = status_out["targets"][0]
    assert t["repo"] == "zulip/zulip"
    assert t["merged_prs"] == 3
    assert t["pr_progress"] == "3/3"
    assert t["mentor_interactions"] == 1
    assert t["mentors"] == ["@timabbott"]
    assert t["ai_compliant"] is True
    assert t["walkthrough_verified"] is True
    assert t["readiness_score"] == 95  # 20 (disclosure_required) + 45 (3/3 PRs) + 15 (mentor) + 15 (wt)


def test_gsoc_check_readiness_fails_closed_and_passes_when_ready(tmp_path: Path, capsys) -> None:
    db_path = tmp_path / "gsoc.db"

    # Untargeted repo fails closed.
    rc_untargeted = main(["gsoc", "check-readiness", "--repo", "org/missing", "--gsoc-db", str(db_path)])
    assert rc_untargeted == 2
    assert json.loads(capsys.readouterr().out)["ready"] is False

    # Banned AI policy fails closed even with merged PR and walkthrough.
    main(
        [
            "gsoc",
            "target",
            "--org",
            "strict-org",
            "--repo",
            "strict-org/repo",
            "--ai-policy",
            "banned",
            "--walkthrough-verified",
            "--gsoc-db",
            str(db_path),
        ]
    )
    capsys.readouterr()
    main(
        [
            "gsoc",
            "log-pr",
            "--repo",
            "strict-org/repo",
            "--pr",
            "7",
            "--status",
            "merged",
            "--walkthrough-verified",
            "--gsoc-db",
            str(db_path),
        ]
    )
    capsys.readouterr()

    rc_banned = main(["gsoc", "check-readiness", "--repo", "strict-org/repo", "--gsoc-db", str(db_path)])
    assert rc_banned == 2
    banned_out = json.loads(capsys.readouterr().out)
    assert banned_out["ready"] is False
    assert any("ai_policy_banned" in b for b in banned_out["blockers"])

    # Allowed repo with 0 merged PRs and no walkthrough fails closed on both.
    main(
        [
            "gsoc",
            "target",
            "--org",
            "good-org",
            "--repo",
            "good-org/repo",
            "--ai-policy",
            "allowed",
            "--gsoc-db",
            str(db_path),
        ]
    )
    capsys.readouterr()
    main(
        [
            "gsoc",
            "log-pr",
            "--repo",
            "good-org/repo",
            "--pr",
            "1",
            "--status",
            "open",
            "--gsoc-db",
            str(db_path),
        ]
    )
    capsys.readouterr()

    rc_incomplete = main(["gsoc", "check-readiness", "--repo", "good-org/repo", "--gsoc-db", str(db_path)])
    assert rc_incomplete == 2
    inc_out = json.loads(capsys.readouterr().out)
    assert inc_out["ready"] is False
    assert any("insufficient_merged_prs" in b for b in inc_out["blockers"])
    assert any("missing_walkthrough" in b for b in inc_out["blockers"])

    # Merging PR 1 still fails without walkthrough, then passes with --walkthrough-file.
    main(
        [
            "gsoc",
            "log-pr",
            "--repo",
            "good-org/repo",
            "--pr",
            "1",
            "--status",
            "merged",
            "--gsoc-db",
            str(db_path),
        ]
    )
    capsys.readouterr()

    rc_no_wt = main(["gsoc", "check-readiness", "--repo", "good-org/repo", "--gsoc-db", str(db_path)])
    assert rc_no_wt == 2
    assert any("missing_walkthrough" in b for b in json.loads(capsys.readouterr().out)["blockers"])

    wt_file = tmp_path / "walkthrough.md"
    wt_file.write_text("Root cause: off-by-one in queue pop. Verified with unit test.", encoding="utf-8")
    rc_ready = main(
        [
            "gsoc",
            "check-readiness",
            "--repo",
            "good-org/repo",
            "--walkthrough-file",
            str(wt_file),
            "--gsoc-db",
            str(db_path),
        ]
    )
    assert rc_ready == 0
    ready_out = json.loads(capsys.readouterr().out)
    assert ready_out["ready"] is True
    assert ready_out["merged_prs"] == 1
    assert ready_out["walkthrough_verified"] is True


def test_krittika_gsoc_skill_exists() -> None:
    skill_path = Path(__file__).resolve().parent.parent / "skills" / "krittika-gsoc" / "SKILL.md"
    assert skill_path.is_file()
    text = skill_path.read_text(encoding="utf-8")
    assert "name: krittika-gsoc" in text
    assert "3 to 5" in text or "3-5" in text
    assert "check-readiness" in text
