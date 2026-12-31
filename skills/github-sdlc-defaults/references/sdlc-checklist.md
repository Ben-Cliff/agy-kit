# GitHub Repo SDLC Baseline Checklist

Verify these 5 baseline controls on any `agy-kit` repository:

- [ ] **Branch protection on `main`:** Require a pull request before merging, block force pushes, and require passing status checks if CI exists (`Settings -> Branches` or `Rulesets`).
- [ ] **PR-required merges:** All changes land via feature branch + PR (`autonomous-ship`); never push directly to `main`.
- [ ] **Issue linking (`Closes #<n>`):** Every PR addressing a tracked issue includes `Closes #<n>` (or `Closes <owner>/<repo>#<n>`) in the PR body.
- [ ] **`lane-b` label convention:** Repository has the `lane-b` label so issues requiring human review cannot be auto-merged in Lane A.
- [ ] **Optional PR template:** `.github/pull_request_template.md` is present if contributors need a consistent prompt for `Closes #<n>`, verification evidence, and Lane A/B selection.
