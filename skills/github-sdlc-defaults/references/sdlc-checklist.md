# GitHub Repo SDLC Baseline Checklist

Verify these controls on any `agy-kit` repository:

- [ ] **Default branch ruleset:** `gh api repos/<OWNER>/<REPO>/rules/branches/main` lists `pull_request`, `non_fast_forward`, `deletion`, and (if CI exists) `required_status_checks`.
- [ ] **PR-required merges:** All changes land via feature branch + PR (`autonomous-ship`); never push directly to `main`.
- [ ] **Issue linking (`Closes #<n>`):** Every PR addressing a tracked issue includes `Closes #<n>` (or `Closes <owner>/<repo>#<n>`) in the PR body.
- [ ] **Labels:** `lane-b` exists so human-review issues cannot auto-merge in Lane A. All `.github/release.yml` category labels (`enhancement`, `bug`, `documentation`, `dependencies`, `ignore-for-release`) exist.
- [ ] **Release path & badges:** `.github/workflows/release.yml` gates on CI (`pull-requests: read` + `contents: write` on `release`) and auto-cuts SemVer releases on `main` pushes (plus manual `v[0-9]*` tags), `.github/release.yml` groups generated notes, and `README.md` omits the external `img.shields.io` `Latest Release` badge on private repos.
- [ ] **Deployment environments (deployed services only):** `staging` and `production` GitHub Environments exist, `deploy.yml` promotes an immutable `@sha256` digest from `staging` to `production` after smoke checks, and separate staging/prod cloud OIDC identities enforce blast-radius isolation (`staging-environment`).
- [ ] **Optional PR template:** `.github/pull_request_template.md` is present if contributors need a consistent prompt for `Closes #<n>`, verification evidence, and Lane A/B selection.
