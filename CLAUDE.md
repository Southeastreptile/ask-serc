# Ask SERC

RAG chatbot for Southeastern Reptile Conservation (SERC), voiced as "Susie" the box turtle ambassador. Uses a custom agentic loop with `google-genai` directly — no ADK dependency.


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
- **Backend**: Custom FastAPI agentic loop using `google-genai`, packaged as a container
- **Agentic loop**: `backend/main.py` runs the loop directly — calls Gemini, handles tool calls, executes tools, feeds results back, loops until final answer
- **Tools**:
  - `search_knowledge_base` — custom function calling Discovery Engine REST API. Runs two searches in parallel: document mode (top 3 `.txt`/`.md` hits, i.e. SOPs, are downloaded in full from GCS because standard-edition snippets truncate) and chunk mode (`searchResultMode: CHUNKS`, relevant passages from any file type incl. PDF/DOCX/PPTX). Results are merged and de-duplicated by document. Requires the backend's identity to have read access to the knowledge-base bucket.
  - `google_search` — Gemini built-in grounding tool (passed as `types.Tool(google_search=types.GoogleSearch())`)
- **Generation**: Gemini 3.8 Flash via Vertex AI (`GEMINI_MODEL=gemini-3.8-flash`, `GOOGLE_CLOUD_LOCATION=global`)
- **Sessions**: Firestore (`sessions/{session_id}` with `history` array — last 20 turns)
- **Data store**: Firestore (knowledge gaps, feedback)
- **Indexing**: a scheduled job syncs Google Drive files to Cloud Storage and registers them in Discovery Engine (native PDF/DOCX parsing) daily. The job runs as its own service account, which the rescue shares its Drive folder with as a Viewer; no keys or domain-wide delegation. Copies are stored by Drive file ID. Conversations auto-delete 30 days after the last message and knowledge gaps after a year (Firestore TTL on `expire_at`)

## Key Files

- `backend/main.py` — FastAPI app: agentic loop (`_run_loop`), all API endpoints, Discovery Engine search function
- `tenants/<name>/` — everything specific to one rescue: `tenant.json` (names, region, wording, colors), `persona.md` (the ambassador's persona) and `images/` (logo, avatar). `TENANT` picks the folder; SERC is `tenants/serc/`
- `backend/tenant.py` — loads the tenant folder and builds the system prompt
- `backend/prompt_template.py` — shared instructions and safety rules for every ambassador; `{placeholders}` are filled from `tenant.json`
- `frontend/scripts/load-tenant.js` — runs before `npm start`/`build`/`test`; copies `tenant.json` to `src/tenant.generated.json` and images to `public/tenant/` (both gitignored)
- `frontend/src/services/api.js` — Session creation, `/run` calls, source extraction, gap tracking
- `functions/main.py` — scheduled job: Drive → Cloud Storage sync + Discovery Engine registration

## API Endpoints

- `POST /apps/{app_name}/users/{user_id}/sessions` — create session (returns `{id}`; `app_name` is ignored)
- `POST /run` — run one agent turn (returns list of events with `content.parts[].text` and optional `grounding_metadata`)
- `POST /api/track-gap` — log knowledge gap after each exchange
- `POST /api/feedback` — thumbs up/down on a response
- `GET /api/gaps` — list gaps for admin review (admin, `limit` ≤ 100)
- `PATCH /api/gaps/{gap_id}` — mark gap as reviewed, add notes (admin)
- `GET /api/me` — current user's email and `is_admin`

All endpoints require a valid access JWT. `/api/gaps*` also require admin.

## Agentic Loop

```
_run_loop(history, user_message):
  1. Convert history to genai Content objects
  2. Call Gemini (model + system prompt + tools)
  3. If response has function_calls:
       - Execute each (search_knowledge_base or unknown)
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
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env  # fill in values; set ASK_SERC_DEV_AUTH_EMAIL=you@example.org to skip Access locally
python main.py
pytest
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

Backend expects: `TENANT` (default `serc`), `CF_ACCESS_TEAM_DOMAIN`, `CF_ACCESS_AUD`, `ADMIN_EMAILS`, `GCP_PROJECT_ID`, `DATASTORE_ID`, `GOOGLE_CLOUD_LOCATION`, `GEMINI_MODEL`, `FRONTEND_ORIGIN`, `GEMINI_THINKING_LEVEL` (optional, default `LOW`; `MEDIUM`/`HIGH` = slower but deeper reasoning)

## Deployment

- **Backend**: merging to `main` deploys the container (see `cloudbuild.yaml`).
- **Frontend + API proxy**: `cd edge && npm run deploy`. `API_ORIGIN` is a secret.
- **Access**: configured in the identity-aware proxy; its audience tag and issuer are the `CF_ACCESS_AUD` / `CF_ACCESS_TEAM_DOMAIN` secrets.
- **Sync job**: trigger manually with `?force=true` to re-index all Drive files
- **Model**: set via `GEMINI_MODEL` in `cloudbuild.yaml`
