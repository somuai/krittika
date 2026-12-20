"""Tests for deterministic krittika blast-radius budget gate."""

from __future__ import annotations

from pathlib import Path

from krittika.cli import main


def test_blast_radius_passes_and_fails_on_budget(tmp_path: Path, capsys) -> None:
    src = tmp_path / "app.py"
    src.write_text(
        "def target(x):\n"
        "    return x + 1\n\n"
        "def caller_one():\n"
        "    return target(1)\n\n"
        "def caller_two():\n"
        "    return target(2)\n",
        encoding="utf-8",
    )
    diff_file = tmp_path / "pr.diff"
    diff_file.write_text(
        "diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1,2 +1,3 @@\n+# line 1\n+# line 2\n",
        encoding="utf-8",
    )

    rc_ok = main(
        [
            "blast-radius",
            "--repo-dir",
            str(tmp_path),
            "--symbol",
            "target",
            "--diff-file",
            str(diff_file),
            "--max-callers",
            "5",
            "--max-files",
            "2",
            "--max-added-lines",
            "5",
        ]
    )
    assert rc_ok == 0
    capsys.readouterr()

    rc_fail = main(
        [
            "blast-radius",
            "--repo-dir",
            str(tmp_path),
            "--symbol",
            "target",
            "--diff-file",
            str(diff_file),
            "--max-callers",
            "1",
            "--max-added-lines",
            "1",
        ]
    )
    assert rc_fail == 2


def test_blast_radius_reads_merged_setup_profile_defaults(tmp_path: Path, capsys) -> None:
    import json

    src = tmp_path / "app.py"
    src.write_text(
        "def target(x):\n"
        "    return x + 1\n\n"
        "def caller_one():\n"
        "    return target(1)\n\n"
        "def caller_two():\n"
        "    return target(2)\n",
        encoding="utf-8",
    )
    diff_file = tmp_path / "pr.diff"
    diff_file.write_text(
        "diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1,2 +1,3 @@\n+# line 1\n+# line 2\n",
        encoding="utf-8",
    )
    db_path = tmp_path / "ledger.db"

    assert (
        main(
            [
                "setup",
                "--author",
                "somuai",
                "--max-files",
                "1",
                "--max-added-lines",
                "1",
                "--max-callers",
                "10",
                "--ledger-db",
                str(db_path),
            ]
        )
        == 0
    )
    capsys.readouterr()

    # Merge only --max-callers; max_files and max_added_lines must be preserved.
    assert main(["setup", "--max-callers", "5", "--ledger-db", str(db_path)]) == 0
    merged = json.loads(capsys.readouterr().out)["profile"]
    assert merged["author"] == "somuai"
    assert merged["max_files"] == 1
    assert merged["max_added_lines"] == 1
    assert merged["max_callers"] == 5

    # Omitting budget flags on blast-radius should apply saved profile defaults (fails on added_lines 2 > 1).
    rc_saved_fail = main(
        [
            "blast-radius",
            "--repo-dir",
            str(tmp_path),
            "--symbol",
            "target",
            "--diff-file",
            str(diff_file),
            "--ledger-db",
            str(db_path),
        ]
    )
    assert rc_saved_fail == 2
    out_fail = json.loads(capsys.readouterr().out)
    assert out_fail["budget_passed"] is False
    assert any("max_added_lines 1" in v for v in out_fail["violations"])

    # Explicit CLI flag overrides saved profile default while keeping other saved defaults.
    rc_override_ok = main(
        [
            "blast-radius",
            "--repo-dir",
            str(tmp_path),
            "--symbol",
            "target",
            "--diff-file",
            str(diff_file),
            "--max-added-lines",
            "2",
            "--ledger-db",
            str(db_path),
        ]
    )
    assert rc_override_ok == 0


def test_plugin_manifests_register_all_skills() -> None:
    import json

    repo_root = Path(__file__).resolve().parents[1]
    expected = {
        f"./skills/{p.name}"
        for p in (repo_root / "skills").iterdir()
        if p.is_dir() and (p / "SKILL.md").exists()
    }
    assert len(expected) == 16
    for rel in (".claude-plugin/plugin.json", ".cursor-plugin/plugin.json"):
        manifest = json.loads((repo_root / rel).read_text(encoding="utf-8"))
        assert set(manifest["skills"]) == expected
