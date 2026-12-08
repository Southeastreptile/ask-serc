# Ask SERC

RAG chatbot for Southeastern Reptile Conservation (SERC), voiced as "Susie" the box turtle ambassador. Uses a custom agentic loop with `google-genai` directly — no ADK dependency.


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
- **Backend**: Custom FastAPI agentic loop using `google-genai`, deployed to Cloud Run (us-east4)
- **Agentic loop**: `backend/main.py` runs the loop directly — calls Gemini, handles tool calls, executes tools, feeds results back, loops until final answer
- **Tools**:
  - `search_serc_knowledge_base` — custom function calling Discovery Engine REST API. Runs two searches in parallel: document mode (top 3 `.txt`/`.md` hits, i.e. SOPs, are downloaded in full from GCS because standard-edition snippets truncate) and chunk mode (`searchResultMode: CHUNKS`, relevant passages from any file type incl. PDF/DOCX/PPTX). Results are merged and de-duplicated by document. Requires `ask-serc-api@` SA to have `roles/storage.objectViewer` on `gs://ask-serc-knowledge-base`.
  - `google_search` — Gemini built-in grounding tool (passed as `types.Tool(google_search=types.GoogleSearch())`)
- **Generation**: Gemini 3.8 Flash via Vertex AI (`GEMINI_MODEL=gemini-3.8-flash`, `GOOGLE_CLOUD_LOCATION=global`)
- **Sessions**: Firestore (`sessions/{session_id}` with `history` array — last 20 turns)
- **Data store**: Firestore (knowledge gaps, feedback)
- **Indexing**: Cloud Function syncs Google Drive files to GCS and registers in Discovery Engine (native PDF/DOCX parsing) daily via Cloud Scheduler

## Key Files

- `backend/main.py` — FastAPI app: agentic loop (`_run_loop`), all API endpoints, Discovery Engine search function
- `backend/agents/susie_agent/prompt.py` — Susie persona + tool routing instructions (imported by `main.py`)
- `backend/agents/susie_agent/agent.py` — Legacy ADK agent definition (not used at runtime; keep for reference)
- `frontend/src/services/api.js` — Session creation, `/run` calls, source extraction, gap tracking
- `functions/main.py` — Cloud Function: Drive → GCS sync + Discovery Engine registration

## API Endpoints

- `POST /apps/susie_agent/users/{user_id}/sessions` — create session (returns `{id}`)
- `POST /run` — run one agent turn (returns list of events with `content.parts[].text` and optional `grounding_metadata`)
- `POST /api/track-gap` — log knowledge gap after each exchange
- `POST /api/feedback` — thumbs up/down on a response
- `GET /api/gaps` — list gaps for admin review
- `PATCH /api/gaps/{gap_id}` — mark gap as reviewed, add notes

## Agentic Loop

```
_run_loop(history, user_message):
  1. Convert history to genai Content objects
  2. Call Gemini (model + system prompt + tools)
  3. If response has function_calls:
       - Execute each (search_serc_knowledge_base or unknown)
       - google_search is handled natively by Gemini grounding
       - Append function responses to contents
       - Loop (max 10 iterations)
  4. If text response: return (text, updated_history, grounding_chunks)
```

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

Matches the SERC website. Key tokens:
- Colors: bg #EDEAE3, text #2C2A26, accent #B5A898, surface #EDE9E1
- Fonts: Marcellus (headings), PT Serif (body)
- Buttons: pill-shaped (border-radius: 999px)

## Environment Variables

Backend expects: `GCP_PROJECT_ID`, `DATASTORE_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON`, `GOOGLE_CLOUD_LOCATION`, `GEMINI_MODEL`, `FRONTEND_ORIGIN`, `GEMINI_THINKING_LEVEL` (optional, default `LOW`; `MEDIUM`/`HIGH` = slower but deeper reasoning)

## Deployment

```bash
gcloud builds submit --project=ask-serc
```

Cloud Build builds the Docker image, deploys to Cloud Run, builds React, deploys to Firebase Hosting.

- **Sync function**: trigger manually with `?force=true` to re-index all Drive files
- **Firebase deploy**: uses Cloud Build SA with `roles/firebasehosting.admin` — no FIREBASE_TOKEN needed
- **Model**: set via `GEMINI_MODEL` env var in `cloudbuild.yaml`
