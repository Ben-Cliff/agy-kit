# agy-kit

A small Google Antigravity (AGY) plugin for shipping changes with proof: write the smallest change, prove it on the running app, get a fresh-eyes review, and ship through a gated PR.

## Install

```bash
agy plugin install https://github.com/Ben-Cliff/agy-kit
```

That loads the skills, the engineering rules (`rules/AGENTS.md`) and the merge-gate hook. Then, in each repo:

1. Copy [`templates/AGENTS.md`](./templates/AGENTS.md) to the repo root and fill in its build/test/dev commands.
2. Run `/env-setup` if you use Remote Agents.
3. Ask AGY to run **`create-verification-skill`**. It generates `.agents/skills/verify-<app>/`: a proven recipe for launching and driving your real app.
4. **Protect `main` on GitHub** (Settings → Branches/Rulesets: require a pull request, block force pushes). This is the real safety boundary; the hook is only an early warning.

## The loop

| Gate | What runs | Passes when |
| :-- | :-- | :-- |
| 1. Scope | `/grill-me` → `/plan` for big or ambiguous work; [`templates/PROMPT_TEMPLATE.md`](./templates/PROMPT_TEMPLATE.md) for bounded fixes | Objective, scope, and falsifiable acceptance criteria are written down |
| 2. Build | `ponytail` | Smallest complete diff, callers and tests updated |
| 3. Prove | Fast checks + `verify-<app>` + `verify-this` (browser subagent, screenshots in `walkthrough.md`) | Verdict `VERIFIED` |
| 4. Review | `ponytail-review` on the whole diff in a fresh subagent (`thermo-nuclear-code-quality-review` for refactors or on request) | Verdict `Ship`, zero Must-fix |
| 5. Ship | `autonomous-ship` | Lane B: PR open for a human. Lane A: pinned auto-merge (below) |

**Lane A** (autonomous merge) is only for authorized, bounded bug fixes with a regression test. The agent writes `.git/agy-verify-receipt.json` (`{"headSha", "lane": "A"}`) and runs `gh pr merge --squash --auto --match-head-commit <headSha>`. The hook ([`scripts/merge-gate.py`](./scripts/merge-gate.py)) then independently:

- denies pushes that would update `main`/`master` (explicit refspecs, `HEAD`/bare pushes while on main, `+main`, `:main`, `--all`, `git -C`, `sh -c`);
- asks for human approval on `gh pr merge` unless the receipt is Lane A, matches local `HEAD` and `--match-head-commit`, and the diff is within the limits and sensitive-path list defined in that file;
- asks for approval on merges via `gh api`.

It parses shell text, so it's best-effort. Branch protection is what actually stops a bad push.

## Picking an AGY execution mode

Single thread for small tasks, `/plan` or `/goal` for multi-step work, `/teamwork` for large multi-agent projects, and Remote Agents to run with your laptop closed. See the Antigravity docs for current options. This kit doesn't depend on any of them.

## Hygiene (one weekly `/automation`)

> Run `maintain-verification-skill` for this repo. Then, for each skill in the agy-kit plugin, diff its `SKILL.md` against the upstream file at the commit linked in its "Upstream source" line versus upstream HEAD, and open one PR proposing any worthwhile merges. Run `/learn` for anything this run taught you.

## Skills

| Skill | Purpose | Origin |
| :-- | :-- | :-- |
| `ponytail` / `ponytail-review` | Smallest complete change; senior on-call review | [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) |
| `verify-this` | Falsifiable baseline-vs-treatment proof | [cursor/plugins](https://github.com/cursor/plugins/tree/main/cursor-team-kit) |
| `create-` / `maintain-verification-skill` | Generate and maintain `verify-<app>` | [cursor/plugins pstack](https://github.com/cursor/plugins/tree/main/pstack) |
| `thermo-nuclear-code-quality-review` | Strict structural audit | [cursor/plugins](https://github.com/cursor/plugins/tree/main/cursor-team-kit) |
| `autonomous-ship` | Lane A / Lane B shipping | Original |

## Development

```bash
python3 -m unittest discover -s tests
```

## License

MIT ([LICENSE](./LICENSE)). Adapted skills keep their upstream MIT licenses; see [THIRD_PARTY_LICENSES.md](./THIRD_PARTY_LICENSES.md).
