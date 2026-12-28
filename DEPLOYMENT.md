# SwarmRescue — Cloud Run, Firestore & Secret Manager Deployment Guide

Target Project:
- **Project ID:** `gen-lang-client-0051684219`
- **Project Number:** `367973581718`

> **Important:** Per Google Cloud CLI operational safety rules, validate leaf-level command syntax with `gcloud help <command>` on your deployment workstation before executing state-changing commands, and only enable paid APIs or deploy after explicit authorization.

---

## Local Production Container Build & Test

`Dockerfile` uses a two-stage build (`node:22-alpine` frontend build → `python:3.12-slim` FastAPI + static SPA server listening on `0.0.0.0:${PORT:-8080}`). `.dockerignore` excludes `.env` and all local secrets.

```powershell
# Start Docker Desktop first, then from SwarmRescue/:
docker build -t swarmrescue:latest .
docker run --rm -p 8080:8080 -e GEMINI_API_KEY="YOUR_KEY" -e GEMINI_MODEL="gemini-helium" swarmrescue:latest
# Verify: http://localhost:8080/health and http://localhost:8080
```

---

## Google Cloud Deployment Plan (4-Step Verified Workflow)

### Step 1: Syntax Validation via `gcloud help <leaf_command>`
After installing the [Google Cloud SDK](https://cloud.google.com/sdk/docs/install), authenticate and verify exact leaf-command flags:
```bash
gcloud auth login
gcloud auth application-default login
gcloud config set project gen-lang-client-0051684219

gcloud help services enable
gcloud help secrets create
gcloud help secrets add-iam-policy-binding
gcloud help firestore databases create
gcloud help run deploy
```

### Step 2: Parameter Verification & `--dry-run` / `--validate-only` Check
- Check whether `--validate-only` is supported on `gcloud run deploy` in your installed SDK version via `gcloud help run deploy`.
- Required APIs:
  - `run.googleapis.com` (Cloud Run Admin API)
  - `cloudbuild.googleapis.com` (Cloud Build API)
  - `artifactregistry.googleapis.com` (Artifact Registry API)
  - `secretmanager.googleapis.com` (Secret Manager API)
  - `firestore.googleapis.com` (Cloud Firestore API)
  - `aiplatform.googleapis.com` (optional — required only if setting `GEMINI_USE_ENTERPRISE=true`)

### Step 3: Dry-Run / Validation Command Proposal
```bash
# Verify active account, billing, and enabled services (read-only):
gcloud auth list
gcloud billing projects describe gen-lang-client-0051684219
gcloud services list --enabled --project=gen-lang-client-0051684219

# Validate Cloud Run service configuration without serving traffic (if supported by your SDK version):
gcloud run deploy swarmrescue \
  --source=. \
  --region=asia-south1 \
  --project=gen-lang-client-0051684219 \
  --validate-only
```

### Step 4: Command Proposal & Authorization (Execute Only When Authorized)
```bash
# 1. Enable required Google Cloud APIs
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  secretmanager.googleapis.com \
  firestore.googleapis.com \
  --project=gen-lang-client-0051684219

# 2. Create Firestore Native database (if not yet provisioned)
gcloud firestore databases create \
  --location=asia-south1 \
  --project=gen-lang-client-0051684219

# 3. Store GEMINI_API_KEY in Secret Manager (never in source or image)
printf "%s" "$GEMINI_API_KEY" | gcloud secrets create swarmrescue-gemini-key \
  --data-file=- \
  --replication-policy=automatic \
  --project=gen-lang-client-0051684219

# 4. Grant Secret Accessor to the runtime service account
gcloud secrets add-iam-policy-binding swarmrescue-gemini-key \
  --member="serviceAccount:367973581718-compute@developer.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor" \
  --project=gen-lang-client-0051684219

# 5. Deploy SwarmRescue to Cloud Run (session affinity preserves in-memory grid state per tab)
gcloud run deploy swarmrescue \
  --source=. \
  --region=asia-south1 \
  --project=gen-lang-client-0051684219 \
  --port=8080 \
  --session-affinity \
  --max-instances=2 \
  --set-env-vars="GEMINI_MODEL=gemini-helium,GCP_PROJECT_ID=gen-lang-client-0051684219,GCP_PROJECT_NUMBER=367973581718" \
  --set-secrets="GEMINI_API_KEY=swarmrescue-gemini-key:latest" \
  --no-invoker-iam-check
```

## Simulation State & Container Restart Behavior
- Each browser tab sends a unique `X-Session-ID` header isolating its `DisasterSimulation` instance in memory (`MAX_SESSIONS = 40`).
- Meaningful mission events, proposals, human approvals, and 10-tick analytics snapshots are written to Cloud Firestore (`swarmrescue_sessions/{session_id}`).
- If a Cloud Run container scales to zero or restarts, `/api/v1/sim/state` cleanly initializes a fresh deterministic session for that `X-Session-ID` without crashing or leaking another user's state.
