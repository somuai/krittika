---
name: krittika-scout
description: >-
  Deterministic, competition-aware OSS issue scout. Screens author open-PR caps,
  competing PR cross-references, repro/traceback signals, and krittika-gate check-repo
  before cloning.
---

# `/krittika-scout` — Competition-Aware OSS Issue Scout

Run the deterministic scout instead of raw GitHub searches:

```bash
krittika scout \
  --repos open-telemetry/opentelemetry-python-genai,agno-agi/agno,PrefectHQ/prefect,topoteretes/cognee \
  --author somuai \
  --limit 10
```

It automatically rejects:
- Repos where `--author` already hits `--max-author-open-prs` (e.g., 2-open-PR repo limits).
- Issues with assignees or competing open PRs referencing `#<issue>`.
- Repos/issues blocked by `krittika-gate check-repo` (`require-issue-link`, vouch bots, missing `ready` labels).
And ranks remaining candidates by repro/traceback/file-path signal, freshness, and low comment noise.
