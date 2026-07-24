"""The exclusive owner of the `message_feedback` collection -- see db.py's
get_feedback_collection docstring for why this is a separate top-level collection rather than
embedded on the message (unlike `sources`, which chat_repository.py owns)."""
import uuid
from datetime import datetime, timezone
from typing import Literal

from backend.repositories.db import get_feedback_collection
from backend.repositories.models import FeedbackDoc


def _new_id() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _to_out(doc: FeedbackDoc) -> dict:
    return {
        "message_id": doc["message_id"],
        "rating": doc["rating"],
        "reason": doc.get("reason"),
        "comment": doc.get("comment"),
        "created_at": doc["created_at"],
    }


def submit_feedback(
    message_id: str,
    chat_id: str,
    user_id: str | None,
    rating: Literal["up", "down"],
    reason: str | None,
    comment: str | None,
) -> dict:
    """Upsert on message_id -- rating a message a second time replaces the first rating rather
    than accumulating duplicate feedback documents for the same message."""
    existing = get_feedback_collection().find_one({"message_id": message_id})
    doc: FeedbackDoc = {
        "_id": existing["_id"] if existing else _new_id(),
        "message_id": message_id,
        "chat_id": chat_id,
        "user_id": user_id,
        "rating": rating,
        "reason": reason,
        "comment": comment,
        "created_at": _utcnow(),
    }
    get_feedback_collection().replace_one({"_id": doc["_id"]}, doc, upsert=True)
    return _to_out(doc)


def get_feedback_for_message(message_id: str) -> dict | None:
    doc = get_feedback_collection().find_one({"message_id": message_id})
    return _to_out(doc) if doc else None


def get_feedback_for_chat(chat_id: str) -> dict[str, dict]:
    """Keyed by message_id -- used when loading a whole chat's history (see
    chat_repository.get_chat) so the frontend shows the right already-submitted thumbs state
    after a reload, in one query instead of one lookup per message."""
    cursor = get_feedback_collection().find({"chat_id": chat_id})
    return {doc["message_id"]: _to_out(doc) for doc in cursor}
