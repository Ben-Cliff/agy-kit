# agy-kit Engineering Rules

1. **Smallest complete change:** Follow the `ponytail` skill while coding—reuse existing helpers, avoid speculative abstractions, and update every affected caller and test.
2. **Design before big changes:** For multi-file features or architectural shifts, draft and review a spec first (`/grill-me` → `/plan`, or the Elephant-Goldfish `/egm:*` commands if that plugin is installed).
3. **Prove behavior, don't assume it:** Before declaring a fix or feature done, run the repo's fast checks AND verify real user-facing behavior with `.agents/skills/verify-<app>/` (if present) + `verify-this`. Embed visual proof in `walkthrough.md` for UI changes.
4. **Never bypass guardrails:** Never push to `main`/`master`, never use `--no-verify`, and never run `gh pr merge` without completing `autonomous-ship`.
