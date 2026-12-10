"""Unit tests for competition-aware krittika scout."""

from __future__ import annotations

from datetime import datetime, timezone

from krittika.scout import score_issue_candidate, scout_repos


def test_score_issue_candidate_rejects_competing_prs_and_author_cap() -> None:
    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    issue = {
        "number": 42,
        "title": "TypeError in parser.py",
        "body": "Traceback (most recent call last): File src/parser.py:12",
        "html_url": "https://github.com/org/repo/issues/42",
        "assignees": [],
        "comments": 0,
        "updated_at": "2026-12-09T12:00:00Z",
    }

    good = score_issue_candidate(
        repo="org/repo",
        issue=issue,
        competing_prs=0,
        author_open_prs=1,
        check_repo_result={"decision": "ALLOW"},
        now=now,
    )
    assert good.eligible is True
    assert good.score >= 85

    competing = score_issue_candidate(
        repo="org/repo",
        issue=issue,
        competing_prs=1,
        author_open_prs=0,
        check_repo_result={"decision": "ALLOW"},
        now=now,
    )
    assert competing.eligible is False
    assert any("competing" in r for r in competing.reasons)

    capped = score_issue_candidate(
        repo="org/repo",
        issue=issue,
        competing_prs=0,
        author_open_prs=2,
        check_repo_result={"decision": "ALLOW"},
        now=now,
    )
    assert capped.eligible is False
    assert any("open PR" in r for r in capped.reasons)


def test_scout_repos_filters_and_ranks_candidates() -> None:
    def fake_fetcher(url: str, _token: str | None) -> dict:
        if "author%3Asomuai" in url and "org/capped" in url:
            return {"total_count": 2, "items": []}
        if "author%3Asomuai" in url:
            return {"total_count": 0, "items": []}
        if "no%3Aassignee" in url:
            return {
                "items": [
                    {
                        "number": 10,
                        "title": "Minor doc typo",
                        "body": "Fix wording",
                        "html_url": "https://github.com/org/good/issues/10",
                        "assignees": [],
                        "comments": 5,
                        "updated_at": "2025-01-01T00:00:00Z",
                    },
                    {
                        "number": 20,
                        "title": "Crash in runner.py",
                        "body": "Traceback: ValueError at runner.py:88",
                        "html_url": "https://github.com/org/good/issues/20",
                        "assignees": [],
                        "comments": 0,
                        "updated_at": "2026-12-10T10:00:00Z",
                    },
                    {
                        "number": 30,
                        "title": "Already has PR",
                        "body": "Traceback",
                        "html_url": "https://github.com/org/good/issues/30",
                        "assignees": [],
                        "comments": 0,
                        "updated_at": "2026-12-10T10:00:00Z",
                    },
                ]
            }
        if "30" in url:
            return {"total_count": 1, "items": [{"title": "Fixes #30", "body": ""}]}
        return {"total_count": 0, "items": []}

    out = scout_repos(
        ["org/capped", "org/good"],
        author="somuai",
        token="dummy",
        fetcher=fake_fetcher,
        repo_checker=lambda _r, _n, _b: {"decision": "ALLOW"},
    )
    assert len(out["skipped_repos"]) == 1
    assert out["skipped_repos"][0]["repo"] == "org/capped"
    assert [c["issue_number"] for c in out["eligible"]] == [20, 10]
    assert out["rejected_count"] == 1
