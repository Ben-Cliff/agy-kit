---
name: ponytail-review
description: >-
  Senior on-call code review of a diff, branch, or PR: checks correctness,
  safety, behavior under real load, missing tests for risky logic, performance,
  and bloat. Reads connected callers and tests, not only the diff. Lists
  numbered plain-English findings and changes no code. Use for "review this",
  "code review", "review my PR", "ponytail review", or before merging.
license: MIT
---

# Ponytail Review (AGY Edition)

> **Upstream source:** Adapted for Google Antigravity from [`DietrichGebert/ponytail`](https://github.com/DietrichGebert/ponytail/blob/c11c373e058aedea849669b2c5805535ffad368c/skills/ponytail-review/SKILL.md) (MIT, synced @ `c11c373`). Drift is checked by the monthly upstream-sync `/automation` (see README).

Review a change like the senior engineer who will be paged at 3 AM when it breaks.
Order of importance: **correct, safe, holds under load, tested, fast, lean.**
Lean still matters: every extra line must be read, tested, and maintained later.
This skill **lists findings and changes no code**.

## 1. Understand first

- Review what the user names: uncommitted or staged changes, a branch (`git diff origin/main...HEAD`), a GitHub PR (`gh pr view` / `gh pr diff`), or specific files. If nothing is named, inspect uncommitted changes, or the last commit if the working tree is clean.
- Read the diff, then read the code it touches: callers of every changed function, callees, tests, and `README.md` / `AGENTS.md`.
- Trace the real data flow: where data enters, what is stored, and what goes out.
- When a signature, return value, or behavior changes, grep **every** caller across the repo.
- Estimate expected load from the repo (`README.md`, deploy config): single-user script vs. multi-user concurrent service. Judge scale against that and state your assumption.

## 2. Look for

1. **Bug:** wrong result, crash, missed edge case (empty, zero, last item, rounding, time zones), broken caller, or a fix patched in one caller while the shared helper stays broken. Check values just below and above every boundary against the actual invariant, not just the ticket's example.
2. **Risk:** security holes (injection, weak randomness, leaked secrets, missing validation at trust boundaries), data loss (swallowed errors, wrong write order, missing transaction/atomicity), and—on deployed services—staging/prod bleed (hardcoded prod table/collection prefixes or OAuth callback URLs, background jobs/workers missing env overrides, duplicate staging crons burning quotas, over-broad staging CI IAM, or deploy workflows rebuilding images instead of promoting an immutable `@sha256` digest).
3. **Scale:** works for 1 user, breaks for many: check-then-write races, duplicated work across workers, unbounded memory/list growth, N+1 queries, $O(n^2)$ on large input, per-process state that must be shared.
4. **Missing test:** risky new logic (a branch, parser, money, security, data write, bug fix) without a test that fails when it breaks. One good test beats high coverage numbers.
5. **Speed:** real slowdowns are problems; small wins (repeated work in a hot loop) are suggestions.
6. **Lean:** code that should not exist or should be smaller:
   - *delete*: dead code, unused options, speculative features
   - *reuse*: repo already has a canonical helper (name exact file path)
   - *stdlib / native*: stdlib or platform handles it; new dependency for a few lines
   - *yagni*: abstraction with one implementation, config nobody sets
   - *merge*: near-copies that must change together
   - *split*: one function doing unrelated jobs; split by job, never by arbitrary line count or thin one-line helpers.

## 3. Check before you report

- Every finding needs a concrete case: *"this input or situation leads to this wrong result."* No concrete case, no finding.
- Re-read the actual lines and confirm the caller exists, the value can really be empty, or the code is genuinely unused.
- A shortcut marked `shortcut: <limit>, <when to upgrade>` is an explicit decision, not a finding—unless expected load already crosses its limit.
- Propose the smallest fix that works. Prefer fixes that delete code.
- No style nitpicks, no "consider", no vague worries.

## 4. Output format

Use crisp, plain English. Start with `What this change does:` in 2–3 sentences.

Group findings (skip empty groups), numbered continuously across all groups so the user can say *"fix 2 and 5"*:

- **Must fix:** bug, security, data loss, breaks at expected load.
- **Should fix:** risky code without a test, real slowness, duplication, mixed-responsibility function, unnecessary bloat.
- **Nice to have:** small speed-ups, cleaner/shorter forms.

Each finding has four short parts:

1. **Short title** (`path/to/file.py:L40-52`)
   - **What this is:** What this code is responsible for.
   - **Problem:** Exact concrete failure scenario.
   - **Fix:** Smallest complete fix.
   - **If we skip it:** Concrete user/ops impact.

End with:
- `Verdict: Ship.` or `Verdict: Fix 1 and 3 first.`
- `Lean: -<N> lines possible.` (when lean findings exist)
- `Not checked:` one line if something important could not be verified.

If nothing is found: `What this change does:`, then `Looks good. Ship.` and one line on what you checked.
