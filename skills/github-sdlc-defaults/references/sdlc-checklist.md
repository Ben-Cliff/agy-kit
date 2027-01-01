# GitHub Repo SDLC Baseline Checklist

Verify these controls on any `agy-kit` repository:

- [ ] **Default branch ruleset:** `gh api repos/<OWNER>/<REPO>/rules/branches/main` lists `pull_request`, `non_fast_forward`, `deletion`, and (if CI exists) `required_status_checks`.
- [ ] **PR-required merges:** All changes land via feature branch + PR (`autonomous-ship`); never push directly to `main`.
- [ ] **Issue linking (`Closes #<n>`):** Every PR includes `Closes #<n>` (or `Closes <owner>/<repo>#<n>`) in the PR body; create a board-ready issue via `github-projects` Playbook 5 first if none exists, and carry forward all `Closes #<n>` lines on consolidated PRs.
- [ ] **Labels:** `lane-b` exists so human-review issues cannot auto-merge in Lane A. Every PR carries a `.github/release.yml` category label (`enhancement`, `bug`, `documentation`, `dependencies`, or `ignore-for-release`), passed via `--label` on `gh pr create`.
- [ ] **Release path:** `.github/workflows/release.yml` gates on CI, and `.github/release.yml` groups the generated notes.
- [ ] **Deployment environments (deployed services only):** `staging` and `production` GitHub Environments exist, `deploy.yml` promotes an immutable `@sha256` digest from `staging` to `production` after smoke checks, and separate staging/prod cloud OIDC identities enforce blast-radius isolation (`staging-environment`).
- [ ] **Optional PR template:** `.github/pull_request_template.md` is present if contributors need a consistent prompt for `Closes #<n>`, verification evidence, and Lane A/B selection.
