# GSoC 2027 L6 Strategy Playbook (`somuai`)

> **Mission:** Convert `somuai`'s broad open-source footprint (33 merged PRs, 50 open PRs across 20+ repositories) into **high-conviction GSoC 2027 acceptance** by concentrating on **2 official GSoC mentoring organizations**, enforcing strict **AI-policy compliance**, and reaching **3–5+ meaningful merged PRs + direct mentor alignment** before proposal submission.

---

## 1. Official GSoC Rules, Timeline & AI Policy Compliance

### 1.1 Program Rules & Hard Caps
- **2-Proposal Cap:** Contributors may submit **at most 2 project proposals** per GSoC cycle (reduced from 3 in earlier cycles). Only **1** proposal can be accepted.
- **Eligibility:**
  - At least **18 years old** at registration.
  - **Student or open-source beginner** (formal university enrollment is not strictly mandatory).
  - Accepted into GSoC **at most once previously** (lifetime cap of 2 GSoC acceptances).
  - Eligible to work in country of residence (not under comprehensive US embargo).
- **Project Sizes:** Small (~90 hrs), Medium (~175 hrs), Large (~350 hrs).

### 1.2 Official GSoC 2027 Timeline (Modeled on 2026/2027 Cycle)
| Phase | Window | Strategic Objective |
|---|---|---|
| **Pre-GSoC Deepening** | **Dec – Feb** | Lock 2 target GSoC orgs; land **3–5 merged PRs** per target; engage in Slack/Discord/GitHub Discussions. |
| **Org Applications** | **Mid-Jan – Early Feb** | Mentoring orgs submit applications (e.g., Jan 18/19 – Feb 2/3). CNCF publishes ideas in `cncf/mentoring`. |
| **Orgs Announced** | **~Feb 18** | Official accepted GSoC org list published. Verify your 2 targets are on the list; pivot backup if needed. |
| **Idea Discussion** | **Feb 18 – Mar 14** | Discuss project ideas directly with named primary/secondary mentors; share early architecture drafts for feedback. |
| **Proposal Submission** | **Mar 15 – Mar 30** | Submit **max 2 deeply researched proposals** (never generic templates). |
| **Accepted Projects** | **~Apr 29** | Accepted contributors announced. |
| **Community Bonding** | **Apr 29 – May 23** | Finalize milestones, dev environment, test harnesses, and review cadence with mentors. |
| **Coding & Evals** | **May 24 – Aug 23** | Coding begins (~May 24); Midterm eval (~Jul 5–9); Final submission & eval (~Aug 16–23). |

### 1.3 GSoC AI Policy Compliance (Google + Org-Level)
Google mandates that **each mentoring organization publishes and enforces its own AI usage policy**. Across GSoC 2026/2027, three rules are universal:
1. **No LLM-Generated Proposals:** Copy-pasted or boilerplate LLM proposals result in **immediate disqualification** by org admins. Mentors screen for human voice, codebase-specific design decisions, and prior merged PRs.
2. **100% Human Accountability & Explainability:** If an org permits AI coding assistants, the contributor bears **100% responsibility** for every line submitted. Any PR or proposal detail you cannot explain, debug, or defend in a live walkthrough is grounds for rejection.
3. **Never Post AI-Generated Comments/Reviews:** Orgs like OpenTelemetry explicitly prohibit AI-generated comments on issues, PRs, or Slack.

---

## 2. Portfolio Audit & Ranked Top 5 GSoC Target Orgs for `somuai`

### 2.1 Current `somuai` Portfolio Diagnosis (33 Merged / 50 Open PRs)
`somuai` has strong engineering receipts across AI agents, LLM inference, and observability—including **7** merged PRs in `kestra-io/blueprints`, **3** in `google/adk-go`, **3** in OpenTelemetry (`opentelemetry-python`, `opentelemetry-python-genai`), **2** in Hugging Face (`transformers`, `smolagents`), **1** in `vllm-project/vllm`, and **1** in `agno-agi/agno`.

**The Strategic Bottleneck:** 50 open PRs are spread across 20+ repositories—including many non-GSoC commercial/startup repos (`agno`, `cognee`, `mem0`, `dspy`, `crewAI`, `litellm`, `Dokploy`, `comet-ml`, `kestra-io/blueprints`). Spraying PRs across non-GSoC repos dilutes maintainer trust during the critical Dec–Mar GSoC window.

### 2.2 Ranked Top 5 GSoC Target Orgs & Repos

| Rank | Mentoring Org (Umbrella) | Target Repos (`somuai` Footprint) | GSoC Track Record | AI Policy (`CONTRIBUTING.md` / `AGENTS.md`) | Fit & Strategy |
|---|---|---|---|---|---|
| **1** | **CNCF** (`cncf/mentoring`) — **OpenTelemetry** (+ Jaeger v2 / containerd) | `open-telemetry/opentelemetry-python` (1 merged, 1 open)<br>`open-telemetry/opentelemetry-python-genai` (2 merged, 4 open)<br>`open-telemetry/opentelemetry-python-contrib` (1 open)<br>`containerd/containerd` (1 open) | **Tier-1 Perennial GSoC Org** (Accepted 2025 & 2026; active GenAI/Observability & Jaeger v2 AI trace-analysis ideas). | **`disclosure_required` / Strict Human Comms** (`open-telemetry/community/policies/genai.md` & `AGENTS.md`): AI coding allowed with full human ownership, **strict ban on AI-generated issue/PR comments**, must agree on design with maintainers before implementing, PR descriptions `< 200 words`. | **Primary Proposal #1.** Already 3 merged + 6 open PRs in OTel Python/GenAI. Land the open PRs (`#1185`, `#1244`, `#1229`, `#1172`, `#5632`), join CNCF/OTel Slack & `cncf/mentoring` discussions, and target GenAI semantic conventions / instrumentation. |
| **2** | **Google / Google DeepMind** — **Agent Development Kit (ADK)** | `google/adk-go` (3 merged: `#1465`, `#1493`, `#1510`)<br>`google/adk-python` (2 open: `#8238`, `#8266`) | **Tier-1 GSoC Org** (Google DeepMind accepted 2025; Google/ADK is Google's flagship open-source agent framework). | **`allowed` with Human Ownership** (`AGENTS.md` + `.agents/skills/`): Explicitly ships `adk-go-self-review` & `adk-sample-creator` skills for AI agents; requires offline `httprr`/cassette tests, Google CLA, and 100% author comprehension. | **Primary Proposal #2.** Already 3 merged PRs in `adk-go` and 2 active PRs in `adk-python`. Deepen `adk-python` + `adk-go` parity (evaluation, session backends, A2A/MCP) with Google maintainers. |
| **3** | **NumFOCUS** — **PyTorch Ecosystem** | `pytorch/ao` (2 open: `#4870`, `#4901`)<br>`meta-pytorch/torchtune` (2 open: `#2992`, `#2996`) | **Tier-1 Perennial Umbrella** (NumFOCUS accepted 2025 & 2026; hosts PyTorch-Ignite & ML libraries). | **`allowed` with Repro & Benchmark Proof**: Requires failing-before-fix reproducers and hardware-grounded benchmarks. | **Strong Backup.** Convert open `pytorch/ao` and `torchtune` PRs to merged; check NumFOCUS GSoC ideas list on Feb 18. |
| **4** | **CNCF** — **Kubeflow / kgateway / KitOps** | `cncf/mentoring` (2026 ideas included *kgateway Inference Routing* & *KitOps + Kubeflow Model Registry*) | **Tier-1 Perennial Umbrella** (CNCF / Kubeflow). | **Linux Foundation GenAI Policy**: Human accountability, Apache-2.0 IP hygiene, real cluster/test-bench validation required. | **Backup CNCF Track.** High synergy with `somuai`'s inference/eval background if OTel slots are oversubscribed. |
| **5** | **Hugging Face / vLLM Ecosystem** (Indirect GSoC) | `huggingface/smolagents` (1 merged, 2 open)<br>`huggingface/transformers` (1 merged)<br>`vllm-project/vllm` (1 merged, 3 open) | **Indirect / Ecosystem Only** (Appears via Hugging Science, R `mlr3hf`, or Debian/Keras packaging, not a standalone GSoC org). | **Strict Anti-Slop Enforcement** (`transformers/AGENTS.md`): **Bans theoretical static-analysis PRs**; repeat offenders risk org-wide GitHub block. Real reproducer required. | **Resume/Portfolio Only (Not a GSoC Proposal Slot).** Land existing open PRs cleanly, but do not spend a GSoC proposal slot unless an official GSoC org lists a direct project. |

> **Deprioritize for GSoC (Dec–Mar):** Pause new PRs to non-GSoC repos (`agno`, `cognee`, `mem0`, `dspy`, `crewAI`, `litellm`, `Dokploy`, `kestra-io/blueprints`) until after the March 30 proposal deadline.

---

## 3. Phased Execution Plan (Dec 2026 – Aug 2027)

### Phase 1: Pre-GSoC PRs & Maintainer Trust (Dec 2026 – Feb 17, 2027)
- **Lock 2 Active Targets:** `open-telemetry/opentelemetry-python-genai` (CNCF) and `google/adk-python` / `google/adk-go` (Google).
- **Clear Open Backlog First:** Focus on merging existing open PRs (`opentelemetry-python-genai#1185, #1244, #1229, #1172`, `opentelemetry-python#5632`, `adk-python#8238, #8266`) before opening new ones.
- **Target Milestone:** Reach **5+ merged PRs** in OpenTelemetry and **5+ merged PRs** across ADK (`adk-go` + `adk-python`).
- **Human-Only Engagement:** Post human-written triage notes, attend OTel GenAI SIG / ADK community calls, and ask maintainers which roadmap issues are GSoC-sized (175h or 350h).

### Phase 2: Idea Discussion & 2 Focused Proposals (Feb 18 – Mar 30, 2027)
- **Feb 18:** Verify CNCF/OpenTelemetry and Google/DeepMind/ADK on the official GSoC org list.
- **Feb 18 – Mar 14:** Pick **1 project idea per org** (max 2 total). Open a public discussion/draft doc with the primary & secondary mentors. Reference your merged PRs as proof of domain mastery.
- **Mar 15 – Mar 30:** Write both proposals **personally** (no LLM-generated prose). Include:
  - Exact architectural design & module boundaries
  - Links to your 3–5+ merged PRs in that exact repo
  - Week-by-week deliverable schedule (Midterm + Final)
  - Risk mitigation & testing plan (e.g., `httprr` / VCR cassettes, no live network flakiness)

### Phase 3: Community Bonding (Apr 29 – May 23, 2027)
- Confirm weekly sync cadence with mentors.
- Set up local dev/CI/replay test harnesses and break the first 2 weeks of coding into small, reviewable PRs.

### Phase 4: Coding & Delivery (May 24 – Aug 23, 2027)
- Ship small, atomic PRs every 1–2 weeks with Red-on-Base -> Green-on-Patch tests.
- Maintain a human-comprehension walkthrough for every PR so midterm (Jul) and final (Aug) evaluations are effortless.

---

## 4. How `krittika gsoc` + `krittika-gate gsoc-check` Enforce GSoC-Only Discipline

To prevent PR scatter and AI-policy violations, Krittika's GSoC mode enforces **GSoC-only guardrails** without altering standard non-GSoC workflows:

1. **2-Org Proposal Cap (`krittika gsoc target`)**
   - Tracks active GSoC targets in `.krittika/gsoc.db` (SQLite WAL) and **blocks adding a 3rd active target** unless an existing target is retired.
   - Records each target's verified `ai_policy` (`allowed`, `disclosure_required`, `banned`, `unknown`) and official GSoC URL.
2. **Pre-GSoC Milestone & Mentor Ledger (`krittika gsoc log-pr` & `krittika gsoc status`)**
   - Tracks `open` / `merged` / `closed` PRs per target repo, mentor handles, and readiness score against the **3–5 merged PRs before March** milestone and `N/2` proposal slot budget.
3. **Fail-Closed Readiness Gate (`krittika gsoc check-readiness`)**
   - Refuses GSoC readiness if `ai_policy == banned`, if merged PR count `< 1`, or if a human-comprehension walkthrough receipt is missing.
4. **Automated Repo AI-Policy & PR Hygiene Gate (`krittika-gate gsoc-check`)**
   - **`scan_gsoc_ai_policy`**: Scans `CONTRIBUTING.md`, `AGENTS.md`, `GSOC.md`, and `README.md` for AI rules (`banned`, `disclosure_required`, `allowed`, `unspecified`). Fails closed (non-zero exit) when AI PRs are `banned` and emits explicit disclosure requirements when `disclosure_required` (e.g., OpenTelemetry).
   - **`check_gsoc_pr_hygiene`**: Rejects drive-by trivial PRs (docs/typo-only diffs with zero code/test substance), verifies human-comprehension walkthrough receipts (`--walkthrough-file`), and enforces the `<= 2` active GSoC org cap.
5. **Skill Guidance (`skills/krittika-gsoc/SKILL.md`)**
   - Encodes the full L6 GSoC workflow so every agent session respects org AI policies, avoids non-GSoC distractions, and produces human-defensible code and proposal evidence receipts.
