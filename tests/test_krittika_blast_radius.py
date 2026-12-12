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
