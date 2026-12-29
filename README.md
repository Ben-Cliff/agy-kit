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

> **Visibility note:** Keep this repository **private** while it contains skills adapted from `cursor/plugins` (which does not publish an open-source `LICENSE` file).

---

## Repository Layout

```text
.
├── AGENTS.md                           # Concise repo rules template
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
│       ├── autonomous-ship/            # Lane A vs Lane B PR & merge workflow (original)
│       ├── create-verification-skill/  # Generates verify-<app> + feature map (cursor/plugins)
│       ├── maintain-verification-skill/# Audits & updates verify-<app> live (cursor/plugins)
│       ├── ponytail/                   # Smallest complete change while coding (MIT)
│       ├── ponytail-review/            # Senior on-call code review (MIT)
│       ├── thermo-nuclear-code-quality-review/ # Strict "code judo" audit (cursor/plugins)
│       └── verify-this/                # Falsifiable baseline-vs-treatment proof (cursor/plugins)
├── templates/
│   └── PROMPT_TEMPLATE.md              # 3-part one-shot AGY prompt template
├── tests/
│   ├── test_check_upstream_drift.py    # Offline unit tests for drift checker
│   └── test_merge_gate.py              # Unit tests for merge-gate hook
└── workflows/
    └── parallel-pr-review.py           # Reusable /run-workflow script
```

## Attributions

- `ponytail` & `ponytail-review` adapted for Antigravity from [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) (MIT).
- `create-verification-skill`, `maintain-verification-skill`, `verify-this`, and `thermo-nuclear-code-quality-review` adapted for Antigravity from [cursor/plugins](https://github.com/cursor/plugins) (no upstream license; tracked in `upstream-skills.json` for private personal use only).
- Design-first spec workflow integrates with [google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model) (Apache 2.0).
