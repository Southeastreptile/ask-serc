"""Ask SERC — ADK api_server with custom gap-tracking endpoints."""

import json
import logging
import os
import tempfile
import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from dotenv import load_dotenv

load_dotenv()

# --- Bootstrap credentials before any Google SDK imports -----------------

_sa_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
if _sa_json and not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
    _tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
    _tmp.write(_sa_json)
    _tmp.close()
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = _tmp.name

os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
os.environ.setdefault(
    "GOOGLE_CLOUD_PROJECT", os.environ.get("GCP_PROJECT_ID", "ask-serc")
)
os.environ.setdefault("GOOGLE_CLOUD_LOCATION", "us-central1")

# --- Now safe to import Google / ADK / FastAPI ---------------------------

from google.adk.cli.fast_api import get_fast_api_app  # noqa: E402
from google.cloud import firestore  # noqa: E402
from google.oauth2 import service_account  # noqa: E402
from pydantic import BaseModel  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

# --- Build ADK app -------------------------------------------------------

_origins = [
    o.strip()
    for o in os.environ.get("FRONTEND_ORIGIN", "http://localhost:3000").split(",")
    if o.strip()
]

AGENTS_DIR = os.path.join(os.path.dirname(__file__), "agents")

app = get_fast_api_app(
    agents_dir=AGENTS_DIR,
    web=False,
    allow_origins=_origins,
)

# --- Firestore client for gap tracking -----------------------------------

GCP_PROJECT_ID = os.environ.get("GCP_PROJECT_ID", "ask-serc")

_db: firestore.Client | None = None


def _get_db() -> firestore.Client:
    global _db
    if _db is None:
        creds = None
        if _sa_json:
            info = json.loads(_sa_json)
            creds = service_account.Credentials.from_service_account_info(info)
        _db = firestore.Client(project=GCP_PROJECT_ID, credentials=creds)
    return _db


# --- Pydantic models for custom endpoints --------------------------------


class TrackGapRequest(BaseModel):
    session_id: str
    question: str
    response: str
    was_answered: bool


class FeedbackRequest(BaseModel):
    message_id: str
    feedback: Literal["positive", "negative"]
    notes: str | None = None


class GapUpdateRequest(BaseModel):
    reviewed: bool | None = None
    reviewed_by: str | None = None
    volunteer_notes: str | None = None


# --- Custom endpoints (gap tracking, feedback, admin) --------------------


@app.post("/api/track-gap")
async def track_gap(req: TrackGapRequest) -> dict:
    """Log a knowledge gap after each chat exchange."""
    db = _get_db()
    gap_id = uuid.uuid4().hex
    db.collection("knowledge_gaps").document(gap_id).set(
        {
            "session_id": req.session_id,
            "question": req.question,
            "timestamp": datetime.now(timezone.utc),
            "was_answered": req.was_answered,
            "bot_response": req.response,
            "sources": [],
            "user_feedback": None,
            "flagged": False,
            "volunteer_notes": None,
            "reviewed": False,
            "reviewed_by": None,
            "reviewed_at": None,
        }
    )
    return {"gap_id": gap_id}


@app.post("/api/feedback")
async def feedback(req: FeedbackRequest) -> dict:
    """Record user feedback (thumbs up/down) on a response."""
    db = _get_db()
    ref = db.collection("knowledge_gaps").document(req.message_id)
    update: dict = {"user_feedback": req.feedback}
    if req.feedback == "negative":
        update["flagged"] = True
    if req.notes:
        update["volunteer_notes"] = req.notes
    ref.update(update)
    return {"status": "ok"}


@app.get("/api/gaps")
async def list_gaps(
    reviewed: bool | None = None,
    flagged: bool | None = None,
    was_answered: bool | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    """List knowledge gap records for admin review."""
    db = _get_db()
    query = db.collection("knowledge_gaps").order_by(
        "timestamp", direction=firestore.Query.DESCENDING
    )
    if reviewed is not None:
        query = query.where(filter=firestore.FieldFilter("reviewed", "==", reviewed))
    if flagged is not None:
        query = query.where(filter=firestore.FieldFilter("flagged", "==", flagged))
    if was_answered is not None:
        query = query.where(
            filter=firestore.FieldFilter("was_answered", "==", was_answered)
        )
    query = query.offset(offset).limit(limit)
    results = []
    for doc in query.stream():
        data = doc.to_dict()
        data["id"] = doc.id
        results.append(data)
    return results


@app.patch("/api/gaps/{gap_id}")
async def update_gap(gap_id: str, req: GapUpdateRequest) -> dict:
    """Update a knowledge gap record (mark reviewed, add notes)."""
    db = _get_db()
    updates = req.model_dump(exclude_none=True)
    if updates:
        if "reviewed" in updates and updates["reviewed"]:
            updates["reviewed_at"] = datetime.now(timezone.utc)
        db.collection("knowledge_gaps").document(gap_id).update(updates)
    return {"status": "ok"}


# --- Run -----------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
