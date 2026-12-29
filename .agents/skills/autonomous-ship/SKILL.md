---
name: autonomous-ship
description: >-
  End-to-end AGY verification, code-quality review, and PR shipping gate.
  Strictly separates Lane A (bounded bug/error fixes eligible for autonomous
  squash auto-merge when authorized) from Lane B (human-reviewed PRs). Writes
  a HEAD-bound verification receipt checked by .agents/hooks.json before any
  gh pr merge. Use when finishing a task, opening a verified PR, or running
  an autonomous bug-fix loop.
---

# Autonomous Ship (AGY Lane A / Lane B Gate)

Ship high-confidence changes with proof—never merge on vibes.

## Step 1: Deterministic Local Checks

Run the repository's fast checks (typecheck, linter, unit/integration tests) and confirm exit code `0`. Never skip failing checks or bypass pre-commit hooks.

## Step 2: Live Verification & Visual Proof

1. If `.agents/skills/verify-<app>/` exists, run its `Doctor` + relevant feature journeys (using AGY's `browser` subagent for UI flows).
2. Run **`verify-this`** for the primary fix or feature claim:
   - Confirm `baseline` vs. `treatment` evidence and obtain verdict `VERIFIED`.
   - For UI changes, capture before/after screenshots (and recordings when available) and embed them in `walkthrough.md`.
3. If verdict is `NOT VERIFIED` or `INCONCLUSIVE`, **stop**—fix the issue or report the blocker. Do not open a merge-ready PR.

## Step 3: Code Quality Review

1. Run **`ponytail-review`** against `git diff origin/main...HEAD` (ideally in a fresh subagent or `/swarm` reviewer context).
2. If the diff exceeds 150 changed lines or introduces/changes abstractions, also run **`thermo-nuclear-code-quality-review`**.
3. Fix all **Must fix** findings and structural blockers, then re-run Steps 1–2 so verification matches the final `HEAD` commit.

## Step 4: Classify Lane A vs. Lane B

Default to **Lane B (Human Review)** unless **every single Lane A condition** is true:

### Lane A — Autonomous Merge Eligible (ALL required)
- [ ] The user (or authorized automation prompt) explicitly permitted autonomous merge for this run.
- [ ] Change is a bounded bug fix, error fix, or trivial mechanical fix with a clear, falsifiable before/after state.
- [ ] Diff size is strictly within bounds: `<= 250` total changed lines (`insertions + deletions`) and `<= 5` files modified.
- [ ] **Zero sensitive paths touched:** no edits to `auth`, `security`, `billing`, `payments`, `migrations`, `schema`, `infra`, `terraform`, `.github/workflows/`, `.agents/hooks.json`, or permission/config files.
- [ ] A focused regression test (or verified repro check) fails on baseline and passes on `HEAD`.
- [ ] `verify-this` verdict is `VERIFIED`.
- [ ] `ponytail-review` verdict is `Ship` with zero Must-fix findings.

### Lane B — Human-Reviewed PR (Everything else)
- New features, refactors, API/schema changes, auth/billing/infra touches, `> 5` files, `> 250` lines, or no explicit auto-merge authorization.

## Step 5: Write Verification Receipt (for `.agents/hooks.json` Gate)

Write `.git/agy-verify-receipt.json` (untracked inside `.git/` so it is never committed) bound to the exact current commit SHA (`git rev-parse HEAD`):

```json
{
  "headSha": "<git rev-parse HEAD>",
  "lane": "A | B",
  "testsPassed": true,
  "verifyVerdict": "VERIFIED",
  "reviewVerdict": "Ship",
  "filesChanged": 2,
  "linesChanged": 34,
  "sensitivePathsTouched": false,
  "timestampUtc": "<ISO-8601 UTC>"
}
```

## Step 6: Open PR (and Auto-Merge Only for Lane A)

1. Push the feature branch (never push directly to `main`/`master`):
   ```bash
   git push -u origin <branch-name>
   ```
2. Open the PR with `gh pr create`, including:
   - What changed & why (2–3 sentences)
   - Falsifiable verification summary (`verify-this` verdict + baseline vs. treatment)
   - Code review verdict (`ponytail-review` / `thermo-nuclear-code-quality-review`)
   - Lane classification (`Lane A` or `Lane B`)
3. **If Lane B:** Stop here, return the PR URL and walkthrough summary for human review.
4. **If Lane A:**
   - Verify CI status with `gh pr checks`.
   - Merge cleanly via GitHub branch protection:
     ```bash
     gh pr merge <pr-number> --squash --auto --delete-branch
     ```
   - Report the PR URL, merge status, and any follow-up risks in 2–3 lines.
