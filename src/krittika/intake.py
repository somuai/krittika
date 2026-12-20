"""L6-grade yap-to-spec intake and structured AI-agent prompt compiler.

Combines deterministic noise/filler stripping, canonical L6 terminology
normalization, contradiction & ambiguity detection, brownfield repo-context
discovery (constitution + stack + test runner), EARS acceptance criteria
(``WHEN / IF / WHILE / THE <system> SHALL``), traceable phased ``tasks.md``
(``REQ -> AC -> T``), and SHA-256 spec pinning with zero third-party deps.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_FILLER_RE = re.compile(
    r"\b(?:um+|uh+|er+|ah+|like,?\s+|you know,?\s+|basically,?\s+|actually,?\s+|"
    r"literally,?\s+|i mean,?\s+|kind of\s+|sort of\s+|pretty much\s+|"
    r"honestly,?\s+|just like\s+|stuff like that|or whatever|and all that|"
    r"you get what i mean|does that make sense)\b",
    re.IGNORECASE,
)

_WHITESPACE_RE = re.compile(r"[ \t]+")
_SENTENCE_SPLIT_RE = re.compile(r"(?:[.!?\n;]+|\s+--\s+)+")

# (regex, canonical L6 term, domain, engineering implication)
_TERM_GLOSSARY: Tuple[Tuple[re.Pattern[str], str, str, str], ...] = (
    (
        re.compile(
            r"\b(?:super\s+fast|really\s+fast|blazing\s+fast|instant|no\s+lag|snappy|low\s+latency)\b",
            re.I,
        ),
        "p95/p99 latency SLO",
        "performance",
        "Specify numeric latency targets (e.g., p95 < 200ms) and hot-path I/O budget.",
    ),
    (
        re.compile(
            r"\b(?:don'?t\s+lose\s+data|never\s+lose|if\s+it\s+crashes|survives?\s+crash|crash[- ]safe|durable)\b",
            re.I,
        ),
        "durability / WAL / crash recovery",
        "reliability",
        "Define persistence boundary, atomic write/transaction semantics, and restart recovery.",
    ),
    (
        re.compile(
            r"\b(?:run\s+twice|double[- ]charge|duplicate\s+request|retry\s+safely|idempoten\w*)\b",
            re.I,
        ),
        "idempotency key & deduplication",
        "reliability",
        "Enforce idempotency keys, unique DB constraints, and safe retry semantics.",
    ),
    (
        re.compile(
            r"\b(?:stop\s+(?:people|users|bots)\s+spam\w*|spam\s+protect\w*|"
            r"too\s+many\s+requests|abuse\s+protect\w*|rate\s+limit\w*)\b",
            re.I,
        ),
        "rate limiting & backpressure",
        "security",
        "Specify quota window, burst limit, key (IP/user/API key), and 429 behavior.",
    ),
    (
        re.compile(
            r"\b(?:login\s+with\s+google|sign\s+in\s+with|google\s+login|sso|oauth|oidc|jwt|login\s+system)\b",
            re.I,
        ),
        "OAuth 2.0 / OIDC authentication & session lifecycle",
        "security",
        "Define token storage (HttpOnly cookie vs bearer), refresh/revocation, and CSRF protection.",
    ),
    (
        re.compile(
            r"\b(?:roles?|admin\s+only|permissions?|who\s+can\s+see|multi[- ]tenant|organizations?|teams?)\b",
            re.I,
        ),
        "RBAC / tenant isolation (AuthZ)",
        "security",
        "Enforce server-side row/tenant scoping on every query; never trust client-supplied tenant IDs.",
    ),
    (
        re.compile(
            r"\b(?:postgres|postgresql|sql|database|db|store\s+it\s+in\s+a?\s*table|migrations?)\b",
            re.I,
        ),
        "PostgreSQL schema, transactions & migrations",
        "data",
        "Define normalized schema, indexes, foreign keys, and reversible migrations.",
    ),
    (
        re.compile(
            r"\b(?:background\s+job|run\s+in\s+the\s+background|async\s+queue|"
            r"worker|cron|scheduled\s+task|job\s+queue)\b",
            re.I,
        ),
        "durable async job queue & DLQ",
        "reliability",
        "Specify queue backend, retry backoff with jitter, max attempts, and dead-letter handling.",
    ),
    (
        re.compile(
            r"\b(?:real[- ]time|live\s+updates?|push\s+updates?|chat|streaming|websockets?|sse)\b",
            re.I,
        ),
        "WebSockets / SSE streaming transport",
        "api",
        "Define reconnect behavior, ordering guarantees, backpressure, and fan-out scaling.",
    ),
    (
        re.compile(
            r"\b(?:undo|roll\s*back|revert|audit\s+log|history\s+of\s+changes|version\s+history)\b",
            re.I,
        ),
        "append-only audit log / compensating action",
        "data",
        "Specify retention, immutability, actor attribution, and rollback invariants.",
    ),
    (
        re.compile(r"\b(?:ai\s+agent|llm|chatbot|rag|prompt|evals?|hallucinat\w*|guardrail\w*)\b", re.I),
        "bounded LLM runtime & deterministic gates",
        "ai_agent",
        "Separate probabilistic model output from deterministic validation, schema checks, and eval suites.",
    ),
    (
        re.compile(r"\b(?:upload|files?|images?|pdf|video|attachments?|s3|bucket)\b", re.I),
        "object storage with pre-signed uploads & MIME limits",
        "security",
        "Validate file size, content-type sniffing, virus/SSRF checks, and orphan cleanup.",
    ),
    (
        re.compile(r"\b(?:search|fuzzy|full[- ]text|filter|semantic\s+search|embeddings?|vector)\b", re.I),
        "search indexing & ranking strategy",
        "data",
        "Choose lexical (FTS/GIN) vs vector index, recall/latency target, and re-index path.",
    ),
    (
        re.compile(r"\b(?:payments?|billing|stripe|subscription|checkout|invoice)\b", re.I),
        "webhook-driven billing & ledger consistency",
        "reliability",
        "Verify webhook signatures, handle out-of-order events idempotently, and reconcile state.",
    ),
    (
        re.compile(
            r"\b(?:works?\s+on\s+(?:my\s+)?phone|mobile|responsive|dark\s+mode|accessible|a11y)\b",
            re.I,
        ),
        "responsive UI & WCAG accessibility",
        "frontend",
        "Specify viewport breakpoints, keyboard navigation, contrast >= 4.5:1, and loading/error states.",
    ),
    (
        re.compile(
            r"\b(?:scale\s+to\s+millions|huge\s+traffic|viral|lots\s+of\s+users|high\s+scale)\b", re.I
        ),
        "horizontal scaling & capacity envelope",
        "performance",
        "Quantify peak QPS, concurrent users, data growth/month, and bottleneck tier.",
    ),
    (
        re.compile(
            r"\b(?:logs?|metrics?|alerts?|dashboard|monitor\w*|debug\s+in\s+prod|tracing|otel|opentelemetry)\b",
            re.I,
        ),
        "structured logging, metrics & tracing (OTel)",
        "observability",
        "Define golden signals (latency, errors, traffic, saturation) and alert thresholds.",
    ),
    (
        re.compile(r"\b(?:cache|redis|avoid\s+hitting\s+(?:the\s+)?db|speed\s+up\s+reads)\b", re.I),
        "caching strategy & invalidation policy",
        "performance",
        "Define TTL, invalidation trigger, stampede protection, and stale-read tolerance.",
    ),
)

_CONTRADICTION_RULES: Tuple[Tuple[re.Pattern[str], re.Pattern[str], str, str], ...] = (
    (
        re.compile(r"\b(?:real[- ]time|instant|live)\b", re.I),
        re.compile(r"\b(?:batch|nightly|daily\s+job|once\s+a\s+day)\b", re.I),
        "real-time vs. batch processing",
        "Which path must be real-time (synchronous/streaming) vs. deferred to batch/async?",
    ),
    (
        re.compile(r"\b(?:offline[- ]first|works?\s+offline)\b", re.I),
        re.compile(
            r"\b(?:always\s+consistent|single\s+source\s+of\s+truth|strong\s+consistency|zero\s+conflicts?)\b",
            re.I,
        ),
        "offline-first vs. strong consistency",
        "How should offline write conflicts reconcile on reconnect (LWW, CRDT, server-wins, or manual merge)?",
    ),
    (
        re.compile(r"\b(?:mvp|simple|minimal|tiny|quick\s+prototype)\b", re.I),
        re.compile(
            r"\b(?:everything|all\s+features|enterprise|scale\s+to\s+millions|multi[- ]region)\b", re.I
        ),
        "minimal MVP vs. full enterprise scope",
        "Which 1-3 vertical-slice capabilities ship in v1, and what moves explicitly to Non-Goals?",
    ),
    (
        re.compile(r"\b(?:no\s+database|stateless|zero\s+storage)\b", re.I),
        re.compile(r"\b(?:history|audit\s+log|save\s+user|persist|undo|login)\b", re.I),
        "stateless design vs. persisted state",
        "Where does durable state live (PostgreSQL, SQLite WAL, Redis, object store, or external API)?",
    ),
)

_AMBIGUOUS_TERM_RE = re.compile(
    r"\b(?:fast|faster|scalable|secure|simple|clean|cheap|soon|asap|tbd|todo|"
    r"smart|flexible|robust|enterprise|handle\s+everything|never\s+fails?|magic|etc\.?)\b",
    re.IGNORECASE,
)

_NON_GOAL_RE = re.compile(
    r"\b(?:don'?t\s+(?:need|want|build|touch|change)|not\s+in\s+scope|out\s+of\s+scope|"
    r"skip\s+for\s+now|later|v2|phase\s*2|without\s+(?:adding|building|touching)|no\s+need\s+for)\b",
    re.IGNORECASE,
)
_DATA_HINT_RE = re.compile(
    r"\b(?:schema|table|model|field|column|json|api|endpoint|route|webhook|"
    r"payload|event|record|database|db|postgres|sqlite|redis)\b",
    re.IGNORECASE,
)
_FAILURE_HINT_RE = re.compile(
    r"\b(?:fail\w*|error|crash\w*|timeout|retry|duplicate|race|deadlock|"
    r"offline|down|invalid|fallback|corrupt|exception|edge\s+case)\b",
    re.IGNORECASE,
)
_SECURITY_HINT_RE = re.compile(
    r"\b(?:auth\w*|login|token|secret|key|pii|gdpr|encrypt\w*|rbac|permission|"
    r"tenant|inject\w*|ssrf|xss|csrf|rate\s+limit\w*|sandbox)\b",
    re.IGNORECASE,
)
_PERF_HINT_RE = re.compile(
    r"\b(?:\d+\s*(?:ms|s|sec|rps|qps|mb|gb|kb|users?|req/s)|p50|p95|p99|"
    r"latency|throughput|budget|memory|cpu|slo|sla)\b",
    re.IGNORECASE,
)
_VERIFY_HINT_RE = re.compile(
    r"\b(?:test|pytest|vitest|jest|benchmark|eval|metric|verify|assert|"
    r"ci|playwright|e2e|red[- ]on[- ]base|canary|rollback)\b",
    re.IGNORECASE,
)
_GOAL_HINT_RE = re.compile(
    r"\b(?:want\s+to\s+build|building|goal|so\s+that|so\s+users?\s+can|"
    r"need\s+(?:a|an|to)|help\s+users?|problem\s+is|pain\s+point|trying\s+to)\b",
    re.IGNORECASE,
)
_CONSTITUTION_FILES: Tuple[str, ...] = (
    "AGENTS.md",
    "CLAUDE.md",
    "CONTRIBUTING.md",
    ".cursorrules",
    ".github/copilot-instructions.md",
)


@dataclass(frozen=True)
class RepoContext:
    """Brownfield context discovered directly from the target repository."""

    change_mode: str  # "greenfield" | "brownfield"
    languages: List[str] = field(default_factory=list)
    test_runners: List[str] = field(default_factory=list)
    constitution_files: List[str] = field(default_factory=list)
    top_level_dirs: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "change_mode": self.change_mode,
            "languages": list(self.languages),
            "test_runners": list(self.test_runners),
            "constitution_files": list(self.constitution_files),
            "top_level_dirs": list(self.top_level_dirs),
        }


@dataclass(frozen=True)
class NormalizedTerm:
    """Mapping from casual user wording to canonical L6 engineering vocabulary."""

    raw_phrase: str
    canonical_term: str
    domain: str
    implication: str

    def to_dict(self) -> Dict[str, str]:
        return {
            "raw_phrase": self.raw_phrase,
            "canonical_term": self.canonical_term,
            "domain": self.domain,
            "implication": self.implication,
        }


@dataclass(frozen=True)
class ClarifyingQuestion:
    """High-signal L6 clarifying question with concrete options."""

    id: str
    dimension: str
    severity: str  # "blocker" | "should_clarify"
    question: str
    why_it_matters: str
    options: Tuple[str, ...] = ()
    recommended: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "dimension": self.dimension,
            "severity": self.severity,
            "question": self.question,
            "why_it_matters": self.why_it_matters,
            "options": list(self.options),
            "recommended": self.recommended,
        }


@dataclass(frozen=True)
class ExecutionTask:
    """Discrete, phase-gated task traced back to REQ and AC IDs."""

    id: str
    phase: str
    title: str
    refs: Tuple[str, ...] = ()
    verification: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "phase": self.phase,
            "title": self.title,
            "refs": list(self.refs),
            "verification": self.verification,
        }


@dataclass(frozen=True)
class StructuredSpec:
    """Structured AI-ready engineering specification compiled from raw user input."""

    mode: str  # "app" | "oss"
    title: str
    raw_summary: str
    problem_and_outcome: List[str] = field(default_factory=list)
    functional_requirements: List[str] = field(default_factory=list)
    data_and_contracts: List[str] = field(default_factory=list)
    non_functional_slos: List[str] = field(default_factory=list)
    failure_modes_and_edge_cases: List[str] = field(default_factory=list)
    security_and_constraints: List[str] = field(default_factory=list)
    non_goals: List[str] = field(default_factory=list)
    verification_and_rollout: List[str] = field(default_factory=list)
    acceptance_criteria: List[str] = field(default_factory=list)
    requirement_ids: List[str] = field(default_factory=list)
    tasks: List[ExecutionTask] = field(default_factory=list)
    repo_context: Optional[RepoContext] = None
    glossary: List[NormalizedTerm] = field(default_factory=list)
    contradictions: List[str] = field(default_factory=list)
    ambiguous_terms: List[str] = field(default_factory=list)
    open_questions: List[ClarifyingQuestion] = field(default_factory=list)
    locked_decisions: Dict[str, str] = field(default_factory=dict)
    blast_radius_budget: Dict[str, int] = field(default_factory=dict)
    spec_sha256: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "title": self.title,
            "spec_sha256": self.spec_sha256,
            "raw_summary": self.raw_summary,
            "repo_context": self.repo_context.to_dict() if self.repo_context else None,
            "requirement_ids": list(self.requirement_ids),
            "problem_and_outcome": list(self.problem_and_outcome),
            "functional_requirements": list(self.functional_requirements),
            "data_and_contracts": list(self.data_and_contracts),
            "non_functional_slos": list(self.non_functional_slos),
            "failure_modes_and_edge_cases": list(self.failure_modes_and_edge_cases),
            "security_and_constraints": list(self.security_and_constraints),
            "non_goals": list(self.non_goals),
            "verification_and_rollout": list(self.verification_and_rollout),
            "acceptance_criteria": list(self.acceptance_criteria),
            "tasks": [t.to_dict() for t in self.tasks],
            "glossary": [g.to_dict() for g in self.glossary],
            "contradictions": list(self.contradictions),
            "ambiguous_terms": list(self.ambiguous_terms),
            "open_questions": [q.to_dict() for q in self.open_questions],
            "locked_decisions": dict(self.locked_decisions),
            "blast_radius_budget": dict(self.blast_radius_budget),
        }


def inspect_repo_context(repo_dir: Path) -> RepoContext:
    """Detect brownfield stack, test runners, and constitution files without modifying disk."""
    if not repo_dir.is_dir():
        return RepoContext(change_mode="greenfield")

    languages: List[str] = []
    test_runners: List[str] = []
    constitution: List[str] = []
    top_dirs = sorted(
        p.name
        for p in repo_dir.iterdir()
        if p.is_dir() and not p.name.startswith(".") and p.name != "node_modules"
    )[:12]

    for rel in _CONSTITUTION_FILES:
        if (repo_dir / rel).is_file():
            constitution.append(rel)

    if (repo_dir / "pyproject.toml").is_file() or (repo_dir / "setup.py").is_file():
        languages.append("python")
        test_runners.append("pytest")
    if (repo_dir / "package.json").is_file():
        languages.append("javascript/typescript")
        pkg_text = (repo_dir / "package.json").read_text(encoding="utf-8", errors="ignore")
        if "vitest" in pkg_text:
            test_runners.append("vitest")
        elif "jest" in pkg_text:
            test_runners.append("jest")
        else:
            test_runners.append("npm test")
    if (repo_dir / "go.mod").is_file():
        languages.append("go")
        test_runners.append("go test ./...")
    if (repo_dir / "Cargo.toml").is_file():
        languages.append("rust")
        test_runners.append("cargo test")

    is_brownfield = bool(languages or constitution or top_dirs)
    return RepoContext(
        change_mode="brownfield" if is_brownfield else "greenfield",
        languages=languages,
        test_runners=test_runners,
        constitution_files=constitution,
        top_level_dirs=top_dirs,
    )


def compute_spec_sha256(payload: Mapping[str, Any]) -> str:
    """Compute canonical SHA-256 over the spec content (excluding `spec_sha256` itself)."""
    filtered = {k: v for k, v in payload.items() if k != "spec_sha256"}
    canonical = json.dumps(filtered, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _clean_text(text: str) -> str:
    cleaned = _FILLER_RE.sub("", text)
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r",{2,}", ",", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned)
    return cleaned.strip(" ,")


def _split_clauses(raw_text: str) -> List[str]:
    clauses: List[str] = []
    seen: set[str] = set()
    for part in _SENTENCE_SPLIT_RE.split(raw_text):
        cleaned = _clean_text(part)
        if len(cleaned) < 8:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            clauses.append(cleaned)
    return clauses


def _extract_glossary(raw_text: str) -> List[NormalizedTerm]:
    terms: List[NormalizedTerm] = []
    seen: set[str] = set()
    for pattern, canonical, domain, implication in _TERM_GLOSSARY:
        match = pattern.search(raw_text)
        if match and canonical not in seen:
            seen.add(canonical)
            terms.append(
                NormalizedTerm(
                    raw_phrase=match.group(0).strip(),
                    canonical_term=canonical,
                    domain=domain,
                    implication=implication,
                )
            )
    return terms


def _detect_contradictions(raw_text: str) -> List[Tuple[str, str]]:
    found: List[Tuple[str, str]] = []
    for pat_a, pat_b, label, question in _CONTRADICTION_RULES:
        if pat_a.search(raw_text) and pat_b.search(raw_text):
            found.append((label, question))
    return found


def _extract_ambiguous_terms(raw_text: str) -> List[str]:
    hits: List[str] = []
    seen: set[str] = set()
    for m in _AMBIGUOUS_TERM_RE.finditer(raw_text):
        tok = re.sub(r"\s+", " ", m.group(0).strip().lower())
        if tok not in seen:
            seen.add(tok)
            hits.append(tok)
    return hits


def _derive_title(clauses: Sequence[str], explicit_title: Optional[str]) -> str:
    if explicit_title and explicit_title.strip():
        return explicit_title.strip()
    if not clauses:
        return "Untitled Specification"
    first = re.sub(
        r"^(?:so|well|hey|okay|ok|i\s+want\s+to\s+build|we\s+want\s+to\s+build|i\s+am\s+building|build)\s+",
        "",
        clauses[0],
        flags=re.IGNORECASE,
    ).strip()
    words = first.split()
    snippet = " ".join(words[:10])
    return snippet[:1].upper() + snippet[1:] if snippet else "Untitled Specification"


def _to_ears(req_id: str, statement: str, kind: str = "event") -> str:
    """Convert a requirement or invariant statement into EARS notation."""
    text = statement.strip().rstrip(".")
    lowered = text.lower()
    if lowered.startswith(("when ", "if ", "while ", "where ")):
        if " shall " in lowered:
            return f"AC-{req_id}: {text}."
        return f"AC-{req_id}: {text}, THE system SHALL satisfy this behavior deterministically."
    if kind == "failure":
        return f"AC-{req_id}: IF a failure or edge condition occurs ({text}), THEN THE system SHALL fail safely without corrupting state."
    if kind == "security":
        return f"AC-{req_id}: WHILE serving requests, THE system SHALL enforce the invariant: {text}."
    return f"AC-{req_id}: WHEN invoked for the target workflow, THE system SHALL {text[:1].lower() + text[1:] if len(text) > 1 else text}."


def _build_tasks(
    req_ids: Sequence[str],
    ac_list: Sequence[str],
    repo_context: Optional[RepoContext],
) -> List[ExecutionTask]:
    runner = repo_context.test_runners[0] if (repo_context and repo_context.test_runners) else "pytest"
    all_refs = tuple(req_ids) + tuple(f"AC-{i + 1}" for i in range(len(ac_list)))
    phase1_refs = tuple(req_ids[:2]) if req_ids else ("REQ-1",)
    return [
        ExecutionTask(
            id="T-1",
            phase="Phase 1: Contracts & Schemas",
            title="Define data models, API/CLI contracts, and explicit error types matching the locked spec.",
            refs=phase1_refs,
            verification="Typecheck / schema validation passes cleanly.",
        ),
        ExecutionTask(
            id="T-2",
            phase="Phase 2: Red-on-Base Failing Tests",
            title="Write failing tests covering every EARS acceptance criterion and failure path before implementation.",
            refs=all_refs or ("REQ-1",),
            verification=f"`{runner}` fails on base (Red-on-Base receipt captured via `krittika prove`).",
        ),
        ExecutionTask(
            id="T-3",
            phase="Phase 3: Minimal Implementation",
            title="Implement strictly in-scope behavior within the blast-radius budget without adding unrequested features.",
            refs=tuple(req_ids) or ("REQ-1",),
            verification=f"`{runner}` passes (Green-on-Patch).",
        ),
        ExecutionTask(
            id="T-4",
            phase="Phase 4: Gate & Spec-Drift Verification",
            title="Verify spec SHA-256 hash, AST anti-slop gate, blast-radius limits, and PR/diff hygiene.",
            refs=all_refs or ("REQ-1",),
            verification="`krittika-gate check-spec --verify-hash <sha256>` and `krittika-gate check-diff` exit 0.",
        ),
    ]


def parse_answers(text: str) -> Dict[str, str]:
    """Parse JSON mapping or ``Q1: answer`` lines into a dictionary."""
    stripped = text.strip()
    if not stripped:
        return {}
    if stripped.startswith("{"):
        data = json.loads(stripped)
        if not isinstance(data, Mapping):
            raise ValueError("Answers JSON must be an object mapping question id/dimension to answer.")
        return {str(k).strip(): str(v).strip() for k, v in data.items() if str(v).strip()}
    answers: Dict[str, str] = {}
    current_key: Optional[str] = None
    for line in stripped.splitlines():
        m = re.match(r"^\s*(Q\d+|[a-z_]+)\s*[:=-]\s*(.+?)\s*$", line, re.IGNORECASE)
        if m:
            current_key = m.group(1).strip()
            answers[current_key] = m.group(2).strip()
        elif current_key and line.strip():
            answers[current_key] = f"{answers[current_key]} {line.strip()}"
    return answers


def _dimension_target(spec_fields: Dict[str, List[str]], dimension: str, value: str) -> None:
    mapping = {
        "problem_and_outcome": "problem_and_outcome",
        "users_and_tenancy": "security_and_constraints",
        "data_and_contracts": "data_and_contracts",
        "non_functional_slos": "non_functional_slos",
        "failure_modes": "failure_modes_and_edge_cases",
        "security_auth": "security_and_constraints",
        "non_goals": "non_goals",
        "verification_rollout": "verification_and_rollout",
    }
    bucket = mapping.get(dimension)
    if bucket and value not in spec_fields[bucket]:
        spec_fields[bucket].append(value)


def _build_l6_questions(
    mode: str,
    buckets: Mapping[str, List[str]],
    contradictions: Sequence[Tuple[str, str]],
    ambiguous_terms: Sequence[str],
    answers: Mapping[str, str],
    repo_context: Optional[RepoContext],
) -> Tuple[List[ClarifyingQuestion], Dict[str, str]]:
    candidates: List[ClarifyingQuestion] = []

    if mode == "app":
        if not buckets["problem_and_outcome"]:
            candidates.append(
                ClarifyingQuestion(
                    id="Q1",
                    dimension="problem_and_outcome",
                    severity="blocker",
                    question="Who is the primary user, what exact problem hurts today, and what single metric proves v1 worked?",
                    why_it_matters="Without a measurable outcome, agents optimize for feature count instead of value.",
                    options=(
                        "Reduce manual time / steps for a named workflow",
                        "Increase conversion / completion / retention metric",
                        "Replace a brittle script/tool with a reliable service",
                    ),
                )
            )
        if not buckets["non_goals"]:
            candidates.append(
                ClarifyingQuestion(
                    id="Q2",
                    dimension="non_goals",
                    severity="blocker",
                    question="What is explicitly OUT OF SCOPE (Non-Goals) for v1?",
                    why_it_matters="Unbounded scope is the #1 cause of AI agent drift, extra dependencies, and bloated diffs.",
                    options=(
                        "No billing, multi-region HA, or mobile native app in v1",
                        "No custom auth — use managed OIDC/OAuth provider",
                        "Single-tenant CLI/MVP first; multi-tenant RBAC in v2",
                    ),
                )
            )
        if not buckets["data_and_contracts"]:
            candidates.append(
                ClarifyingQuestion(
                    id="Q3",
                    dimension="data_and_contracts",
                    severity="blocker",
                    question="What are the core entities/schemas, API inputs/outputs, and single source of truth (state ownership)?",
                    why_it_matters="Ambiguous data ownership leads to duplicated state, sync bugs, and breaking migrations.",
                    options=(
                        "PostgreSQL + REST JSON / OpenAPI contract",
                        "SQLite WAL (local-first) + typed CLI/Python API",
                        "Document/KV store + event stream",
                    ),
                )
            )
        if not buckets["non_functional_slos"]:
            candidates.append(
                ClarifyingQuestion(
                    id="Q4",
                    dimension="non_functional_slos",
                    severity="blocker",
                    question="What are the concrete scale and SLO budgets (peak QPS, data volume, p95 latency, monthly cost ceiling)?",
                    why_it_matters="L6 architecture depends on 10x envelope: SQLite vs Postgres, sync vs queue, caching vs direct query.",
                    options=(
                        "Small/Internal: <10 RPS, p95 <500ms, single node",
                        "Growth SaaS: 10–500 RPS, p95 <200ms, Postgres + cache",
                        "High-scale/Batch: >500 RPS or large async jobs + queues",
                    ),
                )
            )
        if not buckets["failure_modes_and_edge_cases"]:
            candidates.append(
                ClarifyingQuestion(
                    id="Q5",
                    dimension="failure_modes",
                    severity="blocker",
                    question="When dependencies fail, time out, or requests retry twice, what must happen (idempotency, fallback, DLQ)?",
                    why_it_matters="Happy-path code is easy; production incidents come from partial failures and duplicate writes.",
                    options=(
                        "Fail closed with explicit error + idempotency keys",
                        "Async retry with exponential backoff + jitter + DLQ",
                        "Graceful degradation with cached/read-only fallback",
                    ),
                )
            )
        if not buckets["security_and_constraints"]:
            candidates.append(
                ClarifyingQuestion(
                    id="Q6",
                    dimension="security_auth",
                    severity="blocker",
                    question="What is the AuthN/AuthZ and trust boundary (public vs internal, RBAC/tenants, secrets, PII)?",
                    why_it_matters="Retrofitting tenant isolation or secrets handling after codegen causes security regressions.",
                    options=(
                        "Local/internal tool — no public ingress, env-var secrets",
                        "OIDC/OAuth login + server-side tenant/user ownership checks",
                        "Public API — API keys, rate limiting, strict input validation",
                    ),
                )
            )
        if not buckets["verification_and_rollout"]:
            detected_runner = (
                f" (detected `{repo_context.test_runners[0]}`)"
                if (repo_context and repo_context.test_runners)
                else ""
            )
            candidates.append(
                ClarifyingQuestion(
                    id="Q7",
                    dimension="verification_rollout",
                    severity="blocker",
                    question=f"What exact command proves acceptance{detected_runner} and how will you roll back a bad release?",
                    why_it_matters="Krittika requires machine-verified Red-on-Base -> Green-on-Patch proof before merging.",
                    options=(
                        "pytest + ruff + mypy + krittika-gate check-diff",
                        "vitest/playwright E2E + typecheck + migration rollback",
                        "Eval benchmark suite + canary deploy + feature flag",
                    ),
                )
            )
    else:
        if not buckets["problem_and_outcome"]:
            candidates.append(
                ClarifyingQuestion(
                    id="Q1",
                    dimension="problem_and_outcome",
                    severity="blocker",
                    question="Which issue/bug URL is being fixed, is it unassigned/approved, and what is the exact reproduction?",
                    why_it_matters="Prevents duplicate PRs and policy closures.",
                )
            )
        if not buckets["non_goals"]:
            candidates.append(
                ClarifyingQuestion(
                    id="Q2",
                    dimension="non_goals",
                    severity="blocker",
                    question="Which files/behaviors are explicitly untouched (blast-radius ceiling)?",
                    why_it_matters="Keeps PRs surgical and reviewable.",
                )
            )
        if not buckets["verification_and_rollout"]:
            candidates.append(
                ClarifyingQuestion(
                    id="Q3",
                    dimension="verification_rollout",
                    severity="blocker",
                    question="What exact test command reproduces Red-on-Base and verifies Green-on-Patch?",
                    why_it_matters="Required for krittika prove receipt.",
                )
            )

    next_idx = len(candidates) + 1
    for label, q_text in contradictions:
        candidates.append(
            ClarifyingQuestion(
                id=f"Q{next_idx}",
                dimension=f"contradiction_{next_idx}",
                severity="blocker",
                question=f"Contradiction detected ({label}): {q_text}",
                why_it_matters="Conflicting requirements force the coding agent to guess arbitrarily.",
            )
        )
        next_idx += 1

    if ambiguous_terms:
        joined = ", ".join(f"`{t}`" for t in ambiguous_terms[:8])
        candidates.append(
            ClarifyingQuestion(
                id=f"Q{next_idx}",
                dimension="quantify_ambiguity",
                severity="should_clarify",
                question=f"Replace vague terms ({joined}) with concrete numbers, bounds, or explicit examples.",
                why_it_matters="Unquantified adjectives let agents ship weak defaults or skip edge cases.",
            )
        )

    open_questions: List[ClarifyingQuestion] = []
    locked_decisions: Dict[str, str] = {}
    for q in candidates:
        ans = answers.get(q.id) or answers.get(q.dimension)
        if ans:
            locked_decisions[f"{q.id} ({q.dimension})"] = ans
        else:
            open_questions.append(q)

    for k, v in answers.items():
        if not any(k in key for key in locked_decisions):
            locked_decisions[k] = v

    return open_questions, locked_decisions


def structure_user_yap(
    raw_text: str,
    *,
    mode: str = "app",
    title: Optional[str] = None,
    answers: Optional[Mapping[str, str]] = None,
    repo_dir: Optional[Path] = None,
    max_files: int = 8,
    max_added_lines: int = 400,
    max_callers: int = 25,
) -> StructuredSpec:
    """Compile unstructured user text into a structured, SHA-256-pinned L6 specification."""
    if mode not in {"app", "oss"}:
        raise ValueError(f"Unsupported mode {mode!r}; expected 'app' or 'oss'.")

    repo_context = inspect_repo_context(repo_dir) if repo_dir is not None else None
    ans_map = dict(answers or {})
    clauses = _split_clauses(raw_text)
    glossary = _extract_glossary(raw_text)
    contradictions = _detect_contradictions(raw_text)
    ambiguous_terms = _extract_ambiguous_terms(raw_text)

    buckets: Dict[str, List[str]] = {
        "problem_and_outcome": [],
        "functional_requirements": [],
        "data_and_contracts": [],
        "non_functional_slos": [],
        "failure_modes_and_edge_cases": [],
        "security_and_constraints": [],
        "non_goals": [],
        "verification_and_rollout": [],
    }

    for clause in clauses:
        if _NON_GOAL_RE.search(clause):
            buckets["non_goals"].append(clause)
            continue
        matched_special = False
        if _GOAL_HINT_RE.search(clause):
            buckets["problem_and_outcome"].append(clause)
            matched_special = True
        if _DATA_HINT_RE.search(clause):
            buckets["data_and_contracts"].append(clause)
            matched_special = True
        if _PERF_HINT_RE.search(clause):
            buckets["non_functional_slos"].append(clause)
            matched_special = True
        if _FAILURE_HINT_RE.search(clause):
            buckets["failure_modes_and_edge_cases"].append(clause)
            matched_special = True
        if _SECURITY_HINT_RE.search(clause):
            buckets["security_and_constraints"].append(clause)
            matched_special = True
        if _VERIFY_HINT_RE.search(clause):
            buckets["verification_and_rollout"].append(clause)
            matched_special = True
        if not matched_special:
            buckets["functional_requirements"].append(clause)

    open_questions, locked_decisions = _build_l6_questions(
        mode=mode,
        buckets=buckets,
        contradictions=contradictions,
        ambiguous_terms=ambiguous_terms,
        answers=ans_map,
        repo_context=repo_context,
    )
    for key, val in locked_decisions.items():
        m = re.search(r"\(([^)]+)\)", key)
        dim = m.group(1) if m else key
        _dimension_target(buckets, dim, val)

    if locked_decisions:
        open_questions = [q for q in open_questions if q.id not in ans_map and q.dimension not in ans_map]

    if "quantify_ambiguity" in ans_map or any("quantify_ambiguity" in k for k in locked_decisions):
        ambiguous_terms = []

    req_source = buckets["functional_requirements"] or buckets["problem_and_outcome"]
    req_ids = [f"REQ-{i + 1}" for i in range(len(req_source[:8]))]

    acceptance_criteria: List[str] = []
    for idx, req in enumerate(req_source[:8], start=1):
        acceptance_criteria.append(_to_ears(str(idx), req, kind="event"))
    if buckets["failure_modes_and_edge_cases"]:
        acceptance_criteria.append(
            _to_ears(
                str(len(acceptance_criteria) + 1), buckets["failure_modes_and_edge_cases"][0], kind="failure"
            )
        )
    if buckets["security_and_constraints"]:
        acceptance_criteria.append(
            _to_ears(
                str(len(acceptance_criteria) + 1), buckets["security_and_constraints"][0], kind="security"
            )
        )

    tasks = _build_tasks(req_ids, acceptance_criteria, repo_context)

    raw_cleaned = _clean_text(raw_text)
    raw_summary = raw_cleaned[:360] + ("..." if len(raw_cleaned) > 360 else "")

    spec = StructuredSpec(
        mode=mode,
        title=_derive_title(clauses, title),
        raw_summary=raw_summary,
        problem_and_outcome=buckets["problem_and_outcome"],
        functional_requirements=buckets["functional_requirements"],
        data_and_contracts=buckets["data_and_contracts"],
        non_functional_slos=buckets["non_functional_slos"],
        failure_modes_and_edge_cases=buckets["failure_modes_and_edge_cases"],
        security_and_constraints=buckets["security_and_constraints"],
        non_goals=buckets["non_goals"],
        verification_and_rollout=buckets["verification_and_rollout"],
        acceptance_criteria=acceptance_criteria,
        requirement_ids=req_ids,
        tasks=tasks,
        repo_context=repo_context,
        glossary=glossary,
        contradictions=[label for label, _ in contradictions],
        ambiguous_terms=ambiguous_terms,
        open_questions=open_questions,
        locked_decisions=locked_decisions,
        blast_radius_budget={
            "max_files": max_files,
            "max_added_lines": max_added_lines,
            "max_callers": max_callers,
        },
        spec_sha256="",
    )
    digest = compute_spec_sha256(spec.to_dict())
    return StructuredSpec(**{**spec.__dict__, "spec_sha256": digest})


def _fmt_list(items: Sequence[str], empty: str = "- _(MISSING — resolve in Open Questions)_") -> str:
    if not items:
        return empty
    return "\n".join(f"- {item}" for item in items)


def render_tasks_markdown(spec: StructuredSpec) -> str:
    """Render phased, traceable `tasks.md` (`REQ -> AC -> T`)."""
    lines = [
        f"# Tasks: {spec.title}",
        "",
        f"> Pinned `spec_sha256`: `{spec.spec_sha256}`",
        "",
    ]
    for task in spec.tasks:
        refs = ", ".join(task.refs) if task.refs else "—"
        lines.append(f"## {task.phase}")
        lines.append(f"- [ ] **{task.id}:** {task.title}")
        lines.append(f"  - _Traces:_ `{refs}`")
        if task.verification:
            lines.append(f"  - _Verify:_ {task.verification}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_spec_markdown(spec: StructuredSpec) -> str:
    """Render an AI-Ready RFC / spec.md document with EARS criteria and SHA-256 pin."""
    glossary_md = (
        "\n".join(
            f'- **{g.canonical_term}** (from `"{g.raw_phrase}"`, _{g.domain}_): {g.implication}'
            for g in spec.glossary
        )
        if spec.glossary
        else "- _(No domain-specific shorthand detected.)_"
    )
    ac_md = (
        "\n".join(f"- [ ] {ac}" for ac in spec.acceptance_criteria)
        if spec.acceptance_criteria
        else "- [ ] _(Add EARS WHEN/IF/WHILE ... SHALL acceptance criteria)_"
    )
    questions_md = (
        "\n".join(
            f"- **[{q.id} | {q.severity.upper()} | {q.dimension}]** {q.question}\n"
            f"  - _Why:_ {q.why_it_matters}"
            + (f"\n  - _Options:_ {' | '.join(q.options)}" if q.options else "")
            for q in spec.open_questions
        )
        if spec.open_questions
        else "- None — specification is locked and ready for execution."
    )
    decisions_md = (
        "\n".join(f"- **{k}:** {v}" for k, v in spec.locked_decisions.items())
        if spec.locked_decisions
        else "- _(None yet)_"
    )
    br = spec.blast_radius_budget
    repo_line = (
        f" · Repo: `{spec.repo_context.change_mode}` ({', '.join(spec.repo_context.languages) or 'empty'})"
        if spec.repo_context
        else ""
    )
    return f"""# Spec: {spec.title}

> Mode: `{spec.mode}`{repo_line} · `spec_sha256`: `{spec.spec_sha256}` · Blast-radius budget: `max_files={br.get("max_files", 8)}`, `max_added_lines={br.get("max_added_lines", 400)}`, `max_callers={br.get("max_callers", 25)}`

## 1. Goal & Outcome
{_fmt_list(spec.problem_and_outcome)}

## 2. Normalized Terminology Glossary
{glossary_md}

## 3. Functional Requirements
{_fmt_list(spec.functional_requirements, empty="- _(No standalone functional requirements extracted yet.)_")}

## 4. Data Models & API Contracts
{_fmt_list(spec.data_and_contracts)}

## 5. Non-Functional SLOs & Budgets
{_fmt_list(spec.non_functional_slos)}

## 6. Failure Modes & Edge Cases
{_fmt_list(spec.failure_modes_and_edge_cases)}

## 7. Security & Trust Boundaries
{_fmt_list(spec.security_and_constraints)}

## 8. Out of Scope (Non-Goals)
{_fmt_list(spec.non_goals)}

## 9. Acceptance Criteria (EARS)
{ac_md}

## 10. Verification & Rollout
{_fmt_list(spec.verification_and_rollout)}

## 11. Locked Decisions
{decisions_md}

## 12. Open Questions & Ambiguities
{questions_md}
"""


def render_agent_prompt(spec: StructuredSpec) -> str:
    """Compile a crisp, hash-pinned execution prompt for an AI coding agent."""
    has_blockers = any(q.severity == "blocker" for q in spec.open_questions)
    directive = (
        "STOP: Unresolved BLOCKER questions remain. Ask the user these questions FIRST before writing code."
        if has_blockers
        else "EXECUTE: Specification is locked. Implement strictly within scope, prove Red-on-Base -> Green-on-Patch, and run krittika-gate."
    )
    br = spec.blast_radius_budget
    lines = [
        f"You are executing an L6-specified engineering task: **{spec.title}**.",
        f"SPEC_SHA256: `{spec.spec_sha256}`",
        f"STATUS: {directive}",
        "",
    ]
    if spec.repo_context and spec.repo_context.change_mode == "brownfield":
        lines.extend(
            [
                "### Brownfield Repository Context",
                f"- Languages: {', '.join(spec.repo_context.languages) or 'unknown'}",
                f"- Detected test runners: {', '.join(spec.repo_context.test_runners) or 'unspecified'}",
                f"- Constitution files (READ FIRST): {', '.join(spec.repo_context.constitution_files) or 'none'}",
                "",
            ]
        )

    lines.append("### Normalized Engineering Terms (do not reinterpret loosely)")
    if spec.glossary:
        for g in spec.glossary:
            lines.append(f"- `{g.raw_phrase}` -> **{g.canonical_term}**: {g.implication}")
    else:
        lines.append("- None.")

    lines.extend(["", "### In Scope Requirements"])
    lines.append(_fmt_list(spec.functional_requirements or spec.problem_and_outcome))

    lines.extend(["", "### Explicit Non-Goals (DO NOT BUILD OR TOUCH)"])
    lines.append(_fmt_list(spec.non_goals))

    lines.extend(["", "### Contracts, Data Ownership & SLOs"])
    lines.append(_fmt_list(spec.data_and_contracts + spec.non_functional_slos))

    lines.extend(["", "### Failure Modes & Security Invariants"])
    lines.append(_fmt_list(spec.failure_modes_and_edge_cases + spec.security_and_constraints))

    lines.extend(["", "### EARS Acceptance Criteria"])
    lines.append(_fmt_list(spec.acceptance_criteria))

    lines.extend(["", "### Guardrails & Verification"])
    lines.append(
        f"- Blast-radius ceiling: `max_files={br.get('max_files', 8)}`, "
        f"`max_added_lines={br.get('max_added_lines', 400)}`, `max_callers={br.get('max_callers', 25)}`."
    )
    lines.append("- Write a failing test first (Red-on-Base), then minimal fix/feature (Green-on-Patch).")
    lines.append(
        f"- Run `krittika-gate check-spec --verify-hash {spec.spec_sha256}` and `krittika-gate check-diff` before finishing."
    )
    if spec.verification_and_rollout:
        lines.append(_fmt_list(spec.verification_and_rollout))

    if spec.open_questions:
        lines.extend(["", "### Blocking Questions to Resolve Before Coding"])
        for q in spec.open_questions:
            lines.append(f"- [{q.id} | {q.severity}] {q.question}")

    return "\n".join(lines) + "\n"


def register_intake_parser(sub: argparse._SubParsersAction) -> None:
    """Register the `krittika intake` subcommand."""
    cmd = sub.add_parser(
        "intake",
        help="Turn unstructured user brain dumps into L6 questions, spec.md, tasks.md, and hash-pinned prompts.",
    )
    cmd.add_argument(
        "--input-file", type=Path, default=None, help="Path to raw text/brain dump (or read stdin)."
    )
    cmd.add_argument("--text", type=str, default=None, help="Inline raw user request / yap text.")
    cmd.add_argument("--title", type=str, default=None, help="Optional explicit feature/spec title.")
    cmd.add_argument(
        "--mode", choices=("app", "oss"), default="app", help="Target workflow mode (default: app)."
    )
    cmd.add_argument(
        "--repo-dir",
        type=Path,
        default=None,
        help="Optional target repo root for brownfield stack, test runner, and constitution detection.",
    )
    cmd.add_argument(
        "--answers-file",
        type=Path,
        default=None,
        help="Optional JSON or 'Q1: ...' answers file for Pass 2 locking.",
    )
    cmd.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Write spec.json, spec.md, tasks.md, and agent_prompt.md here.",
    )
    cmd.add_argument("--max-files", type=int, default=8, help="Blast-radius max files (default: 8).")
    cmd.add_argument(
        "--max-added-lines", type=int, default=400, help="Blast-radius max added lines (default: 400)."
    )
    cmd.add_argument(
        "--max-callers", type=int, default=25, help="Blast-radius max AST callers (default: 25)."
    )
    cmd.add_argument(
        "--format",
        choices=("json", "markdown", "prompt", "tasks"),
        default="json",
        help="Stdout format (default: json).",
    )
    cmd.add_argument(
        "--strict",
        action="store_true",
        help="Exit 2 when unresolved blocker open questions remain.",
    )


def run_intake_command(args: argparse.Namespace) -> int:
    """Execute `krittika intake`."""
    if args.text is not None:
        raw_text = args.text
    elif args.input_file is not None:
        raw_text = args.input_file.read_text(encoding="utf-8", errors="replace")
    else:
        raw_text = sys.stdin.read()

    if not raw_text.strip():
        print(json.dumps({"error": "Empty intake input. Pass --text, --input-file, or stdin."}))
        return 2

    answers: Dict[str, str] = {}
    if args.answers_file is not None:
        answers = parse_answers(args.answers_file.read_text(encoding="utf-8", errors="replace"))

    spec = structure_user_yap(
        raw_text,
        mode=args.mode,
        title=args.title,
        answers=answers,
        repo_dir=args.repo_dir,
        max_files=args.max_files,
        max_added_lines=args.max_added_lines,
        max_callers=args.max_callers,
    )

    spec_md = render_spec_markdown(spec)
    tasks_md = render_tasks_markdown(spec)
    prompt_md = render_agent_prompt(spec)
    if args.out_dir is not None:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / "spec.json").write_text(json.dumps(spec.to_dict(), indent=2), encoding="utf-8")
        (args.out_dir / "spec.md").write_text(spec_md, encoding="utf-8")
        (args.out_dir / "tasks.md").write_text(tasks_md, encoding="utf-8")
        (args.out_dir / "agent_prompt.md").write_text(prompt_md, encoding="utf-8")

    if args.format == "markdown":
        print(spec_md)
    elif args.format == "tasks":
        print(tasks_md)
    elif args.format == "prompt":
        print(prompt_md)
    else:
        print(json.dumps(spec.to_dict(), indent=2))

    has_blockers = any(q.severity == "blocker" for q in spec.open_questions)
    return 2 if (args.strict and has_blockers) else 0
