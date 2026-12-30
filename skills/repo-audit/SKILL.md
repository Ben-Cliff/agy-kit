---
name: repo-audit
description: >-
  Read-only multi-wave repository, GitHub, and GCP audit. Runs the repo's own
  checks, a gh branch/CI audit, a read-only gcloud drift check, parallel
  ponytail-review + thermo-nuclear-code-quality-review, and a safe verify-<app>
  pass, then outputs a ranked trouble report (Must fix, Should fix, Code-Judo).
  Use when auditing a repo's health before a release or milestone.
---

# Repo Audit (Read-Only)

Run a full-stack health check across the repo, GitHub, and GCP without modifying tracked files or cloud state.

## Rules

- **Read-only:** Never edit tracked files, commit, push, merge, or run mutating `gh`/`gcloud` commands (`create`, `update`, `delete`, `deploy`, `set-*`, `add-*`, `gh api -X POST/PATCH/PUT/DELETE`).
- **Ephemeral scratch in `/tmp`:** Put venvs, Terraform copies, and logs in `/tmp/repo-audit-*`. Tests may leave gitignored caches; that is acceptable, but `git status --short` must match the starting snapshot.
- **Execution mode:** Run in the main thread and fan out with **one `invoke_subagent` call holding parallel read-only entries** (`Model: inherit`). Do not use `swarm`: every wave is read-only and nothing needs board handoffs (see the `agy-kit` skill §3).

## Waves

Record `git status --short` first. Run applicable waves, and list skipped waves with the reason (tool absent, no GCP config, no `verify-<app>`):

1. **Deterministic checks** (main thread):
   - The repo's documented checks from `AGENTS.md` or `scripts/check.sh`, else its obvious test runner (`pytest`, `python3 -m unittest`, `npm test`).
   - Linter/typecheck the repo already configures (`ruff`, `mypy`, `tsc`). Do not add new tools.
   - Security or secret-scan scripts only if the repo already has one.
   - Terraform: copy the Terraform directory to `/tmp/repo-audit-tf`, then run `terraform init -backend=false` and `terraform validate` there so `.terraform.lock.hcl` never lands in the repo.
2. **GitHub branch & CI audit** (main thread, read-only `gh`): open and stale PRs, stale branches, branch protection on the default branch, recent failed runs (`gh pr list`, `gh run list --limit 10`, `gh api` GET only).
3. **GCP drift check** (main thread, only if the repo deploys to GCP): compare repo config with live state using `gcloud ... list`/`describe` with `--quiet`, `--project`, and `--limit`.
4. **Reviews** (one `invoke_subagent` call, two parallel entries): `ponytail-review` and `thermo-nuclear-code-quality-review` over the codebase or the diff since the last release.
5. **Live app verification** (only if `.agents/skills/verify-<app>/` exists): run `Doctor` plus journeys the recipe marks safe or read-only, via a `browser` subagent for UI. Skip any journey that writes real data unless it targets a local or test environment.

## Output: Ranked Trouble Report

Compile findings into one report, each with file/line or resource and evidence:

- **Must fix:** broken tests/CI, security or secret risks, live app failures, data-loss or drift bugs.
- **Should fix:** lint/typecheck debt, missing tests on risky logic, stale PRs/branches, non-blocking review findings.
- **Code-Judo:** high-leverage simplifications and dead-code removal from `thermo-nuclear-code-quality-review`.

End with the skipped waves and confirm `git status --short` still matches the starting snapshot.
