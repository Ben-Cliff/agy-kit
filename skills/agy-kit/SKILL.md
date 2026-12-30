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
- **Task stage:** Scoping/designing, actively coding, finished coding/verifying, pre-PR review, or ready to ship.

## 2. Select & Run Applicable Skills

Activate only what matches the current stage (do not load or run unrelated skills):

| Stage / Signal | Applicable Skill / Action |
| :--- | :--- |
| **New repo or missing verification** (no `.agents/skills/verify-<app>/` for an app) | Run `create-verification-skill` (or `maintain-verification-skill` for periodic upkeep). |
| **Big, ambiguous, or multi-file design** | Recommend `/grill-me` → `/plan` before coding. |
| **Writing or editing code** | Load and follow `ponytail` (smallest complete change, reuse helpers, update callers & tests). |
| **Code written, claiming it works** | Run repo checks (`scripts/check.sh` or test suite), `.agents/skills/verify-<app>/` if present, and `verify-this` for baseline-vs-treatment proof. |
| **Ready for code review** (diff complete, checks passing) | Run `ponytail-review` on the whole diff in a fresh subagent. Add `thermo-nuclear-code-quality-review` only for refactors, new abstractions, or if requested. |
| **Ready to open or merge a PR** | Run `autonomous-ship` (Lane B human-reviewed PR by default; Lane A only if explicitly authorized and within `scripts/merge-gate.py` limits). |

## 3. Execution-Mode & `swarm` Decision Gate

Pick the lightest execution mode that fits the work:

| Mode | When to use | Rule |
| :--- | :--- | :--- |
| **Single thread** | 1–2 files or tight sequential edits | Forbid `swarm`. Work directly in one thread. |
| **`invoke_subagent`** | Isolated read-only lookups, `browser` checks, or a single fresh-eyes `ponytail-review` | Forbid `swarm`. Use `research`, `browser`, or `self` (`inherit`). |
| **`swarm`** | **3+ non-colliding workstreams** that genuinely benefit from parallel execution, shared-board handoffs (author/verifier), or `share` workspaces | Only call `swarm` when this threshold is met (or the user explicitly invokes `/swarm`). |

**Model selection:**
- **Default:** `inherit` (omit `model` on `swarm` / `invoke_subagent`).
- **When to suggest/pin another model:** `Orchestrator` for complex multi-step planning + execution; `Neon` or `Carbon` for deep code review, architecture, or high-stakes reasoning; `Helium` for fast checks, parallel read-only lookups, or `browser` tasks.

**Board & cleanup rules (`swarm`):**
- Give each worker a public brief on the board stating what it owns and what "done" looks like.
- Use `workspace: "share"` only for concurrent editors/builders; keep `inherit` for readers and verifiers.
- Land or merge a worker's changes before calling `swarm(action="kill")`, and kill finished workers promptly so they do not consume the 20-worker live limit.

## 4. Report Status

End with a brief status summary so the user knows we are on track:
- **Done:** gates/checks already satisfied.
- **Running / Applied now:** which skill(s) were activated and their outcome.
- **Next:** the next gate or action needed (if any).
