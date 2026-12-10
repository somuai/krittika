"""Unit tests for deterministic krittika scout."""

from __future__ import annotations

from datetime import datetime, timezone

from krittika.scout import score_issue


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
