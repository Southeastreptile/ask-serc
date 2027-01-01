from datetime import datetime, timezone
from unittest.mock import MagicMock

import usage


def test_doc_id_hides_email_and_uses_eastern_day():
    # 03:00 UTC on Jan 2 is still Jan 1 in Virginia.
    doc_id = usage.usage_doc_id("Vol@Example.org", datetime(2027, 1, 2, 3, 0, tzinfo=timezone.utc))
    assert doc_id.startswith("2027-01-01-")
    assert "example" not in doc_id.lower()
    assert doc_id == usage.usage_doc_id("vol@example.org", datetime(2027, 1, 2, 3, 0, tzinfo=timezone.utc))


class _FakeDb:
    """Just enough Firestore for try_count_question."""

    def __init__(self):
        self.docs = {}

    def collection(self, _name):
        return self

    def document(self, doc_id):
        db = self
        ref = MagicMock()

        def get(transaction=None):
            snap = MagicMock()
            snap.exists = doc_id in db.docs
            snap.to_dict.return_value = db.docs.get(doc_id)
            return snap

        ref.get.side_effect = get
        ref.doc_id = doc_id
        return ref

    def transaction(self):
        db = self
        tx = MagicMock()
        tx.set.side_effect = lambda ref, data, merge: db.docs.__setitem__(ref.doc_id, data)
        return tx


def test_limit_is_enforced(monkeypatch):
    monkeypatch.setattr(usage.firestore, "transactional", lambda fn: fn)
    db = _FakeDb()
    results = [usage.try_count_question(db, "vol@example.org", limit=3) for _ in range(5)]
    assert results == [True, True, True, False, False]
    # A different person has their own count.
    assert usage.try_count_question(db, "other@example.org", limit=3) is True
