"""Unit tests for the L5 krittika CLI subcommands: trace, history, arena, pr-body."""

from __future__ import annotations

import hashlib
import json
import stat
import subprocess
import sys
from pathlib import Path

from krittika.cli import main


def _init_git_repo(repo: Path) -> None:
    """Initialize a git repo with test user config."""
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True)


def _write_fake_gate(tmp_path: Path, exit_code: int = 0) -> Path:
    """Create a fake krittika-gate executable returning audit-bundle JSON."""
    script = tmp_path / "fake-krittika-gate"
    script.write_text(
        f"""#!{sys.executable}
import json
import sys
from pathlib import Path

cmd = sys.argv[1] if len(sys.argv) > 1 else ""
diff_path = None
for idx, arg in enumerate(sys.argv):
    if arg == "--diff-file" and idx + 1 < len(sys.argv):
        diff_path = Path(sys.argv[idx + 1])
files_changed = 0
added_lines = 0
if diff_path and diff_path.exists():
    in_hunk = False
    for line in diff_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("diff --git "):
            files_changed += 1
            in_hunk = False
        elif line.startswith("@@ "):
            in_hunk = True
        elif in_hunk and line.startswith("+") and not line.startswith("+++"):
            added_lines += 1

passed = {exit_code == 0!r}
print(json.dumps({{
    "passed": passed,
    "bundle_sha256": "bundle-sha-test",
    "diff": {{"passed": passed, "files_changed": files_changed, "added_lines": added_lines}},
    "proof": {{"passed": passed, "proof_sha256": "proof-sha-test"}},
}}))
sys.exit({exit_code})
""",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script


def test_trace_function_calls_and_references(tmp_path: Path, capsys) -> None:
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    mod = pkg / "core.py"
    mod.write_text(
        "\n".join(
            [
                "def helper(x):",
                "    return x + 1",
                "",
                "def compute(val):",
                "    a = helper(val)",
                "    return str(a)",
                "",
            ]
        ),
        encoding="utf-8",
    )
    caller = pkg / "runner.py"
    caller.write_text(
        "\n".join(
            [
                "from pkg.core import compute",
                "",
                "def run():",
                "    return compute(41)",
                "",
            ]
        ),
        encoding="utf-8",
    )

    rc = main(["trace", "pkg/core.py", "compute", "--repo-dir", str(tmp_path)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["definition"]["file"] == "pkg/core.py"
    assert out["definition"]["line"] == 4
    assert out["definition"]["location"] == "pkg/core.py:4"

    callees = [c["callee"] for c in out["calls"]]
    assert callees == ["helper", "str"]
    assert out["calls"][0]["location"] == "pkg/core.py:5"

    ref_locations = [(r["file"], r["line"], r["kind"]) for r in out["references"]]
    assert ("pkg/runner.py", 1, "import") in ref_locations
    assert ("pkg/runner.py", 4, "call") in ref_locations


def test_trace_class_method_and_missing_file(tmp_path: Path, capsys) -> None:
    target = tmp_path / "svc.py"
    target.write_text(
        "\n".join(
            [
                "class Engine:",
                "    def start(self):",
                "        return self.boot()",
                "    def boot(self):",
                "        return True",
                "",
            ]
        ),
        encoding="utf-8",
    )

    rc = main(["trace", str(target), "Engine.start", "--repo-dir", str(tmp_path)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["definition"]["line"] == 2
    assert [c["callee"] for c in out["calls"]] == ["self.boot"]

    rc_missing = main(["trace", "missing.py", "foo", "--repo-dir", str(tmp_path)])
    assert rc_missing == 2
    err_out = json.loads(capsys.readouterr().out)
    assert err_out["passed"] is False


def test_history_extracts_commits_pr_numbers_and_symbol_filter(tmp_path: Path, capsys) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_git_repo(repo)

    app = repo / "app.py"
    app.write_text("def alpha():\n    return 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.py"], cwd=repo, check=True)
    subprocess.run(
        ["git", "commit", "-m", "feat: add alpha (#101)"], cwd=repo, check=True, capture_output=True
    )

    app.write_text("def alpha():\n    return 1\n\ndef beta():\n    return 2\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.py"], cwd=repo, check=True)
    subprocess.run(
        ["git", "commit", "-m", "fix: add beta (#202, #203)"],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    rc = main(["history", str(app), "--limit", "5"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["file"] == "app.py"
    assert len(out["commits"]) == 2
    assert out["commits"][0]["pr_numbers"] == [202, 203]
    assert out["commits"][1]["pr_numbers"] == [101]
    assert out["commits"][0]["author"] == "Test User"
    assert len(out["commits"][0]["sha"]) == 40

    rc_sym = main(["history", "app.py", "--symbol", "beta", "--repo-dir", str(repo)])
    assert rc_sym == 0
    out_sym = json.loads(capsys.readouterr().out)
    assert len(out_sym["commits"]) == 1
    assert out_sym["commits"][0]["pr_numbers"] == [202, 203]


def test_arena_scores_candidates_and_picks_smallest_passing_branch(tmp_path: Path, capsys) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_git_repo(repo)

    app = repo / "app.py"
    extra = repo / "extra.py"
    app.write_text("VALUE = 0\n", encoding="utf-8")
    extra.write_text("EXTRA = 0\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.py", "extra.py"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "base"], cwd=repo, check=True, capture_output=True)

    # Candidate 1: passes, 2 files changed, 3 added lines -> score 5
    subprocess.run(["git", "checkout", "-b", "cand-large"], cwd=repo, check=True, capture_output=True)
    app.write_text("VALUE = 1\n", encoding="utf-8")
    extra.write_text("EXTRA = 1\nNOTE = 'ok'\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.py", "extra.py"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "large fix"], cwd=repo, check=True, capture_output=True)

    # Candidate 2: passes, 1 file changed, 1 added line -> score 2 (winner)
    subprocess.run(["git", "checkout", "-b", "cand-small", "main"], cwd=repo, check=True, capture_output=True)
    app.write_text("VALUE = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.py"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "minimal fix"], cwd=repo, check=True, capture_output=True)

    # Candidate 3: fails test -> ineligible
    subprocess.run(
        ["git", "checkout", "-b", "cand-broken", "main"], cwd=repo, check=True, capture_output=True
    )
    app.write_text("VALUE = 99\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.py"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "broken fix"], cwd=repo, check=True, capture_output=True)

    subprocess.run(["git", "checkout", "main"], cwd=repo, check=True, capture_output=True)

    gate = _write_fake_gate(tmp_path, exit_code=0)
    rc = main(
        [
            "arena",
            "--base-ref",
            "main",
            "--test-cmd",
            f"{sys.executable} -c 'import app; assert app.VALUE == 1'",
            "--branches",
            "cand-large",
            "cand-small",
            "cand-broken",
            "--repo-dir",
            str(repo),
            "--gate-bin",
            str(gate),
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is True
    assert out["winner"] == "cand-small"
    by_branch = {item["branch"]: item for item in out["scorecard"]}
    assert by_branch["cand-small"]["passed"] is True
    assert by_branch["cand-small"]["score"] == 2
    assert by_branch["cand-large"]["passed"] is True
    assert by_branch["cand-large"]["score"] == 5
    assert by_branch["cand-broken"]["passed"] is False
    assert by_branch["cand-broken"]["score"] is None


def test_pr_body_includes_template_changelog_and_proof_sha(tmp_path: Path, capsys) -> None:
    repo = tmp_path / "repo"
    (repo / ".github").mkdir(parents=True)
    (repo / ".changelog").mkdir()
    (repo / ".github" / "PULL_REQUEST_TEMPLATE.md").write_text(
        "## Summary\n\nDescribe changes.\n\n## Testing\n\nDescribe tests.\n",
        encoding="utf-8",
    )

    diff_file = tmp_path / "pr.diff"
    diff_content = (
        "diff --git a/src/app.py b/src/app.py\n"
        "--- a/src/app.py\n"
        "+++ b/src/app.py\n"
        "@@ -1 +1 @@\n"
        "-x = 1\n"
        "+x = 2\n"
    )
    diff_file.write_text(diff_content, encoding="utf-8")

    receipt_file = tmp_path / "proof_receipt.json"
    expected_sha = hashlib.sha256(diff_content.encode("utf-8")).hexdigest()
    receipt_file.write_text(
        json.dumps(
            {
                "base_exit": 1,
                "patch_exit": 0,
                "diff_sha256": expected_sha,
                "gate_mode": "audit-bundle",
            }
        ),
        encoding="utf-8",
    )

    rc = main(
        [
            "pr-body",
            "--diff-file",
            str(diff_file),
            "--receipt",
            str(receipt_file),
            "--repo-dir",
            str(repo),
        ]
    )
    assert rc == 0
    body = capsys.readouterr().out
    assert "## Summary" in body
    assert "## Testing" in body
    assert "Red-on-Base -> Green-on-Patch" in body
    assert expected_sha in body
    assert "## Changelog" in body
    assert "- [ ] No `.changelog/` entry detected in diff." in body
