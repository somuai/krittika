"""CLI entrypoint for the Krittika proof-driven PR harness."""

from __future__ import annotations

import argparse
import hashlib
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
    sibling = Path(sys.executable).resolve().parent / "krittika-gate"
    if sibling.is_file() and os.access(sibling, os.X_OK):
        return str(sibling)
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


def _sha256_bytes(data: bytes) -> str:
    """Return the lowercase SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def _git_rev_parse(repo_dir: Path, ref: str) -> Optional[str]:
    """Resolve a git ref to its full commit SHA, or None if unavailable."""
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", "--verify", ref],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    sha = proc.stdout.strip()
    return sha or None


def _git_diff_bytes(repo_dir: Path, base_ref: Optional[str]) -> bytes:
    """Return unified diff bytes against base_ref (or HEAD), or empty bytes if unavailable."""
    target_ref = base_ref or "HEAD"
    if _git_rev_parse(repo_dir, target_ref) is None:
        return b""
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), "diff", target_ref],
        capture_output=True,
        check=False,
    )
    return proc.stdout if proc.returncode == 0 else b""


def _is_unsupported_subcommand(payload: Dict[str, Any], subcommand: str) -> bool:
    """Return True if krittika-gate rejected subcommand as an older CLI without it."""
    stderr = str(payload.get("stderr", "")).lower()
    raw_stdout = str(payload.get("raw_stdout", "")).lower()
    combined = f"{stderr}\n{raw_stdout}"
    sub_lower = subcommand.lower()
    return (
        ("invalid choice" in combined and sub_lower in combined)
        or ("unrecognized arguments" in combined and sub_lower in combined)
        or ("unknown command" in combined and sub_lower in combined)
    )


def _run_audit_or_fallback(
    gate_bin: str,
    diff_file: Path,
    base_log: Path,
    patch_log: Path,
    repo_dir: Optional[Path] = None,
    pr_body_file: Optional[Path] = None,
    protect_workflows: bool = False,
    protect_lockfiles: bool = False,
    allow_skipped: bool = False,
) -> Tuple[int, str, Dict[str, Any]]:
    """Run krittika-gate audit-bundle, falling back to check-diff + check-proof on older gates."""
    audit_args: List[str] = [
        "audit-bundle",
        "--diff-file",
        str(diff_file),
        "--red-log",
        str(base_log),
        "--green-log",
        str(patch_log),
    ]
    if repo_dir is not None:
        audit_args.extend(["--repo-dir", str(repo_dir)])
    if pr_body_file is not None:
        audit_args.extend(["--pr-body-file", str(pr_body_file)])
    if protect_workflows:
        audit_args.append("--protect-workflows")
    if protect_lockfiles:
        audit_args.append("--protect-lockfiles")
    if allow_skipped:
        audit_args.append("--allow-skipped")

    audit_rc, audit_payload = _run_gate(gate_bin, audit_args)
    if audit_rc != 0 and _is_unsupported_subcommand(audit_payload, "audit-bundle"):
        diff_args: List[str] = ["check-diff", "--diff-file", str(diff_file)]
        if repo_dir is not None:
            diff_args.extend(["--repo-dir", str(repo_dir)])
        if pr_body_file is not None:
            diff_args.extend(["--pr-body-file", str(pr_body_file)])
        if protect_workflows:
            diff_args.append("--protect-workflows")
        if protect_lockfiles:
            diff_args.append("--protect-lockfiles")

        proof_args: List[str] = [
            "check-proof",
            "--red-log",
            str(base_log),
            "--green-log",
            str(patch_log),
        ]
        if allow_skipped:
            proof_args.append("--allow-skipped")

        diff_rc, diff_payload = _run_gate(gate_bin, diff_args)
        proof_rc, proof_payload = _run_gate(gate_bin, proof_args)
        passed = diff_rc == 0 and proof_rc == 0
        return (
            0 if passed else 2,
            "check-diff+check-proof",
            {"check_diff": diff_payload, "check_proof": proof_payload},
        )

    return (
        0 if audit_rc == 0 else 2,
        "audit-bundle",
        {"audit_bundle": audit_payload},
    )


def _write_proof_receipt(
    receipt_path: Path,
    base_sha: Optional[str],
    head_sha: Optional[str],
    diff_sha256: str,
    base_exit: Optional[int],
    patch_exit: Optional[int],
    passed: bool,
    gate_mode: str,
) -> Dict[str, Any]:
    """Write a deterministic proof_receipt.json binding git SHAs, diff hash, and exit codes."""
    receipt: Dict[str, Any] = {
        "base_exit": base_exit,
        "base_sha": base_sha,
        "diff_sha256": diff_sha256,
        "gate_mode": gate_mode,
        "head_sha": head_sha,
        "passed": passed,
        "patch_exit": patch_exit,
    }
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return receipt


def _run_prove(args: argparse.Namespace) -> int:
    """Capture Red-on-Base and Green-on-Patch logs, audit via krittika-gate, and write proof_receipt.json."""
    repo_dir = args.repo_dir.resolve()
    krittika_dir = repo_dir / ".krittika"
    base_log = args.base_log or (krittika_dir / "red.log")
    patch_log = args.patch_log or (krittika_dir / "green.log")
    diff_file = args.diff_file or (krittika_dir / "pr.diff")
    receipt_path = args.receipt or (krittika_dir / "proof_receipt.json")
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

    if args.diff_file is None:
        diff_file.parent.mkdir(parents=True, exist_ok=True)
        diff_bytes = _git_diff_bytes(repo_dir, args.base_ref)
        diff_file.write_bytes(diff_bytes)
    else:
        diff_bytes = diff_file.read_bytes()

    gate_rc, gate_mode, gate_payloads = _run_audit_or_fallback(
        gate_bin=gate_bin,
        diff_file=diff_file,
        base_log=base_log,
        patch_log=patch_log,
        repo_dir=repo_dir,
        pr_body_file=args.pr_body_file,
        protect_workflows=args.protect_workflows,
        protect_lockfiles=args.protect_lockfiles,
        allow_skipped=args.allow_skipped,
    )
    passed = gate_rc == 0
    base_sha = _git_rev_parse(repo_dir, args.base_ref or "HEAD")
    head_sha = _git_rev_parse(repo_dir, "HEAD")
    receipt = _write_proof_receipt(
        receipt_path=receipt_path,
        base_sha=base_sha,
        head_sha=head_sha,
        diff_sha256=_sha256_bytes(diff_bytes),
        base_exit=base_rc,
        patch_exit=patch_rc,
        passed=passed,
        gate_mode=gate_mode,
    )

    result: Dict[str, Any] = {
        "passed": passed,
        "base_returncode": base_rc,
        "patch_returncode": patch_rc,
        "base_log": str(base_log),
        "patch_log": str(patch_log),
        "diff_file": str(diff_file),
        "receipt_file": str(receipt_path),
        "proof_receipt": receipt,
        "gate_mode": gate_mode,
        **gate_payloads,
    }
    print(json.dumps(result, indent=2))
    return 0 if passed else 2


def _read_existing_exit_codes(receipt_path: Path) -> Tuple[Optional[int], Optional[int]]:
    """Read prior base_exit/patch_exit from an existing receipt if available."""
    if not receipt_path.exists():
        return None, None
    try:
        data = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None, None
    if not isinstance(data, dict):
        return None, None
    base_exit = data.get("base_exit")
    patch_exit = data.get("patch_exit")
    return (
        base_exit if isinstance(base_exit, int) and not isinstance(base_exit, bool) else None,
        patch_exit if isinstance(patch_exit, int) and not isinstance(patch_exit, bool) else None,
    )


def _run_verify(args: argparse.Namespace) -> int:
    """Verify diff and proof logs via krittika-gate audit-bundle (or fallback) and write receipt."""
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

    repo_dir = args.repo_dir.resolve() if args.repo_dir is not None else None
    receipt_path = args.receipt or (
        (repo_dir / ".krittika" / "proof_receipt.json")
        if repo_dir is not None
        else (args.diff_file.parent / "proof_receipt.json")
    )

    gate_rc, gate_mode, gate_payloads = _run_audit_or_fallback(
        gate_bin=gate_bin,
        diff_file=args.diff_file,
        base_log=args.base_log,
        patch_log=args.patch_log,
        repo_dir=repo_dir,
        pr_body_file=args.pr_body_file,
        protect_workflows=args.protect_workflows,
        protect_lockfiles=args.protect_lockfiles,
        allow_skipped=args.allow_skipped,
    )
    passed = gate_rc == 0

    prev_base_exit, prev_patch_exit = _read_existing_exit_codes(receipt_path)
    base_exit = args.base_exit if args.base_exit is not None else prev_base_exit
    patch_exit = args.patch_exit if args.patch_exit is not None else prev_patch_exit
    base_sha = _git_rev_parse(repo_dir, args.base_ref or "HEAD") if repo_dir is not None else None
    head_sha = _git_rev_parse(repo_dir, "HEAD") if repo_dir is not None else None
    diff_sha256 = _sha256_bytes(args.diff_file.read_bytes())

    receipt = _write_proof_receipt(
        receipt_path=receipt_path,
        base_sha=base_sha,
        head_sha=head_sha,
        diff_sha256=diff_sha256,
        base_exit=base_exit,
        patch_exit=patch_exit,
        passed=passed,
        gate_mode=gate_mode,
    )

    result: Dict[str, Any] = {
        "passed": passed,
        "receipt_file": str(receipt_path),
        "proof_receipt": receipt,
        "gate_mode": gate_mode,
        **gate_payloads,
    }
    print(json.dumps(result, indent=2))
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
        help="Capture Red-on-Base and Green-on-Patch logs, audit via krittika-gate, and write receipt.",
    )
    prove_cmd.add_argument("--base-cmd", default=None, help="Command to run on base (expected to fail).")
    prove_cmd.add_argument("--patch-cmd", default=None, help="Command to run on patch (expected to pass).")
    prove_cmd.add_argument("--base-ref", default=None, help="Git ref for detached base worktree.")
    prove_cmd.add_argument("--test-cmd", default=None, help="Test command to run on base-ref and HEAD.")
    prove_cmd.add_argument("--repo-dir", type=Path, default=Path("."), help="Repository root directory.")
    prove_cmd.add_argument("--base-log", type=Path, default=None, help="Output path for Red-on-Base log.")
    prove_cmd.add_argument("--patch-log", type=Path, default=None, help="Output path for Green-on-Patch log.")
    prove_cmd.add_argument("--diff-file", type=Path, default=None, help="Optional unified diff file path.")
    prove_cmd.add_argument("--pr-body-file", type=Path, default=None, help="Optional PR body markdown file.")
    prove_cmd.add_argument("--protect-workflows", action="store_true", help="Block .github/workflows edits.")
    prove_cmd.add_argument("--protect-lockfiles", action="store_true", help="Block lockfile edits.")
    prove_cmd.add_argument("--receipt", type=Path, default=None, help="Output path for proof_receipt.json.")
    prove_cmd.add_argument("--allow-skipped", action="store_true", help="Allow skipped tests in green log.")
    prove_cmd.add_argument("--gate-bin", default=None, help="Path to krittika-gate executable.")

    verify_cmd = sub.add_parser(
        "verify",
        help="Run krittika-gate audit-bundle (or check-diff + check-proof fallback) and write receipt.",
    )
    verify_cmd.add_argument("--diff-file", type=Path, required=True, help="Unified diff file path.")
    verify_cmd.add_argument("--base-log", type=Path, required=True, help="Red-on-Base log file path.")
    verify_cmd.add_argument("--patch-log", type=Path, required=True, help="Green-on-Patch log file path.")
    verify_cmd.add_argument("--repo-dir", type=Path, default=None, help="Optional repo root directory.")
    verify_cmd.add_argument("--base-ref", default=None, help="Optional git ref for base_sha resolution.")
    verify_cmd.add_argument("--pr-body-file", type=Path, default=None, help="Optional PR body markdown file.")
    verify_cmd.add_argument("--protect-workflows", action="store_true", help="Block .github/workflows edits.")
    verify_cmd.add_argument("--protect-lockfiles", action="store_true", help="Block lockfile edits.")
    verify_cmd.add_argument("--base-exit", type=int, default=None, help="Optional Red-on-Base exit code.")
    verify_cmd.add_argument("--patch-exit", type=int, default=None, help="Optional Green-on-Patch exit code.")
    verify_cmd.add_argument("--receipt", type=Path, default=None, help="Output path for proof_receipt.json.")
    verify_cmd.add_argument("--allow-skipped", action="store_true", help="Allow skipped tests in green log.")
    verify_cmd.add_argument("--gate-bin", default=None, help="Path to krittika-gate executable.")

    trace_cmd = sub.add_parser(
        "trace",
        help="Trace Python AST call-graph and repository references for a symbol.",
    )
    trace_cmd.add_argument("file", type=Path, help="Target Python file path.")
    trace_cmd.add_argument("symbol", help="Symbol name (e.g. func or Class.method) to trace.")
    trace_cmd.add_argument("--repo-dir", type=Path, default=Path("."), help="Repository root directory.")

    history_cmd = sub.add_parser(
        "history",
        help="Extract deterministic git commit and PR history for a file or symbol.",
    )
    history_cmd.add_argument("file", type=Path, help="Target file path.")
    history_cmd.add_argument("--symbol", default=None, help="Optional symbol filter via git log -S.")
    history_cmd.add_argument("--limit", type=int, default=10, help="Maximum number of commits to return.")
    history_cmd.add_argument(
        "--repo-dir", type=Path, default=None, help="Optional repository root directory."
    )

    arena_cmd = sub.add_parser(
        "arena",
        help="Evaluate candidate branches via prove + audit-bundle and select deterministic winner.",
    )
    arena_cmd.add_argument("--base-ref", required=True, help="Base git ref for Red-on-Base verification.")
    arena_cmd.add_argument("--test-cmd", required=True, help="Test command to run on base-ref and branches.")
    arena_cmd.add_argument("--branches", nargs="+", required=True, help="Candidate branch/ref names.")
    arena_cmd.add_argument("--repo-dir", type=Path, default=Path("."), help="Repository root directory.")
    arena_cmd.add_argument("--pr-body-file", type=Path, default=None, help="Optional PR body markdown file.")
    arena_cmd.add_argument("--protect-workflows", action="store_true", help="Block .github/workflows edits.")
    arena_cmd.add_argument("--protect-lockfiles", action="store_true", help="Block lockfile edits.")
    arena_cmd.add_argument("--allow-skipped", action="store_true", help="Allow skipped tests in green log.")
    arena_cmd.add_argument("--gate-bin", default=None, help="Path to krittika-gate executable.")

    pr_body_cmd = sub.add_parser(
        "pr-body",
        help="Generate a compliant PR markdown body with Red-on-Base -> Green-on-Patch and proof_sha256.",
    )
    pr_body_cmd.add_argument("--diff-file", type=Path, required=True, help="Unified diff file path.")
    pr_body_cmd.add_argument("--receipt", type=Path, default=None, help="Optional proof_receipt.json path.")
    pr_body_cmd.add_argument("--repo-dir", type=Path, default=Path("."), help="Repository root directory.")
    pr_body_cmd.add_argument("--output", type=Path, default=None, help="Optional output markdown file path.")

    scout_cmd = sub.add_parser(
        "scout",
        help="Discover, filter, and rank unassigned 0-competition OSS issues via krittika-gate check-repo.",
    )
    scout_cmd.add_argument("--repos", nargs="+", required=True, help="Target repos in owner/name format.")
    scout_cmd.add_argument("--author", default=None, help="GitHub username to enforce per-repo open-PR cap.")
    scout_cmd.add_argument("--limit", type=int, default=10, help="Max open issues to scan per repo.")
    scout_cmd.add_argument(
        "--max-open-prs-per-author", type=int, default=2, help="Skip repo if author has >= N open PRs."
    )
    scout_cmd.add_argument("--no-gate", action="store_true", help="Skip calling krittika-gate check-repo.")
    scout_cmd.add_argument("--gate-bin", default=None, help="Path to krittika-gate executable.")
    scout_cmd.add_argument("--allow-gpu", action="store_true", help="Do not reject GPU/CUDA-only issues.")
    scout_cmd.add_argument(
        "--allow-os-specific", action="store_true", help="Do not reject Windows-only issues."
    )
    scout_cmd.add_argument(
        "--ledger-db",
        type=Path,
        default=Path(".krittika/ledger.db"),
        help="Path to SQLite consistency ledger (default: .krittika/ledger.db).",
    )
    scout_cmd.add_argument(
        "--min-rate-limit",
        type=int,
        default=100,
        help="Fail closed when GitHub X-RateLimit-Remaining drops below N (default: 100).",
    )

    metrics_cmd = sub.add_parser(
        "metrics",
        help="Print 24h/30d throughput, merge rate, active claim, and circuit-breaker metrics.",
    )
    metrics_cmd.add_argument(
        "--ledger-db",
        type=Path,
        default=Path(".krittika/ledger.db"),
        help="Path to SQLite consistency ledger (default: .krittika/ledger.db).",
    )
    metrics_cmd.add_argument(
        "--reap-expired",
        action="store_true",
        help="Reap expired issue claim leases before reporting metrics.",
    )

    hooks_cmd = sub.add_parser(
        "install-hooks",
        help="Install a deterministic pre-push git hook that runs krittika-gate check-diff.",
    )
    hooks_cmd.add_argument("--repo-dir", type=Path, default=Path("."), help="Target git repository root.")
    hooks_cmd.add_argument("--base-ref", default="origin/main", help="Base ref for pre-push diff audit.")
    hooks_cmd.add_argument("--gate-bin", default=None, help="Path to krittika-gate executable.")

    blast_cmd = sub.add_parser(
        "blast-radius",
        help="Compute AST caller fanout and diff blast-radius budget (fails closed on breach).",
    )
    blast_cmd.add_argument("--repo-dir", type=Path, default=Path("."), help="Repository root directory.")
    blast_cmd.add_argument("--symbol", default=None, help="Target symbol name to measure caller fanout.")
    blast_cmd.add_argument("--diff-file", type=Path, default=None, help="Unified diff file to measure.")
    blast_cmd.add_argument("--max-callers", type=int, default=None, help="Max allowed caller references.")
    blast_cmd.add_argument("--max-files", type=int, default=None, help="Max allowed changed files.")
    blast_cmd.add_argument("--max-added-lines", type=int, default=None, help="Max allowed added lines.")
    blast_cmd.add_argument(
        "--ledger-db",
        type=Path,
        default=Path(".krittika/ledger.db"),
        help="Path to SQLite consistency ledger for saved profile defaults (default: .krittika/ledger.db).",
    )

    doctor_cmd = sub.add_parser(
        "doctor",
        help="Verify both krittika and krittika-gate, git, skills, and SQLite ledger health.",
    )
    doctor_cmd.add_argument("--gate-bin", default=None, help="Optional path to krittika-gate executable.")
    doctor_cmd.add_argument(
        "--ledger-db",
        type=Path,
        default=Path(".krittika/ledger.db"),
        help="Path to SQLite consistency ledger (default: .krittika/ledger.db).",
    )

    setup_cmd = sub.add_parser(
        "setup",
        help="Save or inspect critical startup onboarding preferences (budgets, perf, test cmd).",
    )
    setup_cmd.add_argument("--author", default=None, help="GitHub author handle.")
    setup_cmd.add_argument(
        "--max-files", type=int, default=None, help="Default max changed files budget (default: 4)."
    )
    setup_cmd.add_argument(
        "--max-added-lines",
        type=int,
        default=None,
        help="Default max added lines budget (default: 150).",
    )
    setup_cmd.add_argument(
        "--max-callers", type=int, default=None, help="Default max AST caller fanout (default: 20)."
    )
    setup_cmd.add_argument(
        "--perf-budget",
        default=None,
        help="Performance/latency constraint for patches (default: no-blocking-io-in-hot-path).",
    )
    setup_cmd.add_argument("--test-cmd", default=None, help="Default regression test command.")
    setup_cmd.add_argument(
        "--merge",
        action="store_true",
        help="Merge provided flags into existing profile instead of overwriting unset fields (default).",
    )
    setup_cmd.add_argument(
        "--replace",
        action="store_true",
        help="Replace existing profile with defaults plus provided flags instead of merging.",
    )
    setup_cmd.add_argument("--show", action="store_true", help="Show saved onboarding profile & feedback.")
    setup_cmd.add_argument(
        "--ledger-db",
        type=Path,
        default=Path(".krittika/ledger.db"),
        help="Path to SQLite consistency ledger (default: .krittika/ledger.db).",
    )

    fb_cmd = sub.add_parser(
        "feedback",
        help="Record user feedback (rating, outcome, lesson) to continuously improve future runs.",
    )
    fb_cmd.add_argument("--rating", type=int, required=True, help="Quality rating from 1 to 5.")
    fb_cmd.add_argument(
        "--outcome",
        required=True,
        choices=["accepted", "revised", "rejected"],
        help="Outcome of the PR/task.",
    )
    fb_cmd.add_argument("--lesson", required=True, help="Actionable lesson to apply on future runs.")
    fb_cmd.add_argument("--repo", default=None, help="Optional owner/name repository.")
    fb_cmd.add_argument("--pr-number", type=int, default=None, help="Optional PR number.")
    fb_cmd.add_argument(
        "--ledger-db",
        type=Path,
        default=Path(".krittika/ledger.db"),
        help="Path to SQLite consistency ledger (default: .krittika/ledger.db).",
    )

    guidelines_cmd = sub.add_parser(
        "guidelines",
        help="Inspect repo CONTRIBUTING.md, AGENTS.md, and PR templates (fails closed on external-PR bans).",
    )
    guidelines_cmd.add_argument("--repo-dir", type=Path, default=Path("."), help="Target repository root.")
    guidelines_cmd.add_argument(
        "--include-snippets", action="store_true", help="Include leading guideline text snippets in output."
    )

    from krittika.gsoc import register_gsoc_parser
    from krittika.intake import register_intake_parser

    register_gsoc_parser(sub)
    register_intake_parser(sub)

    return parser


_DEFAULT_SETUP_PROFILE: dict[str, Any] = {
    "author": None,
    "max_files": 4,
    "max_added_lines": 150,
    "max_callers": 20,
    "perf_budget": "no-blocking-io-in-hot-path",
    "test_cmd": None,
}


def _run_doctor(args: argparse.Namespace) -> int:
    """Verify krittika, krittika-gate, git, installed skills, and SQLite ledger health."""
    gate_bin = _resolve_gate_bin(args.gate_bin)
    gate_ok = False
    if gate_bin:
        proc = subprocess.run([gate_bin, "--help"], capture_output=True, text=True, check=False)
        gate_ok = proc.returncode == 0

    git_bin = shutil.which("git")
    skills_root = Path.home() / ".agents" / "skills"
    installed_skills = (
        sorted(p.name for p in skills_root.glob("krittika*") if (p / "SKILL.md").is_file())
        if skills_root.is_dir()
        else []
    )

    ledger_ok = False
    feedback_summary: Optional[dict[str, Any]] = None
    try:
        from krittika.ledger import KrittikaLedger

        with KrittikaLedger(args.ledger_db) as ledger:
            ledger.get_metrics()
            feedback_summary = ledger.get_feedback_summary(limit=5)
        ledger_ok = True
    except Exception:
        ledger_ok = False

    healthy = bool(gate_ok and git_bin and ledger_ok)
    payload = {
        "healthy": healthy,
        "krittika_bin": sys.executable,
        "krittika_gate_bin": gate_bin,
        "krittika_gate_ok": gate_ok,
        "git_ok": bool(git_bin),
        "ledger_ok": ledger_ok,
        "installed_skills_count": len(installed_skills),
        "installed_skills": installed_skills,
        "feedback_summary": feedback_summary,
        "tuning_suggestions": feedback_summary["tuning_suggestions"] if feedback_summary else [],
        "remediation": (
            None if healthy else "Run: uv tool install --force git+https://github.com/somuai/krittika.git"
        ),
    }
    print(json.dumps(payload, indent=2))
    return 0 if healthy else 2


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "prove":
        return _run_prove(args)
    if args.command == "verify":
        return _run_verify(args)
    if args.command == "trace":
        from krittika.trace import run_trace

        return run_trace(args)
    if args.command == "history":
        from krittika.history import run_history

        return run_history(args)
    if args.command == "arena":
        from krittika.arena import run_arena

        return run_arena(args)
    if args.command == "pr-body":
        from krittika.pr_body import run_pr_body

        return run_pr_body(args)
    if args.command == "scout":
        from krittika.ledger import RateLimitExceededError
        from krittika.scout import scout_repos

        gate_bin = _resolve_gate_bin(args.gate_bin) or "krittika-gate"
        try:
            res = scout_repos(
                args.repos,
                author=args.author,
                limit_per_repo=args.limit,
                max_open_prs_per_author=args.max_open_prs_per_author,
                run_gate=not args.no_gate,
                gate_bin=gate_bin,
                allow_gpu=args.allow_gpu,
                allow_os_specific=args.allow_os_specific,
                ledger_db=args.ledger_db,
                min_rate_limit=args.min_rate_limit,
            )
        except RateLimitExceededError as exc:
            print(json.dumps({"error": "rate_limit_exceeded", "detail": str(exc)}), file=sys.stderr)
            return 1
        print(json.dumps(res, indent=2))
        return 0
    if args.command == "metrics":
        from krittika.ledger import KrittikaLedger

        with KrittikaLedger(args.ledger_db) as ledger:
            reaped = ledger.reap_expired_claims() if args.reap_expired else 0
            payload = ledger.get_metrics()
            if args.reap_expired:
                payload["reaped_claims"] = reaped
        print(json.dumps(payload, indent=2))
        return 0
    if args.command == "install-hooks":
        repo_dir = args.repo_dir.resolve()
        hooks_dir = repo_dir / ".git" / "hooks"
        if not hooks_dir.is_dir():
            print(json.dumps({"error": f"Not a git repository: {repo_dir}"}), file=sys.stderr)
            return 2
        gate_bin = _resolve_gate_bin(args.gate_bin) or "krittika-gate"
        hook_path = hooks_dir / "pre-push"
        hook_script = (
            "#!/usr/bin/env sh\n"
            "set -eu\n"
            f'BASE_REF="${{KRITTIKA_BASE_REF:-{args.base_ref}}}"\n'
            'DIFF_FILE="$(mktemp)"\n'
            "trap 'rm -f \"$DIFF_FILE\"' EXIT\n"
            'git diff "${BASE_REF}...HEAD" > "$DIFF_FILE"\n'
            'if [ -s "$DIFF_FILE" ]; then\n'
            f'  "{gate_bin}" check-diff --diff-file "$DIFF_FILE" --repo-dir .\n'
            "fi\n"
        )
        hook_path.write_text(hook_script, encoding="utf-8")
        hook_path.chmod(0o755)
        print(json.dumps({"installed": str(hook_path), "gate_bin": gate_bin, "base_ref": args.base_ref}))
        return 0
    if args.command == "blast-radius":
        from krittika.blast_radius import run_blast_radius
        from krittika.ledger import KrittikaLedger

        if any(getattr(args, k) is None for k in ("max_callers", "max_files", "max_added_lines")):
            db_path = args.ledger_db
            if not db_path.exists() and db_path == Path(".krittika/ledger.db"):
                candidate = args.repo_dir / ".krittika/ledger.db"
                if candidate.exists():
                    db_path = candidate
            if db_path.exists():
                with KrittikaLedger(db_path) as ledger:
                    profile = ledger.get_profile() or {}
                if args.max_callers is None and profile.get("max_callers") is not None:
                    args.max_callers = int(profile["max_callers"])
                if args.max_files is None and profile.get("max_files") is not None:
                    args.max_files = int(profile["max_files"])
                if args.max_added_lines is None and profile.get("max_added_lines") is not None:
                    args.max_added_lines = int(profile["max_added_lines"])

        return run_blast_radius(args)
    if args.command == "doctor":
        return _run_doctor(args)
    if args.command == "setup":
        from krittika.ledger import KrittikaLedger

        with KrittikaLedger(args.ledger_db) as ledger:
            if args.show:
                profile = ledger.get_profile()
                lessons = ledger.list_feedback(limit=5)
                feedback_summary = ledger.get_feedback_summary(limit=5)
                print(
                    json.dumps(
                        {
                            "profile": profile,
                            "recent_feedback": lessons,
                            "feedback_summary": feedback_summary,
                            "tuning_suggestions": feedback_summary["tuning_suggestions"],
                        },
                        indent=2,
                    )
                )
                return 0 if profile is not None else 2
            existing = {} if getattr(args, "replace", False) else (ledger.get_profile() or {})
            profile = {**_DEFAULT_SETUP_PROFILE, **existing}
            for key in ("author", "max_files", "max_added_lines", "max_callers", "perf_budget", "test_cmd"):
                val = getattr(args, key)
                if val is not None:
                    profile[key] = val
            ledger.save_profile(profile)
            print(json.dumps({"saved": True, "profile": profile}, indent=2))
            return 0
    if args.command == "feedback":
        from krittika.ledger import KrittikaLedger

        with KrittikaLedger(args.ledger_db) as ledger:
            ledger.record_feedback(
                rating=args.rating,
                outcome=args.outcome,
                lesson=args.lesson,
                repo=args.repo,
                pr_number=args.pr_number,
            )
            print(json.dumps({"recorded": True, "recent_feedback": ledger.list_feedback(limit=3)}, indent=2))
            return 0
    if args.command == "guidelines":
        from krittika.guidelines import run_guidelines

        return run_guidelines(args)
    if args.command == "gsoc":
        from krittika.gsoc import run_gsoc

        return run_gsoc(args)
    if args.command == "intake":
        from krittika.intake import run_intake_command

        return run_intake_command(args)
    return 1


if __name__ == "__main__":
    sys.exit(main())
