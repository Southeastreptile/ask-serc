# Ask SERC

A RAG chatbot for [Southeastern Reptile Conservation](https://southeastreptile.org) (SERC), a 501(c)(3) wildlife rehabilitation nonprofit in Norfolk, Virginia. The chatbot is voiced as **Susie**, one of SERC's ambassador Eastern Box Turtles, and helps volunteers and wildlife rehabilitators find information about husbandry, wound care, enclosure setup, and rehabilitation protocols.

**Live at [ask-serc.example.org](https://ask-serc.example.org)**

## Architecture

- **Frontend** — React 19 + MUI v7 on Firebase Hosting
- **Backend** — FastAPI (Python 3.12) on Cloud Run (us-east4)
- **RAG** — Vertex AI Search (Discovery Engine) with Cloud Storage data store
- **Generation** — Gemini 1.5 Flash via Vertex AI
- **Database** — Firestore (conversations, knowledge gaps)
- **Sync** — Cloud Function syncs Google Drive folder to Cloud Storage daily

## How It Works

1. Volunteers add educational documents to a shared Google Drive folder
2. A Cloud Function syncs Drive files to Cloud Storage on a schedule
3. Discovery Engine indexes the documents for retrieval
4. When a user asks a question, the backend retrieves relevant context and generates an answer using Gemini with the Susie persona
5. Unanswered questions are logged as knowledge gaps for review at `/admin`

## Development

### Backend
```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # fill in real values
uvicorn main:app --reload
```

### Frontend
```bash
cd frontend
npm install
npm start
```

## Environment Variables

Backend (`.env` or Secret Manager):

| Variable | Description |
|----------|-------------|
| `GCP_PROJECT_ID` | GCP project ID |
| `VERTEX_SEARCH_DATA_STORE_ID` | Discovery Engine data store ID |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | Service account key JSON |
| `FRONTEND_ORIGIN` | Allowed CORS origins |

## Deployment

Push-triggered via Cloud Build (`cloudbuild.yaml`): builds Docker image, deploys to Cloud Run, builds React app, deploys to Firebase Hosting.
