"""Unit tests for deterministic krittika scout."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from krittika.scout import _github_get, _resolve_github_token, score_issue, scout_repos


def test_score_issue_accepts_clean_repro_bug() -> None:
    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    issue = {
        "number": 12283,
        "title": "Parallel.aexecute_stream hangs on cancellation",
        "body": "```python\nTraceback (most recent call last):\n  AssertionError: hang\n```",
        "labels": [{"name": "bug"}],
        "assignees": [],
        "comments": 0,
        "updated_at": "2026-12-09T10:00:00Z",
    }
    cand = score_issue(
        "agno-agi/agno",
        issue,
        gate_result={"decision": "ALLOW", "systemone_confidence": 0.87},
        now=now,
    )
    assert cand.decision == "ALLOW"
    assert cand.score >= 80
    assert "repro_or_traceback" in cand.reasons


def test_score_issue_rejects_assigned_and_author_pr_cap() -> None:
    issue = {
        "number": 3434,
        "title": "MCPClient schema bug",
        "body": "Traceback (most recent call last): TypeError",
        "labels": [{"name": "bug"}],
        "assignees": [],
        "comments": 0,
    }
    capped = score_issue("huggingface/smolagents", issue, open_prs_by_author=2, max_open_prs_per_author=2)
    assert capped.decision == "REJECT"
    assert "author_open_pr_cap_reached=2/2" in capped.reasons

    assigned = {**issue, "assignees": [{"login": "someone"}]}
    res = score_issue("huggingface/smolagents", assigned)
    assert res.decision == "REJECT"
    assert "already_assigned" in res.reasons


def test_score_issue_rejects_comment_claims_and_gate_blocks() -> None:
    issue = {
        "number": 99,
        "title": "Bug",
        "body": "```py\npytest fails\n```",
        "labels": [{"name": "bug"}],
        "assignees": [],
        "comments": 1,
    }
    claimed = score_issue("org/repo", issue, comments=[{"body": "I'm working on this, opened a PR!"}])
    assert claimed.decision == "REJECT"
    assert "comment_claim_or_pr_link" in claimed.reasons

    blocked = score_issue("org/repo", issue, gate_result={"decision": "BLOCK", "systemone_confidence": 0.91})
    assert blocked.decision == "REJECT"
    assert "krittika_gate=BLOCK" in blocked.reasons


def test_scout_repos_rejects_open_timeline_cross_referenced_pr() -> None:
    issues_payload = [
        {
            "number": 101,
            "title": "Crash in parser",
            "body": "Traceback (most recent call last):\nValueError",
            "labels": [{"name": "bug"}],
            "assignees": [],
            "comments": 0,
        },
        {
            "number": 102,
            "title": "Closed PR ref only",
            "body": "Traceback (most recent call last):\nValueError",
            "labels": [{"name": "bug"}],
            "assignees": [],
            "comments": 0,
        },
    ]

    def fake_get(url: str, token: str | None = None) -> object:
        if "/issues?" in url:
            return issues_payload
        if "/issues/101/timeline" in url:
            return [
                {
                    "event": "cross-referenced",
                    "source": {"issue": {"number": 555, "state": "open", "pull_request": {"url": "..."}}},
                }
            ]
        if "/issues/102/timeline" in url:
            return [
                {
                    "event": "cross-referenced",
                    "source": {"issue": {"number": 554, "state": "closed", "pull_request": {"url": "..."}}},
                }
            ]
        return []

    with patch("krittika.scout._github_get", side_effect=fake_get):
        res = scout_repos(["org/repo"], run_gate=False, token="tok")

    assert [c["number"] for c in res["accepted"]] == [102]
    assert res["rejected_count"] == 1
    assert res["rejected"][0]["number"] == 101
    assert "competing_prs=1" in res["rejected"][0]["reasons"]


def test_score_issue_rejects_gpu_cuda_and_windows_unless_allowed() -> None:
    gpu_issue = {
        "number": 201,
        "title": "CUDA out of memory on H100 with nccl",
        "body": "Traceback (most recent call last): RuntimeError",
        "labels": [{"name": "bug"}],
        "assignees": [],
        "comments": 0,
    }
    rej_gpu = score_issue("org/repo", gpu_issue)
    assert rej_gpu.decision == "REJECT"
    assert "requires_gpu_or_windows" in rej_gpu.reasons

    allow_gpu = score_issue("org/repo", gpu_issue, allow_gpu=True)
    assert allow_gpu.decision == "ALLOW"

    win_issue = {
        "number": 202,
        "title": "Path separator fails",
        "body": "This is Windows-only. Traceback (most recent call last): ValueError",
        "labels": [{"name": "bug"}],
        "assignees": [],
        "comments": 0,
    }
    rej_win = score_issue("org/repo", win_issue)
    assert rej_win.decision == "REJECT"
    assert "requires_gpu_or_windows" in rej_win.reasons

    allow_win = score_issue("org/repo", win_issue, allow_os_specific=True)
    assert allow_win.decision == "ALLOW"


def test_score_issue_boosts_concrete_file_and_module_paths() -> None:
    base_issue = {
        "number": 301,
        "title": "Small bug",
        "body": "Fails when called with empty input.",
        "labels": [{"name": "bug"}],
        "assignees": [],
        "comments": 0,
    }
    without_path = score_issue("org/repo", base_issue)
    with_file_path = score_issue(
        "org/repo",
        {**base_issue, "body": "Fails in src/krittika/scout.py when called with empty input."},
    )
    with_mod_path = score_issue(
        "org/repo",
        {**base_issue, "body": "Fails in foo.bar.baz when called with empty input."},
    )
    assert with_file_path.score == without_path.score + 15
    assert "concrete_file_or_module_path" in with_file_path.reasons
    assert with_mod_path.score == without_path.score + 15
    assert "concrete_file_or_module_path" in with_mod_path.reasons


def test_github_get_ssl_cert_and_gh_credential_fallback(monkeypatch: object) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)  # type: ignore[attr-defined]
    monkeypatch.delenv("GH_TOKEN", raising=False)  # type: ignore[attr-defined]
    fake_proc = MagicMock(returncode=0, stdout="protocol=https\nhost=github.com\npassword=gho_test123\n")
    with patch("krittika.scout.subprocess.run", return_value=fake_proc):
        assert _resolve_github_token() == "gho_test123"

    monkeypatch.setenv("SSL_CERT_FILE", "/tmp/custom-ca.pem")  # type: ignore[attr-defined]
    fake_resp = MagicMock()
    fake_resp.read.return_value = b'{"ok": true}'
    fake_resp.__enter__.return_value = fake_resp
    with (
        patch("krittika.scout.ssl.create_default_context", return_value="SSL_CTX") as mock_ssl,
        patch("krittika.scout.urllib.request.urlopen", return_value=fake_resp) as mock_open,
    ):
        data = _github_get("https://api.github.com/rate_limit", token="gho_test123")
    assert data == {"ok": True}
    mock_ssl.assert_called_once_with(cafile="/tmp/custom-ca.pem")
    assert mock_open.call_args.kwargs["context"] == "SSL_CTX"
