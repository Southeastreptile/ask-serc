import logging
import uuid
from datetime import datetime, timezone

from google.cloud import firestore

import config

logger = logging.getLogger(__name__)

_db: firestore.Client | None = None


def _get_db() -> firestore.Client:
    global _db
    if _db is None:
        credentials = config.get_credentials()
        _db = firestore.Client(
            project=config.GCP_PROJECT_ID,
            credentials=credentials,
        )
    return _db


def log_gap(
    session_id: str,
    question: str,
    was_answered: bool,
    bot_response: str,
    source_titles: list[str],
) -> str:
    db = _get_db()
    gap_id = uuid.uuid4().hex
    db.collection("knowledge_gaps").document(gap_id).set({
        "session_id": session_id,
        "question": question,
        "timestamp": datetime.now(timezone.utc),
        "was_answered": was_answered,
        "bot_response": bot_response,
        "sources": source_titles,
        "user_feedback": None,
        "flagged": False,
        "volunteer_notes": None,
        "reviewed": False,
        "reviewed_by": None,
        "reviewed_at": None,
    })
    return gap_id


def submit_feedback(
    message_id: str,
    feedback: str,
    notes: str | None = None,
) -> None:
    db = _get_db()
    ref = db.collection("knowledge_gaps").document(message_id)
    update: dict = {"user_feedback": feedback}
    if feedback == "negative":
        update["flagged"] = True
    if notes:
        update["volunteer_notes"] = notes
    ref.update(update)


def list_gaps(
    reviewed: bool | None = None,
    flagged: bool | None = None,
    was_answered: bool | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    db = _get_db()
    query = db.collection("knowledge_gaps").order_by(
        "timestamp", direction=firestore.Query.DESCENDING
    )

    if reviewed is not None:
        query = query.where(filter=firestore.FieldFilter("reviewed", "==", reviewed))
    if flagged is not None:
        query = query.where(filter=firestore.FieldFilter("flagged", "==", flagged))
    if was_answered is not None:
        query = query.where(filter=firestore.FieldFilter("was_answered", "==", was_answered))

    query = query.offset(offset).limit(limit)
    docs = query.stream()

    results = []
    for doc in docs:
        data = doc.to_dict()
        data["id"] = doc.id
        results.append(data)
    return results


def update_gap(gap_id: str, updates: dict) -> None:
    db = _get_db()
    ref = db.collection("knowledge_gaps").document(gap_id)
    if "reviewed" in updates and updates["reviewed"]:
        updates["reviewed_at"] = datetime.now(timezone.utc)
    ref.update(updates)
