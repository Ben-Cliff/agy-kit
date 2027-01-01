---
name: agy-kit
description: >-
  General agy-kit checkpoint and skill router. Checks where the current task is
  in the build-prove-review-ship loop, activates only the applicable agy-kit
  skills for this stage, and reports what is done, missing, or next. Use when
  the user asks to check that we are on track or invokes /agy-kit.
---

# agy-kit Checkpoint & Router

Inspect the current workspace and conversation state, pick **only** the skills that apply right now, run them, and report where the task stands in the 5-gate loop.

## 1. Assess Current State (Read-Only)

Check quickly without making speculative edits:
- **Repo setup:** Does `AGENTS.md` or `.agents/skills/verify-<app>/` exist? Is `scripts/check.sh` present?
- **Git state:** `git status --short` and `git branch --show-current` (are we on `main`/`master` or a feature branch? Are there uncommitted changes or a diff against `origin/main`?).
- **Board state (required):** Does this branch track a GitHub issue on a Project board (`github-projects`, defaulting to `Personal Engineering` #2 unless overridden via Playbook 6) with `Status` matching the current gate? If none exists, search open issues first or create one via Playbook 5 and move it to `In Progress` before branching (repo-only `gh issue create` fallback only when no board/PAT is configured).
- **Task stage:** Scoping/designing, actively coding, finished coding/verifying, pre-PR review, or ready to ship.

## 2. Select & Run Applicable Skills

Activate only what matches the current stage (do not load or run unrelated skills):

| Stage / Signal | Applicable Skill / Action |
| :--- | :--- |
| **Picking board work, scoping issues, or syncing status** | Load `github-projects` (`To Do` at Scope, `In Progress` when cutting a branch to build, `In Review (PR)` on Lane B PR, `Done` after merge). Required before branching/shipping. |
| **New repo or missing verification** (no `.agents/skills/verify-<app>/` for an app) | Run `create-verification-skill` (or `maintain-verification-skill` for periodic upkeep). |
| **Adopting GitHub SDLC defaults** (release workflow, README badges, branch protection, PR template) | Load `github-sdlc-defaults` to set up `.github/workflows/release.yml`, README status badges, and repo baseline controls. |
| **Big, ambiguous, or multi-file design** | Recommend `/grill-me` → `/plan` before coding. |
| **Starting a new project or picking a stack** | Load `choose-language` to pick TypeScript, Go, Rust, or Python, then load its `*-design` skill. |
| **Writing or reviewing code** | Load `ponytail` plus the repo's language skill (`typescript-design`, `go-design`, `rust-design`, or `python-design`). |
| **Code written, claiming it works** | Run repo checks (`scripts/check.sh` or test suite), `.agents/skills/verify-<app>/` if present, and `verify-this` for baseline-vs-treatment proof. |
| **Designing/auditing staging or diff crosses a cloud stand-in boundary** (`Dockerfile`, auth/IAP, cloud DB, secrets/IAM, jobs, callbacks, `infra/`, `deploy.yml`) | Load `staging-environment` to design/audit isolation or dispatch and smoke-check the feature branch on staging before merge. |
| **Ready for code review** (diff complete, checks passing) | Run `ponytail-review` on the whole diff in a fresh subagent. Add `thermo-nuclear-code-quality-review` only for refactors, new abstractions, or if requested. |
| **Adding or refreshing PR visual/data evidence** | Run `pr-evidence` (`/pr-evidence`) to attach `pr-assets` screenshots, data tables, or JSON/CLI examples, `Closes #<n>`, and a release-note `--label` to the PR. |
| **Ready to open or merge a PR** | Run `autonomous-ship` (requires `Closes #<n>`, `--label`, and `pr-evidence`; Lane B human-reviewed PR by default; Lane A only if explicitly authorized and within `scripts/merge-gate.py` limits). |

## 3. Execution-Mode & `swarm` Decision Gate

This section is the single source of truth for execution mode. Pick the lightest mode that fits:

| Mode | When to use | Rule |
| :--- | :--- | :--- |
| **Single thread** | 1–2 files, tight sequential edits, or steps that depend on each other | No subagents, no `swarm`. |
| **`invoke_subagent`** | Read-only lookups, `browser` checks, fresh-eyes reviews. Pass several entries in one call to run independent read-only tasks in parallel (e.g. `ponytail-review` + `thermo-nuclear-code-quality-review`). | No `swarm`. Workers report back once and do not talk to each other. |
| **`swarm`** | 3+ workstreams that **edit** different files at the same time (`share` workspaces), or need ongoing board handoffs such as author → verifier loops | Only valid when the user typed `/swarm` or a swarm is already active. Otherwise recommend `/swarm` to the user and wait. |

Parallel read-only work never needs `swarm`. For one long task that must not stop early, recommend `/goal`. For a large multi-agent project with its own coordinator, recommend `/teamwork`.

**Model selection:**
- **Default:** `inherit` everywhere. Do not switch tiers on your own.
- **`invoke_subagent`:** `Model` only accepts `inherit`, `flash_lite`, `flash`, or `pro`. `browser` subagents default to `flash`. Use `pro` only if the user asks for a deeper tier.
- **`swarm`:** pin a worker only to a name returned by `swarm(action="models")`, which depends on the user's plan. If listed, a Neon/Carbon-class model suits deep review and a Helium-class model suits fast checks. `Orchestrator` is a planner + executor pairing the user selects, not a per-worker model.

**Board & cleanup rules (`swarm`):**
- Give each worker a public brief on the board stating what it owns, which files, and what "done" looks like. Two workers never own the same file.
- Use `workspace: "share"` only for concurrent editors; keep `inherit` for readers and verifiers.
- Land or merge a worker's changes before `swarm(action="kill")`, and kill finished workers promptly so they do not hold the 20-worker live limit.

## 4. Report Status

End with a brief status summary so the user knows we are on track:
- **Done:** gates/checks already satisfied.
- **Running / Applied now:** which skill(s) were activated and their outcome.
- **Next:** the next gate or action needed (if any).
