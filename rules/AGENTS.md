# agy-kit Engineering Rules

1. **Smallest complete change:** Follow the `ponytail` skill while coding so changes stay minimal, reuse existing helpers, and update affected callers and tests.
2. **Design before big changes:** For multi-file features or architectural shifts, draft and review a spec first (`/grill-me` → `/plan`, or `/egm:*` if installed).
3. **Prove behavior, don't assume it:** Write or confirm failing acceptance tests first, run the repo's checks (`scripts/check.sh` if present), and verify real user-facing behavior with `.agents/skills/verify-<app>/` + `verify-this`.
4. **Respect deterministic guardrails:** Push to feature branches, include concrete PR evidence by default via `pr-evidence` (screenshots, data tables, or JSON/CLI examples), and ship via `autonomous-ship` (hooks block `main`/`master` pushes, `--no-verify`, secret reads, and destructive git resets).
5. **Pick the lightest execution mode:** Before using subagents or `swarm`, apply the decision gate in the `agy-kit` skill (§3). In short: single thread by default, `invoke_subagent` for read-only side work (parallel entries are fine), and `swarm` only for concurrent edits or board handoffs once the user has invoked `/swarm`.
