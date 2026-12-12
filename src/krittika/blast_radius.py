"""Deterministic AST caller-fanout and diff blast-radius budget gate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from krittika.trace import _collect_references


def parse_diff_stats(diff_text: str) -> Dict[str, int]:
    """Count changed files, added lines, and deleted lines in a unified diff."""
    files_changed = 0
    added_lines = 0
    deleted_lines = 0
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            files_changed += 1
        elif line.startswith("+") and not line.startswith("+++"):
            added_lines += 1
        elif line.startswith("-") and not line.startswith("---"):
            deleted_lines += 1
    return {
        "files_changed": files_changed,
        "added_lines": added_lines,
        "deleted_lines": deleted_lines,
    }


def compute_blast_radius(
    repo_dir: Path,
    *,
    symbol: Optional[str] = None,
    diff_file: Optional[Path] = None,
    max_callers: Optional[int] = None,
    max_files: Optional[int] = None,
    max_added_lines: Optional[int] = None,
) -> Dict[str, Any]:
    """Compute caller fanout and diff size, failing closed on budget violations."""
    resolved_repo = repo_dir.resolve()
    violations: List[str] = []

    refs: List[Dict[str, Any]] = []
    caller_files: List[str] = []
    if symbol:
        refs = _collect_references(resolved_repo, symbol, "", None)
        caller_files = sorted({str(r["file"]) for r in refs})
        if max_callers is not None and len(refs) > max_callers:
            violations.append(f"callers_count {len(refs)} > max_callers {max_callers}")

    diff_stats = {"files_changed": 0, "added_lines": 0, "deleted_lines": 0}
    if diff_file is not None:
        diff_text = diff_file.read_text(encoding="utf-8", errors="replace")
        diff_stats = parse_diff_stats(diff_text)
        if max_files is not None and diff_stats["files_changed"] > max_files:
            violations.append(f"files_changed {diff_stats['files_changed']} > max_files {max_files}")
        if max_added_lines is not None and diff_stats["added_lines"] > max_added_lines:
            violations.append(f"added_lines {diff_stats['added_lines']} > max_added_lines {max_added_lines}")

    return {
        "symbol": symbol,
        "callers_count": len(refs),
        "caller_files_count": len(caller_files),
        "caller_files": caller_files,
        "diff": diff_stats if diff_file is not None else None,
        "budget_passed": len(violations) == 0,
        "violations": violations,
    }


def run_blast_radius(args: argparse.Namespace) -> int:
    """CLI handler for `krittika blast-radius`."""
    result = compute_blast_radius(
        args.repo_dir,
        symbol=args.symbol,
        diff_file=args.diff_file,
        max_callers=args.max_callers,
        max_files=args.max_files,
        max_added_lines=args.max_added_lines,
    )
    print(json.dumps(result, indent=2))
    return 0 if result["budget_passed"] else 2
