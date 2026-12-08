# Ask SERC

RAG chatbot for Southeastern Reptile Conservation (SERC), voiced as "Susie" the box turtle ambassador. Built on Google Agent Development Kit (ADK).


## Security rules (read before editing anything)

This repo is **public**. Anyone, including other people's AI agents, can read every file and every past commit. Treat it that way.

### Never commit infrastructure identifiers
Do not put any of these in tracked files (code, YAML, docs, comments, examples, commit messages):
- Cloud Run service URLs (`*.run.app`) or any other live API URL
- GCP project numbers or project IDs beyond the placeholder `ask-serc`
- Service account emails, data store IDs, bucket paths with real names, Firestore document IDs
- API keys, tokens, `.env` contents, service account JSON

Where a value is needed at build time, resolve it at build time (for example `gcloud run services describe ... --format='value(status.url)'`) or read it from Secret Manager or the Cloud Build trigger's substitutions. Examples use obvious placeholders like `https://ask-serc-api-CHANGEME.a.run.app`. Before every commit, run:

```bash
git diff --cached | grep -nE 'run\.app|[0-9]{12}|iam\.gserviceaccount|AIza|BEGIN PRIVATE KEY' && echo "STOP: infra identifier in diff"
```

### README stays provider-agnostic
README.md never says where Ask SERC is hosted (no hosting providers, regions, hostnames or deploy targets). Setup and deploy instructions stay general. Hosting specifics live outside this repo.

### Hiding the URL is not access control
The frontend has to call the API, so the API URL is always visible in the browser. Security comes from authentication, never from keeping the URL secret.

Ask SERC is an internal tool for approved SERC rehabbers and volunteers, not a public chatbot.

- **Front door:** `chat.southeastreptile.org` sits behind Cloudflare Access (Zero Trust). Who can sign in is managed in the Cloudflare dashboard, not in code.
- **Backend:** every route depends on `require_user` or `require_admin` from `backend/auth.py`, which verifies the Cloudflare Access JWT (`Cf-Access-Jwt-Assertion`). The Cloud Run URL is reachable directly, so this check is what actually protects it. It fails closed if config is missing.
- **Admin:** `GET /api/gaps`, `PATCH /api/gaps/{id}` and the `/admin` page require an email in `ADMIN_EMAILS`.
- Never trust a user id, email or role sent in the request body. Use the verified `User` from the dependency.
- Users can only touch their own sessions and their own feedback.
- Cap `limit` on any list endpoint.
- New endpoints are authenticated by default. `backend/tests/test_auth.py` fails if a route in `main.py` has no auth dependency.
- `ASK_SERC_DEV_AUTH_EMAIL` is a local-dev bypass only; `auth.py` refuses to start with it on Cloud Run.

### Deploys
A push to `main` deploys the backend straight to production; there is no staging. Do not push to `main` or trigger Cloud Build. Work on a branch and open a PR for a human to review.

## Architecture

- **Frontend**: React 19 + MUI v7, served by a Cloudflare Worker (`edge/`) that also proxies API paths to Cloud Run
- **Backend**: Google ADK `api_server` with custom FastAPI endpoints, deployed to Cloud Run (us-east4)
- **Agent**: Single ADK agent (`susie_agent`) with two tools:
  - `VertexAiSearchTool` — SERC knowledge base (medical, rehab, husbandry, diet, protocols)
  - `google_search` — general species info, natural history, identification
- **Generation**: Gemini 3 Flash Preview via Vertex AI
- **Data store**: Firestore (knowledge gaps, feedback — NOT conversations; ADK handles session state)
- **Indexing**: Cloud Function syncs Google Drive files to GCS and registers in Discovery Engine (native PDF/DOCX parsing) daily via Cloud Scheduler

## Key Files

- `backend/main.py` — Creates ADK FastAPI app via `get_fast_api_app()`, mounts custom endpoints for gap tracking, feedback, and admin
- `backend/agents/susie_agent/agent.py` — Agent definition: model, tools, instruction
- `backend/agents/susie_agent/prompt.py` — Susie persona + tool routing instructions
- `frontend/src/services/api.js` — ADK session/run calls + custom gap tracking
- `functions/main.py` — Cloud Function: Drive → GCS sync + Discovery Engine registration (native parsing)

## ADK API Endpoints (built-in)

- `POST /apps/susie_agent/users/{user_id}/sessions` — create session
- `POST /run` — send message to agent (returns list of events)
- `GET /apps/susie_agent/users/{user_id}/sessions/{session_id}` — get session with history

## Custom Endpoints (mounted on same app)

- `POST /api/track-gap` — log knowledge gap after each exchange
- `POST /api/feedback` — thumbs up/down on a response
- `GET /api/gaps` — list gaps for admin review
- `PATCH /api/gaps/{gap_id}` — mark gap as reviewed, add notes

## Development

### Backend
```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # fill in values
python main.py
```

### Frontend
```bash
cd frontend
npm install
npm start
```

## Design System

Matches the SERC website (serc-site). Key tokens:
- Colors: bg #EDEAE3, text #2C2A26, accent #B5A898, surface #EDE9E1
- Fonts: Marcellus (headings), PT Serif (body)
- Buttons: pill-shaped (border-radius: 999px)

## Environment Variables

Backend expects: `GCP_PROJECT_ID`, `DATASTORE_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON`, `GOOGLE_CLOUD_LOCATION`, `GEMINI_MODEL`, `FRONTEND_ORIGIN`

## Deployment

- **Backend**: Docker → Cloud Run via `cloudbuild.yaml` or `gcloud run deploy`
- **Frontend**: `npm run build` → Firebase Hosting via `firebase deploy`
- **Sync function**: `gcloud functions deploy sync-drive-to-gcs` — add `?force=true` to re-index all files
