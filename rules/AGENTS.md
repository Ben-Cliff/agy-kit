# agy-kit Engineering Rules

1. **Smallest complete change:** Follow the `ponytail` skill while coding so changes stay minimal, reuse existing helpers, and update affected callers and tests.
2. **Design before big changes:** For multi-file features or architectural shifts, draft and review a spec first (`/grill-me` → `/plan`, or `/egm:*` if installed).
3. **Prove behavior, don't assume it:** Write or confirm failing acceptance tests first, run the repo's checks (`scripts/check.sh` if present), and verify real user-facing behavior with `.agents/skills/verify-<app>/` + `verify-this`.
4. **Respect deterministic guardrails:** Push to feature branches and ship via `autonomous-ship` (hooks block `main`/`master` pushes, `--no-verify`, secret reads, and destructive git resets).
