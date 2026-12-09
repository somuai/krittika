"""CLI entrypoint for the Krittika proof-driven PR harness."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_MISSING_GATE_ERROR = "krittika-gate binary not found on PATH (or via --gate-bin / KRITTIKA_GATE_BIN)."


def _resolve_gate_bin(explicit: Optional[str] = None) -> Optional[str]:
    """Locate the krittika-gate executable."""
    if explicit:
        return explicit
    env_bin = os.environ.get("KRITTIKA_GATE_BIN")
    if env_bin:
        return env_bin
    return shutil.which("krittika-gate")


def _run_command(cmd: str, cwd: Path) -> Tuple[int, str]:
    """Execute a command without a shell and return (returncode, combined_output)."""
    parts = shlex.split(cmd)
    if not parts:
        return 2, "empty command"
    proc = subprocess.run(
        parts,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    combined = proc.stdout
    if proc.stderr:
        combined = f"{combined}\n{proc.stderr}" if combined else proc.stderr
    return proc.returncode, combined


def _run_gate(gate_bin: str, args: Sequence[str]) -> Tuple[int, Dict[str, Any]]:
    """Invoke krittika-gate with the given arguments and parse its JSON output."""
    proc = subprocess.run(
        [gate_bin, *args],
        capture_output=True,
        text=True,
        check=False,
    )
    raw = proc.stdout.strip()
    payload: Dict[str, Any]
    if raw:
        try:
            parsed = json.loads(raw)
            payload = parsed if isinstance(parsed, dict) else {"raw": parsed}
        except json.JSONDecodeError:
            payload = {"raw_stdout": raw}
    else:
        payload = {}
    if proc.stderr.strip():
        payload.setdefault("stderr", proc.stderr.strip())
    return proc.returncode, payload


def _run_prove(args: argparse.Namespace) -> int:
    """Capture Red-on-Base and Green-on-Patch logs and verify via krittika-gate check-proof."""
    repo_dir = args.repo_dir.resolve()
    base_log = args.base_log or (repo_dir / ".krittika" / "red.log")
    patch_log = args.patch_log or (repo_dir / ".krittika" / "green.log")
    base_log.parent.mkdir(parents=True, exist_ok=True)
    patch_log.parent.mkdir(parents=True, exist_ok=True)

    using_explicit_cmds = bool(args.base_cmd and args.patch_cmd)
    using_ref_mode = bool(args.base_ref and args.test_cmd)
    if not (using_explicit_cmds or using_ref_mode):
        print(
            json.dumps(
                {
                    "passed": False,
                    "error": "Provide either (--base-cmd and --patch-cmd) or (--base-ref and --test-cmd).",
                },
                indent=2,
            )
        )
        return 2

    if using_explicit_cmds:
        base_rc, base_out = _run_command(args.base_cmd, cwd=repo_dir)
        patch_rc, patch_out = _run_command(args.patch_cmd, cwd=repo_dir)
    else:
        with tempfile.TemporaryDirectory(prefix="krittika-base-") as tmp_dir:
            worktree_dir = Path(tmp_dir) / "worktree"
            add_proc = subprocess.run(
                ["git", "-C", str(repo_dir), "worktree", "add", "--detach", str(worktree_dir), args.base_ref],
                capture_output=True,
                text=True,
                check=False,
            )
            if add_proc.returncode != 0:
                print(
                    json.dumps(
                        {
                            "passed": False,
                            "error": f"git worktree add failed for ref '{args.base_ref}'",
                            "stderr": add_proc.stderr.strip(),
                        },
                        indent=2,
                    )
                )
                return 2
            try:
                base_rc, base_out = _run_command(args.test_cmd, cwd=worktree_dir)
            finally:
                subprocess.run(
                    ["git", "-C", str(repo_dir), "worktree", "remove", "--force", str(worktree_dir)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
        patch_rc, patch_out = _run_command(args.test_cmd, cwd=repo_dir)

    base_log.write_text(base_out, encoding="utf-8")
    patch_log.write_text(patch_out, encoding="utf-8")

    if base_rc == 0:
        print(
            json.dumps(
                {
                    "passed": False,
                    "error": "Base command exited 0; Krittika Law requires Red-on-Base failure.",
                    "base_returncode": base_rc,
                    "patch_returncode": patch_rc,
                    "base_log": str(base_log),
                    "patch_log": str(patch_log),
                },
                indent=2,
            )
        )
        return 2

    if patch_rc != 0:
        print(
            json.dumps(
                {
                    "passed": False,
                    "error": "Patch command exited non-zero; expected Green-on-Patch pass.",
                    "base_returncode": base_rc,
                    "patch_returncode": patch_rc,
                    "base_log": str(base_log),
                    "patch_log": str(patch_log),
                },
                indent=2,
            )
        )
        return 2

    gate_bin = _resolve_gate_bin(args.gate_bin)
    if not gate_bin:
        print(
            json.dumps(
                {
                    "passed": False,
                    "error": _MISSING_GATE_ERROR,
                    "base_log": str(base_log),
                    "patch_log": str(patch_log),
                },
                indent=2,
            )
        )
        return 2

    gate_args: List[str] = [
        "check-proof",
        "--red-log",
        str(base_log),
        "--green-log",
        str(patch_log),
    ]
    if args.allow_skipped:
        gate_args.append("--allow-skipped")

    gate_rc, gate_payload = _run_gate(gate_bin, gate_args)
    result = {
        "passed": gate_rc == 0,
        "base_returncode": base_rc,
        "patch_returncode": patch_rc,
        "base_log": str(base_log),
        "patch_log": str(patch_log),
        "check_proof": gate_payload,
    }
    print(json.dumps(result, indent=2))
    return 0 if gate_rc == 0 else 2


def _run_verify(args: argparse.Namespace) -> int:
    """Verify both diff anti-slop rules and Red->Green proof logs via krittika-gate."""
    gate_bin = _resolve_gate_bin(args.gate_bin)
    if not gate_bin:
        print(
            json.dumps(
                {
                    "passed": False,
                    "error": _MISSING_GATE_ERROR,
                },
                indent=2,
            )
        )
        return 2

    diff_args: List[str] = ["check-diff", "--diff-file", str(args.diff_file)]
    if args.repo_dir is not None:
        diff_args.extend(["--repo-dir", str(args.repo_dir)])
    if args.pr_body_file is not None:
        diff_args.extend(["--pr-body-file", str(args.pr_body_file)])
    if args.protect_workflows:
        diff_args.append("--protect-workflows")
    if args.protect_lockfiles:
        diff_args.append("--protect-lockfiles")

    proof_args: List[str] = [
        "check-proof",
        "--red-log",
        str(args.base_log),
        "--green-log",
        str(args.patch_log),
    ]
    if args.allow_skipped:
        proof_args.append("--allow-skipped")

    diff_rc, diff_payload = _run_gate(gate_bin, diff_args)
    proof_rc, proof_payload = _run_gate(gate_bin, proof_args)
    passed = diff_rc == 0 and proof_rc == 0

    print(
        json.dumps(
            {
                "passed": passed,
                "check_diff": diff_payload,
                "check_proof": proof_payload,
            },
            indent=2,
        )
    )
    return 0 if passed else 2


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the krittika CLI."""
    parser = argparse.ArgumentParser(
        prog="krittika",
        description="Proof-driven, anti-slop multi-agent harness for open-source PRs.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    prove_cmd = sub.add_parser(
        "prove",
        help="Capture Red-on-Base and Green-on-Patch logs and verify via krittika-gate check-proof.",
    )
    prove_cmd.add_argument("--base-cmd", default=None, help="Command to run on base (expected to fail).")
    prove_cmd.add_argument("--patch-cmd", default=None, help="Command to run on patch (expected to pass).")
    prove_cmd.add_argument("--base-ref", default=None, help="Git ref for detached base worktree.")
    prove_cmd.add_argument("--test-cmd", default=None, help="Test command to run on base-ref and HEAD.")
    prove_cmd.add_argument("--repo-dir", type=Path, default=Path("."), help="Repository root directory.")
    prove_cmd.add_argument("--base-log", type=Path, default=None, help="Output path for Red-on-Base log.")
    prove_cmd.add_argument("--patch-log", type=Path, default=None, help="Output path for Green-on-Patch log.")
    prove_cmd.add_argument("--allow-skipped", action="store_true", help="Allow skipped tests in green log.")
    prove_cmd.add_argument("--gate-bin", default=None, help="Path to krittika-gate executable.")

    verify_cmd = sub.add_parser(
        "verify",
        help="Run krittika-gate check-diff and check-proof on existing artifacts.",
    )
    verify_cmd.add_argument("--diff-file", type=Path, required=True, help="Unified diff file path.")
    verify_cmd.add_argument("--base-log", type=Path, required=True, help="Red-on-Base log file path.")
    verify_cmd.add_argument("--patch-log", type=Path, required=True, help="Green-on-Patch log file path.")
    verify_cmd.add_argument("--repo-dir", type=Path, default=None, help="Optional repo root directory.")
    verify_cmd.add_argument("--pr-body-file", type=Path, default=None, help="Optional PR body markdown file.")
    verify_cmd.add_argument("--protect-workflows", action="store_true", help="Block .github/workflows edits.")
    verify_cmd.add_argument("--protect-lockfiles", action="store_true", help="Block lockfile edits.")
    verify_cmd.add_argument("--allow-skipped", action="store_true", help="Allow skipped tests in green log.")
    verify_cmd.add_argument("--gate-bin", default=None, help="Path to krittika-gate executable.")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "prove":
        return _run_prove(args)
    if args.command == "verify":
        return _run_verify(args)
    return 1


if __name__ == "__main__":
    sys.exit(main())
