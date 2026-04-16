# Ask SERC

RAG chatbot for Southeastern Reptile Conservation (SERC), voiced as "Susie" the box turtle ambassador. Built on Google Agent Development Kit (ADK).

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
