"""Per-person daily question limit, so one person (or a broken script) can't run up the bill.

Counts live in Firestore under usage/{day}-{hash of email}. The email itself is not
stored. The day rolls over at midnight Eastern time, and counts are deleted after 3 days.
"""

import hashlib
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from google.cloud import firestore

DAILY_LIMIT = int(os.environ.get("DAILY_QUESTION_LIMIT", "100"))
_TZ = ZoneInfo("America/New_York")


def usage_doc_id(email: str, now: datetime | None = None) -> str:
    day = (now or datetime.now(_TZ)).astimezone(_TZ).strftime("%Y-%m-%d")
    digest = hashlib.sha256(email.lower().encode()).hexdigest()[:24]
    return f"{day}-{digest}"


def try_count_question(db: firestore.Client, email: str, limit: int = DAILY_LIMIT) -> bool:
    """Count one question for this person today. False if they're already at the limit."""
    ref = db.collection("usage").document(usage_doc_id(email))
    transaction = db.transaction()

    @firestore.transactional
    def _count(tx) -> bool:
        snap = ref.get(transaction=tx)
        count = (snap.to_dict() or {}).get("count", 0) if snap.exists else 0
        if count >= limit:
            return False
        tx.set(ref, {
            "count": count + 1,
            "updated_at": firestore.SERVER_TIMESTAMP,
            "expire_at": datetime.now(_TZ) + timedelta(days=3),
        }, merge=True)
        return True

    return _count(transaction)
