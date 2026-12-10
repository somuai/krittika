"""Deterministic git log and PR history extractor for krittika history."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

_PR_RE = re.compile(r"#(\d+)")
_FIELD_SEP = "\x1f"
_RECORD_SEP = "\x1e"


def _resolve_repo_root(file_path: Path, explicit_repo_dir: Optional[Path]) -> Optional[Path]:
    """Resolve the git repository root for file_path."""
    if explicit_repo_dir is not None:
        return explicit_repo_dir.resolve()
    probe_dir = file_path.resolve().parent if file_path.exists() else Path.cwd()
    proc = subprocess.run(
        ["git", "-C", str(probe_dir), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    return Path(proc.stdout.strip()).resolve()


def _extract_pr_numbers(subject: str) -> List[int]:
    """Extract deduplicated PR numbers from a commit subject in order of appearance."""
    seen = set()
    result: List[int] = []
    for match in _PR_RE.findall(subject):
        num = int(match)
        if num not in seen:
            seen.add(num)
            result.append(num)
    return result


def run_history(args: argparse.Namespace) -> int:
    """Execute `krittika history` and print deterministic JSON commit history."""
    repo_dir = _resolve_repo_root(args.file, args.repo_dir)
    if repo_dir is None:
        print(
            json.dumps(
                {
                    "passed": False,
                    "error": f"Could not resolve git repository root for {args.file}",
                },
                indent=2,
            )
        )
        return 2

    target_file = args.file if args.file.is_absolute() else (repo_dir / args.file)
    try:
        rel_file = target_file.resolve().relative_to(repo_dir).as_posix()
    except ValueError:
        rel_file = args.file.as_posix()

    cmd: List[str] = [
        "git",
        "-C",
        str(repo_dir),
        "log",
        "-n",
        str(args.limit),
        f"--format=%H{_FIELD_SEP}%aI{_FIELD_SEP}%an{_FIELD_SEP}%s{_RECORD_SEP}",
    ]
    if args.symbol:
        cmd.extend(["-S", args.symbol])
    cmd.extend(["--", rel_file])

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        print(
            json.dumps(
                {
                    "passed": False,
                    "error": proc.stderr.strip() or "git log failed",
                },
                indent=2,
            )
        )
        return 2

    commits: List[Dict[str, Any]] = []
    for raw_record in proc.stdout.split(_RECORD_SEP):
        record = raw_record.strip()
        if not record:
            continue
        parts = record.split(_FIELD_SEP)
        if len(parts) < 4:
            continue
        sha, date, author, subject = parts[0], parts[1], parts[2], parts[3]
        commits.append(
            {
                "sha": sha,
                "date": date,
                "author": author,
                "subject": subject,
                "pr_numbers": _extract_pr_numbers(subject),
            }
        )

    payload: Dict[str, Any] = {
        "file": rel_file,
        "symbol": args.symbol,
        "limit": args.limit,
        "commits": commits,
    }
    print(json.dumps(payload, indent=2))
    return 0
