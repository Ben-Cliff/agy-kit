# agy-kit Engineering Rules

1. **Smallest complete change:** Follow the `ponytail` skill while coding so changes stay minimal, reuse existing helpers, and update affected callers and tests.
2. **Design before big changes:** For multi-file features or architectural shifts, draft and review a spec first (`/grill-me` → `/plan`, or `/egm:*` if installed).
3. **Prove behavior, don't assume it:** Write or confirm failing acceptance tests first, run the repo's checks (`scripts/check.sh` if present), and verify real user-facing behavior with `.agents/skills/verify-<app>/` + `verify-this`.
4. **Respect deterministic guardrails:** Push to feature branches and ship via `autonomous-ship` (hooks block `main`/`master` pushes, `--no-verify`, secret reads, and destructive git resets).
5. **Pick the lightest execution mode:** Use a single thread for 1–2 files or tight sequential edits, `invoke_subagent` for isolated read-only lookups, `browser` checks, or a single `ponytail-review`, and `swarm` only for 3+ non-colliding parallel workstreams, shared-board handoffs, or `share` workspaces (see `agy-kit` skill §3 for model and cleanup rules).
