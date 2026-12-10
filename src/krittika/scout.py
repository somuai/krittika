"""Deterministic, competition-aware OSS issue scout for Krittika."""

from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional, Sequence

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


def _github_get(url: str, token: Optional[str] = None) -> Any:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "krittika-scout"}
    if token:
        headers["Authorization"] = f"token {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def score_issue(
    repo: str,
    issue: dict[str, Any],
    *,
    comments: Sequence[dict[str, Any]] = (),
    open_prs_by_author: int = 0,
    max_open_prs_per_author: int = 2,
    competing_pr_count: int = 0,
    gate_result: Optional[dict[str, Any]] = None,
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
    token: Optional[str] = None,
) -> dict[str, Any]:
    tok = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    accepted: list[ScoutCandidate] = []
    rejected: list[ScoutCandidate] = []

    for repo in repos:
        open_prs_count = 0
        if author:
            q = urllib.parse.quote(f"repo:{repo} is:pr is:open author:{author}")
            res = _github_get(f"https://api.github.com/search/issues?q={q}", token=tok)
            open_prs_count = int(res.get("total_count", 0))

        issues = _github_get(
            f"https://api.github.com/repos/{repo}/issues?state=open&sort=updated&direction=desc&per_page={limit_per_repo}",
            token=tok,
        )
        for iss in issues:
            if iss.get("pull_request"):
                continue
            num = int(iss["number"])
            comments: list[dict[str, Any]] = []
            if int(iss.get("comments", 0)) > 0:
                comments = _github_get(
                    f"https://api.github.com/repos/{repo}/issues/{num}/comments?per_page=10",
                    token=tok,
                )
            gate_res = run_check_repo(gate_bin, repo, num) if run_gate else None
            cand = score_issue(
                repo,
                iss,
                comments=comments,
                open_prs_by_author=open_prs_count,
                max_open_prs_per_author=max_open_prs_per_author,
                gate_result=gate_res,
            )
            if cand.decision == "ALLOW":
                accepted.append(cand)
            else:
                rejected.append(cand)

    accepted.sort(key=lambda c: (-c.score, c.repo, c.number))
    return {
        "accepted": [c.to_dict() for c in accepted],
        "rejected_count": len(rejected),
        "rejected": [c.to_dict() for c in rejected[:15]],
    }
