# agy-kit — Pure Google Antigravity Engineering Kit

A lean, composable starter kit for shipping high-quality software with **Google Antigravity (AGY)**—combining Google's off-the-shelf spec workflow, AGY's native multi-agent paradigms, runtime verification skills, anti-slop code review, and deterministic merge-gate hooks.

---

## The Full Stack (Zero Reinvented Wheels)

| Stage | Use This | Source |
| :--- | :--- | :--- |
| **1. Pre-Code Design & Spec Review** | **Elephant-Goldfish Model (EGM)** (`/egm:egm-brainstorm`, `/egm:egm-draft`, `/egm:egm-review`, `/egm:egm-drift-report`) | Official Google OSS plugin: `agy plugin install https://github.com/google/elephant-goldfish-model` |
| **2. Execution & Orchestration** | Native AGY patterns: **Single Thread**, **Orchestrator**, **`/boost`**, **`/swarm`**, **`/run-workflow`**, **`/teamwork`**, **Remote Agents** | Built into Antigravity |
| **3. Lean Implementation** | **`ponytail`** skill + concise **`AGENTS.md`** | Included in `.agents/skills/` |
| **4. Runtime Proof** | **`create-verification-skill`**, **`maintain-verification-skill`**, **`verify-this`**, + AGY **`/browser`** & `walkthrough.md` | Included in `.agents/skills/` |
| **5. Code Quality Audit** | **`ponytail-review`** + **`thermo-nuclear-code-quality-review`** + `workflows/parallel-pr-review.py` | Included in `.agents/skills/` & `workflows/` |
| **6. Deterministic PR / Merge Gate** | **`autonomous-ship`** + **`.agents/hooks.json`** (`PreToolUse` → `.agents/scripts/merge-gate.py`) | Included in `.agents/` |

---

## How It Plays Out: AI-Native SDLC

```mermaid
flowchart TD
    Start["Incoming Work: Feature Idea, Ticket, or Bug Report"] --> Triage{"Clear, bounded bug fix or larger / ambiguous change?"}

    subgraph P1["1. Scope & Spec (Pre-Code)"]
        direction TB
        EGM["Elephant-Goldfish Model: /egm:egm-brainstorm -> /egm:egm-draft (No-Code Spec in docs/designs/)"]
        Goldfish["Zero-Context Goldfish Review: /egm:egm-review (5-stage adversarial critique)"]
        HumanSpec["Human approves trade-offs & spec (or /grill-me -> /plan)"]
        FastPrompt["3-Part Prompt Template (Objective + @Context + Verification Criteria)"]
        EGM --> Goldfish --> HumanSpec
    end

    Triage -->|"New Feature / Architecture / Ambiguous"| EGM
    Triage -->|"Clear Before/After Bug Fix"| FastPrompt

    subgraph P2["2. Build & Execute (Native AGY + Ponytail)"]
        direction TB
        Sandbox["Local Workspace or AGY Remote Agent (.agents/environment.json)"]
        Engine["Pick AGY Pattern: Single Thread · Orchestrator · /boost · /swarm · /run-workflow · /teamwork"]
        Ponytail["Write smallest complete change (ponytail skill + AGENTS.md)"]
        Sandbox --> Engine --> Ponytail
    end

    HumanSpec --> Sandbox
    FastPrompt --> Sandbox

    subgraph P3["3. Runtime Verification & Visual Proof"]
        direction TB
        FastChecks["Fast Checks: typecheck + lint + unit/regression tests"]
        LiveVerify["Live App Proof: verify-app skill + verify-this (baseline vs treatment + /browser screenshots in walkthrough.md)"]
        VerifyGate{"Verdict == VERIFIED & 0 console errors?"}
        FastChecks --> LiveVerify --> VerifyGate
    end

    Ponytail --> FastChecks
    VerifyGate -->|"NOT VERIFIED / INCONCLUSIVE"| Ponytail

    subgraph P4["4. Fresh-Eyes Code Quality Audit"]
        direction TB
        PonyReview["ponytail-review (or /run-workflow parallel-pr-review.py)"]
        Thermo["Diff > 150 lines or structural change? Add thermo-nuclear-code-quality-review"]
        ReviewGate{"Verdict == Ship (0 Must-Fix / 0 Blockers)?"}
        PonyReview --> Thermo --> ReviewGate
    end

    VerifyGate -->|"VERIFIED"| PonyReview
    ReviewGate -->|"Issues found"| Ponytail

    subgraph P5["5. Deterministic Ship Gate (autonomous-ship + PreToolUse Hook)"]
        direction TB
        Receipt["Write HEAD-bound .git/agy-verify-receipt.json + git push branch + gh pr create"]
        Hook["PreToolUse Hook (.agents/scripts/merge-gate.py) independently checks HEAD SHA, diff <= 5 files & <= 250 lines, 0 sensitive paths"]
        Lane{"Lane A Authorized & All Hook Checks Pass?"}
        AutoMerge["Lane A: gh pr merge --squash --auto --delete-branch (waits for GitHub CI)"]
        HumanPR["Lane B: PR stays open with walkthrough.md screenshots for fast human review & merge"]
        Receipt --> Hook --> Lane
        Lane -->|"Yes (Lane A)"| AutoMerge
        Lane -->|"No / force_ask (Lane B)"| HumanPR
    end

    ReviewGate -->|"Ship"| Receipt

    subgraph P6["6. Continuous Hygiene (Prevent Drift)"]
        direction LR
        Maint["maintain-verification-skill (weekly /automation)"]
        SpecDrift["/egm:egm-drift-report (docs/designs/ vs live code)"]
        UpstreamDrift["./scripts/check-upstream-drift.py (upstream skills)"]
        Learn["/learn (persist lessons into AGENTS.md / skills)"]
    end

    AutoMerge --> P6
    HumanPR --> P6
```

### Simulated Walkthrough: Two Real Runs

| Phase | Run A: Small Bug Fix *(Lane A — Autonomous)* | Run B: New Multi-File Feature *(Lane B — Human-Reviewed)* |
| :--- | :--- | :--- |
| **1. Scope** | Paste bug repro into `templates/PROMPT_TEMPLATE.md` (explicitly authorizing Lane A). | Run `/egm:egm-brainstorm` → `/egm:egm-draft` → `/egm:egm-review`. Resolve Goldfish findings and approve `docs/designs/feature.md`. |
| **2. Build** | Launch an **AGY Remote Agent** (Single thread or `/boost` if tricky) with `ponytail` active. Adds 1 failing regression test + 12-line root-cause fix. | Run **Orchestrator** (or **`/swarm`** with separate module workers + cross-model `@verifier`) following the approved spec and `ponytail`. |
| **3. Verify** | `verify-this` captures `baseline` (bug reproduces) vs. `treatment` (bug gone, `/browser` screenshot saved to `walkthrough.md`, exit 0) → `VERIFIED`. | Run `.agents/skills/verify-<app>/` + `verify-this` across every new user flow with `/browser` screenshots embedded in `walkthrough.md`. |
| **4. Review** | `ponytail-review` checks callers, edge cases, and test quality → `Ship`. | Run `/run-workflow Run workflows/parallel-pr-review.py` + `thermo-nuclear-code-quality-review` (catches >1k-line files, spaghetti branches, layer leaks). |
| **5. Ship** | `autonomous-ship` writes `.git/agy-verify-receipt.json`, opens PR, and calls `gh pr merge --squash --auto`. `merge-gate.py` verifies SHA + diff bounds (`2` files, `28` lines, `0` sensitive paths) → allows auto-merge once CI is green. | `autonomous-ship` opens PR with `walkthrough.md` visual proof and stops. Even if an agent attempted `gh pr merge`, `merge-gate.py` returns `force_ask` because it is Lane B. Human reviews in ~2 min and merges. |
| **6. Hygiene** | If the bug revealed a repo quirk, run `/learn` to record it. | Next weekly `/automation` runs `maintain-verification-skill` and `/egm:egm-drift-report` to keep the feature map and design docs synced. |

---

## Choosing the Right Native AGY Agent Pattern

- **Small bounded task:** Single thread (fastest, lowest quota).
- **Everyday multi-file feature:** **Orchestrator** (planner model + fast executor model in one chat).
- **One hard, slippery bug / race condition:** **`/boost`** (depth: challenge-and-retry rounds).
- **Independent pieces that must fit together:** **`/swarm`** (breadth: parallel workers on a shared board + cross-model `@verifier`).
- **Repeatable batch or staged pipeline:** **`/run-workflow`** (Dynamic Workflows: Python `parallel()` / `pipeline()` with JSON schemas, e.g., `workflows/parallel-pr-review.py`).
- **Multi-day milestone project:** **`/teamwork`** (scoping interview + exclusive file ownership).
- **Parallel tasks with laptop closed:** **AGY Remote Agents** (`antigravity.google.com`, App `Remote`, Mobile, or `agy --remote-agent`).

---

## Quickstart

### 1. Install Google's Elephant-Goldfish Model plugin (once per machine)

```bash
agy plugin install https://github.com/google/elephant-goldfish-model
```

### 2. Bootstrap any repository with `agy-kit`

```bash
./install-into-repo.sh /path/to/your-repo
```

This copies:
- `.agents/hooks.json` & `.agents/scripts/merge-gate.py` (blocks direct pushes to `main`/`master` and gates `gh pr merge` on a fresh HEAD-bound Lane A receipt + verified diff bounds)
- `AGENTS.md` starter template
- `.agents/environment.json` starter template (or run `/env-setup` inside a Remote Agent)
- `workflows/parallel-pr-review.py` (run via `/run-workflow Run workflows/parallel-pr-review.py`)

> **Skills:** All 7 skills in `.agents/skills/` can either be installed once as **Personal Skills** (automatically synced across all local & Remote Agent conversations) or copied into a repo's `.agents/skills/` to share with teammates.

### 3. Generate a repo-specific verification harness

Inside your target repo in Antigravity, run:
1. `/env-setup` (configures `.agents/environment.json` for Remote Agents)
2. Ask AGY to run **`create-verification-skill`** (generates `.agents/skills/verify-<app>/` + feature map and proves it end-to-end)
3. Keep it fresh with **`maintain-verification-skill`** (manually or via weekly `/automation`)

---

## Keeping Upstream Skills Fresh (Drift Checks)

Every third-party skill adapted into AGY is pinned to its exact upstream source commit in `upstream-skills.json` (with its upstream license and AGY adaptations listed explicitly).

Run the read-only drift checker anytime (or wire it into a monthly AGY `/automation`):

```bash
./scripts/check-upstream-drift.py          # concise status (exit 0 = synced, exit 2 = drifted)
./scripts/check-upstream-drift.py --diff   # include exact upstream file patches for drifted skills
./scripts/check-upstream-drift.py --json   # machine-readable output
```

---

## Repository Layout

```text
.
├── AGENTS.md                           # Concise repo rules template
├── LICENSE                             # MIT License (original files)
├── THIRD_PARTY_LICENSES.md             # Verbatim MIT notices for adapted upstream skills
├── install-into-repo.sh                # Drop hooks & templates into any repo
├── upstream-skills.json                # Upstream source URLs, commit SHAs & licenses
├── scripts/
│   └── check-upstream-drift.py         # Read-only gh CLI upstream drift checker
├── .agents/
│   ├── environment.json                # Remote Agent setup template
│   ├── hooks.json                      # PreToolUse hook wiring
│   ├── scripts/
│   │   └── merge-gate.py               # Deterministic git/Lane-A PR merge gate
│   └── skills/
│       ├── autonomous-ship/            # Lane A vs Lane B PR & merge workflow (original, MIT)
│       ├── create-verification-skill/  # Generates verify-<app> + feature map (pstack, MIT)
│       ├── maintain-verification-skill/# Audits & updates verify-<app> live (pstack, MIT)
│       ├── ponytail/                   # Smallest complete change while coding (MIT)
│       ├── ponytail-review/            # Senior on-call code review (MIT)
│       ├── thermo-nuclear-code-quality-review/ # Strict "code judo" audit (cursor-team-kit, MIT)
│       └── verify-this/                # Falsifiable baseline-vs-treatment proof (cursor-team-kit, MIT)
├── templates/
│   └── PROMPT_TEMPLATE.md              # 3-part one-shot AGY prompt template
├── tests/
│   ├── test_check_upstream_drift.py    # Offline unit tests for drift checker
│   └── test_merge_gate.py              # Unit tests for merge-gate hook
└── workflows/
    └── parallel-pr-review.py           # Reusable /run-workflow script
```

## License & Attributions

Original files in this repository are licensed under the [MIT License](./LICENSE). Adapted upstream skills retain their original MIT licenses—see [`THIRD_PARTY_LICENSES.md`](./THIRD_PARTY_LICENSES.md) and [`upstream-skills.json`](./upstream-skills.json):

- `ponytail` & `ponytail-review` — adapted for Antigravity from [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) (MIT, Copyright (c) 2026 DietrichGebert).
- `create-verification-skill` & `maintain-verification-skill` — adapted for Antigravity from [cursor/plugins/pstack](https://github.com/cursor/plugins/tree/main/pstack) (MIT, Copyright (c) 2026 Lauren Tan).
- `thermo-nuclear-code-quality-review` & `verify-this` — adapted for Antigravity from [cursor/plugins/cursor-team-kit](https://github.com/cursor/plugins/tree/main/cursor-team-kit) (MIT, Copyright (c) 2026 Cursor).
- Design-first spec workflow integrates with [google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model) (Apache 2.0).
