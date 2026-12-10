"""SQLite-backed scale and consistency ledger for Krittika."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional, Union

DEFAULT_LEDGER_PATH = Path(".krittika/ledger.db")
DEFAULT_CLAIM_TTL_SECONDS = 3600
DEFAULT_COOLDOWN_SECONDS = 7 * 24 * 3600
DEFAULT_CACHE_TTL_SECONDS = 300
DEFAULT_MIN_RATE_LIMIT = 100
CIRCUIT_FAILURE_THRESHOLD = 2
FAILURE_OUTCOMES = frozenset({"closed_unmerged", "policy_block"})


class RateLimitExceededError(RuntimeError):
    """Raised when remaining API rate-limit quota is below the safety threshold."""


class KrittikaLedger:
    """Deterministic SQLite state store for locks, circuit breakers, rate limits, and API cache."""

    def __init__(self, db_path: Union[str, Path] = DEFAULT_LEDGER_PATH) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(
            self.db_path,
            timeout=5.0,
            isolation_level=None,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        if self.db_path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA busy_timeout=5000;")
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS issue_claims (
                repo TEXT NOT NULL,
                issue_number INTEGER NOT NULL,
                worker_id TEXT NOT NULL,
                claimed_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                PRIMARY KEY (repo, issue_number)
            );

            CREATE TABLE IF NOT EXISTS repo_circuits (
                repo TEXT PRIMARY KEY,
                state TEXT NOT NULL DEFAULT 'CLOSED',
                consecutive_failures INTEGER NOT NULL DEFAULT 0,
                last_outcome TEXT,
                opened_at REAL,
                cooldown_until REAL,
                updated_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS api_cache (
                cache_key TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                etag TEXT,
                stored_at REAL NOT NULL,
                expires_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS rate_limits (
                provider TEXT PRIMARY KEY,
                remaining INTEGER NOT NULL,
                reset_at REAL,
                updated_at REAL NOT NULL
            );
            """
        )

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> KrittikaLedger:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def claim_issue(
        self,
        repo: str,
        issue_number: int,
        worker_id: str,
        ttl_seconds: int = DEFAULT_CLAIM_TTL_SECONDS,
        *,
        now: Optional[float] = None,
    ) -> bool:
        """Atomically claim an issue lock for `worker_id`; returns False if held by another worker."""
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        ts = time.time() if now is None else float(now)
        expires_at = ts + ttl_seconds

        self._conn.execute("BEGIN IMMEDIATE")
        try:
            row = self._conn.execute(
                "SELECT worker_id, expires_at FROM issue_claims WHERE repo = ? AND issue_number = ?",
                (repo, int(issue_number)),
            ).fetchone()
            if row is None:
                self._conn.execute(
                    """
                    INSERT INTO issue_claims (repo, issue_number, worker_id, claimed_at, expires_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (repo, int(issue_number), worker_id, ts, expires_at),
                )
                self._conn.execute("COMMIT")
                return True

            if float(row["expires_at"]) <= ts or row["worker_id"] == worker_id:
                self._conn.execute(
                    """
                    UPDATE issue_claims
                    SET worker_id = ?, claimed_at = ?, expires_at = ?
                    WHERE repo = ? AND issue_number = ?
                    """,
                    (worker_id, ts, expires_at, repo, int(issue_number)),
                )
                self._conn.execute("COMMIT")
                return True

            self._conn.execute("ROLLBACK")
            return False
        except Exception:
            self._conn.execute("ROLLBACK")
            raise

    def release_issue(
        self,
        repo: str,
        issue_number: int,
        worker_id: Optional[str] = None,
    ) -> bool:
        """Release an issue lock (optionally restricted to `worker_id`)."""
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            if worker_id is None:
                cur = self._conn.execute(
                    "DELETE FROM issue_claims WHERE repo = ? AND issue_number = ?",
                    (repo, int(issue_number)),
                )
            else:
                cur = self._conn.execute(
                    "DELETE FROM issue_claims WHERE repo = ? AND issue_number = ? AND worker_id = ?",
                    (repo, int(issue_number), worker_id),
                )
            self._conn.execute("COMMIT")
            return cur.rowcount > 0
        except Exception:
            self._conn.execute("ROLLBACK")
            raise

    def is_issue_claimed(
        self,
        repo: str,
        issue_number: int,
        *,
        now: Optional[float] = None,
    ) -> bool:
        """Return True if an unexpired claim exists for `(repo, issue_number)`."""
        ts = time.time() if now is None else float(now)
        row = self._conn.execute(
            "SELECT expires_at FROM issue_claims WHERE repo = ? AND issue_number = ?",
            (repo, int(issue_number)),
        ).fetchone()
        return row is not None and float(row["expires_at"]) > ts

    def record_repo_outcome(
        self,
        repo: str,
        outcome: str,
        *,
        cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS,
        now: Optional[float] = None,
    ) -> str:
        """Record a PR outcome for `repo` and trip circuit OPEN after 2 consecutive failures."""
        ts = time.time() if now is None else float(now)
        normalized = outcome.strip().lower()

        self._conn.execute("BEGIN IMMEDIATE")
        try:
            row = self._conn.execute(
                "SELECT consecutive_failures FROM repo_circuits WHERE repo = ?",
                (repo,),
            ).fetchone()
            prev_failures = int(row["consecutive_failures"]) if row is not None else 0

            if normalized in FAILURE_OUTCOMES:
                failures = prev_failures + 1
                if failures >= CIRCUIT_FAILURE_THRESHOLD:
                    state = "OPEN"
                    opened_at: Optional[float] = ts
                    cooldown_until: Optional[float] = ts + cooldown_seconds
                else:
                    state = "CLOSED"
                    opened_at = None
                    cooldown_until = None
            else:
                failures = 0
                state = "CLOSED"
                opened_at = None
                cooldown_until = None

            self._conn.execute(
                """
                INSERT INTO repo_circuits
                    (repo, state, consecutive_failures, last_outcome, opened_at, cooldown_until, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(repo) DO UPDATE SET
                    state = excluded.state,
                    consecutive_failures = excluded.consecutive_failures,
                    last_outcome = excluded.last_outcome,
                    opened_at = excluded.opened_at,
                    cooldown_until = excluded.cooldown_until,
                    updated_at = excluded.updated_at
                """,
                (repo, state, failures, normalized, opened_at, cooldown_until, ts),
            )
            self._conn.execute("COMMIT")
            return state
        except Exception:
            self._conn.execute("ROLLBACK")
            raise

    def is_repo_open(self, repo: str, *, now: Optional[float] = None) -> bool:
        """Return True if `repo` circuit is currently OPEN (tripped and within cooldown)."""
        ts = time.time() if now is None else float(now)
        row = self._conn.execute(
            "SELECT state, cooldown_until FROM repo_circuits WHERE repo = ?",
            (repo,),
        ).fetchone()
        if row is None or row["state"] != "OPEN":
            return False

        cooldown_until = row["cooldown_until"]
        if cooldown_until is not None and ts >= float(cooldown_until):
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute(
                    """
                    UPDATE repo_circuits
                    SET state = 'CLOSED', consecutive_failures = 0, opened_at = NULL,
                        cooldown_until = NULL, updated_at = ?
                    WHERE repo = ? AND state = 'OPEN' AND cooldown_until <= ?
                    """,
                    (ts, repo, ts),
                )
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
            return False
        return True

    def get_cached(
        self,
        cache_key: str,
        *,
        now: Optional[float] = None,
        include_expired: bool = False,
    ) -> Optional[dict[str, Any]]:
        """Retrieve a cached API response if present (and unexpired unless `include_expired=True`)."""
        ts = time.time() if now is None else float(now)
        row = self._conn.execute(
            "SELECT payload, etag, stored_at, expires_at FROM api_cache WHERE cache_key = ?",
            (cache_key,),
        ).fetchone()
        if row is None:
            return None
        expired = float(row["expires_at"]) <= ts
        if expired and not include_expired:
            return None
        return {
            "payload": json.loads(row["payload"]),
            "etag": row["etag"],
            "stored_at": float(row["stored_at"]),
            "expires_at": float(row["expires_at"]),
            "expired": expired,
        }

    def set_cached(
        self,
        cache_key: str,
        payload: Any,
        *,
        etag: Optional[str] = None,
        ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS,
        now: Optional[float] = None,
    ) -> None:
        """Store an API response payload and optional ETag with TTL."""
        if ttl_seconds < 0:
            raise ValueError("ttl_seconds must be non-negative")
        ts = time.time() if now is None else float(now)
        serialized = json.dumps(payload)
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            self._conn.execute(
                """
                INSERT INTO api_cache (cache_key, payload, etag, stored_at, expires_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload = excluded.payload,
                    etag = excluded.etag,
                    stored_at = excluded.stored_at,
                    expires_at = excluded.expires_at
                """,
                (cache_key, serialized, etag, ts, ts + ttl_seconds),
            )
            self._conn.execute("COMMIT")
        except Exception:
            self._conn.execute("ROLLBACK")
            raise

    def refresh_cached_ttl(
        self,
        cache_key: str,
        ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS,
        *,
        now: Optional[float] = None,
    ) -> bool:
        """Extend TTL for an existing cache entry (e.g. after HTTP 304 Not Modified)."""
        ts = time.time() if now is None else float(now)
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            cur = self._conn.execute(
                "UPDATE api_cache SET stored_at = ?, expires_at = ? WHERE cache_key = ?",
                (ts, ts + ttl_seconds, cache_key),
            )
            self._conn.execute("COMMIT")
            return cur.rowcount > 0
        except Exception:
            self._conn.execute("ROLLBACK")
            raise

    def record_rate_limit(
        self,
        remaining: int,
        *,
        reset_at: Optional[float] = None,
        provider: str = "github",
        now: Optional[float] = None,
    ) -> None:
        """Record latest `X-RateLimit-Remaining` and optional reset timestamp."""
        ts = time.time() if now is None else float(now)
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            self._conn.execute(
                """
                INSERT INTO rate_limits (provider, remaining, reset_at, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(provider) DO UPDATE SET
                    remaining = excluded.remaining,
                    reset_at = excluded.reset_at,
                    updated_at = excluded.updated_at
                """,
                (provider, int(remaining), reset_at, ts),
            )
            self._conn.execute("COMMIT")
        except Exception:
            self._conn.execute("ROLLBACK")
            raise

    def check_rate_limit(
        self,
        min_remaining: int = DEFAULT_MIN_RATE_LIMIT,
        *,
        provider: str = "github",
        now: Optional[float] = None,
    ) -> bool:
        """Return False (fail closed) when remaining quota is below `min_remaining`."""
        ts = time.time() if now is None else float(now)
        row = self._conn.execute(
            "SELECT remaining, reset_at FROM rate_limits WHERE provider = ?",
            (provider,),
        ).fetchone()
        if row is None:
            return True
        reset_at = row["reset_at"]
        if reset_at is not None and ts >= float(reset_at):
            return True
        return int(row["remaining"]) >= int(min_remaining)
