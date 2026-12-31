---
name: github-sdlc-defaults
description: >-
  Adopt GitHub SDLC fundamentals in one step for any agy-kit repository:
  tag-triggered automated release notes (.github/workflows/release.yml gated on
  repo tests), README build/release status badges, and a repo baseline checklist
  (main branch protection, PR-required merges, Closes #n linking, lane-b label
  convention, and optional PR template). Use when bootstrapping or standardizing
  a repo's GitHub release, badge, and protection defaults.
---

# GitHub SDLC Defaults

Apply the standard GitHub release, badge, and branch-protection defaults to any `agy-kit` repo in one pass. Keep changes minimal—only add files and badges that match workflows the repo actually uses.

## 1. Inspect the Repo First

Before writing files, check:
- **Slug:** `gh repo view --json nameWithOwner --jq .nameWithOwner` (or `git remote get-url origin`).
- **Existing workflows:** `ls .github/workflows/` (`ci.yml`, `deploy.yml`, `release.yml`, etc.).
- **Verification command:** `scripts/check.sh` if present, otherwise the repo's test/lint command from `AGENTS.md` or `README.md` (e.g., `pytest`, `npm test`, `go test ./...`, `cargo test`, `python3 -m unittest`).
- **Default branch protection:** `gh api repos/<owner>/<repo>/branches/main/protection` (404 means unprotected).

## 2. Automated Release Notes (`.github/workflows/release.yml`)

Copy `references/release.yml` to `.github/workflows/release.yml` and customize only the `verify` job's runtime setup and test command for the repo.

Key invariants:
- **Triggers:** `push.tags: ["v*"]` and `workflow_dispatch` with a required `tag` string input.
- **Gate:** `release` job has `needs: verify` so broken tags never publish a release.
- **Least privilege:** `permissions: contents: write` at workflow level (no broader write scopes).
- **Idempotent & verified:** checks `gh release view "${TAG_NAME}"` before calling `gh release create "${TAG_NAME}" --title "${TAG_NAME}" --generate-notes --verify-tag` with `fetch-depth: 0` and `GH_TOKEN: ${{ github.token }}`.

> Note: In `agy-kit` repos, `hooks.json` marks `.github/workflows/` edits as `force_ask`, so human approval is expected when writing workflow files.

## 3. README Status Badges

Prepend the badge block from `references/readme-badges.md` directly below the `# <repo>` heading in `README.md`, replacing `<OWNER>/<REPO>`:
- Include `CI`, `Deploy`, and `Release` workflow badges **only** for workflows that exist in `.github/workflows/`.
- Include the `Latest Release` badge (`img.shields.io/github/v/release/<OWNER>/<REPO>`) linking to `https://github.com/<OWNER>/<REPO>/releases`.

## 4. Repo SDLC Baseline Checklist

Apply and verify the checklist in `references/sdlc-checklist.md`:
1. **Branch protection on `main`:** Require pull requests before merging and block force pushes (and require CI status checks if `ci.yml` exists).
2. **PR-required merges:** Never push directly to `main`; use feature branches and PRs (`autonomous-ship`).
3. **Issue linking:** Include `Closes #<n>` (or `Closes <owner>/<repo>#<n>`) in PR bodies so GitHub closes tracked issues on merge.
4. **`lane-b` label convention:** Ensure the `lane-b` label exists (`gh label create lane-b --color D93F0B --description "Requires human PR review" || true`) for issues that must not auto-merge in Lane A.
5. **Optional PR template:** If the repo has no `.github/pull_request_template.md`, offer or copy `references/pull_request_template.md`.
