# README Status Badges

Place directly under the top `# <repo>` heading in `README.md`. Replace `<OWNER>/<REPO>` and keep only the workflow badges that exist in `.github/workflows/`. `?branch=main` keeps failing PR runs from turning the CI and Deploy badges red.

Include the `Latest Release` Shields.io badge on **public repositories only**; omit it on **private repositories** because unauthenticated `img.shields.io` cannot read private GitHub releases and permanently renders a red error badge.

```markdown
[![CI](https://github.com/<OWNER>/<REPO>/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/<OWNER>/<REPO>/actions/workflows/ci.yml)
[![Deploy](https://github.com/<OWNER>/<REPO>/actions/workflows/deploy.yml/badge.svg?branch=main)](https://github.com/<OWNER>/<REPO>/actions/workflows/deploy.yml)
[![Release](https://github.com/<OWNER>/<REPO>/actions/workflows/release.yml/badge.svg)](https://github.com/<OWNER>/<REPO>/actions/workflows/release.yml)
[![Latest Release](https://img.shields.io/github/v/release/<OWNER>/<REPO>)](https://github.com/<OWNER>/<REPO>/releases)
```
