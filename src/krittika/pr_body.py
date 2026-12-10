"""PR markdown body generator for krittika pr-body."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _parse_diff_summary(diff_text: str) -> Tuple[int, int, List[str]]:
    """Return (files_changed, added_lines, changed_files) from unified diff text."""
    changed_files: List[str] = []
    added_lines = 0
    in_hunk = False
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            in_hunk = False
            parts = line.split()
            if len(parts) >= 4 and parts[3].startswith("b/"):
                changed_files.append(parts[3][2:])
        elif line.startswith("@@ "):
            in_hunk = True
        elif in_hunk and line.startswith("+") and not line.startswith("+++"):
            added_lines += 1
    return len(changed_files), added_lines, changed_files


def _find_pr_template(repo_dir: Path) -> Optional[Path]:
    """Locate .github/PULL_REQUEST_TEMPLATE.md (case-tolerant) if present."""
    for rel in (".github/PULL_REQUEST_TEMPLATE.md", ".github/pull_request_template.md"):
        candidate = repo_dir / rel
        if candidate.is_file():
            return candidate
    return None


def _read_receipt(receipt_path: Optional[Path]) -> Dict[str, Any]:
    """Load proof receipt JSON if available."""
    if receipt_path is None or not receipt_path.is_file():
        return {}
    try:
        data = json.loads(receipt_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def run_pr_body(args: argparse.Namespace) -> int:
    """Execute `krittika pr-body` and emit a compliant PR markdown body."""
    diff_file: Path = args.diff_file
    if not diff_file.is_file():
        print(f"Error: diff file not found: {diff_file}", file=sys.stderr)
        return 2

    repo_dir = args.repo_dir.resolve()
    diff_bytes = diff_file.read_bytes()
    diff_text = diff_bytes.decode("utf-8", errors="replace")
    diff_sha256 = hashlib.sha256(diff_bytes).hexdigest()
    files_changed, added_lines, changed_files = _parse_diff_summary(diff_text)

    receipt_path = (
        args.receipt if args.receipt is not None else (repo_dir / ".krittika" / "proof_receipt.json")
    )
    receipt = _read_receipt(receipt_path)
    proof_sha256 = receipt.get("proof_sha256") or receipt.get("diff_sha256") or diff_sha256
    base_exit = receipt.get("base_exit")
    patch_exit = receipt.get("patch_exit")
    gate_mode = receipt.get("gate_mode") or "unverified"

    sections: List[str] = []
    template_path = _find_pr_template(repo_dir)
    if template_path is not None:
        template_text = template_path.read_text(encoding="utf-8").strip()
        if template_text:
            sections.append(template_text)

    proof_lines = [
        "## Proof of Fix (Red-on-Base -> Green-on-Patch)",
        "",
        f"- **Verification:** `Red-on-Base -> Green-on-Patch` (`{gate_mode}`)",
        f"- **proof_sha256:** `{proof_sha256}`",
        f"- **Blast Radius:** `{files_changed}` file(s) changed, `{added_lines}` added line(s)",
    ]
    if base_exit is not None and patch_exit is not None:
        proof_lines.append(f"- **Exit Codes:** base=`{base_exit}`, patch=`{patch_exit}`")
    if changed_files:
        proof_lines.append(f"- **Changed Files:** {', '.join(f'`{f}`' for f in changed_files)}")
    sections.append("\n".join(proof_lines))

    changelog_dir = repo_dir / ".changelog"
    if changelog_dir.is_dir():
        has_changelog_in_diff = any(path.startswith(".changelog/") for path in changed_files)
        status_mark = "x" if has_changelog_in_diff else " "
        status_note = (
            "Changelog entry present in `.changelog/`."
            if has_changelog_in_diff
            else "No `.changelog/` entry detected in diff."
        )
        sections.append(f"## Changelog\n\n- [{status_mark}] {status_note}")

    body = "\n\n".join(sections).rstrip() + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(body, encoding="utf-8")

    sys.stdout.write(body)
    return 0
