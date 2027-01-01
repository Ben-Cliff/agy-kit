# agy-kit

[![CI](https://github.com/Ben-Cliff/agy-kit/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Ben-Cliff/agy-kit/actions/workflows/ci.yml)
[![Release](https://github.com/Ben-Cliff/agy-kit/actions/workflows/release.yml/badge.svg)](https://github.com/Ben-Cliff/agy-kit/actions/workflows/release.yml)
[![Latest Release](https://img.shields.io/github/v/release/Ben-Cliff/agy-kit)](https://github.com/Ben-Cliff/agy-kit/releases)

A small Google Antigravity (AGY) plugin for shipping changes with proof: write the smallest change, prove it on the running app, get a fresh-eyes review, and ship through a gated PR.

## Install

```bash
agy plugin install https://github.com/Ben-Cliff/agy-kit
```

That loads the skills, the always-on rules (`rules/AGENTS.md`, `rules/response-formatting.md`), and the merge-gate hook. Then, in each repo:

1. Copy [`templates/AGENTS.md`](./templates/AGENTS.md) to the repo root and fill in its build/test/dev commands.
2. Run `/env-setup` if you use Remote Agents.
3. Ask AGY to run **`create-verification-skill`**. It generates `.agents/skills/verify-<app>/`: a proven recipe for launching and driving your real app.
4. **Protect `main` on GitHub** (Settings → Branches/Rulesets: require a pull request, block force pushes). This is the real safety boundary; the hook is only an early warning.

## The loop

| Gate | What runs | Passes when |
| :-- | :-- | :-- |
| 1. Scope | `/grill-me` → `/plan` for big or ambiguous work; [`templates/PROMPT_TEMPLATE.md`](./templates/PROMPT_TEMPLATE.md) for bounded fixes | Objective, scope, and falsifiable acceptance criteria are written down |
| 2. Build | `ponytail` | Smallest complete diff, callers and tests updated |
| 3. Prove | Fast checks + `verify-<app>` + `verify-this` (browser subagent, screenshots in `walkthrough.md`; plus `staging-environment` smoke proof when crossing cloud stand-in boundaries) | Verdict `VERIFIED` (and staging smoke green when applicable) |
| 4. Review | `ponytail-review` on the whole diff in a fresh subagent (`thermo-nuclear-code-quality-review` for refactors or on request) | Verdict `Ship`, zero Must-fix |
| 5. Ship | `autonomous-ship` + `pr-evidence` | `Closes #<n>`, category `--label`, and evidence attached. Lane B: PR open for review. Lane A: pinned auto-merge (below) |

**Issue & board sync (mandatory):** Every PR links a GitHub issue (`Closes #<n>` or `Closes <owner>/<repo>#<n>`). If none exists, create one via `github-projects` Playbook 5 before branching and move it through `To Do` → `In Progress` → `In Review (PR)` → `Done` (fall back to repo-only `gh issue create` only when no Project v2 board/PAT is configured). Consolidated PRs carry forward every `Closes #<n>` from superseded PRs.

**Hard gates & Lane A** ([`hooks.json`](./hooks.json)):

- **Irreversible actions (`deny`):** [`scripts/merge-gate.py`](./scripts/merge-gate.py) blocks pushes to `main`/`master` (`--all`, `--mirror`, explicit refspecs, implicit push on `main`/`master`, `git -C`, `sh -c`), `--no-verify`, destructive working-tree resets (`git reset --hard`, `git clean -f`, `git checkout --`, `git restore`, `git stash drop`/`clear`), and reading/writing secret files (`.env*` except `.env.example`/`.template`/`.sample`, `~/.ssh`, `~/.aws`, `*.pem`/`*.key`, including via `gh pr create --body-file`).
- **Sensitive actions (`force_ask`):** forces human approval for editing guardrail/CI files (`hooks.json`, `merge-gate.py`, `stop-check.py`, `scripts/check.sh`, `.github/workflows/`), `git push --force` without `--force-with-lease`, `gh pr create` without a closing issue reference (or `--fill` alone / `--body-file -`), raw `gh api` or `curl` PR creation/merge bypasses, and `gh pr merge` without a valid Lane A receipt (`.git/agy-verify-receipt.json` matching `HEAD` and `--match-head-commit`, within diff and sensitive-path limits, plus `pr-assets` UI proof and a `.github/release.yml` category label when configured).
- **Deterministic `Stop` check:** if a repo defines `scripts/check.sh` and has uncommitted changes, [`scripts/stop-check.py`](./scripts/stop-check.py) runs it before letting the agent finish (up to 2 automatic fix retries).

Shell-text parsing is best-effort; GitHub branch protection on `main` is what actually stops a bad push.

## Picking an AGY execution mode

Rule 5 in `rules/AGENTS.md` makes the agent apply the decision gate in the `agy-kit` skill (§3) before fanning out: single thread by default, `invoke_subagent` for read-only side work (several entries run in parallel), and `swarm` only for concurrent edits or author/verifier board handoffs after you type `/swarm`. Use `/goal` for one long task that must not stop early and `/teamwork` for large multi-agent projects.

## Hygiene (one weekly `/automation`)

> Run `maintain-verification-skill` for this repo. Then, for each skill in the agy-kit plugin, diff its `SKILL.md` against the upstream file at the commit linked in its "Upstream source" line versus upstream HEAD, and open one PR proposing any worthwhile merges. Run `/learn` for anything this run taught you.

## Skills

| Skill | Purpose | Origin |
| :-- | :-- | :-- |
| `agy-kit` | General checkpoint & router (`/agy-kit` to check & run applicable skills) | Original |
| `ponytail` / `ponytail-review` | Smallest complete change; senior on-call review | [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) |
| `verify-this` | Falsifiable baseline-vs-treatment proof | [cursor/plugins](https://github.com/cursor/plugins/tree/main/cursor-team-kit) |
| `create-` / `maintain-verification-skill` | Generate and maintain `verify-<app>` | [cursor/plugins pstack](https://github.com/cursor/plugins/tree/main/pstack) |
| `staging-environment` | Pre-prod staging architecture, dual-OIDC blast-radius isolation, digest promotion, and branch smoke gates | Original |
| `thermo-nuclear-code-quality-review` | Strict structural audit | [cursor/plugins](https://github.com/cursor/plugins/tree/main/cursor-team-kit) |
| `choose-language` | Pick TypeScript, Go, Rust, or Python and route to its design skill | Original |
| `typescript-design` / `go-design` / `rust-design` / `python-design` | Language-specific idioms and strict compiler/linter gates | Original |
| `autonomous-ship` | Lane A / Lane B shipping | Original |
| `pr-evidence` | Default PR evidence: `pr-assets` screenshots, data tables, JSON/CLI examples (`/pr-evidence`) | Original |
| `github-projects` | Sync GitHub Projects v2 (`Personal Engineering`) across the 5-gate loop | Original |
| `github-sdlc-defaults` | CI-gated releases with categorized notes, README status badges, default-branch ruleset, deployment environments, and `lane-b` label | Original |

## Development

```bash
python3 -m unittest discover -s tests
```

## License

MIT ([LICENSE](./LICENSE)). Adapted skills keep their upstream MIT licenses; see [THIRD_PARTY_LICENSES.md](./THIRD_PARTY_LICENSES.md).
