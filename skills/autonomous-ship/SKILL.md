---
name: autonomous-ship
description: >-
  End-to-end AGY verification, code-quality review, and PR shipping gate.
  Strictly separates Lane A (bounded bug/error fixes eligible for autonomous
  squash auto-merge when authorized) from Lane B (human-reviewed PRs). For
  Lane A, writes a HEAD-bound receipt checked by the agy-kit merge-gate hook
  and merges pinned with --match-head-commit. Use when finishing a task,
  opening a verified PR, or running an autonomous bug-fix loop.
---

# Autonomous Ship (AGY Lane A / Lane B Gate)

Ship high-confidence changes with proof—never merge on vibes.

## Step 1: Deterministic Local Checks

Run the repository's fast checks (typecheck, linter, unit/integration tests) and confirm exit code `0`. Never skip failing checks or bypass pre-commit hooks.

## Step 2: Live Verification & Visual Proof

1. If `.agents/skills/verify-<app>/` exists, run its `Doctor` + relevant feature journeys (using AGY's `browser` subagent for UI flows).
2. Run **`verify-this`** for the primary fix or feature claim:
   - Confirm `baseline` vs. `treatment` evidence and obtain verdict `VERIFIED`.
   - For UI changes, capture before/after screenshots (and recordings when available), embed them in `walkthrough.md`, and keep the files ready for `pr-evidence`.
3. **Stand-in boundary gate (deployed services):** If the repo defines a `staging` workflow target and `git diff origin/main...HEAD` crosses a local stand-in boundary (`Dockerfile`, auth/IAP, cloud DB/Firestore, Secret Manager/IAM, background jobs, OAuth callbacks, `infra/`, or `.github/workflows/deploy*`), load **`staging-environment`**, dispatch the feature branch to `staging`, and confirm its smoke gate passes before continuing.
4. If verdict is `NOT VERIFIED`, `INCONCLUSIVE`, or staging smoke fails, **stop**—fix the issue or report the blocker. Do not open a merge-ready PR.

## Step 3: Code Quality Review

1. Run **`ponytail-review`** on the whole diff (`git diff origin/main...HEAD`) in a fresh subagent so the reviewer doesn't inherit the implementer's blind spots.
2. Run **`thermo-nuclear-code-quality-review`** only when the user asks for it or the change is a refactor / introduces new abstractions.
3. Fix all **Must fix** findings, then re-run Steps 1–2 so verification matches the final `HEAD`.

## Step 4: Classify Lane A vs. Lane B

Default to **Lane B (human review)**. Lane A (autonomous merge) requires **all** of:

- The user (or an authorized automation prompt) explicitly permitted autonomous merge for this run.
- A bounded bug/error/mechanical fix with a falsifiable before/after state.
- A regression test (or verified repro) that fails on baseline and passes on `HEAD`.
- `verify-this` verdict `VERIFIED` and `ponytail-review` verdict `Ship`.
- Within the diff limits and sensitive-path list defined in `scripts/merge-gate.py` of this plugin (`MAX_LANE_A_FILES`, `MAX_LANE_A_LINES`, `SENSITIVE_PATH_PATTERNS`). That file is the single source of truth; the hook recomputes these from git and will refuse if they're exceeded.
- No paths the repo's `AGENTS.md` lists as human-review-only.
- Any linked GitHub issue does not carry a `lane-b` label (which forces Lane B).

## Step 5: Open PR (with Default Evidence)

1. Ensure a linked GitHub issue exists before opening the PR: if none exists, create a board-ready issue via **`github-projects`** Playbook 5 and move it to `In Progress` (fall back to repo-only `gh issue create` only when no Project v2 board/PAT is configured). Consolidated PRs must carry forward every `Closes #<n>` line from superseded PRs.
2. Push the feature branch (never `main`/`master`): `git push -u origin <branch>`.
3. Build and attach PR evidence via **`pr-evidence`**, including `Closes #<n>` (or `Closes <owner>/<repo>#<n>`), the `verify-this` baseline vs. treatment summary, any staging smoke digest/run summary, the review verdict, and the lane. Pass `--label <enhancement|bug|documentation|dependencies>` (matching `.github/release.yml`, plus `--label lane-b` for Lane B issues) on `gh pr create`. `scripts/merge-gate.py` enforces closing refs on `gh pr create` and release-note category labels on `gh pr merge`.
4. **Lane B:** move the issue on the GitHub Project (`github-projects`, defaulting to `Personal Engineering` #2 unless overridden via Playbook 6) to `In Review (PR)`, then stop and return the PR URL for human review. No receipt.

## Step 6: Lane A Only — Receipt and Pinned Merge

1. Write `.git/agy-verify-receipt.json` (inside `.git/`, never committed). It records only the Lane A authorization; the evidence lives in the PR body:
   ```json
   {"headSha": "<git rev-parse HEAD>", "lane": "A"}
   ```
2. Check CI with `gh pr checks`, then merge pinned to the verified commit so GitHub refuses if the PR head moved:
   ```bash
   gh pr merge <pr-number> --squash --auto --delete-branch --match-head-commit <headSha>
   ```
3. Once `gh pr view <pr-number> --json state --jq .state` is `MERGED` (not merely queued by `--auto`), if the repo triggers `.github/workflows/deploy*.yml` on `main`, check that the `staging -> production` digest-promotion run passes (or note if awaiting an approval gate), then confirm or set the GitHub Project item's `Status` to `Done`.
4. Report the PR URL, merge/promotion status, and follow-up risks in 2–3 lines.

> The hook is an early warning, not the security boundary. `main` must be protected by GitHub branch protection (PR required, force-push blocked).
