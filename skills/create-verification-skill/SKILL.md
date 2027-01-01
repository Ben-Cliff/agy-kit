---
name: create-verification-skill
description: >-
  Generate a project-local Antigravity verification skill (.agents/skills/verify-<app>/)
  and feature map that drives the real app the way a user does (web UI via AGY
  browser subagent, CLI, API, or service) and captures repeatable evidence. Use
  when onboarding a repo or when a project lacks scripted end-to-end proof.
---

# Create a Verification Skill (AGY Edition)

> **Upstream source:** Adapted for Google Antigravity from [`cursor/plugins`](https://github.com/cursor/plugins/tree/c49b37a2c0e7bede60a71ad7322e3f12c337a3da/pstack/skills/create-verification-skill) (MIT, Lauren Tan; synced @ `c49b37a`). Drift is checked by the monthly upstream-sync `/automation` (see README).

Every serious project needs a repeatable way for an agent to launch the real app, exercise user-facing behavior end to end, and capture proof. This skill generates a project-local skill under **`.agents/skills/verify-<app>/`** (auto-discovered by Antigravity locally and in Remote Agents). Write the generated skill for the *next cold agent*, not a human reader.

## 1. Interview the repo, not the user

Discover these directly from the codebase; only ask the user what cannot be observed:

- **Surface:** What does a user touch? Web UI, CLI/TUI, API/service, desktop/mobile app, or library? Pick the primary surface and note secondary ones.
- **Run:** Exact documented dev/start command (`package.json`, `Makefile`, `pyproject.toml`, `README.md`, `.agents/environment.json`). Note ports, env vars, migrations, seed data, and auth setup.
- **Drive:** Prefer existing harnesses first (Playwright/Cypress, pytest/expect, curl-able endpoints). For web UIs without a custom harness, use **AGY's built-in `browser` subagent (`/browser`)**; for CLIs/TUIs use isolated PTY/`tmux` runs; for services use HTTP requests + side-effect checks.
- **Observe:** Screenshots (embedded into `walkthrough.md` artifacts; plus `recording.webm` where supported), console/network error checks, ARIA/DOM state, terminal transcripts, HTTP responses, exit codes, and DB/file side effects.
- **Isolate:** Can two instances run side by side (custom port, disposable data dir)? If not, state explicitly in the generated skill that agents must refuse to double-drive a shared instance.

If the repo does not build or start as-is, fix that first (or report the exact blocker) before generating the skill. If missing non-critical scaffolding blocks startup, clearly mark it as verification scaffolding and clean it up in teardown.

## 2. Generate `.agents/skills/verify-<app>/SKILL.md`

Create `.agents/skills/verify-<app>/SKILL.md` with valid YAML frontmatter (`name: verify-<app>` and a concrete `description` naming the app, surface, and when to activate it) plus these concrete sections (**zero placeholders**):

- **Launch:** Exact command to start the app from a clean/disposable data dir (including migrations and seed data), plus how to confirm it is truly *usable* (not merely listening on a port). For long-running servers in AGY, note starting via `run_command` with `IsDaemon: true` or via `.agents/environment.json` `terminals`. For short-lived CLIs, launch means building once and running each drive in an isolated shell/PTY. Include teardown.
- **Doctor:** One fast read-only check answering *"is this instance healthy and safe to drive?"* (process up, expected build/revision, port owned by this run, auth/seed ready). Agents run Doctor first whenever anything looks off.
- **Drive:** Exact driving recipe using real selectors, routes, ARIA roles/names, or CLI flags from this repo. Prefer stable semantic handles (ARIA roles/labels, `data-testid`, routes, CLI flags) over brittle coordinates or CSS classes.
- **Evidence:** Exact proof artifacts to capture and where to persist them (e.g., conversation artifact directory for screenshots embedded in `walkthrough.md`, plus `scratch/verify-<app>/` for transcripts/logs). Proof standards:
  - Exercise the real user path—never test-only backdoors or internal state setters.
  - Capture the user action *and* resulting state, not just a static final screen.
  - Verify side effects (DB rows, files written, API persistence on reload) alongside visible UI.
  - Check browser console and network errors (zero uncaught errors).
  - Verify what any `--dry-run` or test mode actually skips by observation rather than trusting its flag name.
- **Cleanup:** Exact teardown for instances and scratch state created by this run. Kill only PIDs/daemons started by the run—never broad `pkill` by process name. **Cleanup must never delete proof artifacts.**
- **Stand-In Delta & Staging Smoke (deployed apps/services only):** Explicitly list every runtime seam the local stand-in fakes or skips (container runtime, IAP/SSO, cloud DB/Firestore, Secret Manager, background jobs, OAuth callbacks) and give the exact pre-merge `staging` branch dispatch + non-interactive CLI/CI `Doctor` smoke commands per `staging-environment` (noting headless browser SSO/IAP limits in Remote Agents).
- **Helpers:** Any helper script under `scripts/` must be executable (`chmod +x`) with exact invocation examples shown in `SKILL.md`.

Also check whether the repo has `.agents/environment.json` for AGY Remote Agents; if missing, recommend running `/env-setup` (or note the install/dev-server commands).

## 3. Seed the feature map

Create `.agents/skills/verify-<app>/features/README.md` plus **3–5 feature files** covering the primary user-facing flows (derived from routes, commands, menus, or docs). Follow the structure in [`references/feature-map-example/`](./references/feature-map-example/):

- `features/README.md`: baseline preconditions, driving conventions, proof/skip reporting contract, and links to every feature file.
- Each `features/<feature>.md`: starts with H1 + 1-paragraph user-visible summary, then exactly four H2s:
  1. `Sub-features`
  2. `How to get to it (user POV)`
  3. `Driving it with <harness>` (starting with `Preconditions:`)
  4. `Gotchas`

Never weaken a journey to make it pass when preconditions/seed data are missing—record the failure and document the gap in `Gotchas`.

## 4. Prove the generated skill end to end before handoff

A generated skill that was never executed is only a draft:
1. Run its own instructions end to end once: **Launch → Doctor → Drive 1 mapped feature → Capture evidence → Cleanup**.
2. Confirm after cleanup that **proof artifacts still exist** at the named location and no orphan processes/ports remain.
3. Fix anything that fails and re-run cleanup after every failed attempt.
4. If proved in a stand-in environment (e.g., local container vs. staging), explicitly list every setup step the stand-in covered that the real target will not.

## 5. Point to the maintenance loop

Once proved, let the user know they can keep `.agents/skills/verify-<app>/` honest over time by running **`maintain-verification-skill`** (manually or on a weekly `/automation` schedule).
