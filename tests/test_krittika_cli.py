"""Unit tests for the krittika CLI."""

from __future__ import annotations

import hashlib
import json
import stat
import subprocess
import sys
from pathlib import Path
from typing import List

from krittika.cli import main


def _write_fake_gate(
    tmp_path: Path,
    exit_code: int = 0,
    reject_audit_bundle: bool = False,
) -> Path:
    """Create a fake krittika-gate executable that records invocations and emits JSON."""
    log_file = tmp_path / "gate_calls.jsonl"
    script = tmp_path / "fake-krittika-gate"
    script.write_text(
        f"""#!{sys.executable}
import json
import sys
from pathlib import Path

log_path = Path({str(log_file)!r})
with log_path.open("a", encoding="utf-8") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\\n")

cmd = sys.argv[1] if len(sys.argv) > 1 else ""
if {reject_audit_bundle!r} and cmd == "audit-bundle":
    sys.stderr.write("krittika-gate: error: argument command: invalid choice: 'audit-bundle'\\n")
    sys.exit(2)

passed = {exit_code == 0!r}
print(json.dumps({{"command": cmd, "passed": passed}}))
sys.exit({exit_code})
""",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script


def _read_gate_calls(tmp_path: Path) -> List[List[str]]:
    log_file = tmp_path / "gate_calls.jsonl"
    if not log_file.exists():
        return []
    return [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_prove_with_base_and_patch_cmds_passes(tmp_path: Path, capsys) -> None:
    gate = _write_fake_gate(tmp_path, exit_code=0)
    base_log = tmp_path / "red.log"
    patch_log = tmp_path / "green.log"

    rc = main(
        [
            "prove",
            "--base-cmd",
            f"{sys.executable} -c 'import sys; print(\"FAILED test_bug\"); sys.exit(1)'",
            "--patch-cmd",
            f"{sys.executable} -c 'print(\"1 passed\")'",
            "--repo-dir",
            str(tmp_path),
            "--base-log",
            str(base_log),
            "--patch-log",
            str(patch_log),
            "--gate-bin",
            str(gate),
        ]
    )
    assert rc == 0
    assert "FAILED test_bug" in base_log.read_text(encoding="utf-8")
    assert "1 passed" in patch_log.read_text(encoding="utf-8")

    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is True
    assert out["base_returncode"] == 1
    assert out["patch_returncode"] == 0
    assert out["gate_mode"] == "audit-bundle"

    receipt_path = tmp_path / ".krittika" / "proof_receipt.json"
    assert receipt_path.exists()
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt == {
        "base_exit": 1,
        "base_sha": None,
        "diff_sha256": hashlib.sha256(b"").hexdigest(),
        "gate_mode": "audit-bundle",
        "head_sha": None,
        "passed": True,
        "patch_exit": 0,
    }

    calls = _read_gate_calls(tmp_path)
    assert len(calls) == 1
    assert calls[0][0] == "audit-bundle"
    assert "--red-log" in calls[0]
    assert str(base_log) in calls[0]
    assert "--green-log" in calls[0]
    assert str(patch_log) in calls[0]


def test_prove_fails_closed_when_base_cmd_passes(tmp_path: Path, capsys) -> None:
    gate = _write_fake_gate(tmp_path, exit_code=0)
    rc = main(
        [
            "prove",
            "--base-cmd",
            f"{sys.executable} -c 'print(\"unexpected pass\")'",
            "--patch-cmd",
            f"{sys.executable} -c 'print(\"1 passed\")'",
            "--repo-dir",
            str(tmp_path),
            "--gate-bin",
            str(gate),
        ]
    )
    assert rc == 2
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is False
    assert "Red-on-Base" in out["error"]
    assert _read_gate_calls(tmp_path) == []


def test_prove_fails_closed_when_patch_cmd_fails(tmp_path: Path, capsys) -> None:
    gate = _write_fake_gate(tmp_path, exit_code=0)
    rc = main(
        [
            "prove",
            "--base-cmd",
            f"{sys.executable} -c 'import sys; sys.exit(1)'",
            "--patch-cmd",
            f"{sys.executable} -c 'import sys; sys.exit(1)'",
            "--repo-dir",
            str(tmp_path),
            "--gate-bin",
            str(gate),
        ]
    )
    assert rc == 2
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is False
    assert "Green-on-Patch" in out["error"]
    assert _read_gate_calls(tmp_path) == []


def test_prove_with_base_ref_and_test_cmd_uses_worktree(tmp_path: Path, capsys) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True)

    target = repo / "app.py"
    target.write_text("VALUE = 0\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.py"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "base"], cwd=repo, check=True, capture_output=True)

    target.write_text("VALUE = 1\n", encoding="utf-8")
    gate = _write_fake_gate(tmp_path, exit_code=0)

    rc = main(
        [
            "prove",
            "--base-ref",
            "HEAD",
            "--test-cmd",
            f"{sys.executable} -c 'import app; assert app.VALUE == 1'",
            "--repo-dir",
            str(repo),
            "--base-log",
            str(tmp_path / "red.log"),
            "--patch-log",
            str(tmp_path / "green.log"),
            "--gate-bin",
            str(gate),
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is True
    assert out["base_returncode"] != 0
    assert out["patch_returncode"] == 0

    head_sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    diff_bytes = subprocess.check_output(["git", "-C", str(repo), "diff", "HEAD"])
    receipt_path = repo / ".krittika" / "proof_receipt.json"
    first_bytes = receipt_path.read_bytes()
    receipt = json.loads(first_bytes.decode("utf-8"))
    assert receipt["base_sha"] == head_sha
    assert receipt["head_sha"] == head_sha
    assert receipt["diff_sha256"] == hashlib.sha256(diff_bytes).hexdigest()
    assert receipt["base_exit"] == out["base_returncode"]
    assert receipt["patch_exit"] == 0

    rc2 = main(
        [
            "prove",
            "--base-ref",
            "HEAD",
            "--test-cmd",
            f"{sys.executable} -c 'import app; assert app.VALUE == 1'",
            "--repo-dir",
            str(repo),
            "--base-log",
            str(tmp_path / "red.log"),
            "--patch-log",
            str(tmp_path / "green.log"),
            "--gate-bin",
            str(gate),
        ]
    )
    assert rc2 == 0
    capsys.readouterr()
    assert receipt_path.read_bytes() == first_bytes


def test_verify_invokes_audit_bundle_and_writes_receipt(tmp_path: Path, capsys) -> None:
    gate = _write_fake_gate(tmp_path, exit_code=0)
    diff_file = tmp_path / "pr.diff"
    base_log = tmp_path / "red.log"
    patch_log = tmp_path / "green.log"
    diff_file.write_text("diff --git a/a.py b/a.py\n", encoding="utf-8")
    base_log.write_text("1 failed\n", encoding="utf-8")
    patch_log.write_text("1 passed\n", encoding="utf-8")

    rc = main(
        [
            "verify",
            "--diff-file",
            str(diff_file),
            "--base-log",
            str(base_log),
            "--patch-log",
            str(patch_log),
            "--repo-dir",
            str(tmp_path),
            "--protect-workflows",
            "--base-exit",
            "1",
            "--patch-exit",
            "0",
            "--gate-bin",
            str(gate),
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is True
    assert out["gate_mode"] == "audit-bundle"

    calls = _read_gate_calls(tmp_path)
    assert len(calls) == 1
    assert calls[0][0] == "audit-bundle"
    assert "--protect-workflows" in calls[0]
    assert "--red-log" in calls[0]
    assert "--green-log" in calls[0]

    receipt_path = tmp_path / ".krittika" / "proof_receipt.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["diff_sha256"] == hashlib.sha256(diff_file.read_bytes()).hexdigest()
    assert receipt["base_exit"] == 1
    assert receipt["patch_exit"] == 0
    assert receipt["passed"] is True


def test_verify_falls_back_to_check_diff_and_check_proof_on_older_gate(tmp_path: Path, capsys) -> None:
    gate = _write_fake_gate(tmp_path, exit_code=0, reject_audit_bundle=True)
    diff_file = tmp_path / "pr.diff"
    base_log = tmp_path / "red.log"
    patch_log = tmp_path / "green.log"
    diff_file.write_text("", encoding="utf-8")
    base_log.write_text("1 failed\n", encoding="utf-8")
    patch_log.write_text("1 passed\n", encoding="utf-8")

    rc = main(
        [
            "verify",
            "--diff-file",
            str(diff_file),
            "--base-log",
            str(base_log),
            "--patch-log",
            str(patch_log),
            "--repo-dir",
            str(tmp_path),
            "--protect-workflows",
            "--gate-bin",
            str(gate),
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is True
    assert out["gate_mode"] == "check-diff+check-proof"

    calls = _read_gate_calls(tmp_path)
    assert len(calls) == 3
    assert calls[0][0] == "audit-bundle"
    assert calls[1][0] == "check-diff"
    assert "--protect-workflows" in calls[1]
    assert calls[2] == ["check-proof", "--red-log", str(base_log), "--green-log", str(patch_log)]


def test_verify_fails_when_gate_returns_nonzero(tmp_path: Path, capsys) -> None:
    gate = _write_fake_gate(tmp_path, exit_code=2)
    diff_file = tmp_path / "pr.diff"
    base_log = tmp_path / "red.log"
    patch_log = tmp_path / "green.log"
    diff_file.write_text("", encoding="utf-8")
    base_log.write_text("", encoding="utf-8")
    patch_log.write_text("", encoding="utf-8")

    rc = main(
        [
            "verify",
            "--diff-file",
            str(diff_file),
            "--base-log",
            str(base_log),
            "--patch-log",
            str(patch_log),
            "--gate-bin",
            str(gate),
        ]
    )
    assert rc == 2
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is False
    assert out["gate_mode"] == "audit-bundle"
    assert len(_read_gate_calls(tmp_path)) == 1


def test_missing_gate_binary_fails_closed(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("PATH", "")
    monkeypatch.delenv("KRITTIKA_GATE_BIN", raising=False)
    diff_file = tmp_path / "pr.diff"
    base_log = tmp_path / "red.log"
    patch_log = tmp_path / "green.log"
    diff_file.write_text("", encoding="utf-8")
    base_log.write_text("1 failed\n", encoding="utf-8")
    patch_log.write_text("1 passed\n", encoding="utf-8")

    rc = main(
        [
            "verify",
            "--diff-file",
            str(diff_file),
            "--base-log",
            str(base_log),
            "--patch-log",
            str(patch_log),
        ]
    )
    assert rc == 2
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is False
    assert "krittika-gate" in out["error"]


def test_doctor_reports_healthy_and_missing_gate(tmp_path: Path, monkeypatch, capsys) -> None:
    gate = _write_fake_gate(tmp_path, exit_code=0)
    db_path = tmp_path / "ledger.db"
    rc_ok = main(["doctor", "--gate-bin", str(gate), "--ledger-db", str(db_path)])
    assert rc_ok == 0
    out_ok = json.loads(capsys.readouterr().out)
    assert out_ok["healthy"] is True
    assert out_ok["krittika_gate_ok"] is True
    assert out_ok["ledger_ok"] is True

    monkeypatch.setenv("PATH", "")
    monkeypatch.delenv("KRITTIKA_GATE_BIN", raising=False)
    rc_bad = main(["doctor", "--ledger-db", str(db_path)])
    assert rc_bad == 2
    out_bad = json.loads(capsys.readouterr().out)
    assert out_bad["healthy"] is False
    assert out_bad["krittika_gate_ok"] is False
    assert out_bad["remediation"] is not None
