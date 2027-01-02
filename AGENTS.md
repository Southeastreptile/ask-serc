# Ask SERC

RAG chatbot for Southeastern Reptile Conservation (SERC), voiced as "Susie" the box turtle ambassador. Built on Google Agent Development Kit (ADK).


## Security rules (read before editing anything)

This repo is **public**. Anyone, including other people's AI agents, can read every file and every past commit. Treat it that way.

### Never commit infrastructure identifiers
Do not put any of these in tracked files (code, YAML, docs, comments, examples, commit messages):
- Hostnames, service URLs or any other live endpoint
- Project numbers, account IDs, regions, or resource names (buckets, data stores, service accounts)
- Firestore document IDs or any record content
- API keys, tokens, `.env` contents, service account JSON

Where a value is needed at build time, resolve it at build time or read it from the secret manager. Examples use obvious placeholders. Before every commit, run:

```bash
git diff --cached | grep -nE 'run\.app|[0-9]{12}|iam\.gserviceaccount|AIza|BEGIN PRIVATE KEY' && echo "STOP: infra identifier in diff"
```

### README and setup docs stay provider-agnostic
README.md and docs/SETUP.md never say where Ask SERC is hosted (no hosting providers, regions, hostnames or deploy targets). Setup and deploy instructions stay general. Hosting specifics live outside this repo.

### Hiding the URL is not access control
The frontend has to call the API, so the API URL is always visible in the browser. Security comes from authentication, never from keeping the URL secret.

Ask SERC is an internal tool for approved SERC rehabbers and volunteers, not a public chatbot.

- **Front door:** the app's hostname sits behind an identity-aware proxy. Who can sign in is managed there, not in code.
- **Backend:** every route depends on `require_user` or `require_admin` from `backend/auth.py`, which verifies the proxy's signed JWT (`Cf-Access-Jwt-Assertion`). The backend URL is reachable directly, so this check is what actually protects it. It fails closed if config is missing.
- **Admin:** `GET /api/gaps`, `PATCH /api/gaps/{id}` and the `/admin` page require an email in `ADMIN_EMAILS`.
- Never trust a user id, email or role sent in the request body. Use the verified `User` from the dependency.
- Users can only touch their own sessions and their own feedback.
- Cap `limit` on any list endpoint.
- New endpoints are authenticated by default. `backend/tests/test_auth.py` fails if a route in `main.py` has no auth dependency.
- `ASK_SERC_DEV_AUTH_EMAIL` is a local-dev bypass only; `auth.py` refuses to start with it in production.

### Deploys
A push to `main` deploys the backend straight to production; there is no staging. Do not push to `main` or trigger a deploy. Work on a branch and open a PR for a human to review.

## Architecture

- **Frontend**: React 19 + MUI v7, served by the edge proxy in `edge/`, which also forwards API paths to the backend
- **Backend**: Custom FastAPI agentic loop using `google-genai` (no ADK), packaged as a container
- **Tools**:
  - `search_knowledge_base` — the rescue's Discovery Engine knowledge base (medical, rehab, husbandry, diet, protocols)
  - `google_search` — Gemini grounding for general species info, natural history, identification
- **Generation**: Gemini 3.8 Flash via Vertex AI
- **Data store**: Firestore (sessions, knowledge gaps, feedback)
- **Rescue settings**: everything specific to one rescue lives in `tenants/<name>/`, chosen by `TENANT`
- **Indexing**: a scheduled job syncs Google Drive files to Cloud Storage and registers them in Discovery Engine (native PDF/DOCX parsing) daily

## Key Files

- `backend/main.py` — FastAPI app: agentic loop, all API endpoints, Discovery Engine search
- `tenants/<name>/` — everything specific to one rescue: `tenant.json` (names, region, wording, colors), `persona.md` (the ambassador's persona) and `images/` (logo, avatar). `TENANT` picks the folder; SERC is `tenants/serc/`
- `backend/tenant.py` — loads the tenant folder and builds the system prompt
- `backend/prompt_template.py` — shared instructions and safety rules for every ambassador; `{placeholders}` are filled from `tenant.json`
- `frontend/scripts/load-tenant.js` — runs before `npm start`/`build`/`test`; copies `tenant.json` to `src/tenant.generated.json` and images to `public/tenant/` (both gitignored)
- `frontend/src/services/api.js` — session/run calls + gap tracking
- `functions/main.py` — scheduled job: Drive → Cloud Storage sync + Discovery Engine registration (native parsing)

## API Endpoints

- `POST /apps/{app_name}/users/{user_id}/sessions` — create session (`app_name` is ignored)
- `POST /run` — send message to agent (returns list of events)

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

Backend expects: `GCP_PROJECT_ID`, `DATASTORE_ID`, `GOOGLE_CLOUD_LOCATION`, `GEMINI_MODEL`, `FRONTEND_ORIGIN`

## Deployment

- **Backend**: merging to `main` deploys the container (see `cloudbuild.yaml`).
- **Frontend + API proxy**: `cd edge && npm run deploy`. `API_ORIGIN` is a secret.
- **Access**: configured in the identity-aware proxy; its audience tag and issuer are the `CF_ACCESS_AUD` / `CF_ACCESS_TEAM_DOMAIN` secrets.
- **Sync job**: trigger manually with `?force=true` to re-index all Drive files
- **Model**: set via `GEMINI_MODEL` in `cloudbuild.yaml`
