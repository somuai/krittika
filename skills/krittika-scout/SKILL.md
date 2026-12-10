---
name: krittika-scout
description: >-
  Deterministic, competition-aware OSS issue scout. Screens author open-PR caps,
  competing PR cross-references, repro/traceback signals, and krittika-gate check-repo
  before cloning.
---

# `/krittika-scout` — Competition-Aware Issue Scout

Never waste time cloning repos or writing fixes for dead-end issues:

1. **Run `krittika scout`:**
   ```bash
   krittika scout --repos owner/repo1 owner/repo2 --author <github_user> --limit 10
   ```
2. **Hard Disqualifiers Enforced Automatically:**
   - Author already at `--max-open-prs-per-author` (default `2`).
   - Issue already assigned or has competing PR links / claim comments.
   - Pure question without reproducible traceback/code snippet.
   - `krittika-gate check-repo` returns `BLOCK` or `ESCALATE_MANUAL_REVIEW`.
3. **Rank & Hand Off:** Pick top-scored `ALLOW` issues (`score >= 45`) and hand off to `krittika-architect` + `krittika prove`.
