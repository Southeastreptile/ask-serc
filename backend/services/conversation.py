import logging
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


def get_conversation(session_id: str) -> list[dict]:
    db = _get_db()
    doc = db.collection("conversations").document(session_id).get()
    if not doc.exists:
        return []
    data = doc.to_dict()
    messages = data.get("messages", [])
    return messages[-config.MAX_CONVERSATION_TURNS * 2 :]


def save_message(session_id: str, role: str, content: str) -> None:
    db = _get_db()
    ref = db.collection("conversations").document(session_id)
    message = {
        "role": role,
        "content": content,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    ref.set(
        {
            "updated_at": firestore.SERVER_TIMESTAMP,
            "messages": firestore.ArrayUnion([message]),
        },
        merge=True,
    )
