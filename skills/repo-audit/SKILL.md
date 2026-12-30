---
name: repo-audit
description: >-
  Strictly read-only multi-wave repository, GitHub, and GCP audit. Runs
  deterministic checks, gh branch/CI audit, read-only gcloud drift check,
  parallel ponytail-review + thermo-nuclear-code-quality-review, and a live
  verify-<app> pass, then outputs a ranked trouble report (Must fix, Should fix,
  Code-Judo). Use when auditing a repo's health before a release or milestone.
---

# Repo Audit (Read-Only)

Run a full-stack health check across the repo, GitHub, and GCP without modifying tracked files or cloud state.

## Rules

- **Strictly read-only:** Never edit tracked files, commit, push, merge, or mutate GitHub/GCP resources.
- **Ephemeral scratch in `/tmp`:** Put temporary Python venvs, `terraform init -backend=false` / plan scratch, and logs in `/tmp/repo-audit-*` so the working tree stays clean.
- **Execution-mode gate:** Follow the `agy-kit` skill (§3). Use `swarm` only when running 3+ non-colliding waves in parallel (for example, deterministic checks + GitHub/GCP read-only audit + parallel reviews + live `verify-<app>`). For smaller repos, use `invoke_subagent` (`Helium` for fast checks, `Neon`/`Carbon` for deep reviews, `inherit` by default) or a single thread.

## Waves

Run applicable waves (skip any wave whose stack/tooling is absent in the repo and note it as skipped):

1. **Deterministic checks** (local, `/tmp` for ephemeral venvs or `terraform init`):
   - Test suite (`scripts/check.sh`, `pytest`, `python3 -m unittest`, `npm test`, etc.)
   - Linter/typecheck (`ruff check`, `mypy`, `tsc`, etc.)
   - Security checklist (`scripts/security-checklist.sh` or repo security script if present)
   - Terraform validation (copy Terraform directory to `/tmp/repo-audit-tf`, then run `terraform init -backend=false` and `terraform validate` there so `.terraform.lock.hcl` never dirties the repo)
2. **GitHub branch & CI audit** (read-only `gh`):
   - Open PRs, stale branches, branch protection on `main`/`master`, and recent failed Actions runs (`gh pr list`, `gh run list --limit 10`, `gh api` read-only endpoints).
3. **GCP drift check** (read-only `gcloud`):
   - Only if the repo deploys to GCP or has `.firebaserc` / Terraform / Cloud Run configs: inspect active project, Cloud Run services/revisions, and IAM/tag state using read-only `gcloud ... list`/`describe` with `--quiet` and `--limit`.
4. **Parallel code & quality reviews** (fresh subagents, read-only):
   - Run `ponytail-review` and `thermo-nuclear-code-quality-review` in parallel on the codebase or recent diff.
5. **Live app verification** (`verify-<app>`):
   - If `.agents/skills/verify-<app>/` exists, run its `Doctor` + smoke/feature pass (`browser` subagent for UI).

## Output: Ranked Trouble Report

Compile all findings into one concise report grouped by severity:

- **Must fix:** Broken tests/CI, security/secret risks, live app failures, data-loss or drift bugs.
- **Should fix:** Lint/typecheck debt, missing tests on risky logic, stale PRs/branches, non-blocking review findings.
- **Code-Judo:** High-leverage simplifications, dead code removal, or structural cleanups from `thermo-nuclear-code-quality-review`.

Include a one-line summary of skipped waves (if any) and confirm `git status --short` is unchanged.
