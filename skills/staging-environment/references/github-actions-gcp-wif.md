# Reference: Two-Stage GitHub Actions + GCP Cloud Run WIF Promotion

Copy-ready patterns for **Tier 2 (`<app>-staging` in the same GCP project)** with build-once `@sha256` digest promotion, isolated staging Workload Identity Pool blast-radius enforcement, zero staging crons, and compatibility across both GitHub Pro and GitHub Free private repositories.

---

## 1. Two-Stage `.github/workflows/deploy.yml`

- **Feature branch (`workflow_dispatch`):** Runs `deploy-staging` + smoke checks using the staging WIF pool/SA, then stops (`promote-production` is skipped).
- **Push or `workflow_dispatch` on `main`:** Runs `deploy-staging` + smoke checks, then `promote-production` promotes the **exact `@sha256` digest** without rebuilding.
- **Fail-closed variables:** Uses dedicated repository variables `GCP_STAGING_WIF_PROVIDER` and `GCP_STAGING_DEPLOYER_SA` (no fallback to `GCP_WIF_PROVIDER`, so missing staging config fails closed instead of running staging with production credentials).
- **Safe concurrency:** Both jobs set `cancel-in-progress: false` so a feature-branch staging dispatch never aborts an active `main` release mid-build before `promote-production` runs. GitHub Actions forbids `${{ env.* }}` inside `jobs.<id>.concurrency.group` (only `github`, `inputs`, `vars`, `needs`, `strategy`, and `matrix` contexts are allowed), so use a static literal like `deploy-staging-my-app` / `deploy-production-my-app` (or `${{ inputs.app_name || vars.APP_NAME || 'my-app' }}` in parameterized templates).

```yaml
name: Deploy — Build Once, Staging Smoke & Production Digest Promotion

on:
  push:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read

env:
  APP_NAME: my-app
  GCP_REGION: ${{ vars.GCP_REGION || 'europe-west1' }}
  GCP_PROJECT_ID: ${{ vars.GCP_PROJECT_ID }}
  AR_REPO: ${{ vars.GCP_AR_REPO || 'personal-apps' }}

jobs:
  deploy-staging:
    name: Build Digest, Deploy Staging & Run Smoke Gate
    runs-on: ubuntu-latest
    environment: staging
    concurrency:
      group: deploy-staging-my-app
      cancel-in-progress: false
    permissions:
      contents: read
      id-token: write
    outputs:
      image_uri: ${{ steps.build.outputs.image_uri }}
    steps:
      - uses: actions/checkout@v4

      - name: Authenticate to GCP (Staging WIF Pool — scoped strictly to *-staging)
        uses: google-github-actions/auth@v2
        with:
          workload_identity_provider: ${{ vars.GCP_STAGING_WIF_PROVIDER }}
          service_account: ${{ vars.GCP_STAGING_DEPLOYER_SA }}

      - uses: google-github-actions/setup-gcloud@v2

      - name: Build once, push, and resolve immutable SHA256 digest
        id: build
        run: |
          gcloud auth configure-docker "${GCP_REGION}-docker.pkg.dev" --quiet
          IMAGE_BASE="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT_ID}/${AR_REPO}/${APP_NAME}"
          TAG="${GITHUB_SHA::12}"
          # Disable BuildKit OCI index attestations so AR's resolved digest matches Cloud Run's single-manifest digest.
          docker build --provenance=false --sbom=false -t "${IMAGE_BASE}:${TAG}" ./app
          docker push "${IMAGE_BASE}:${TAG}"
          DIGEST="$(gcloud artifacts docker images describe "${IMAGE_BASE}:${TAG}" \
            --project="${GCP_PROJECT_ID}" \
            --format="value(image_summary.digest)" --quiet)"
          test -n "${DIGEST}"
          echo "image_uri=${IMAGE_BASE}@${DIGEST}" >> "$GITHUB_OUTPUT"

      - name: Roll out digest to staging service (and optional staging job)
        run: |
          gcloud run services update "${APP_NAME}-staging" \
            --image="${{ steps.build.outputs.image_uri }}" \
            --region="${GCP_REGION}" --project="${GCP_PROJECT_ID}" --quiet
          # If the app has a batch/scheduled job:
          gcloud run jobs update "${APP_NAME}-staging-job" \
            --image="${{ steps.build.outputs.image_uri }}" \
            --region="${GCP_REGION}" --project="${GCP_PROJECT_ID}" --quiet

      - name: Deterministic staging Doctor (revision, traffic, digest, APP_ENV, IAP, job)
        env:
          EXPECTED_IMAGE: ${{ steps.build.outputs.image_uri }}
        run: |
          SVC_JSON="$(gcloud run services describe "${APP_NAME}-staging" \
            --region="${GCP_REGION}" --project="${GCP_PROJECT_ID}" --format=json --quiet)"
          PARSED="$(python3 -c '
          import json, sys
          svc = json.load(sys.stdin)
          st = svc["status"]
          ready, created = st["latestReadyRevisionName"], st["latestCreatedRevisionName"]
          assert ready and ready == created, f"ready={ready} != created={created}"
          traffic = st.get("traffic", [])
          assert any(
              t.get("percent") == 100 and (t.get("revisionName") == ready or t.get("latestRevision") is True)
              for t in traffic
          ), f"100% traffic not on {ready}: {traffic}"
          url = st.get("url") or st.get("uri")
          assert url, f"missing service url/uri in status: {sorted(st)}"
          print(ready, url)
          ' <<<"${SVC_JSON}")"
          read -r READY STAGING_URL <<<"${PARSED}"

          REV_JSON="$(gcloud run revisions describe "${READY}" \
            --region="${GCP_REGION}" --project="${GCP_PROJECT_ID}" --format=json --quiet)"
          python3 -c '
          import json, os, sys
          rev = json.load(sys.stdin)
          c = rev["spec"]["containers"][0]
          img = c["image"]
          assert img == os.environ["EXPECTED_IMAGE"], f"image mismatch: {img}"
          envs = {e["name"]: e.get("value") for e in c.get("env", [])}
          app_env = envs.get("APP_ENV")
          assert app_env == "staging", f"APP_ENV={app_env!r} != staging"
          ' <<<"${REV_JSON}"

          # Protected route MUST reject unauthenticated traffic at IAP/auth edge (never 200 or 5xx)
          HTTP_CODE="$(curl -sS -o /dev/null -w '%{http_code}' "${STAGING_URL}/me")"
          echo "staging_url=${STAGING_URL} ready=${READY} iap_unauth_http_code=${HTTP_CODE}"
          [[ "${HTTP_CODE}" == "302" || "${HTTP_CODE}" == "401" || "${HTTP_CODE}" == "403" ]]

          # Optional non-destructive job smoke check (proves Firestore/Secret IAM + staging- prefix):
          gcloud run jobs execute "${APP_NAME}-staging-job" \
            --region="${GCP_REGION}" --project="${GCP_PROJECT_ID}" --wait --quiet

  promote-production:
    name: Promote Verified Digest to Production
    needs: deploy-staging
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    environment: production
    concurrency:
      group: deploy-production-my-app
      cancel-in-progress: false
    permissions:
      contents: read
      id-token: write
    steps:
      - name: Authenticate to GCP (Production WIF Pool — locked to refs/heads/main)
        uses: google-github-actions/auth@v2
        with:
          workload_identity_provider: ${{ vars.GCP_WIF_PROVIDER }}
          service_account: ${{ vars.GCP_DEPLOYER_SA }}

      - uses: google-github-actions/setup-gcloud@v2

      - name: Tag promoted digest :prod (protects scale-to-zero image from AR cleanup) & roll out
        run: |
          IMAGE_URI="${{ needs.deploy-staging.outputs.image_uri }}"
          DIGEST="${IMAGE_URI##*@}"
          # Use tags update || create (roles/artifactregistry.writer lacks artifactregistry.tags.delete used by docker tags add).
          gcloud artifacts tags update prod \
            --package="${APP_NAME}" \
            --repository="${AR_REPO}" \
            --location="${GCP_REGION}" \
            --project="${GCP_PROJECT_ID}" \
            --version="${DIGEST}" --quiet \
          || gcloud artifacts tags create prod \
            --package="${APP_NAME}" \
            --repository="${AR_REPO}" \
            --location="${GCP_REGION}" \
            --project="${GCP_PROJECT_ID}" \
            --version="${DIGEST}" --quiet
          gcloud run services update "${APP_NAME}" \
            --image="${{ needs.deploy-staging.outputs.image_uri }}" \
            --region="${GCP_REGION}" --project="${GCP_PROJECT_ID}" --quiet
          gcloud run jobs update "${APP_NAME}-job" \
            --image="${{ needs.deploy-staging.outputs.image_uri }}" \
            --region="${GCP_REGION}" --project="${GCP_PROJECT_ID}" --quiet

      - name: Verify production ready revision, traffic, and digest
        env:
          EXPECTED_IMAGE: ${{ needs.deploy-staging.outputs.image_uri }}
        run: |
          SVC_JSON="$(gcloud run services describe "${APP_NAME}" \
            --region="${GCP_REGION}" --project="${GCP_PROJECT_ID}" --format=json --quiet)"
          READY="$(python3 -c '
          import json, sys
          st = json.load(sys.stdin)["status"]
          ready, created = st["latestReadyRevisionName"], st["latestCreatedRevisionName"]
          assert ready and ready == created, f"ready={ready} != created={created}"
          assert any(
              t.get("percent") == 100 and (t.get("revisionName") == ready or t.get("latestRevision") is True)
              for t in st.get("traffic", [])
          )
          print(ready)
          ' <<<"${SVC_JSON}")"
          REV_IMG="$(gcloud run revisions describe "${READY}" \
            --region="${GCP_REGION}" --project="${GCP_PROJECT_ID}" \
            --format="value(spec.containers[0].image)" --quiet)"
          test "${REV_IMG}" = "${EXPECTED_IMAGE}"
```

---

## 2. Dedicated Staging WIF Pool & Resource-Scoped IAM (Terraform HCL)

> **Critical GCP IAM Rule:** Never place the staging OIDC provider inside the production `google_iam_workload_identity_pool`. Pool-level `principalSet://.../attribute.repository/<repo>` bindings on the production deployer SA trust **any** provider in that pool, which would allow a staging-authenticated feature branch to impersonate the production deployer SA. Always create a separate `github-actions-staging-pool` (€0).

- **32-char `display_name` limit:** GCP IAM rejects `display_name` values longer than 32 characters on both `google_iam_workload_identity_pool` and `google_iam_workload_identity_pool_provider`. Keep pool/provider display names `<= 32` chars.

### Bootstrap (`infra/bootstrap/main.tf`)

```hcl
resource "google_service_account" "cicd_staging_deployer" {
  project      = var.project_id
  account_id   = "blueprint-staging-deployer"
  display_name = "GitHub Actions staging deployer (staging resources only)"
}

resource "google_iam_workload_identity_pool" "github_staging" {
  project                   = var.project_id
  workload_identity_pool_id = "github-actions-staging-pool"
  display_name              = "GitHub Actions (Staging Only)"
}

resource "google_iam_workload_identity_pool_provider" "github_staging" {
  project                            = var.project_id
  workload_identity_pool_id          = google_iam_workload_identity_pool.github_staging.workload_identity_pool_id
  workload_identity_pool_provider_id = "github-oidc-staging"
  display_name                       = "GitHub OIDC (staging)"

  attribute_mapping = {
    "google.subject"        = "assertion.sub"
    "attribute.repository"  = "assertion.repository"
    "attribute.environment" = "assertion.environment"
    "attribute.ref"         = "assertion.ref"
  }

  # Hard cloud boundary: only this repo, only the 'staging' GitHub Environment, and only branch refs (no fork PR refs).
  attribute_condition = "assertion.repository == '${var.github_repository}' && assertion.environment == 'staging' && assertion.ref.startsWith('refs/heads/')"

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

resource "google_service_account_iam_member" "wif_staging_deployer_binding" {
  service_account_id = google_service_account.cicd_staging_deployer.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github_staging.name}/attribute.repository/${var.github_repository}"
}

resource "google_artifact_registry_repository_iam_member" "staging_ar_writer" {
  project    = var.project_id
  location   = var.region
  repository = google_artifact_registry_repository.apps.name
  role       = "roles/artifactregistry.writer"
  member     = "serviceAccount:${google_service_account.cicd_staging_deployer.email}"
}

# Read-only project viewer for Cloud Run operation polling; NEVER project-wide run.developer.
resource "google_project_iam_member" "staging_run_viewer" {
  project = var.project_id
  role    = "roles/run.viewer"
  member  = "serviceAccount:${google_service_account.cicd_staging_deployer.email}"
}
```

### Per-App Staging Module Bindings (`infra/modules/personal-app/`)

- **Collision-free 30-char runtime SA ID:** Truncate the base app name *before* appending the environment/runtime suffix so 29–30 char base app names never collide `<app>` and `<app>-staging` SA IDs:
  ```hcl
  locals {
    is_staging    = endswith(var.app_name, "-staging")
    base_app_name = trimsuffix(var.app_name, "-staging")
    sa_suffix     = local.is_staging ? "-stg-rt" : "-rt"
    runtime_sa_id = "${trimsuffix(substr(local.base_app_name, 0, 30 - length(local.sa_suffix)), "-")}${local.sa_suffix}"
  }
  ```
- Grant `var.staging_deployer_sa_email`:
  - `roles/iam.serviceAccountUser` on `<app>-staging-rt` (`runtime_sa_id`) **only**.
  - `google_cloud_run_v2_service_iam_member` (`roles/run.developer`) on `<app>-staging` **only**.
  - `google_cloud_run_v2_job_iam_member` (`roles/run.developer`, plus `roles/run.invoker` if CI executes `--wait` smoke runs) on `<app>-staging-job` **only**.
- Pass `extra_env_vars` (`APP_ENV = "staging"`, `FIRESTORE_COLLECTION_PREFIX = "staging-<app>-"`, `WORKER_COLLECTION_PREFIX = "staging-<worker>-"`) and `shared_secret_ids` to **both** `google_cloud_run_v2_service` and `google_cloud_run_v2_job`.
- Set `enable_scheduler_cron = false` on staging so **zero** `google_cloud_scheduler_job` resources are created for staging.
