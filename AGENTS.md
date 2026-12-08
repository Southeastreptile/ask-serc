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

### Hiding the URL is not access control
The frontend has to call the API, so the API URL is always visible in the browser. Security comes from authentication, never from keeping the URL secret.

- **Every endpoint requires a verified Firebase ID token** (Authorization: Bearer). Ask SERC is an internal tool for approved SERC rehabbers and volunteers, not a public chatbot. This includes `/run`, session creation, `/api/track-gap` and `/api/feedback`.
- **Admin endpoints** (`GET /api/gaps`, `PATCH /api/gaps/{id}`, the `/admin` route) also require an admin claim or an allowlisted email.
- Verify tokens server-side in FastAPI dependencies, per route. Never trust a user id, email or role sent in the request body.
- Cap `limit` on any list endpoint.
- New endpoints are authenticated by default. A route without an auth dependency must have a comment explaining why.

### Deploys
A push to `main` deploys straight to production; there is no staging. Do not push to `main` or trigger Cloud Build. Work on a branch and open a PR for a human to review.

## Architecture

- **Frontend**: React 19 + MUI v7, deployed to Firebase Hosting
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
