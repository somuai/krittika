---
name: krittika-why
description: >-
  Git-archaeology and invariant investigator. Uses git log, git blame, and PR history
  to explain why code was written a specific way before changing it.
---

# `/krittika-why` — Decision & History Investigator

Understand **why** existing code or a threshold exists before modifying it:

1. **Git Blame & History:** Run `git log -n 10 --oneline -L <start>,<end>:<file>` or `git log -S "<symbol>" -p`.
2. **Surface Invariants:** Identify past bugfixes, concurrency guards, backward-compatibility shims, or performance constraints tied to those commits.
3. **Check Existing Tests:** Locate the regression tests protecting that behavior so a new patch never breaks historical invariants.
4. **Report:** Cite exact commit SHAs, dates, and invariants found (mark anything not in git history as unknown).
