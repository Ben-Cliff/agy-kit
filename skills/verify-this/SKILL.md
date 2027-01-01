---
name: verify-this
description: >-
  Verify a specific bug fix, behavior, performance, or UI/CLI/API claim with
  fresh local evidence: restate the claim falsifiably, capture baseline and
  treatment artifacts, compare raw outputs, and return VERIFIED, NOT VERIFIED,
  or INCONCLUSIVE. Use when proving a bug fix, validating before/after state,
  or checking "does this really work?".
---

# Verify This (AGY Edition)

> **Upstream source:** Adapted for Google Antigravity from [`cursor/plugins`](https://github.com/cursor/plugins/blob/679fdaf2c180df94d99b6e3dd862460082b73af6/cursor-team-kit/skills/verify-this/SKILL.md) (MIT, Cursor; synced @ `679fdaf`). Drift is checked by the monthly upstream-sync `/automation` (see README).

Verification is not a recap. It proves or disproves a specific claim with fresh, repeatable evidence.

## When to Use

- Before opening or merging a PR for a bug fix (proving the before/after state).
- When the user asks to "verify this", "prove it works", "did this fix it", or "show me the evidence".
- When unit tests pass, but real user-visible UI, CLI, API, or performance behavior still needs confirmation.

Do **not** use for vague claims like *"the code is cleaner"*. Convert it into a measurable, falsifiable claim first.

## Workflow

1. **Restate the claim falsifiably:** exact condition, observable metric/behavior, and pass threshold.
2. **Pick the smallest real surface** that can disprove it (prefer the repo's `.agents/skills/verify-<app>/` harness if one exists).
3. **Capture baseline** from the old/unfixed state (merge base, parent commit, failing repro, or broken state).
4. **Capture treatment** from the changed state using the exact same command, seed data, warmup, and environment.
5. **Compare raw artifacts:** screenshots, ARIA/DOM state, console/network logs, terminal transcripts, HTTP responses, timings, or test outputs.
6. **Return exactly one verdict:** `VERIFIED`, `NOT VERIFIED`, or `INCONCLUSIVE`.

## AGY Verification Surfaces

- **Web / UI behavior:** Start the app server (with `IsDaemon: true` when keeping it running for preview/browser checks) and use AGY's **built-in `browser` subagent (`/browser`)** to exercise the real user flow, inspect console/network errors, and capture before/after screenshots (and `recording.webm` where supported). Embed proof screenshots in `walkthrough.md`.
- **CLI / TUI behavior:** Run isolated commands or PTY/tmux sessions and capture exact command, exit code, stdout, and stderr.
- **API / Service behavior:** Capture local HTTP/RPC request and response diffs plus DB/file side effects.
- **Code / Logic behavior:** Focused regression test or minimal standalone repro script that fails on baseline and passes on treatment.
- **Performance / Memory:** Same-machine baseline vs. treatment timings, profiles, or heap snapshots.
- **ADK Agent Eval:** When verifying agent prompt, tool, or model changes in a repo containing `*.evalset.json` / `adk eval` fixtures, run the repo's offline eval contract tests (and `adk eval` against isolated fixture stores when model credentials are available) and save raw stdout/verdict artifacts.

## Artifact Layout

Save proof artifacts in the conversation's artifact directory (under `scratch/verify-this/<claim-slug>/`, or copy key screenshots directly to the artifact directory root so they embed cleanly in `walkthrough.md`):

```text
<artifact-dir>/scratch/verify-this/<claim-slug>/
├── claim.md
├── baseline/
├── treatment/
├── diff/
└── verdict.md
```

Never store secrets, auth tokens, or sensitive customer payloads in saved artifacts.

## Verdict Rules

- **`VERIFIED`**: Baseline and treatment differ in the predicted direction, meet the threshold, and have no obvious confound.
- **`NOT VERIFIED`**: Behavior is unchanged, moves the wrong way, misses the threshold, or introduces console/runtime errors.
- **`INCONCLUSIVE`**: Missing/invalid baseline, noisy signal, broken harness, or environment mismatch invalidates the comparison.

## Output Shape

```text
VERIFIED | NOT VERIFIED | INCONCLUSIVE
Claim: <falsifiable claim>

Evidence:
- Surface: <browser | cli | api | test | perf>
- Baseline: <exact observed result + artifact path>
- Treatment: <exact observed result + artifact path>
- Delta / Threshold: <comparison against pass condition>

Reasoning:
<one concise paragraph naming the exact evidence and any confounds>
```

Never soften a negative result. A clear `NOT VERIFIED` prevents shipping regressions.
