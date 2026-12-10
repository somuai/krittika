"""Deterministic, signal-ranked OSS issue scouting for Krittika."""

from __future__ import annotations

import json
import os
import re
import ssl
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

REPRO_RE = re.compile(
    r"(Traceback|AssertionError|TypeError|ValueError|Error:|Exception|"
    r"[a-zA-Z0-9_./-]+\.(?:py|ts|tsx|js|go|rs)(?::\d+)?)",
)


@dataclass
class ScoutCandidate:
    repo: str
    issue_number: int
    title: str
    url: str
    score: int
    eligible: bool
    reasons: list[str]
    competing_prs: int
    author_open_prs: int
    check_repo_decision: str
    comments: int
    updated_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolve_github_token(username: Optional[str] = None) -> Optional[str]:
    for env_key in ("GH_TOKEN", "GITHUB_TOKEN"):
        val = os.environ.get(env_key, "").strip()
        if val:
            return val
    try:
        payload = "protocol=https\nhost=github.com\n"
        if username:
            payload += f"username={username}\n"
        payload += "\n"
        proc = subprocess.run(
            ["gh", "auth", "git-credential", "get"],
            input=payload,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                if line.startswith("password="):
                    tok = line.split("=", 1)[1].strip()
                    if tok:
                        return tok
    except OSError:
        pass
    return None


def _github_ssl_context() -> ssl.SSLContext:
    ca = os.environ.get("SSL_CERT_FILE") or os.environ.get("CURL_CA_BUNDLE")
    if ca and Path(ca).exists():
        return ssl.create_default_context(cafile=ca)
    return ssl.create_default_context()


def github_get_json(url: str, token: Optional[str] = None) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "krittika-scout",
    }
    if token:
        headers["Authorization"] = f"token {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20, context=_github_ssl_context()) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _run_check_repo(repo: str, issue_number: int, gate_bin: str = "krittika-gate") -> dict[str, Any]:
    cmd = [gate_bin, "check-repo", "--repo", repo, "--issue", str(issue_number)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    except FileNotFoundError:
        return {"decision": "UNKNOWN", "reasons": ["krittika-gate binary not found"]}
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"decision": "BLOCK" if proc.returncode != 0 else "ALLOW", "reasons": [proc.stderr.strip()]}


def _days_since(iso_ts: str, now: Optional[datetime] = None) -> float:
    if not iso_ts:
        return 999.0
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        ref = now or datetime.now(timezone.utc)
        return max(0.0, (ref - dt).total_seconds() / 86400.0)
    except ValueError:
        return 999.0


def score_issue_candidate(
    *,
    repo: str,
    issue: dict[str, Any],
    competing_prs: int,
    author_open_prs: int,
    check_repo_result: dict[str, Any],
    max_author_open_prs: int = 2,
    now: Optional[datetime] = None,
) -> ScoutCandidate:
    reasons: list[str] = []
    eligible = True
    score = 0

    assignees = issue.get("assignees") or ([issue["assignee"]] if issue.get("assignee") else [])
    if assignees:
        eligible = False
        reasons.append(f"already assigned ({len(assignees)})")
    else:
        score += 15

    if competing_prs > 0:
        eligible = False
        reasons.append(f"{competing_prs} competing open PR(s)")
    else:
        score += 25

    if author_open_prs >= max_author_open_prs:
        eligible = False
        reasons.append(f"author already has {author_open_prs} open PR(s) in {repo}")

    decision = str(check_repo_result.get("decision", "UNKNOWN"))
    if decision == "ALLOW":
        score += 30
    elif decision in ("BLOCK", "ESCALATE_MANUAL_REVIEW"):
        eligible = False
        gate_reasons = check_repo_result.get("reasons") or []
        reasons.append(f"check-repo={decision}" + (f": {gate_reasons[0]}" if gate_reasons else ""))
    else:
        reasons.append(f"check-repo={decision}")

    body = str(issue.get("body") or "")
    title = str(issue.get("title") or "")
    if REPRO_RE.search(body) or REPRO_RE.search(title):
        score += 20
        reasons.append("has repro/trace/file signal")

    age_days = _days_since(str(issue.get("updated_at") or ""), now=now)
    if age_days <= 14.0:
        score += 10
        reasons.append(f"fresh ({age_days:.1f}d)")

    comments = int(issue.get("comments") or 0)
    if comments <= 2:
        score += 5

    return ScoutCandidate(
        repo=repo,
        issue_number=int(issue["number"]),
        title=title,
        url=str(issue.get("html_url") or ""),
        score=score,
        eligible=eligible,
        reasons=reasons,
        competing_prs=competing_prs,
        author_open_prs=author_open_prs,
        check_repo_decision=decision,
        comments=comments,
        updated_at=str(issue.get("updated_at") or ""),
    )


def scout_repos(
    repos: Sequence[str],
    *,
    author: Optional[str] = None,
    limit: int = 10,
    per_repo: int = 10,
    max_author_open_prs: int = 2,
    gate_bin: str = "krittika-gate",
    token: Optional[str] = None,
    fetcher: Callable[[str, Optional[str]], Any] = github_get_json,
    repo_checker: Callable[[str, int, str], dict[str, Any]] = _run_check_repo,
) -> dict[str, Any]:
    tok = token if token is not None else resolve_github_token(author)
    candidates: list[ScoutCandidate] = []
    skipped_repos: list[dict[str, Any]] = []

    for repo in repos:
        repo = repo.strip()
        if not repo:
            continue
        author_open_prs = 0
        if author:
            q_prs = urllib.parse.quote(f"repo:{repo} is:pr is:open author:{author}")
            try:
                pr_search = fetcher(f"https://api.github.com/search/issues?q={q_prs}&per_page=10", tok)
                author_open_prs = int(pr_search.get("total_count", 0))
            except urllib.error.HTTPError as exc:
                skipped_repos.append({"repo": repo, "reason": f"HTTP {exc.code}"})
                continue

        if author and author_open_prs >= max_author_open_prs:
            skipped_repos.append(
                {"repo": repo, "reason": f"author open PR cap ({author_open_prs}>={max_author_open_prs})"}
            )
            continue

        q_issues = urllib.parse.quote(f"repo:{repo} is:issue is:open no:assignee sort:updated-desc")
        try:
            issues_resp = fetcher(
                f"https://api.github.com/search/issues?q={q_issues}&per_page={per_repo}", tok
            )
        except urllib.error.HTTPError as exc:
            skipped_repos.append({"repo": repo, "reason": f"HTTP {exc.code}"})
            continue

        for item in issues_resp.get("items", []):
            num = int(item["number"])
            q_comp = urllib.parse.quote(f"repo:{repo} is:pr is:open {num}")
            comp_prs = 0
            try:
                comp_resp = fetcher(f"https://api.github.com/search/issues?q={q_comp}&per_page=5", tok)
                for pr_item in comp_resp.get("items", []):
                    text = f"{pr_item.get('title', '')}\n{pr_item.get('body', '')}"
                    if re.search(rf"(?:#|issues/){num}\b", text):
                        comp_prs += 1
            except urllib.error.HTTPError:
                comp_prs = 0

            gate_res = repo_checker(repo, num, gate_bin)
            cand = score_issue_candidate(
                repo=repo,
                issue=item,
                competing_prs=comp_prs,
                author_open_prs=author_open_prs,
                check_repo_result=gate_res,
                max_author_open_prs=max_author_open_prs,
            )
            candidates.append(cand)

    eligible = sorted(
        [c for c in candidates if c.eligible], key=lambda c: (-c.score, c.comments, c.issue_number)
    )
    rejected = sorted([c for c in candidates if not c.eligible], key=lambda c: (-c.score, c.issue_number))
    return {
        "eligible": [c.to_dict() for c in eligible[:limit]],
        "rejected_count": len(rejected),
        "skipped_repos": skipped_repos,
        "total_scanned": len(candidates),
    }
