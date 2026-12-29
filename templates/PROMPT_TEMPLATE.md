# 3-Part One-Shot AGY Prompt Template

Use this structure for high-confidence, single-pass execution in Antigravity (local or Remote Agents).

- **Unclear design?** Start with `/egm:egm-brainstorm` or `/grill-me` → `/plan` first.
- **Crystal-clear spec & checks?** Prefix with `/goal` so AGY iterates until every check passes.

---

```markdown
## 1. Objective
<One-sentence description of the bug fix or bounded feature.>
- **Scope boundary (do NOT touch):** <files/subsystems out of scope>
- **Shipping lane:** <Lane B: open PR for my review | Lane A: auto-merge only if all receipt & diff bounds pass>

## 2. Context
- **Entry points & tests:** @path/to/file.ts @path/to/file.test.ts
- **Design spec / prior thread:** @docs/designs/feature.md (or @conversation:...)
- **Engineering discipline:** Follow `AGENTS.md` and apply the `ponytail` skill (smallest complete change).

## 3. Verification & Acceptance Criteria
- Use `.agents/skills/verify-<app>/` (if present) and `verify-this` to prove:
  1. **Baseline:** <exact failing behavior or missing state before the fix>
  2. **Treatment:** <exact user-visible passing state + zero console/network errors>
  3. **Fast checks:** `<typecheck command>`, `<lint command>`, `<test command>` all exit 0.
- For UI changes, capture before/after screenshots with `/browser` and embed them in `walkthrough.md`.
- Finish with `autonomous-ship` (`ponytail-review` + `thermo-nuclear-code-quality-review` if diff > 150 lines).
```
