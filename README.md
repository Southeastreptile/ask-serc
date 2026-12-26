# Ask SERC

A RAG chatbot for [Southeastern Reptile Conservation](https://southeastreptile.org) (SERC). The chatbot is voiced as **Susie**, one of SERC's ambassador Eastern Box Turtles, and helps SERC volunteers and wildlife rehabilitators find information about husbandry, wound care, enclosure setup, and rehabilitation protocols.

Ask SERC is an internal tool. Every request must come from a signed-in, approved user.

<img width="400" height="400" alt="susie box turtle" src="https://github.com/user-attachments/assets/a45ceaaa-012c-4b31-8375-422bf974eca6" />

## Architecture

- **Frontend**: React 19 + MUI v7 single-page app
- **Edge proxy** (`edge/`): serves the frontend and forwards API paths to the backend, so the browser only talks to one origin
- **Backend**: FastAPI agentic loop using `google-genai`, packaged as a Docker container
- **Authentication**: an identity-aware proxy in front of the app signs each request with a JWT; the backend verifies it on every route (`backend/auth.py`)
- **RAG**: Vertex AI Search (Discovery Engine) grounded in SERC's knowledge base
- **Web search**: Gemini built-in Google Search grounding for general species info and natural history
- **Generation**: Gemini via Vertex AI
- **Data**: Firestore (sessions, knowledge gaps, feedback)
- **Sync** (`functions/`): a scheduled job copies Google Drive files to Cloud Storage and registers them in Discovery Engine

## How It Works

1. Volunteers add educational documents (PDFs, DOCX, Google Docs) to a shared Google Drive folder
2. The sync job copies them daily and registers them in Discovery Engine
3. When a user asks a question, Susie's agentic loop decides which tool to use:
   - **search_knowledge_base**: Discovery Engine, for medical, rehab, husbandry and protocols
   - **google_search**: Gemini grounding, for general species info, natural history and identification
4. Gemini answers in the Susie persona with source citations
5. Every exchange is logged as a knowledge gap for admin review at `/admin`
6. Users can give thumbs up/down feedback on their own responses

## Project Structure

```
ask-serc/
├── backend/
│   ├── main.py            # FastAPI app: agentic loop, sessions, gap/feedback endpoints
│   ├── auth.py            # JWT verification, user and admin dependencies
│   ├── tenant.py          # Loads the rescue's settings from tenants/<TENANT>/
│   ├── prompt_template.py # Shared instructions and safety rules for every ambassador
│   ├── tests/             # pytest suite (auth is required on every route)
│   └── Dockerfile
├── edge/                  # Static hosting + API proxy
├── frontend/src/          # App, components, services/api.js
├── frontend/scripts/load-tenant.js  # Copies the rescue's settings in before start/build
├── tenants/serc/          # One folder per rescue: tenant.json, persona.md, images/
├── functions/main.py      # Drive → Cloud Storage → Discovery Engine sync
└── cloudbuild.yaml        # Backend container build and deploy pipeline
```

## Development

### Backend
```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env    # fill in values
# To skip JWT checks locally only: ASK_SERC_DEV_AUTH_EMAIL=you@example.org
python main.py
pytest
```

### Frontend
```bash
cd frontend
npm install
echo "REACT_APP_API_BASE_URL=http://localhost:8000" > .env.local
npm start               # TENANT=<folder> npm start to preview another rescue
```

## Rescue Settings

Everything that names a rescue or its ambassador lives in `tenants/<name>/`, so the code stays the same for every rescue:

| File | What it holds |
|------|---------------|
| `tenant.json` | Organization and ambassador names, region, the animals they work with, welcome text and starter questions, the ambassador's fallback replies, footer links, colors and fonts |
| `persona.md` | Who the ambassador is, who they're talking to, and their personality. It becomes the top of the system prompt |
| `images/logo.png`, `images/avatar.png` | Header logo and the ambassador's avatar |

The shared rules in `backend/prompt_template.py` (grounding answers in the knowledge base, dosing questions, euthanasia, staying on topic) apply to every rescue.

To add a rescue, copy `tenants/serc/` to `tenants/<new-name>/`, edit the three parts, then set `TENANT=<new-name>` for both the backend and the frontend build. Each rescue also needs its own knowledge base data store, Drive folder and sign-in settings.

## Environment Variables

Backend (keep in a secret manager, never in the repo):

| Variable | Description |
|----------|-------------|
| `CF_ACCESS_TEAM_DOMAIN` | Issuer of the access JWT; its signing keys are fetched from here |
| `CF_ACCESS_AUD` | Expected JWT audience for this app |
| `ADMIN_EMAILS` | Comma-separated emails allowed to use admin endpoints |
| `TENANT` | Folder under `tenants/` with the rescue's settings (default: `serc`) |
| `GCP_PROJECT_ID` | Google Cloud project for Vertex AI, Discovery Engine and Firestore |
| `DATASTORE_ID` | Discovery Engine data store resource path |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | Service account key JSON |
| `GOOGLE_CLOUD_LOCATION` | Vertex AI location (default: `global`) |
| `GEMINI_MODEL` | Gemini model name |
| `FRONTEND_ORIGIN` | Allowed CORS origins (comma-separated) |

Edge proxy: `API_ORIGIN`, the backend's base URL (a secret, never committed).

## Deployment

1. Build the backend container from the repo root (`docker build -f backend/Dockerfile .`, so `tenants/` is included) and run it on any container platform with the variables above.
2. Put an identity-aware proxy in front of the app's hostname and set `CF_ACCESS_TEAM_DOMAIN` / `CF_ACCESS_AUD` to match it. The backend rejects any request without a valid JWT, including requests sent straight to the backend.
3. Build the frontend (`TENANT=<name> npm run build` in `frontend/`) and deploy it with the edge proxy in `edge/`, setting `API_ORIGIN` as a secret.
4. Deploy the sync job in `functions/` on a daily schedule with `DRIVE_FOLDER_ID`, `GCS_BUCKET`, `GCP_PROJECT_ID`, `VERTEX_SEARCH_DATA_STORE_ID` and (if it uses a service account key) `DRIVE_IMPERSONATE_USER` set. Call it with `force=true` to re-index everything.

Deployment-specific settings (hostnames, project numbers, service URLs) are never committed. See `CLAUDE.md` for the security rules.
