"""Unit tests for Krittika SQLite scale & consistency ledger."""

from __future__ import annotations

import threading
from pathlib import Path
from unittest.mock import patch

import pytest

from krittika.cli import main
from krittika.ledger import DEFAULT_COOLDOWN_SECONDS, KrittikaLedger, RateLimitExceededError
from krittika.scout import scout_repos


def test_atomic_issue_claim_contention_and_release(tmp_path: Path) -> None:
    db_path = tmp_path / "ledger.db"
    workers = [KrittikaLedger(db_path) for _ in range(6)]
    results = [False] * len(workers)
    barrier = threading.Barrier(len(workers))

    def try_claim(idx: int) -> None:
        barrier.wait()
        results[idx] = workers[idx].claim_issue("org/repo", 42, f"worker-{idx}", ttl_seconds=3600, now=1000.0)

    threads = [threading.Thread(target=try_claim, args=(i,)) for i in range(len(workers))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    try:
        assert results.count(True) == 1
        assert results.count(False) == len(workers) - 1

        winner_idx = results.index(True)
        # Re-entrant renewal by same worker succeeds; wrong worker release fails.
        assert workers[winner_idx].claim_issue("org/repo", 42, f"worker-{winner_idx}", now=1100.0)
        assert not workers[winner_idx].release_issue("org/repo", 42, worker_id="other-worker")
        assert workers[winner_idx].is_issue_claimed("org/repo", 42, now=1100.0)
        assert workers[winner_idx].release_issue("org/repo", 42, worker_id=f"worker-{winner_idx}")
        assert not workers[winner_idx].is_issue_claimed("org/repo", 42, now=1100.0)
    finally:
        for w in workers:
            w.close()


def test_issue_claim_ttl_expiry(tmp_path: Path) -> None:
    with KrittikaLedger(tmp_path / "ledger.db") as ledger:
        assert ledger.claim_issue("org/repo", 7, "worker-a", ttl_seconds=60, now=1000.0)
        assert not ledger.claim_issue("org/repo", 7, "worker-b", ttl_seconds=60, now=1059.0)
        assert ledger.is_issue_claimed("org/repo", 7, now=1059.0)

        # At expiry boundary, another worker can take over the lock.
        assert not ledger.is_issue_claimed("org/repo", 7, now=1060.0)
        assert ledger.claim_issue("org/repo", 7, "worker-b", ttl_seconds=60, now=1060.0)


def test_circuit_breaker_tripping_reset_and_recovery(tmp_path: Path) -> None:
    with KrittikaLedger(tmp_path / "ledger.db") as ledger:
        assert not ledger.is_repo_open("org/hostile", now=1000.0)

        # 1st failure does not trip; a merge resets the consecutive counter.
        assert ledger.record_repo_outcome("org/hostile", "closed_unmerged", now=1000.0) == "CLOSED"
        assert not ledger.is_repo_open("org/hostile", now=1001.0)
        assert ledger.record_repo_outcome("org/hostile", "merged", now=1002.0) == "CLOSED"
        assert ledger.record_repo_outcome("org/hostile", "policy_block", now=1003.0) == "CLOSED"
        assert not ledger.is_repo_open("org/hostile", now=1004.0)

        # 2nd consecutive failure trips OPEN for 7 days.
        assert ledger.record_repo_outcome("org/hostile", "closed_unmerged", now=1005.0) == "OPEN"
        assert ledger.is_repo_open("org/hostile", now=1005.0 + DEFAULT_COOLDOWN_SECONDS - 1)

        # Cooldown expiry auto-recovers circuit to CLOSED.
        assert not ledger.is_repo_open("org/hostile", now=1005.0 + DEFAULT_COOLDOWN_SECONDS)


def test_rate_limit_fail_closed_and_reset(tmp_path: Path) -> None:
    with KrittikaLedger(tmp_path / "ledger.db") as ledger:
        assert ledger.check_rate_limit(100, now=1000.0)

        ledger.record_rate_limit(99, reset_at=2000.0, now=1000.0)
        assert not ledger.check_rate_limit(100, now=1500.0)
        assert ledger.check_rate_limit(99, now=1500.0)

        # Once reset_at passes, quota check recovers.
        assert ledger.check_rate_limit(100, now=2000.0)


def test_etag_and_ttl_cache_hit_and_refresh(tmp_path: Path) -> None:
    with KrittikaLedger(tmp_path / "ledger.db") as ledger:
        url = "https://api.github.com/repos/org/repo/issues"
        payload = [{"number": 1, "title": "Bug"}]
        ledger.set_cached(url, payload, etag='"abc123"', ttl_seconds=60, now=1000.0)

        hit = ledger.get_cached(url, now=1030.0)
        assert hit is not None
        assert hit["payload"] == payload
        assert hit["etag"] == '"abc123"'
        assert hit["expired"] is False

        assert ledger.get_cached(url, now=1060.0) is None
        stale = ledger.get_cached(url, now=1060.0, include_expired=True)
        assert stale is not None
        assert stale["expired"] is True
        assert stale["etag"] == '"abc123"'

        assert ledger.refresh_cached_ttl(url, ttl_seconds=120, now=1060.0)
        refreshed = ledger.get_cached(url, now=1100.0)
        assert refreshed is not None
        assert refreshed["payload"] == payload


def test_scout_repos_respects_ledger_locks_circuit_cache_and_rate_limit(tmp_path: Path) -> None:
    db_path = tmp_path / "ledger.db"
    with KrittikaLedger(db_path) as ledger:
        ledger.record_repo_outcome("org/tripped", "closed_unmerged")
        ledger.record_repo_outcome("org/tripped", "policy_block")
        ledger.claim_issue("org/good", 10, "worker-1", ttl_seconds=3600)

    issues_payload = [
        {
            "number": 10,
            "title": "Claimed issue",
            "body": "Traceback (most recent call last): ValueError",
            "labels": [{"name": "bug"}],
            "assignees": [],
            "comments": 0,
        },
        {
            "number": 11,
            "title": "Available issue",
            "body": "Traceback (most recent call last): ValueError",
            "labels": [{"name": "bug"}],
            "assignees": [],
            "comments": 0,
        },
    ]
    calls: list[str] = []

    def fake_get(url: str, token: str | None = None) -> object:
        calls.append(url)
        if "/issues?" in url:
            return issues_payload
        return []

    with patch("krittika.scout._github_get", side_effect=fake_get):
        res1 = scout_repos(
            ["org/tripped", "org/good"],
            run_gate=False,
            token="tok",
            ledger_db=db_path,
        )
        assert res1["skipped_repos"] == [{"repo": "org/tripped", "reason": "circuit_breaker_open"}]
        assert [c["number"] for c in res1["accepted"]] == [11]
        assert res1["rejected_count"] == 1
        assert res1["rejected"][0]["reasons"] == ["already_claimed_in_ledger"]
        first_call_count = len(calls)

        # Second call hits ledger TTL cache without calling _github_get again.
        res2 = scout_repos(
            ["org/good"],
            run_gate=False,
            token="tok",
            ledger_db=db_path,
        )
        assert [c["number"] for c in res2["accepted"]] == [11]
        assert len(calls) == first_call_count

    # Rate-limit fail-closed via CLI.
    with KrittikaLedger(db_path) as ledger:
        ledger.record_rate_limit(42)

    with pytest.raises(RateLimitExceededError):
        scout_repos(["org/good"], run_gate=False, token="tok", ledger_db=db_path, min_rate_limit=100)

    exit_code = main(
        [
            "scout",
            "--repos",
            "org/good",
            "--no-gate",
            "--ledger-db",
            str(db_path),
            "--min-rate-limit",
            "100",
        ]
    )
    assert exit_code == 1


def test_ledger_reap_quotas_metrics_and_install_hooks(tmp_path: Path) -> None:
    db_path = tmp_path / "ledger.db"
    now = 1_700_000_000.0
    with KrittikaLedger(db_path) as ledger:
        assert ledger.claim_issue("org/a", 1, "w1", ttl_seconds=10, now=now) is True
        assert ledger.claim_issue("org/a", 2, "w2", ttl_seconds=100, now=now) is True
        assert ledger.reap_expired_claims(now=now + 20) == 1
        assert ledger.is_issue_claimed("org/a", 1, now=now + 20) is False
        assert ledger.is_issue_claimed("org/a", 2, now=now + 20) is True

        # Per-repo 24h cap and global daily cap
        assert ledger.can_submit_to_repo("org/a", max_per_day=2, global_daily_cap=3, now=now) == (True, "ok")
        ledger.record_pr_submission("org/a", 10, pr_number=100, now=now)
        ledger.record_pr_submission("org/a", 11, pr_number=101, now=now)
        assert ledger.can_submit_to_repo("org/a", max_per_day=2, global_daily_cap=3, now=now) == (
            False,
            "repo_daily_cap",
        )
        ledger.record_pr_submission("org/b", 12, pr_number=102, now=now)
        assert ledger.can_submit_to_repo("org/c", max_per_day=2, global_daily_cap=3, now=now) == (
            False,
            "global_daily_cap",
        )

        # Outcome telemetry + circuit breaker integration
        ledger.record_pr_outcome("org/a", 10, "merged", now=now + 1)
        ledger.record_pr_outcome("org/a", 11, "closed_unmerged", now=now + 2)
        metrics = ledger.get_metrics(now=now + 3)
        assert metrics["submissions_24h"] == 3
        assert metrics["submissions_30d"] == 3
        assert metrics["merged_30d"] == 1
        assert metrics["closed_unmerged_30d"] == 1
        assert metrics["merge_rate_30d"] == 0.5

    # CLI metrics
    assert main(["metrics", "--ledger-db", str(db_path), "--reap-expired"]) == 0

    # CLI install-hooks
    fake_repo = tmp_path / "repo"
    (fake_repo / ".git" / "hooks").mkdir(parents=True)
    assert main(["install-hooks", "--repo-dir", str(fake_repo), "--gate-bin", "krittika-gate"]) == 0
    hook = fake_repo / ".git" / "hooks" / "pre-push"
    assert hook.is_file()
    assert "krittika-gate" in hook.read_text(encoding="utf-8")


def test_setup_profile_and_feedback_loop(tmp_path: Path, capsys) -> None:
    db_path = tmp_path / "ledger.db"
    assert main(["setup", "--show", "--ledger-db", str(db_path)]) == 2
    capsys.readouterr()

    assert (
        main(
            [
                "setup",
                "--author",
                "somuai",
                "--max-files",
                "3",
                "--max-added-lines",
                "120",
                "--perf-budget",
                "O(1)-memory",
                "--test-cmd",
                "pytest -q",
                "--ledger-db",
                str(db_path),
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert (
        main(
            [
                "feedback",
                "--rating",
                "5",
                "--outcome",
                "accepted",
                "--lesson",
                "Always run NO_PROXY for localhost test servers",
                "--repo",
                "PrefectHQ/prefect",
                "--pr-number",
                "24215",
                "--ledger-db",
                str(db_path),
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert main(["setup", "--show", "--ledger-db", str(db_path)]) == 0
    import json

    shown = json.loads(capsys.readouterr().out)
    assert shown["profile"]["author"] == "somuai"
    assert shown["profile"]["perf_budget"] == "O(1)-memory"
    assert shown["recent_feedback"][0]["rating"] == 5
    assert "NO_PROXY" in shown["recent_feedback"][0]["lesson"]
