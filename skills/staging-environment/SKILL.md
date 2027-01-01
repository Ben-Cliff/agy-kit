---
name: staging-environment
description: >-
  Design, audit, onboard, and exercise pre-production staging environments for
  deployed services, workers, and web apps: isolation tier selection, build-once
  immutable digest promotion, dual-OIDC blast-radius boundaries, full-path data
  and cron quota isolation, and pre-merge branch smoke gates whenever a diff
  crosses a local stand-in boundary.
---

# Staging Environment (`staging-environment`)

Local harnesses (`SQLite`, in-memory stores, loopback auth proxies) prove app logic fast, but they cannot prove runtime seams they fake. A staging environment closes that gap without risking production data, quotas, or zero-touch Lane A velocity.

Skip this skill for pure libraries, static docs, or local-only CLIs with no deployed runtime.

## 1. Pick the Lightest Isolation Tier That Eliminates Prod Bleed

| Tier | Architecture | When to pick | Hard limit |
| :--- | :--- | :--- | :--- |
| **1. Stateless Revision Tag** | Same service deployed with `--no-traffic` + revision tag URL | Stateless APIs or static UIs with zero shared mutable persistence | Unsafe if revisions share live DB tables/collections or background workers |
| **2. Same-Project `<app>-staging` Service** *(default)* | Separate `<app>-staging` service (+ `<app>-staging-job`), `<app>-staging-rt` runtime SA, `staging-` data prefix/schema, zero recurring crons | Solo / small-team cloud services keeping a €0/$0 free-tier footprint while proving real IAM, IAP/OIDC, secrets, and DB queries | Shares project-level quotas and bootstrap IAM; cannot test destructive project/billing teardown |
| **3. Separate Staging Project / Account** | Dedicated staging cloud project/account + separate state & WIF pool | Testing bootstrap IAM, VPC/firewall changes, billing kill-switches, or regulated multi-tenant boundaries | Duplicates project bootstrap, secrets, and audit plumbing |

## 2. Five Non-Negotiable Staging Invariants (Build & Audit Checklist)

When designing or auditing a repository's staging setup, check all five:

1. **Build Once, Promote Immutable Digest:**
   - Build the container/artifact **once**, push it, resolve its `@sha256:<digest>`, deploy that digest to `staging`, run automated smoke checks, and promote the **exact same `@sha256:<digest>`** to `production` without rebuilding.
   - If the container registry runs a `keep-last-N` / untagged-delete cleanup policy, move a `:prod` tag onto the promoted `@sha256:<digest>` during `promote-production` (and keep `tag_prefixes = ["prod"]`) so unmerged feature-branch staging builds never garbage-collect the live scale-to-zero production image.
   - Keep all environment differences (`APP_ENV`, collection/schema prefixes, alert webhooks, callback URLs) in external env vars/secrets—never baked into build layers.
   - Serialize rollouts per environment with `concurrency` (`cancel-in-progress: false` on **both** `staging` and `production` so a feature-branch staging dispatch never cancels an in-flight `main` release before `promote-production` starts).
2. **Cloud-Enforced Blast-Radius Boundary (Separate WIF Pools, Never YAML-Only `if:`):**
   - Feature-branch `workflow_dispatch` to `staging` must be physically unable to touch `production` even if a branch modifies `.github/workflows/deploy.yml`.
   - Use **separate Workload Identity Pools and deployer identities** for `staging` and `production`:
     - **Never share a GCP Workload Identity Pool across staging and production:** `principalSet://iam.googleapis.com/<pool>/attribute.repository/<owner>/<repo>` is **pool-scoped**, not provider-scoped. Adding a staging provider to a production pool lets a feature branch exchange a staging token and impersonate the production deployer SA. Always create a dedicated `github-actions-staging-pool` (€0).
     - **Staging WIF pool + provider:** requires `assertion.repository == '<owner>/<repo>' && assertion.environment == 'staging' && assertion.ref.startsWith('refs/heads/')` (blocking fork `refs/pull/*` refs) and binds to a staging-only deployer SA holding **resource-level** deploy permissions strictly on `*-staging` services/jobs and `actAs` strictly on `*-staging` runtime SAs (never project-wide write/admin; grant read-only `run.viewer` only if needed to poll rollout status).
     - **Production WIF pool + provider:** requires `assertion.ref == 'refs/heads/main'` (and `assertion.environment == 'production'` when using GitHub Environments).
   - Scope `permissions: { contents: read, id-token: write }` at the **job** level, never workflow-wide.
   - **GitHub Free & Pro compatibility (fail-closed variables):** Named environments (`environment: staging`, `environment: production`) work on private GitHub Free repos and emit `assertion.environment` in OIDC tokens, whereas branch rulesets, required reviewers, and App-token environment-variable calls return HTTP `403`. Standardize on dedicated non-secret repository variables `GCP_STAGING_WIF_PROVIDER` and `GCP_STAGING_DEPLOYER_SA` (with **no** `|| vars.GCP_WIF_PROVIDER` fallback, so misconfiguration fails closed instead of running staging with prod credentials on `main`) and enforce branch + environment locks in cloud WIF CEL conditions.
3. **Full-Path Data & Governance Isolation (Web + Jobs + Cross-Service Readers):**
   - Every persistence path must read its prefix/schema from env (e.g. `FIRESTORE_COLLECTION_PREFIX=staging-<app>-`), never hardcoded table/collection constants.
   - **Audit every non-web entry point:**
     - Confirm scheduled/batch job IaC (e.g. Cloud Run Job Terraform `scheduler.tf`) actually passes `extra_env_vars` and shared secrets into the **job** container—omitting `extra_env_vars` on a job silently writes staging runs into production collections.
     - Confirm cross-service ingestion jobs reading upstream worker collections/tables also read an env-configurable upstream prefix (e.g. `WORKER_COLLECTION_PREFIX=staging-<worker>-`).
   - Add an automated unit test proving `staging-` prefix isolation across all collections/tables.
   - Ensure org/compliance audit scripts check **per-service** resource IAM (e.g. `gcloud run services get-iam-policy` across both `<app>` and `<app>-staging` for zero `allUsers`/`allAuthenticatedUsers`), not only project-level IAM.
4. **Quota, Cron & External Side-Effect Safety:**
   - **Disable recurring crons on staging** (`enable_scheduler_cron = false`): trigger `<app>-staging-job` on-demand or in CI smoke checks instead. This protects free-tier scheduler limits (e.g. GCP's 3 free Cloud Scheduler jobs/billing account) and third-party API rate caps (e.g. 4x/day PSD2 bank syncs).
   - **Secrets:** When active secret versions are quota-capped (e.g. 6 free Secret Manager versions) and reads are non-destructive, grant `<app>-staging-rt` read-only `secretAccessor` on existing secrets rather than duplicating secret containers; use separate sandbox secrets whenever calls mutate external state.
   - **Outbound & UI hygiene:** Leave staging alert webhooks empty (or routed to a staging sink), derive OAuth redirect/callback URLs dynamically from the incoming request host, return `"environment": os.environ.get("APP_ENV", "production")` on `/health` and `/me`, and render a clear `[STAGING]` badge in web UIs.
5. **Deterministic Staging `Doctor` / Smoke Gate:**
   - Every `staging` deploy job must verify before exiting green (and before `main` auto-promotes to `production`):
     1. Latest ready revision equals latest created revision and serves the expected `@sha256` digest.
     2. Service metadata or `/health` confirms `APP_ENV=staging`.
     3. Unauthenticated HTTP probes to protected endpoints (`/me`, `/sync`, `/auth/start`) return `302`, `401`, or `403` fail-closed—never `200` or `5xx`.
     4. Where safe and non-destructive, execute `<app>-staging-job --wait` to prove real cloud IAM, secret mounting, and `staging-` datastore writes end to end.

## 3. The Stand-In Boundary (When Agents Must Prove on Staging Pre-Merge)

Keep local `verify-<app>` as the fast default, **except** when `git diff origin/main...HEAD` touches any runtime seam that local stand-ins mock or skip:
- `Dockerfile`, container user/rootfs hardening, or native system packages
- Edge auth (`auth.*`, IAP/OIDC JWT audiences, proxy headers, CORS)
- Cloud persistence adapters, queries, indexes, migrations, or collection prefixes
- Secret Manager / KMS bindings or runtime IAM roles
- Background jobs, workers, queues, or external OAuth callbacks
- `infra/`, `terraform/`, or `.github/workflows/deploy*`

**Pre-merge branch proof procedure:**
1. Push the feature branch and dispatch staging:
   ```bash
   gh workflow run deploy.yml --ref "$(git branch --show-current)"
   ```
2. Watch the newly dispatched run to completion (poll `gh run list --workflow=deploy.yml --branch "$(git branch --show-current)" --limit 1` until a new run ID appears, then `gh run watch <run-id> --exit-status`).
3. Confirm `deploy-staging` + smoke checks passed and `promote-production` was skipped on the non-`main` ref. Record the run URL, `@sha256` digest, and smoke output in `pr-evidence`.
4. **Headless / Remote Agent browser boundary:** Never weaken IAP/SSO to let a sandboxed headless browser log in. Prove edge auth fail-closed (`302`/`401`/`403`) + cloud revision/job health via CI/CLI smoke checks, paired with local UI proof via `verify-<app>`.

## 4. Reference Templates

For copy-ready two-stage GitHub Actions `deploy.yml` and GCP Cloud Run + dual-WIF Terraform HCL templates, read [`./references/github-actions-gcp-wif.md`](./references/github-actions-gcp-wif.md).
