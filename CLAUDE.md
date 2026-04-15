# Ask SERC

Public-facing RAG chatbot for Southeastern Reptile Conservation (SERC), voiced as "Susie" the box turtle ambassador.

## Architecture

- **Frontend**: React 19 + MUI v7, deployed to Firebase Hosting
- **Backend**: FastAPI (Python 3.12), deployed to Cloud Run (us-east4)
- **RAG**: Vertex AI Search (Discovery Engine) with Google Drive connector
- **Generation**: Gemini 1.5 Flash via Vertex AI
- **Data store**: Firestore (conversations, knowledge gaps)
- **Indexing**: Cloud Scheduler + Cloud Function triggers daily re-crawl of Drive folder

## Development

### Backend
```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # fill in values
uvicorn main:app --reload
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

Backend expects: `GCP_PROJECT_ID`, `VERTEX_SEARCH_DATA_STORE_ID`, `FRONTEND_ORIGIN`, `GOOGLE_SERVICE_ACCOUNT_JSON`
