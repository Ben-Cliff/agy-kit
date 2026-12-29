---
name: thermo-nuclear-code-quality-review
description: >-
  Run an extremely strict structural maintainability audit for abstraction
  quality, file-size bloat (>1,000 lines), spaghetti-condition growth, and
  "code judo" simplifications. Use for deep pre-merge audits, large feature
  branches, or when the user asks for a "thermo-nuclear review", "deep code
  quality audit", or "harsh maintainability review".
---

# Thermo-Nuclear Code Quality Review (AGY Edition)

> **Upstream source:** Adapted for Google Antigravity from [`cursor/plugins`](https://github.com/cursor/plugins/blob/6e3d2ea56d7d446b955eaae6ac4c8eef8bf504cf/cursor-team-kit/skills/thermo-nuclear-code-quality-review/SKILL.md) (synced @ `6e3d2ea`; no upstream license — private personal use only). Tracked in `upstream-skills.json` — run `./scripts/check-upstream-drift.py` to check for upstream updates.

Use this skill for an unusually strict review focused on implementation structure, maintainability, abstraction quality, and long-term codebase health.

Above all, be **ambitious** about code structure. Do not merely suggest local polish. Actively hunt for **"code judo"** moves: restructurings that preserve behavior while deleting whole categories of branches, layers, or incidental complexity.

> **AGY tip:** Run this against `git diff origin/main...HEAD` (or `gh pr diff`), ideally in a fresh context (such as a `/swarm` `@reviewer` worker or `/run-workflow` stage) so you do not inherit the implementer's blind spots.

## Core Mandate

- Perform a deep code quality audit of the current branch's changes.
- Rethink how to structure/implement the changes to meaningfully improve code quality without changing intended behavior.
- Improve abstractions and modularity, eliminate spaghetti branching, and maximize legibility.
- Measure twice, cut once: if a clean architectural refactor deletes complexity, push for it directly.

## Non-Negotiable Standards

0. **Be ambitious about structural simplification ("code judo").**
   - Do not stop at "this could be a bit cleaner."
   - Reframe state models or ownership boundaries so whole branches, modes, conditionals, or wrapper layers disappear entirely.
   - Prefer solutions that delete complexity over refactors that merely move it around.

1. **Flag any PR pushing a file from under 1,000 lines to over 1,000 lines.**
   - Treat crossing 1,000 lines as a presumptive blocker unless strongly justified.
   - Push to decompose cohesive modules/subcomponents first.

2. **Zero tolerance for ad-hoc spaghetti growth in existing flows.**
   - Treat scattered special-case `if` statements, one-off booleans, or nullable mode flags bolted onto shared paths as design defects, not nits.
   - Move feature-specific branching behind a dedicated abstraction, typed model, policy object, or explicit dispatcher.

3. **Never rubber-stamp "it works" code that makes the codebase messier.**
   - Working tests do not earn approval if the diff increases cognitive load or coupling unnecessarily.

4. **Prefer direct, boring, maintainable code over clever/magical indirection.**
   - Flag thin wrappers, identity helpers, pass-through layers, or brittle generic "magic" that obscures simple data shapes.

5. **Enforce clean type and invariant boundaries.**
   - Question unnecessary optionality, `any`/`unknown`, casts, or silent fallbacks papering over unclear invariants. Make contracts explicit.

6. **Keep logic in its canonical layer and reuse existing helpers.**
   - Flag feature logic leaking into shared utilities, implementation details leaking across APIs, and bespoke helpers duplicating canonical codebase utilities.

7. **Flag avoidable sequential orchestration and non-atomic state updates.**
   - Independent async work serialized without reason, or partial updates that can leave inconsistent state, should be simplified and made atomic.

## Review Checklist

Ask for every meaningful hunk:
- Is there a "code judo" reframing that eliminates whole branches or layers?
- Does this improve or worsen the local architecture?
- Did this push a file past 1,000 lines or make a cohesive module harder to scan?
- Are repeated conditionals signaling a missing typed model or dispatcher?
- Is every new abstraction genuinely earning its keep, or is it a thin wrapper?
- Is this logic in the canonical package/layer, reusing existing canonical helpers?
- Are types/boundaries explicit, or propped up by casts and optionality churn?

## Output Priority

Rank findings strictly in this order (skip cosmetic nits when larger structural issues exist):

1. Structural code-quality regressions
2. Missed "code judo" / dramatic simplification opportunities
3. Spaghetti / branching complexity growth
4. Boundary, abstraction, or type-contract defects
5. File-size (>1,000 lines) and decomposition issues
6. Layer leaks and duplicated canonical helpers
7. Legibility and maintainability concerns

Be direct, serious, and specific—name exact files, line ranges, concrete structural remedies, and end with an explicit approval decision.

## Approval Bar (Presumptive Blockers)

Do **not** approve if the diff:
- Preserves major incidental complexity where a clear code-judo simplification exists
- Pushes a file across 1,000 lines without clear justification
- Bolts ad-hoc feature conditionals onto shared flows
- Adds thin wrappers or cast-heavy contracts that obscure invariants
- Duplicates a canonical helper or places logic in the wrong layer

End with `Verdict: Approve.` or `Verdict: Request Changes — <top structural blockers>.`
