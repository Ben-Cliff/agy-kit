---
name: pr-evidence
description: >-
  Build reviewer-navigable PR evidence by default: UI screenshots hosted on an
  orphan pr-assets branch, markdown data tables, JSON request/response examples,
  or CLI outputs mapped to what changed. Use when opening a PR (default in
  autonomous-ship), when asked to add screenshots or proof to a PR, or when the
  user invokes /pr-evidence.
---

# PR Evidence (`/pr-evidence`)

Every PR should show concrete proof of what changed so a reviewer can navigate the diff at a glance—not just read prose.

## 1. Map What Changed

Inspect `git diff origin/main...HEAD --stat` (or `gh pr diff <n> --name-only`) and group the user-visible or behavioral changes into a short numbered sequence (`1..N`) in the order a reviewer should inspect the PR.

## 2. Pick the Evidence Format per Surface

Match the evidence to what actually changed (combine formats in mixed PRs):

| Change surface | Evidence to include in the PR body |
| :--- | :--- |
| **UI / Web** | Numbered screenshots of each changed screen, modal, or state (before/after when clarifying a fix or layout change). Reuse `verify-this` / `verify-<app>` screenshots if they match `HEAD`; otherwise capture them with AGY's `browser` subagent. |
| **API / Backend / Schema** | Sanitized request and response JSON examples (or before/after JSON diffs) captured from the verified run. |
| **Data / Config / CLI / Docs / Rules / Skills** | Concise markdown data tables (e.g., before vs. after behavior, changed routes/files, case matrix) or exact CLI commands and outputs. |

Never include secrets, tokens, or real sensitive PII in screenshots, tables, or JSON blocks.

## 3. Host UI Screenshots on `pr-assets`

GitHub CLI cannot upload drag-and-drop PR attachments directly. Host UI screenshots on a dedicated orphan `pr-assets` branch so they never pollute the feature branch or `main` and still render in private repos:

1. Ensure the PR exists so you have its real PR number `<n>` (when opening a new UI PR, run `gh pr create` first, then upload screenshots and update the PR body with `gh pr edit <n> --body-file ...`).
2. Upload via a detached temporary `git worktree` (works on single-branch clones and git `< 2.42`, leaves your working tree untouched, avoids locking a local `pr-assets` branch, and passes `merge-gate.py`):
   ```bash
   TMP=$(mktemp -d)
   trap 'git worktree remove --force "$TMP" 2>/dev/null || rm -rf "$TMP"' EXIT
   rc=0; git ls-remote --exit-code --heads origin pr-assets >/dev/null || rc=$?
   if [ "$rc" -eq 0 ]; then
     git fetch origin pr-assets
     git worktree add --detach "$TMP" FETCH_HEAD
   elif [ "$rc" -eq 2 ]; then
     ORPHAN=$(git commit-tree "$(git hash-object -t tree /dev/null)" -m "chore: initialize pr-assets")
     git worktree add --detach "$TMP" "$ORPHAN"
   else
     echo "Failed to query origin/pr-assets (exit $rc)" >&2; exit "$rc"
   fi
   mkdir -p "$TMP/pr-<n>"
   cp <screenshots...> "$TMP/pr-<n>/"
   git -C "$TMP" add "pr-<n>"
   if ! git -C "$TMP" diff --cached --quiet; then
     git -C "$TMP" commit -m "chore: add PR #<n> evidence screenshots"
     git -C "$TMP" push origin HEAD:refs/heads/pr-assets
   fi
   SHA=$(git -C "$TMP" rev-parse HEAD)
   ```
3. Embed each screenshot pinned to `$SHA` so GitHub's Camo proxy never serves stale cached images after PR updates:
   ```markdown
   ![<short caption>](https://github.com/<owner>/<repo>/blob/<sha>/pr-<n>/<slug>.png?raw=true)
   ```

If repo policy, permissions, or a repo pre-commit hook blocks pushing `pr-assets`, do not bypass hooks or commit images to the feature branch; keep them in `walkthrough.md` and note why in the PR body. `scripts/merge-gate.py` enforces `pr-assets` screenshot links on UI diffs at merge time; for non-visual refactors, include `screenshots-waived: <reason>` or `no-ui-change` in the PR body.

## 4. Structure the PR Body

Use numbered `### 1. ...` subsections titled after what changed so the reviewer can walk the PR in order:

```markdown
Closes #<n>

## Summary
- <what changed and why, naming the key components, routes, or files>

## Screenshots

### 1. <First user-visible change or navigation entry point>
![<caption matching change>](https://github.com/<owner>/<repo>/blob/<sha>/pr-<n>/<slug>.png?raw=true)

### 2. <Second changed view, modal, or decluttered state>
![<caption matching change>](https://github.com/<owner>/<repo>/blob/<sha>/pr-<n>/<slug2>.png?raw=true)

## Verification
- `<exact lint / typecheck / test command>` (<pass count or result>)
- `verify-this`: `VERIFIED` (<one-line baseline -> treatment summary>)
- `staging` (when crossing stand-in boundaries): `<run URL or id>` · `@sha256:<digest>` smoke gate passed
- `ponytail-review`: `Ship` · Lane B (human review)
```

For non-UI or mixed PRs, title the middle section `## Evidence` and place markdown tables, sanitized JSON blocks, CLI outputs, or screenshots under the numbered `### 1. ...` headings. Every PR requires `Closes #<n>` (or `Closes <owner>/<repo>#<n>` for cross-repo issues); if none was supplied, search open issues first or create one via `github-projects` Playbook 5 (repo-only `gh issue create` fallback only when no Project v2 board/PAT is configured).

## 5. Apply to the PR

- **New PR:** Write the body (with `Closes #<n>`) to a temp file and pass `--body-file <file> --label <enhancement|bug|documentation|dependencies>` to `gh pr create` matching `.github/release.yml` (`ignore-for-release` only for non-release housekeeping). For UI PRs, create first to obtain `<n>`, push `pr-<n>/` to `pr-assets`, then run `gh pr edit <n> --body-file <file>`.
- **Existing PR (`/pr-evidence`):** Read the current body (`gh pr view <n> --json body --jq .body`), preserve existing `Closes #<n>` links and reviewer context, ensure a `.github/release.yml` category label is set via `gh pr edit <n> --add-label <category>`, add or refresh the evidence section, and update via `gh pr edit <n> --body-file <file>`.
- **GraphQL 403 fallback:** Update via REST with `gh api -X PATCH repos/<owner>/<repo>/pulls/<n> -F body=@<file>`.
