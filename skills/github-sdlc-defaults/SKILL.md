---
name: github-sdlc-defaults
description: >-
  Adopt GitHub SDLC fundamentals in one step for any agy-kit repository:
  tag-triggered releases gated on the repo's CI (.github/workflows/release.yml),
  categorized auto-generated release notes (.github/release.yml), README
  build/release status badges, a default-branch ruleset applied via the REST
  API, staging/production deployment environments for deployed services, the
  lane-b label, and an optional PR template. Use when bootstrapping or
  standardizing a repo's GitHub release, badge, environment, and protection defaults.
---

# GitHub SDLC Defaults

Apply the standard GitHub release, badge, and branch-protection defaults to any `agy-kit` repo in one pass. Only add files and badges that match workflows the repo actually uses.

## 1. Inspect the Repo First

- **Slug:** `gh repo view --json nameWithOwner,visibility --jq '.nameWithOwner + " " + .visibility'`.
- **Existing workflows:** `ls .github/workflows/` (`ci.yml`, `deploy.yml`, `release.yml`, etc.). Note the CI job's check name (the `name:` of the job, shown in `gh pr checks`).
- **Verification command:** `scripts/check.sh` if present, otherwise the test/lint command from `AGENTS.md` or `README.md`. Only needed when there is no `ci.yml`.
- **Current protection:** `gh api repos/<OWNER>/<REPO>/rules/branches/main` (rulesets; `[]` means none) and `gh api repos/<OWNER>/<REPO>/branches/main/protection` (classic; 404 means none).

> In `agy-kit` repos, `hooks.json` marks `.github/workflows/` edits as `force_ask`, so expect a human approval prompt when writing workflow files.

## 2. Release Workflow (`.github/workflows/release.yml`)

Copy `references/release.yml`. If `ci.yml` exists, add `workflow_call:` to its `on:` block so the release reuses it as the gate. If there is no `ci.yml`, swap `uses:` for the inline job shown in the template comment.

What the template guarantees:
- Runs on `v[0-9]*` tag pushes, or `gh workflow run release.yml --ref <tag>` to retry a tag whose release failed or was deleted (an existing release is left untouched). Dispatch from a branch skips both jobs. Tags created before `release.yml` existed cannot be dispatched because the workflow file is read from the tag.
- `release` needs `verify`, so a red tag never publishes. `secrets: inherit` passes repo secrets to the reused CI so secret-dependent tests behave as they do on `main`.
- `contents: read` at workflow level and `contents: write` only on `release`. A reused `ci.yml` that requests more permissions will fail to start, so keep its permissions at `contents: read`.
- Idempotent: skips if the release exists, then runs `gh release create --generate-notes --verify-tag`, adding `--prerelease` for tags containing `-` (e.g. `v1.2.0-rc1`).

Cut a release with `git tag v0.1.0 && git push origin v0.1.0`.

## 3. Release Notes Categories (`.github/release.yml`)

Copy `references/release-notes.yml` to `.github/release.yml` (same name as the workflow, different directory). It groups generated notes by the PR labels `enhancement`, `bug`, `documentation`, and `dependencies`, drops PRs labelled `ignore-for-release`, and puts everything else under "Other Changes". Adjust the labels to match `gh label list`. Both `autonomous-ship` and `pr-evidence` require `--label` on `gh pr create` (or `--add-label` on `gh pr edit`), and `scripts/merge-gate.py` checks these labels on `gh pr merge` when `.github/release.yml` exists.

## 4. README Status Badges

Insert the block from `references/readme-badges.md` under the `# <repo>` heading, replacing `<OWNER>/<REPO>`. Keep only badges for workflows that exist, plus the `Latest Release` badge.

## 5. Default-Branch Ruleset and Labels

This step changes who can push to the repo, so show the user the ruleset and get confirmation before applying it.

1. Copy `references/main-ruleset.json` to a temp file. Set `<CI_CHECK_NAME>` to the CI job's check name, or delete the `required_status_checks` rule if there is no CI. Approvals stay at `0` because GitHub blocks approving your own PR in solo repos; Lane B review happens in the PR itself.
2. Skip if a ruleset named `main-protection` already exists: `gh api repos/<OWNER>/<REPO>/rulesets --jq '.[].name'`.
3. Apply:
   ```bash
   gh api -X POST repos/<OWNER>/<REPO>/rulesets --input /tmp/main-ruleset.json
   ```
   In AGY Remote Agents the default `gh` token lacks admin rights. On a 403, retry with the PAT (never print it):
   ```bash
   curl -sS --fail-with-body -X POST "https://api.github.com/repos/<OWNER>/<REPO>/rulesets" \
     -H "Authorization: Bearer $GITHUB_PROJECTS_PAT" -H "Accept: application/vnd.github+json" \
     -d @/tmp/main-ruleset.json
   ```
   If that also fails, give the user the command or the Settings → Rules → Rulesets path instead. Private repos on GitHub Free cannot use rulesets; say so rather than retrying.
4. Create the `lane-b` label without hiding auth or repo errors:
   ```bash
   gh label create lane-b --color D93F0B --description "Requires human PR review" --force
   ```
5. Offer `references/pull_request_template.md` as `.github/pull_request_template.md` if the repo has none.

## 6. Deployment Environments (`staging` & `production`)

Skip if the repo does not deploy a runtime service (no `.github/workflows/deploy*.yml`). Otherwise configure `staging` -> `production` per **`staging-environment`**:

1. Create both named environments idempotently so GitHub OIDC emits `assertion.environment` (`staging` vs. `production`) and tracks deployment history (use `$GITHUB_PROJECTS_PAT` if `gh api` returns 403 in Remote Agents):
   ```bash
   for env in staging production; do
     curl -sS --fail-with-body -X PUT "https://api.github.com/repos/<OWNER>/<REPO>/environments/${env}" \
       -H "Authorization: Bearer $GITHUB_PROJECTS_PAT" -H "Accept: application/vnd.github+json" -d '{}'
   done
   ```
2. **Standardize on fail-closed staging WIF variables (works on Free & Pro):** store non-secret `GCP_STAGING_WIF_PROVIDER` and `GCP_STAGING_DEPLOYER_SA` as dedicated repository variables (`gh variable set`, pointing to a **separate** staging WIF pool) with no fallback to `GCP_WIF_PROVIDER`.
3. **Branch policies (Public / GitHub Pro vs. Free):** on Public or Pro/Team repos, pass `{"deployment_branch_policy":{"protected_branches":true,"custom_branch_policies":false}}` on `production` (keeping required reviewers at `0` for zero-touch Lane A auto-promotion). On GitHub Free private repos, paid protection rules return HTTP `403`—do not retry them; enforce branch + `assertion.environment` locks directly in cloud OIDC/WIF CEL conditions.

Finish by walking `references/sdlc-checklist.md` and reporting each item as done or skipped with the reason.
