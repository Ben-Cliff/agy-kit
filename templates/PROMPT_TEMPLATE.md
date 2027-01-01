# 3-Part One-Shot AGY Prompt Template

Use this structure for high-confidence, single-pass execution in Antigravity (local or Remote Agents).

- **Unclear design?** Start with `/egm:egm-brainstorm` or `/grill-me` → `/plan` first.
- **Crystal-clear spec & checks?** Prefix with `/goal` so AGY iterates until every check passes.

---

```markdown
## 1. Objective
<One-sentence description of the bug fix or bounded feature.>
- **Scope boundary (do NOT touch):** <files/subsystems out of scope>
- **Shipping lane:** <Lane B: open PR for my review | Lane A: you may auto-merge if every autonomous-ship Lane A condition holds>
- **Tracking issue (required):** <#N or URL — if absent, search open issues first, else create via `github-projects` Playbook 5 (repo-only `gh issue create` only without a board/PAT) and move to `In Progress` before branching; `lane-b` label forces Lane B>

## 2. Context
- **Entry points & tests:** @path/to/file.ts @path/to/file.test.ts
- **Design spec / prior thread:** @docs/designs/feature.md (or @conversation:...)
- **Engineering discipline:** Follow `AGENTS.md` and apply the `ponytail` skill (smallest complete change).

## 3. Verification & Acceptance Criteria
- Write or confirm failing acceptance tests first, then implement.
- Use `.agents/skills/verify-<app>/` (if present) and `verify-this` to prove:
  1. **Baseline:** <exact failing behavior or missing state before the fix>
  2. **Treatment:** <exact user-visible passing state + zero console/network errors>
  3. **Checks:** `bash scripts/check.sh` (or `<typecheck && lint && test>`) exits 0.
  4. **Staging (when crossing cloud/container/auth/DB stand-in boundaries):** dispatch branch to staging via `staging-environment` and include digest + smoke result in PR evidence.
- Include `Closes #<n>`, a `.github/release.yml` `--label`, and concrete PR evidence via `pr-evidence` (screenshots via `/browser` for UI changes, or data tables / JSON / CLI examples for non-UI changes) and embed UI proof in `walkthrough.md`.
- Finish with `autonomous-ship`.
```
