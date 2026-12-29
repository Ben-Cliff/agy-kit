# AGENTS.md (Starter Template)

Keep this file short and high-signal. Put multi-step procedures in `.agents/skills/` and architecture specs in `docs/designs/`.

## Core Engineering Rules

1. **Smallest complete change:** Follow the `ponytail` skill while coding—reuse existing helpers, avoid speculative abstractions, and update every affected caller and test.
2. **Design before big changes:** For multi-file features or architectural shifts, draft and review a spec first using `/egm:egm-draft` + `/egm:egm-review` (Elephant-Goldfish Model) or `/grill-me` → `/plan`.
3. **Prove behavior, don't assume it:** Before declaring a fix or feature complete, run fast checks (typecheck, lint, unit tests) AND verify real user-facing behavior with `.agents/skills/verify-<app>/` + `verify-this`. Embed visual proof in `walkthrough.md` for UI changes.
4. **Never bypass guardrails:** Never push directly to `main`/`master`, never use `--no-verify`, and never run `gh pr merge` without completing `autonomous-ship` (Lane A requires a fresh `.git/agy-verify-receipt.json` bound to `HEAD`).

## Project-Specific Invariants (Customize Per Repo)

- **Build / typecheck command:** `<e.g. npm run typecheck>`
- **Test command:** `<e.g. npm test>`
- **Dev server command:** `<e.g. npm run dev>`
- **Protected / human-review-only paths:** `auth/`, `billing/`, `migrations/`, `.github/workflows/`, `.agents/hooks.json`
