"""Deterministic, competition-aware OSS issue scout for Krittika."""

from __future__ import annotations

import json
import os
import re
import ssl
import subprocess
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence, Union

from krittika.ledger import DEFAULT_MIN_RATE_LIMIT, KrittikaLedger, RateLimitExceededError

REPRO_RE = re.compile(
    r"(Traceback \(most recent call last\)|AssertionError|TypeError|"
    r"ValueError|AttributeError|```|pytest|reproduc)",
    re.IGNORECASE,
)
PR_LINK_RE = re.compile(r"github\.com/[^/\s]+/[^/\s]+/pull/\d+|#\d+", re.IGNORECASE)
CLAIM_RE = re.compile(
    r"\b(i(?:'m| am) working on|opened (?:a )?pr|submitted (?:a )?pr|assign me|take this)\b",
    re.IGNORECASE,
)
GPU_BLOCKED_RE = re.compile(
    r"\b(?:cuda\s+out\s+of\s+memory|nccl|h100|a100|v100|rocm|triton\s+kernel|multi-?gpu|nvidia-smi|torch\.cuda)\b",
    re.IGNORECASE,
)
OS_BLOCKED_RE = re.compile(
    r"\b(?:windows[- ]only|only\s+(?:on|in)\s+windows|win32\s+only)\b",
    re.IGNORECASE,
)
PATH_OR_MODULE_RE = re.compile(
    r"(?:(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+\.(?:py|ts|tsx|js|jsx|rs|go)\b|"
    r"(?<!/)\b[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*){2,}\b)"
)


@dataclass
class ScoutCandidate:
    repo: str
    number: int
    title: str
    url: str
    score: int
    decision: str
    reasons: list[str] = field(default_factory=list)
    gate_decision: Optional[str] = None
    gate_confidence: Optional[float] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "repo": self.repo,
            "number": self.number,
            "title": self.title,
            "url": self.url,
            "score": self.score,
            "decision": self.decision,
            "reasons": self.reasons,
            "gate_decision": self.gate_decision,
            "gate_confidence": self.gate_confidence,
        }


def _resolve_github_token(explicit_token: Optional[str] = None) -> Optional[str]:
    """Resolve GitHub token from explicit arg, env vars, or `gh auth git-credential`."""
    if explicit_token:
        return explicit_token
    env_token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if env_token:
        return env_token
    try:
        proc = subprocess.run(
            ["gh", "auth", "git-credential", "get"],
            input="protocol=https\nhost=github.com\n\n",
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    for line in proc.stdout.splitlines():
        if line.startswith("password="):
            tok = line.split("=", 1)[1].strip()
            if tok:
                return tok
    return None


_LAST_RESPONSE_META = threading.local()


def _extract_header_int(headers: Any, name: str) -> Optional[int]:
    if headers is None:
        return None
    val = headers.get(name) if hasattr(headers, "get") else None
    if isinstance(val, (str, int)):
        try:
            return int(val)
        except ValueError:
            return None
    return None


def _github_get(url: str, token: Optional[str] = None) -> Any:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "krittika-scout"}
    if token:
        headers["Authorization"] = f"token {token}"
    req = urllib.request.Request(url, headers=headers)
    cafile = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    ctx = ssl.create_default_context(cafile=cafile) if cafile else None
    with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
        resp_headers = getattr(resp, "headers", None)
        etag_raw = resp_headers.get("ETag") if hasattr(resp_headers, "get") else None
        _LAST_RESPONSE_META.meta = {
            "remaining": _extract_header_int(resp_headers, "X-RateLimit-Remaining"),
            "reset_at": _extract_header_int(resp_headers, "X-RateLimit-Reset"),
            "etag": etag_raw if isinstance(etag_raw, str) else None,
        }
        return json.loads(resp.read().decode("utf-8"))


def _fetch_github_json(
    url: str,
    *,
    token: Optional[str] = None,
    ledger: Optional[KrittikaLedger] = None,
    min_rate_limit: int = DEFAULT_MIN_RATE_LIMIT,
) -> Any:
    if ledger is not None:
        if not ledger.check_rate_limit(min_rate_limit):
            raise RateLimitExceededError(
                f"GitHub API rate limit below threshold ({min_rate_limit}); failing closed."
            )
        cached = ledger.get_cached(url)
        if cached is not None:
            return cached["payload"]

    _LAST_RESPONSE_META.meta = {}
    data = _github_get(url, token=token)
    if ledger is not None:
        meta = getattr(_LAST_RESPONSE_META, "meta", {}) or {}
        if meta.get("remaining") is not None:
            ledger.record_rate_limit(
                int(meta["remaining"]),
                reset_at=float(meta["reset_at"]) if meta.get("reset_at") is not None else None,
            )
        ledger.set_cached(url, data, etag=meta.get("etag"))
    return data


def _count_competing_prs(timeline: Any) -> int:
    """Count open pull requests cross-referenced in an issue's timeline."""
    if not isinstance(timeline, list):
        return 0
    count = 0
    for ev in timeline:
        if not isinstance(ev, dict) or ev.get("event") != "cross-referenced":
            continue
        source_issue = (ev.get("source") or {}).get("issue") or {}
        if source_issue.get("pull_request") and source_issue.get("state") == "open":
            count += 1
    return count


def score_issue(
    repo: str,
    issue: dict[str, Any],
    *,
    comments: Sequence[dict[str, Any]] = (),
    open_prs_by_author: int = 0,
    max_open_prs_per_author: int = 2,
    competing_pr_count: int = 0,
    gate_result: Optional[dict[str, Any]] = None,
    allow_gpu: bool = False,
    allow_os_specific: bool = False,
    now: Optional[datetime] = None,
) -> ScoutCandidate:
    """Deterministically screen and score an issue for PR readiness."""
    num = int(issue["number"])
    title = str(issue.get("title", ""))
    url = str(issue.get("html_url", f"https://github.com/{repo}/issues/{num}"))
    body = str(issue.get("body") or "")
    labels = {str(lb.get("name", "")).lower() for lb in issue.get("labels", []) if isinstance(lb, dict)}
    reasons: list[str] = []

    if issue.get("pull_request"):
        return ScoutCandidate(repo, num, title, url, 0, "REJECT", ["is_pull_request"])
    if issue.get("assignees"):
        return ScoutCandidate(repo, num, title, url, 0, "REJECT", ["already_assigned"])
    if competing_pr_count > 0:
        return ScoutCandidate(repo, num, title, url, 0, "REJECT", [f"competing_prs={competing_pr_count}"])
    if open_prs_by_author >= max_open_prs_per_author:
        return ScoutCandidate(
            repo,
            num,
            title,
            url,
            0,
            "REJECT",
            [f"author_open_pr_cap_reached={open_prs_by_author}/{max_open_prs_per_author}"],
        )

    for c in comments:
        cbody = str(c.get("body") or "")
        if CLAIM_RE.search(cbody) or "/pull/" in cbody:
            return ScoutCandidate(repo, num, title, url, 0, "REJECT", ["comment_claim_or_pr_link"])

    env_text = f"{title}\n{body}"
    if (not allow_gpu and GPU_BLOCKED_RE.search(env_text)) or (
        not allow_os_specific and OS_BLOCKED_RE.search(env_text)
    ):
        return ScoutCandidate(repo, num, title, url, 0, "REJECT", ["requires_gpu_or_windows"])

    gate_decision = None
    gate_conf = None
    if gate_result is not None:
        gate_decision = str(gate_result.get("decision", "UNKNOWN"))
        gate_conf = gate_result.get("systemone_confidence")
        if gate_decision != "ALLOW":
            return ScoutCandidate(
                repo,
                num,
                title,
                url,
                0,
                "REJECT",
                [f"krittika_gate={gate_decision}"],
                gate_decision=gate_decision,
                gate_confidence=gate_conf,
            )

    score = 0
    if REPRO_RE.search(body):
        score += 35
        reasons.append("repro_or_traceback")
    if PATH_OR_MODULE_RE.search(body):
        score += 15
        reasons.append("concrete_file_or_module_path")
    if "question" in labels and not REPRO_RE.search(body):
        return ScoutCandidate(repo, num, title, url, 0, "REJECT", ["question_without_repro"])

    c_count = int(issue.get("comments", len(comments)))
    if c_count == 0:
        score += 25
        reasons.append("zero_comments")
    elif c_count <= 2:
        score += 15
        reasons.append("low_discussion")

    if labels & {"bug", "good first issue", "confirmed", "regression"}:
        score += 20
        reasons.append("bug_label")

    updated_raw = str(issue.get("updated_at") or "")
    if updated_raw:
        try:
            updated_dt = datetime.fromisoformat(updated_raw.replace("Z", "+00:00"))
            ref_now = now or datetime.now(timezone.utc)
            if (ref_now - updated_dt).days <= 14:
                score += 10
                reasons.append("fresh_14d")
        except ValueError:
            reasons.append("unparseable_updated_at")

    if gate_decision == "ALLOW":
        score += 10
        reasons.append("gate_allow")

    decision = "ALLOW" if score >= 45 else "SKIP_LOW_SIGNAL"
    if decision != "ALLOW":
        reasons.append("low_repro_signal")
    return ScoutCandidate(
        repo=repo,
        number=num,
        title=title,
        url=url,
        score=min(100, score),
        decision=decision,
        reasons=reasons,
        gate_decision=gate_decision,
        gate_confidence=gate_conf,
    )


def run_check_repo(gate_bin: str, repo: str, issue_num: int) -> Optional[dict[str, Any]]:
    proc = subprocess.run(
        [gate_bin, "check-repo", "--repo", repo, "--issue", str(issue_num)],
        capture_output=True,
        text=True,
        check=False,
    )
    if not proc.stdout.strip():
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def scout_repos(
    repos: Sequence[str],
    *,
    author: Optional[str] = None,
    limit_per_repo: int = 10,
    max_open_prs_per_author: int = 2,
    run_gate: bool = True,
    gate_bin: str = "krittika-gate",
    allow_gpu: bool = False,
    allow_os_specific: bool = False,
    token: Optional[str] = None,
    ledger_db: Optional[Union[str, Path]] = None,
    min_rate_limit: int = DEFAULT_MIN_RATE_LIMIT,
    ledger: Optional[KrittikaLedger] = None,
) -> dict[str, Any]:
    tok = _resolve_github_token(token)
    accepted: list[ScoutCandidate] = []
    rejected: list[ScoutCandidate] = []
    skipped_repos: list[dict[str, str]] = []
    owns_ledger = ledger is None and ledger_db is not None
    active_ledger = ledger if ledger is not None else (KrittikaLedger(ledger_db) if ledger_db else None)

    try:
        for repo in repos:
            if active_ledger is not None and active_ledger.is_repo_open(repo):
                skipped_repos.append({"repo": repo, "reason": "circuit_breaker_open"})
                continue

            open_prs_count = 0
            if author:
                q = urllib.parse.quote(f"repo:{repo} is:pr is:open author:{author}")
                res = _fetch_github_json(
                    f"https://api.github.com/search/issues?q={q}",
                    token=tok,
                    ledger=active_ledger,
                    min_rate_limit=min_rate_limit,
                )
                open_prs_count = int(res.get("total_count", 0))

            issues = _fetch_github_json(
                f"https://api.github.com/repos/{repo}/issues?state=open&sort=updated&direction=desc&per_page={limit_per_repo}",
                token=tok,
                ledger=active_ledger,
                min_rate_limit=min_rate_limit,
            )
            for iss in issues:
                if iss.get("pull_request"):
                    continue
                num = int(iss["number"])
                if active_ledger is not None and active_ledger.is_issue_claimed(repo, num):
                    rejected.append(
                        ScoutCandidate(
                            repo=repo,
                            number=num,
                            title=str(iss.get("title", "")),
                            url=str(iss.get("html_url", f"https://github.com/{repo}/issues/{num}")),
                            score=0,
                            decision="REJECT",
                            reasons=["already_claimed_in_ledger"],
                        )
                    )
                    continue
                comments: list[dict[str, Any]] = []
                if int(iss.get("comments", 0)) > 0:
                    comments = _fetch_github_json(
                        f"https://api.github.com/repos/{repo}/issues/{num}/comments?per_page=10",
                        token=tok,
                        ledger=active_ledger,
                        min_rate_limit=min_rate_limit,
                    )
                try:
                    timeline = _fetch_github_json(
                        f"https://api.github.com/repos/{repo}/issues/{num}/timeline?per_page=30",
                        token=tok,
                        ledger=active_ledger,
                        min_rate_limit=min_rate_limit,
                    )
                except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
                    timeline = []
                competing_pr_count = _count_competing_prs(timeline)
                gate_res = run_check_repo(gate_bin, repo, num) if run_gate else None
                cand = score_issue(
                    repo,
                    iss,
                    comments=comments,
                    open_prs_by_author=open_prs_count,
                    max_open_prs_per_author=max_open_prs_per_author,
                    competing_pr_count=competing_pr_count,
                    gate_result=gate_res,
                    allow_gpu=allow_gpu,
                    allow_os_specific=allow_os_specific,
                )
                if cand.decision == "ALLOW":
                    accepted.append(cand)
                else:
                    rejected.append(cand)
    finally:
        if owns_ledger and active_ledger is not None:
            active_ledger.close()

    accepted.sort(key=lambda c: (-c.score, c.repo, c.number))
    return {
        "accepted": [c.to_dict() for c in accepted],
        "rejected_count": len(rejected),
        "rejected": [c.to_dict() for c in rejected[:15]],
        "skipped_repos": skipped_repos,
    }
