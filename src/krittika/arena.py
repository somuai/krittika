"""Multi-branch candidate evaluator and scorer for krittika arena."""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _count_diff_stats(diff_text: str) -> Tuple[int, int]:
    """Return (files_changed, added_lines) from unified diff text."""
    files_changed = 0
    added_lines = 0
    in_hunk = False
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            files_changed += 1
            in_hunk = False
        elif line.startswith("@@ "):
            in_hunk = True
        elif in_hunk and line.startswith("+") and not line.startswith("+++"):
            added_lines += 1
    return files_changed, added_lines


def _extract_gate_metrics(
    gate_payloads: Dict[str, Any],
    diff_text: str,
) -> Tuple[int, int, Optional[str], Optional[str]]:
    """Extract (files_changed, added_lines, proof_sha256, bundle_sha256) from gate output."""
    audit = gate_payloads.get("audit_bundle")
    if isinstance(audit, dict):
        diff_info = audit.get("diff") if isinstance(audit.get("diff"), dict) else {}
        proof_info = audit.get("proof") if isinstance(audit.get("proof"), dict) else {}
        files_changed = diff_info.get("files_changed")
        added_lines = diff_info.get("added_lines")
        if not isinstance(files_changed, int) or not isinstance(added_lines, int):
            files_changed, added_lines = _count_diff_stats(diff_text)
        proof_sha = proof_info.get("proof_sha256")
        bundle_sha = audit.get("bundle_sha256")
        return (
            files_changed,
            added_lines,
            proof_sha if isinstance(proof_sha, str) else None,
            bundle_sha if isinstance(bundle_sha, str) else None,
        )

    files_changed, added_lines = _count_diff_stats(diff_text)
    check_diff = gate_payloads.get("check_diff")
    if isinstance(check_diff, dict):
        fc = check_diff.get("files_changed")
        al = check_diff.get("added_lines")
        if isinstance(fc, int) and isinstance(al, int):
            files_changed, added_lines = fc, al
    check_proof = gate_payloads.get("check_proof")
    proof_sha = check_proof.get("proof_sha256") if isinstance(check_proof, dict) else None
    return (
        files_changed,
        added_lines,
        proof_sha if isinstance(proof_sha, str) else None,
        None,
    )


def _run_in_worktree(repo_dir: Path, ref: str, cmd: str) -> Tuple[Optional[int], str, Optional[str]]:
    """Run cmd in a detached temporary worktree for ref, returning (rc, output, error)."""
    from krittika.cli import _run_command

    with tempfile.TemporaryDirectory(prefix="krittika-arena-wt-") as tmp_dir:
        wt_dir = Path(tmp_dir) / "worktree"
        add_proc = subprocess.run(
            ["git", "-C", str(repo_dir), "worktree", "add", "--detach", str(wt_dir), ref],
            capture_output=True,
            text=True,
            check=False,
        )
        if add_proc.returncode != 0:
            return None, "", add_proc.stderr.strip() or f"git worktree add failed for '{ref}'"
        try:
            rc, out = _run_command(cmd, cwd=wt_dir)
            return rc, out, None
        finally:
            subprocess.run(
                ["git", "-C", str(repo_dir), "worktree", "remove", "--force", str(wt_dir)],
                capture_output=True,
                text=True,
                check=False,
            )


def run_arena(args: argparse.Namespace) -> int:
    """Execute `krittika arena` to evaluate candidate branches and pick a deterministic winner."""
    from krittika.cli import (
        _MISSING_GATE_ERROR,
        _git_rev_parse,
        _resolve_gate_bin,
        _run_audit_or_fallback,
        _run_command,
    )

    repo_dir = args.repo_dir.resolve()
    gate_bin = _resolve_gate_bin(args.gate_bin)
    if not gate_bin:
        print(json.dumps({"passed": False, "winner": None, "error": _MISSING_GATE_ERROR}, indent=2))
        return 2

    base_sha = _git_rev_parse(repo_dir, args.base_ref)
    if base_sha is None:
        print(
            json.dumps(
                {
                    "passed": False,
                    "winner": None,
                    "error": f"Base ref '{args.base_ref}' could not be resolved.",
                },
                indent=2,
            )
        )
        return 2

    base_rc, base_out, base_err = _run_in_worktree(repo_dir, args.base_ref, args.test_cmd)
    if base_err is not None or base_rc is None:
        print(
            json.dumps(
                {
                    "passed": False,
                    "winner": None,
                    "error": base_err or "Failed to run base_ref worktree.",
                },
                indent=2,
            )
        )
        return 2

    if base_rc == 0:
        print(
            json.dumps(
                {
                    "passed": False,
                    "winner": None,
                    "base_returncode": base_rc,
                    "error": "Base command exited 0; Krittika Law requires Red-on-Base failure.",
                },
                indent=2,
            )
        )
        return 2

    scorecard: List[Dict[str, Any]] = []
    for branch in args.branches:
        branch_sha = _git_rev_parse(repo_dir, branch)
        if branch_sha is None:
            scorecard.append(
                {
                    "branch": branch,
                    "passed": False,
                    "score": None,
                    "files_changed": 0,
                    "added_lines": 0,
                    "gate_mode": None,
                    "proof_sha256": None,
                    "bundle_sha256": None,
                    "error": f"Branch '{branch}' could not be resolved.",
                }
            )
            continue

        with tempfile.TemporaryDirectory(prefix="krittika-arena-cand-") as tmp_dir:
            tmp_path = Path(tmp_dir)
            wt_dir = tmp_path / "worktree"
            add_proc = subprocess.run(
                ["git", "-C", str(repo_dir), "worktree", "add", "--detach", str(wt_dir), branch],
                capture_output=True,
                text=True,
                check=False,
            )
            if add_proc.returncode != 0:
                scorecard.append(
                    {
                        "branch": branch,
                        "passed": False,
                        "score": None,
                        "files_changed": 0,
                        "added_lines": 0,
                        "gate_mode": None,
                        "proof_sha256": None,
                        "bundle_sha256": None,
                        "error": add_proc.stderr.strip() or f"git worktree add failed for '{branch}'",
                    }
                )
                continue

            try:
                patch_rc, patch_out = _run_command(args.test_cmd, cwd=wt_dir)
                diff_proc = subprocess.run(
                    ["git", "-C", str(repo_dir), "diff", base_sha, branch_sha],
                    capture_output=True,
                    check=False,
                )
                diff_bytes = diff_proc.stdout if diff_proc.returncode == 0 else b""
                diff_text = diff_bytes.decode("utf-8", errors="replace")

                if patch_rc != 0:
                    fc, al = _count_diff_stats(diff_text)
                    scorecard.append(
                        {
                            "branch": branch,
                            "passed": False,
                            "score": None,
                            "files_changed": fc,
                            "added_lines": al,
                            "gate_mode": None,
                            "proof_sha256": None,
                            "bundle_sha256": None,
                            "error": f"Patch command exited {patch_rc}; expected Green-on-Patch pass.",
                        }
                    )
                    continue

                red_log = tmp_path / "red.log"
                green_log = tmp_path / "green.log"
                diff_file = tmp_path / "candidate.diff"
                red_log.write_text(base_out, encoding="utf-8")
                green_log.write_text(patch_out, encoding="utf-8")
                diff_file.write_bytes(diff_bytes)

                gate_rc, gate_mode, gate_payloads = _run_audit_or_fallback(
                    gate_bin=gate_bin,
                    diff_file=diff_file,
                    base_log=red_log,
                    patch_log=green_log,
                    repo_dir=wt_dir,
                    pr_body_file=args.pr_body_file,
                    protect_workflows=args.protect_workflows,
                    protect_lockfiles=args.protect_lockfiles,
                    allow_skipped=args.allow_skipped,
                )
                fc, al, proof_sha, bundle_sha = _extract_gate_metrics(gate_payloads, diff_text)
                passed = gate_rc == 0
                scorecard.append(
                    {
                        "branch": branch,
                        "passed": passed,
                        "score": (fc + al) if passed else None,
                        "files_changed": fc,
                        "added_lines": al,
                        "gate_mode": gate_mode,
                        "proof_sha256": proof_sha,
                        "bundle_sha256": bundle_sha,
                        "error": None if passed else "krittika-gate audit failed",
                    }
                )
            finally:
                subprocess.run(
                    ["git", "-C", str(repo_dir), "worktree", "remove", "--force", str(wt_dir)],
                    capture_output=True,
                    text=True,
                    check=False,
                )

    eligible = [entry for entry in scorecard if entry["passed"]]
    eligible.sort(
        key=lambda item: (
            item["score"],
            item["files_changed"],
            item["added_lines"],
            item["branch"],
        )
    )
    winner = eligible[0]["branch"] if eligible else None
    payload: Dict[str, Any] = {
        "passed": winner is not None,
        "base_ref": args.base_ref,
        "winner": winner,
        "scorecard": scorecard,
    }
    print(json.dumps(payload, indent=2))
    return 0 if winner is not None else 2
