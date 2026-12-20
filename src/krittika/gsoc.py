"""GSoC-only tracking, focus-cap enforcement, and readiness verification for Krittika."""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

DEFAULT_GSOC_DB_PATH = Path(".krittika/gsoc.db")
MAX_ACTIVE_GSOC_TARGETS = 2
TARGET_MERGED_PRS = 3

VALID_AI_POLICIES = ("allowed", "disclosure_required", "banned", "unknown")
VALID_PR_STATUSES = ("open", "merged", "closed")
VALID_TARGET_STATUSES = ("active", "retired")


class GSoCSlotCapError(RuntimeError):
    """Raised when attempting to exceed the max active GSoC target cap without override."""


class GSoCStore:
    """SQLite WAL-backed state store for GSoC target orgs, PRs, mentors, and walkthroughs."""

    def __init__(self, db_path: Union[str, Path] = DEFAULT_GSOC_DB_PATH) -> None:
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
            CREATE TABLE IF NOT EXISTS gsoc_targets (
                repo TEXT PRIMARY KEY,
                org TEXT NOT NULL,
                ai_policy TEXT NOT NULL,
                gsoc_url TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                walkthrough_verified INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_gsoc_targets_status
                ON gsoc_targets (status);

            CREATE TABLE IF NOT EXISTS gsoc_prs (
                repo TEXT NOT NULL,
                pr_number INTEGER NOT NULL,
                status TEXT NOT NULL,
                mentor TEXT,
                notes TEXT,
                walkthrough_verified INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                PRIMARY KEY (repo, pr_number)
            );

            CREATE INDEX IF NOT EXISTS idx_gsoc_prs_repo_status
                ON gsoc_prs (repo, status);
            """
        )

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> GSoCStore:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def set_target(
        self,
        *,
        org: str,
        repo: str,
        ai_policy: str,
        gsoc_url: Optional[str] = None,
        retire: bool = False,
        override: bool = False,
        walkthrough_verified: bool = False,
        now: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Register or update a GSoC target org/repo, enforcing the 2-target active cap."""
        if ai_policy not in VALID_AI_POLICIES:
            raise ValueError(f"Invalid ai_policy {ai_policy!r}; expected one of {VALID_AI_POLICIES}")
        ts = time.time() if now is None else float(now)
        new_status = "retired" if retire else "active"

        self._conn.execute("BEGIN IMMEDIATE")
        try:
            existing = self._conn.execute(
                "SELECT repo, status, walkthrough_verified, created_at FROM gsoc_targets WHERE repo = ?",
                (repo,),
            ).fetchone()

            active_count_row = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM gsoc_targets WHERE status = 'active'"
            ).fetchone()
            active_count = int(active_count_row["cnt"]) if active_count_row else 0

            already_active = existing is not None and existing["status"] == "active"
            if new_status == "active" and not already_active and active_count >= MAX_ACTIVE_GSOC_TARGETS:
                if not override:
                    raise GSoCSlotCapError(
                        f"Active GSoC target limit reached ({active_count}/{MAX_ACTIVE_GSOC_TARGETS}). "
                        "Retire an existing target with --retire or pass --override."
                    )

            wt_flag = 1 if (walkthrough_verified or (existing and existing["walkthrough_verified"])) else 0
            created_at = float(existing["created_at"]) if existing is not None else ts

            self._conn.execute(
                """
                INSERT INTO gsoc_targets (
                    repo, org, ai_policy, gsoc_url, status, walkthrough_verified, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(repo) DO UPDATE SET
                    org = excluded.org,
                    ai_policy = excluded.ai_policy,
                    gsoc_url = COALESCE(excluded.gsoc_url, gsoc_targets.gsoc_url),
                    status = excluded.status,
                    walkthrough_verified = MAX(
                        gsoc_targets.walkthrough_verified,
                        excluded.walkthrough_verified
                    ),
                    updated_at = excluded.updated_at
                """,
                (repo, org, ai_policy, gsoc_url, new_status, wt_flag, created_at, ts),
            )
            self._conn.execute("COMMIT")
        except Exception:
            self._conn.execute("ROLLBACK")
            raise

        target = self.get_target(repo)
        assert target is not None
        return target

    def get_target(self, repo: str) -> Optional[Dict[str, Any]]:
        """Return a single target record or None."""
        row = self._conn.execute(
            "SELECT repo, org, ai_policy, gsoc_url, status, walkthrough_verified, created_at, updated_at "
            "FROM gsoc_targets WHERE repo = ?",
            (repo,),
        ).fetchone()
        if row is None:
            return None
        return {
            "repo": row["repo"],
            "org": row["org"],
            "ai_policy": row["ai_policy"],
            "gsoc_url": row["gsoc_url"],
            "status": row["status"],
            "walkthrough_verified": bool(row["walkthrough_verified"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_targets(self, include_retired: bool = True) -> List[Dict[str, Any]]:
        """Return registered GSoC targets ordered by updated_at desc."""
        query = (
            "SELECT repo, org, ai_policy, gsoc_url, status, walkthrough_verified, created_at, updated_at "
            "FROM gsoc_targets"
        )
        if not include_retired:
            query += " WHERE status = 'active'"
        query += " ORDER BY updated_at DESC, repo ASC"
        rows = self._conn.execute(query).fetchall()
        return [
            {
                "repo": row["repo"],
                "org": row["org"],
                "ai_policy": row["ai_policy"],
                "gsoc_url": row["gsoc_url"],
                "status": row["status"],
                "walkthrough_verified": bool(row["walkthrough_verified"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
            for row in rows
        ]

    def log_pr(
        self,
        *,
        repo: str,
        pr_number: int,
        status: str,
        mentor: Optional[str] = None,
        notes: Optional[str] = None,
        walkthrough_verified: bool = False,
        now: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Insert or update a GSoC PR milestone entry for `repo`."""
        if status not in VALID_PR_STATUSES:
            raise ValueError(f"Invalid PR status {status!r}; expected one of {VALID_PR_STATUSES}")
        if pr_number <= 0:
            raise ValueError("pr_number must be positive")
        ts = time.time() if now is None else float(now)

        self._conn.execute("BEGIN IMMEDIATE")
        try:
            existing = self._conn.execute(
                "SELECT walkthrough_verified, created_at FROM gsoc_prs WHERE repo = ? AND pr_number = ?",
                (repo, int(pr_number)),
            ).fetchone()
            wt_flag = 1 if (walkthrough_verified or (existing and existing["walkthrough_verified"])) else 0
            created_at = float(existing["created_at"]) if existing is not None else ts
            clean_mentor = mentor.strip() if isinstance(mentor, str) and mentor.strip() else None

            self._conn.execute(
                """
                INSERT INTO gsoc_prs (
                    repo, pr_number, status, mentor, notes, walkthrough_verified, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(repo, pr_number) DO UPDATE SET
                    status = excluded.status,
                    mentor = COALESCE(excluded.mentor, gsoc_prs.mentor),
                    notes = COALESCE(excluded.notes, gsoc_prs.notes),
                    walkthrough_verified = MAX(gsoc_prs.walkthrough_verified, excluded.walkthrough_verified),
                    updated_at = excluded.updated_at
                """,
                (repo, int(pr_number), status, clean_mentor, notes, wt_flag, created_at, ts),
            )
            self._conn.execute("COMMIT")
        except Exception:
            self._conn.execute("ROLLBACK")
            raise

        row = self._conn.execute(
            "SELECT repo, pr_number, status, mentor, notes, walkthrough_verified, created_at, updated_at "
            "FROM gsoc_prs WHERE repo = ? AND pr_number = ?",
            (repo, int(pr_number)),
        ).fetchone()
        assert row is not None
        return {
            "repo": row["repo"],
            "pr_number": row["pr_number"],
            "status": row["status"],
            "mentor": row["mentor"],
            "notes": row["notes"],
            "walkthrough_verified": bool(row["walkthrough_verified"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_prs(self, repo: Optional[str] = None) -> List[Dict[str, Any]]:
        """List logged PRs, optionally filtered by repo."""
        if repo is not None:
            rows = self._conn.execute(
                "SELECT repo, pr_number, status, mentor, notes, walkthrough_verified, created_at, updated_at "
                "FROM gsoc_prs WHERE repo = ? ORDER BY pr_number ASC",
                (repo,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT repo, pr_number, status, mentor, notes, walkthrough_verified, created_at, updated_at "
                "FROM gsoc_prs ORDER BY repo ASC, pr_number ASC"
            ).fetchall()
        return [
            {
                "repo": row["repo"],
                "pr_number": row["pr_number"],
                "status": row["status"],
                "mentor": row["mentor"],
                "notes": row["notes"],
                "walkthrough_verified": bool(row["walkthrough_verified"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
            for row in rows
        ]

    def _compute_repo_summary(self, target: Dict[str, Any]) -> Dict[str, Any]:
        prs = self.list_prs(target["repo"])
        merged_prs = sum(1 for pr in prs if pr["status"] == "merged")
        open_prs = sum(1 for pr in prs if pr["status"] == "open")
        closed_prs = sum(1 for pr in prs if pr["status"] == "closed")
        mentors = sorted({pr["mentor"] for pr in prs if pr["mentor"]})
        mentor_interactions = sum(1 for pr in prs if pr["mentor"])
        walkthrough_verified = target["walkthrough_verified"] or any(
            pr["walkthrough_verified"] for pr in prs
        )

        ai_policy = target["ai_policy"]
        ai_compliant = ai_policy in ("allowed", "disclosure_required")

        if ai_policy == "banned":
            score = 0
        else:
            policy_pts = {"allowed": 25, "disclosure_required": 20, "unknown": 0}.get(ai_policy, 0)
            pr_pts = round((min(merged_prs, TARGET_MERGED_PRS) / TARGET_MERGED_PRS) * 45)
            mentor_pts = 15 if mentor_interactions > 0 else 0
            wt_pts = 15 if walkthrough_verified else 0
            score = policy_pts + pr_pts + mentor_pts + wt_pts

        return {
            "org": target["org"],
            "repo": target["repo"],
            "status": target["status"],
            "gsoc_url": target["gsoc_url"],
            "ai_policy": ai_policy,
            "ai_compliant": ai_compliant,
            "merged_prs": merged_prs,
            "open_prs": open_prs,
            "closed_prs": closed_prs,
            "target_merged_prs": TARGET_MERGED_PRS,
            "pr_progress": f"{merged_prs}/{TARGET_MERGED_PRS}",
            "mentor_interactions": mentor_interactions,
            "mentors": mentors,
            "walkthrough_verified": walkthrough_verified,
            "readiness_score": score,
        }

    def get_status(self) -> Dict[str, Any]:
        """Compute GSoC readiness status across all registered targets."""
        targets = self.list_targets(include_retired=True)
        active_count = sum(1 for t in targets if t["status"] == "active")
        summaries = [self._compute_repo_summary(t) for t in targets]
        return {
            "active_targets": active_count,
            "max_targets": MAX_ACTIVE_GSOC_TARGETS,
            "slot_usage": f"{active_count}/{MAX_ACTIVE_GSOC_TARGETS}",
            "over_slot_cap": active_count > MAX_ACTIVE_GSOC_TARGETS,
            "targets": summaries,
        }

    def check_readiness(
        self,
        repo: str,
        *,
        walkthrough_file: Optional[Path] = None,
        min_merged_prs: int = 1,
    ) -> Dict[str, Any]:
        """Evaluate fail-closed GSoC readiness for a target repository."""
        target = self.get_target(repo)
        if target is None:
            return {
                "repo": repo,
                "ready": False,
                "blockers": ["repo_not_targeted: register with `krittika gsoc target` first"],
                "warnings": [],
                "merged_prs": 0,
                "ai_policy": "unknown",
                "walkthrough_verified": False,
                "mentor_interactions": 0,
                "readiness_score": 0,
            }

        summary = self._compute_repo_summary(target)
        walkthrough_ok = summary["walkthrough_verified"]
        if walkthrough_file is not None and walkthrough_file.is_file():
            content = walkthrough_file.read_text(encoding="utf-8", errors="replace").strip()
            if content:
                walkthrough_ok = True

        blockers: List[str] = []
        warnings: List[str] = []

        if target["status"] != "active":
            blockers.append(f"target_not_active: status is {target['status']!r}")
        if summary["ai_policy"] == "banned":
            blockers.append("ai_policy_banned: organization bans AI-assisted contributions")
        if summary["merged_prs"] < min_merged_prs:
            blockers.append(
                f"insufficient_merged_prs: {summary['merged_prs']} merged < {min_merged_prs} required"
            )
        if not walkthrough_ok:
            blockers.append(
                "missing_walkthrough: verify human comprehension via "
                "--walkthrough-verified or --walkthrough-file"
            )

        if summary["ai_policy"] == "unknown":
            warnings.append("ai_policy_unverified: confirm org AI policy before submitting")
        elif summary["ai_policy"] == "disclosure_required":
            warnings.append("ai_disclosure_required: include explicit AI disclosure in PR/proposal")
        if summary["merged_prs"] < TARGET_MERGED_PRS:
            warnings.append(
                f"below_recommended_target: {summary['merged_prs']}/{TARGET_MERGED_PRS} merged PRs"
            )
        if summary["mentor_interactions"] == 0:
            warnings.append("no_mentor_interactions: engage with a mentor on an issue or PR")

        return {
            "repo": repo,
            "org": summary["org"],
            "ready": len(blockers) == 0,
            "blockers": blockers,
            "warnings": warnings,
            "merged_prs": summary["merged_prs"],
            "target_merged_prs": TARGET_MERGED_PRS,
            "ai_policy": summary["ai_policy"],
            "walkthrough_verified": walkthrough_ok,
            "mentor_interactions": summary["mentor_interactions"],
            "readiness_score": summary["readiness_score"],
        }


def register_gsoc_parser(subparsers: Any) -> None:
    """Register the `krittika gsoc` subcommand group on the root CLI parser."""
    gsoc_cmd = subparsers.add_parser(
        "gsoc",
        help="GSoC-only contributor tracking, 2-org focus cap, PR milestones, and readiness gates.",
    )
    gsoc_sub = gsoc_cmd.add_subparsers(dest="gsoc_command", required=True)

    target_cmd = gsoc_sub.add_parser(
        "target",
        help="Register or update a target GSoC org/repo (enforces max 2 active targets).",
    )
    target_cmd.add_argument("--org", required=True, help="GSoC organization name.")
    target_cmd.add_argument("--repo", required=True, help="Target repository (owner/repo).")
    target_cmd.add_argument(
        "--ai-policy",
        required=True,
        choices=list(VALID_AI_POLICIES),
        help="Organization AI contribution policy.",
    )
    target_cmd.add_argument("--gsoc-url", default=None, help="Optional GSoC org/ideas URL.")
    target_cmd.add_argument(
        "--retire",
        action="store_true",
        help="Mark this target as retired to free a GSoC proposal slot.",
    )
    target_cmd.add_argument(
        "--override",
        action="store_true",
        help="Allow exceeding the 2-target active focus cap.",
    )
    target_cmd.add_argument(
        "--walkthrough-verified",
        action="store_true",
        help="Mark human-comprehension walkthrough as verified for this repo.",
    )
    target_cmd.add_argument(
        "--gsoc-db",
        type=Path,
        default=DEFAULT_GSOC_DB_PATH,
        help="Path to SQLite GSoC store (default: .krittika/gsoc.db).",
    )

    log_pr_cmd = gsoc_sub.add_parser(
        "log-pr",
        help="Log a PR contribution and optional mentor interaction for a GSoC repo.",
    )
    log_pr_cmd.add_argument("--repo", required=True, help="Target repository (owner/repo).")
    log_pr_cmd.add_argument("--pr", type=int, required=True, help="Pull request number.")
    log_pr_cmd.add_argument(
        "--status",
        required=True,
        choices=list(VALID_PR_STATUSES),
        help="Pull request status.",
    )
    log_pr_cmd.add_argument("--mentor", default=None, help="Mentor GitHub handle.")
    log_pr_cmd.add_argument("--notes", default=None, help="Summary notes or evidence receipt.")
    log_pr_cmd.add_argument(
        "--walkthrough-verified",
        action="store_true",
        help="Mark human-comprehension walkthrough as verified for this PR.",
    )
    log_pr_cmd.add_argument(
        "--gsoc-db",
        type=Path,
        default=DEFAULT_GSOC_DB_PATH,
        help="Path to SQLite GSoC store (default: .krittika/gsoc.db).",
    )

    status_cmd = gsoc_sub.add_parser(
        "status",
        help="Show GSoC readiness score, merged PRs vs 3-PR target, mentors, and N/2 slot usage.",
    )
    status_cmd.add_argument(
        "--gsoc-db",
        type=Path,
        default=DEFAULT_GSOC_DB_PATH,
        help="Path to SQLite GSoC store (default: .krittika/gsoc.db).",
    )

    check_cmd = gsoc_sub.add_parser(
        "check-readiness",
        help="Fail closed if AI policy is banned, merged PRs < 1, or walkthrough is missing.",
    )
    check_cmd.add_argument("--repo", required=True, help="Target repository (owner/repo).")
    check_cmd.add_argument(
        "--walkthrough-file",
        type=Path,
        default=None,
        help="Optional path to a non-empty human-comprehension walkthrough file.",
    )
    check_cmd.add_argument(
        "--min-merged-prs",
        type=int,
        default=1,
        help="Minimum merged PRs required to pass readiness check (default: 1).",
    )
    check_cmd.add_argument(
        "--gsoc-db",
        type=Path,
        default=DEFAULT_GSOC_DB_PATH,
        help="Path to SQLite GSoC store (default: .krittika/gsoc.db).",
    )


def run_gsoc(args: argparse.Namespace) -> int:
    """CLI handler for `krittika gsoc` subcommands."""
    with GSoCStore(args.gsoc_db) as store:
        if args.gsoc_command == "target":
            try:
                target = store.set_target(
                    org=args.org,
                    repo=args.repo,
                    ai_policy=args.ai_policy,
                    gsoc_url=args.gsoc_url,
                    retire=args.retire,
                    override=args.override,
                    walkthrough_verified=args.walkthrough_verified,
                )
            except GSoCSlotCapError as exc:
                print(json.dumps({"error": "gsoc_slot_cap_exceeded", "detail": str(exc)}, indent=2))
                return 2
            status = store.get_status()
            payload: Dict[str, Any] = {
                "saved": True,
                "target": target,
                "slot_usage": status["slot_usage"],
            }
            if target["ai_policy"] == "banned":
                payload["warning"] = "org AI policy is banned; check-readiness will fail closed"
            print(json.dumps(payload, indent=2))
            return 0

        if args.gsoc_command == "log-pr":
            pr_entry = store.log_pr(
                repo=args.repo,
                pr_number=args.pr,
                status=args.status,
                mentor=args.mentor,
                notes=args.notes,
                walkthrough_verified=args.walkthrough_verified,
            )
            print(json.dumps({"logged": True, "pr": pr_entry}, indent=2))
            return 0

        if args.gsoc_command == "status":
            print(json.dumps(store.get_status(), indent=2))
            return 0

        if args.gsoc_command == "check-readiness":
            res = store.check_readiness(
                args.repo,
                walkthrough_file=args.walkthrough_file,
                min_merged_prs=args.min_merged_prs,
            )
            print(json.dumps(res, indent=2))
            return 0 if res["ready"] else 2

    return 1
