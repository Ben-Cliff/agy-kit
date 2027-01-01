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

- **ADK eval gate (conditional):** If the repo contains an ADK eval suite (`*.evalset.json`), run its offline eval harness tests (and live `adk eval` against isolated fixtures when configured) and require exit code `0` before proceeding to Step 2.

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
- The linked GitHub issue does not carry a `lane-b` label (which forces Lane B).

## Step 5: Open PR (with Default Evidence)

1. **Mandatory issue tracking:** Every PR requires a linked GitHub issue. If the user did not supply one, search open issues first; if none matches, create one via **`github-projects`** Playbook 5 and move it to `In Progress` when cutting the branch (fall back to repo-only `gh issue create` only when no Project v2 board/PAT is configured).
2. Push the feature branch (never `main`/`master`): `git push -u origin <branch>`.
3. Open the PR with release-note label and **`pr-evidence`**:
   - Pass `--label <enhancement|bug|documentation|dependencies>` on `gh pr create` (or `--add-label` on `gh pr edit`) matching `.github/release.yml` (`ignore-for-release` only for non-release housekeeping).
   - Include `Closes #<n>` (or `Closes <owner>/<repo>#<n>`) in the PR body, the `verify-this` baseline vs. treatment summary, any staging smoke digest/run summary, the review verdict, and the lane.
   - **Consolidated / roll-up PRs:** carry forward every `Closes #<n>` line from all superseded PRs and issues so none remain open after merge.
   - **UI screenshot gate:** `scripts/merge-gate.py` enforces `pr-assets` screenshot links on UI diffs at merge time; for non-visual refactors, include `screenshots-waived: <reason>` or `no-ui-change` in the PR body.
4. **Lane B:** move the tracked GitHub Project item (`github-projects`, defaulting to `Personal Engineering` #2 unless overridden via Playbook 6) to `In Review (PR)`, then stop and return the PR URL for human review. No receipt.

## Step 6: Lane A Only — Receipt and Pinned Merge

1. Write `.git/agy-verify-receipt.json` (inside `.git/`, never committed). It records only the Lane A authorization; the evidence lives in the PR body:
   ```json
   {"headSha": "<git rev-parse HEAD>", "lane": "A"}
   ```
2. Check CI with `gh pr checks`, then merge pinned to the verified commit so GitHub refuses if the PR head moved (`merge-gate.py` also checks `.github/release.yml` category labels and UI screenshot evidence):
   ```bash
   gh pr merge <pr-number> --squash --auto --delete-branch --match-head-commit <headSha>
   ```
3. Once `gh pr view <pr-number> --json state --jq .state` is `MERGED` (not merely queued by `--auto`), if the repo triggers `.github/workflows/deploy*.yml` on `main`, check that the `staging -> production` digest-promotion run passes (or note if awaiting an approval gate), then confirm or set the tracked GitHub Project item's `Status` to `Done`.
4. Report the PR URL, merge/promotion status, and follow-up risks in 2–3 lines.

> The hook is an early warning, not the security boundary. `main` must be protected by GitHub branch protection (PR required, force-push blocked).
