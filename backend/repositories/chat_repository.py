"""The exclusive owner of the `chats` collection -- see db.py and the root README's ownership
rule. Every read/write against `chats` goes through this module and nothing else; this file
contains zero access to the `users` collection (that's users_readonly.py's job, deliberately
kept separate so a `grep insert_one\\|update_one\\|delete_one` here always returns nothing --
that grep is exactly what the architecture's verification checklist asks for).

Documents embed their messages array (see models.py's docstring for why) and use plain `_id`/
`id` string values throughout, matching the pre-Mongo SQLite schema's id shapes exactly -- no
ObjectId anywhere in this file, so nothing above this layer (routes, schemas, the frontend) had
to change its notion of what a chat/message id looks like.
"""
import uuid
from datetime import datetime, timezone

from backend.repositories import feedback_repository
from backend.repositories.db import get_chats_collection
from backend.repositories.models import ChatDoc, MessageDoc


def _new_id() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _to_summary(doc: ChatDoc) -> dict:
    return {"id": doc["_id"], "user_id": doc.get("user_id"), "title": doc.get("title"), "created_at": doc["created_at"]}


def _to_detail(doc: ChatDoc) -> dict:
    # Enrich each message with its feedback state (one query for the whole chat, not one per
    # message) so the thumbs up/down UI shows the right already-submitted state after a reload
    # instead of resetting to blank every time -- same reasoning as sources, see that field's
    # comment on MessageDoc.
    feedback_by_message = feedback_repository.get_feedback_for_chat(doc["_id"])
    messages = [{**m, "feedback": feedback_by_message.get(m["id"])} for m in doc.get("messages", [])]
    return {**_to_summary(doc), "messages": messages}


def create_chat(user_id: str | None, title: str | None = None) -> dict:
    doc: ChatDoc = {
        "_id": _new_id(),
        "user_id": user_id,
        "title": title,
        "created_at": _utcnow(),
        "messages": [],
    }
    get_chats_collection().insert_one(doc)
    return _to_summary(doc)


def list_chats(user_id: str) -> list[dict]:
    cursor = get_chats_collection().find({"user_id": user_id}).sort("created_at", -1)
    return [_to_summary(doc) for doc in cursor]


def get_chat(chat_id: str, user_id: str) -> dict | None:
    doc = get_chats_collection().find_one({"_id": chat_id, "user_id": user_id})
    if doc is None:
        return None
    return _to_detail(doc)


def delete_chat(chat_id: str, user_id: str) -> bool:
    result = get_chats_collection().delete_one({"_id": chat_id, "user_id": user_id})
    return result.deleted_count > 0


def add_message(chat_id: str, role: str, content: str, status: str = "complete") -> dict:
    message: MessageDoc = {
        "id": _new_id(),
        "role": role,  # type: ignore[typeddict-item]
        "content": content,
        "created_at": _utcnow(),
        "status": status,  # type: ignore[typeddict-item]
    }
    get_chats_collection().update_one({"_id": chat_id}, {"$push": {"messages": message}})
    return dict(message)


def get_message(message_id: str) -> dict | None:
    doc = get_chats_collection().find_one(
        {"messages.id": message_id}, {"messages.$": 1}
    )
    if doc is None or not doc.get("messages"):
        return None
    message = dict(doc["messages"][0])
    message["chat_id"] = doc["_id"]
    return message


def finalize_message(
    message_id: str, content: str, status: str = "complete", sources: list[dict] | None = None
) -> None:
    """`sources` is only ever passed by a RAG-mode generation (see rag_service.py) -- omitted
    (None) for a fallback-mode answer or a user message, in which case the field is simply left
    unset rather than written as an empty list, so `MessageOut.sources` reads as null/absent
    for those, matching "this message genuinely has no sources" rather than implying an empty
    RAG lookup happened.

    No `versions` bookkeeping here, deliberately -- the version being superseded by *this*
    generation was already archived (using the content it had at that moment) by
    reset_message_for_regeneration before this generation even started. This function only ever
    writes the message's current/top-level answer, exactly as it did before version history
    existed."""
    update: dict = {"messages.$.content": content, "messages.$.status": status}
    if sources is not None:
        update["messages.$.sources"] = sources
    get_chats_collection().update_one({"messages.id": message_id}, {"$set": update})


def update_chat_title(chat_id: str, title: str) -> None:
    get_chats_collection().update_one({"_id": chat_id}, {"$set": {"title": title}})


def reset_message_for_regeneration(message_id: str) -> dict | None:
    """Archives the current answer into `versions` (see models.py's MessageDoc docstring) before
    clearing content/status/sources for the new generation -- "regenerate" now means create a
    new version, not silently overwrite the old one. The first regeneration of a message seeds a
    fresh `versions` array with just this one archived entry; each later regeneration appends
    another, so the array only ever grows, never gets pruned or overwritten in place.

    A prior attempt that itself ended in "error" (e.g. a transient upstream 503) has no real
    content worth keeping -- archiving it would occupy a version slot with a blank entry the user
    can cycle to and see nothing. Only a previously-"complete" answer gets archived; an errored
    attempt is discarded outright and this call behaves like a plain retry."""
    existing = get_message(message_id)
    if existing is None:
        return None

    if existing.get("status") != "complete":
        get_chats_collection().update_one(
            {"messages.id": message_id},
            {"$set": {
                "messages.$.content": "",
                "messages.$.status": "generating",
                "messages.$.sources": [],
            }},
        )
        return get_message(message_id)

    archived_version = {
        "content": existing.get("content", ""),
        "status": existing.get("status", "complete"),
        "sources": existing.get("sources"),
        "created_at": _utcnow(),
    }
    versions = (existing.get("versions") or []) + [archived_version]

    get_chats_collection().update_one(
        {"messages.id": message_id},
        {
            "$set": {
                "messages.$.content": "",
                "messages.$.status": "generating",
                "messages.$.sources": [],
                "messages.$.versions": versions,
            }
        },
    )
    return get_message(message_id)


def update_message_content(message_id: str, content: str) -> dict | None:
    get_chats_collection().update_one(
        {"messages.id": message_id}, {"$set": {"messages.$.content": content}}
    )
    return get_message(message_id)


def delete_messages_after(chat_id: str, message_id: str) -> None:
    doc = get_chats_collection().find_one({"_id": chat_id}, {"messages": 1})
    if doc is None:
        return
    messages = doc.get("messages", [])
    anchor = next((m for m in messages if m["id"] == message_id), None)
    if anchor is None:
        return
    kept = [m for m in messages if m["created_at"] <= anchor["created_at"]]
    get_chats_collection().update_one({"_id": chat_id}, {"$set": {"messages": kept}})


def get_preceding_user_message(chat_id: str, assistant_message_id: str) -> dict | None:
    doc = get_chats_collection().find_one({"_id": chat_id}, {"messages": 1})
    if doc is None:
        return None
    messages = doc.get("messages", [])
    idx = next((i for i, m in enumerate(messages) if m["id"] == assistant_message_id), None)
    if idx is None:
        return None
    for m in reversed(messages[:idx]):
        if m["role"] == "user":
            return dict(m)
    return None


def get_history_before(chat_id: str, before_message_id: str, limit: int = 12) -> list[dict]:
    """Prior turns strictly before `before_message_id` (the message this generation is
    answering), oldest first, capped at `limit` -- threaded into the LLM's messages array so
    conversational follow-ups (e.g. "explain more") have real context to work from. The
    embedded messages array is already in chronological order (always appended via add_message),
    so "everything before this id's index" is equivalent to the old SQLite version's
    "everything with an earlier created_at"."""
    doc = get_chats_collection().find_one({"_id": chat_id}, {"messages": 1})
    if doc is None:
        return []
    messages = doc.get("messages", [])
    idx = next((i for i, m in enumerate(messages) if m["id"] == before_message_id), len(messages))
    return [dict(m) for m in messages[max(0, idx - limit):idx]]
