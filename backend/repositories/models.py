"""Document shapes for the `chats` collection (FastAPI-owned -- see db.py). No ORM here: Mongo
documents are plain dicts, these TypedDicts exist purely so chat_repository.py's callers and
readers have something to check field names against, not because anything enforces them at
runtime (Pydantic in schemas/chat.py is what actually validates outgoing API responses).

    chats
      _id: str            -- chat id (uuid4 hex, unchanged from the pre-Mongo SQLite schema)
      user_id: str | None  -- plain reference to the .NET-owned `users` collection's _id
                              (that collection's _id is a Mongo ObjectId; stored here as its
                              hex string -- FastAPI never constructs/parses an ObjectId itself,
                              it only stores and compares this as an opaque string)
      title: str | None
      created_at: datetime
      messages: list[MessageDoc]   -- embedded, not a separate collection: messages are only
                                       ever read/written in the context of their owning chat,
                                       and are not referenced from anywhere else, so embedding
                                       is the idiomatic Mongo modeling choice here (this is not
                                       the "don't embed" rule from the architecture doc, which
                                       is specifically about not embedding *user* documents
                                       inside chats or chat arrays inside *users*)

    MessageDoc (embedded, not its own _id-bearing top-level document)
      id: str              -- uuid4 hex, unchanged from the pre-Mongo id field
      role: "user" | "assistant"
      content: str
      created_at: datetime
      status: "generating" | "complete" | "error"
      sources: list[SourceDoc] | None  -- only ever set on assistant messages answered in RAG
                                           mode (see rag_service.py); absent/None for user
                                           messages and fallback-mode answers. Added so the
                                           Sources panel/inline citations survive a reload --
                                           previously this only ever existed transiently in the
                                           SSE stream (generation_registry), never written here,
                                           so GET /chats/{id} silently lost it for every message.
      versions: list[VersionDoc] | None  -- every SUPERSEDED (replaced by a later regeneration)
                                             version of this answer, oldest first -- NOT
                                             including the current one, which is always this
                                             message's own top-level content/status/sources.
                                             Absent/None for a message never regenerated (the
                                             common case stays exactly as cheap as before this
                                             feature). "Total version count" for display is
                                             therefore len(versions or []) + 1.

    VersionDoc (embedded within a MessageDoc's versions array -- a frozen snapshot, never
    mutated once archived)
      content: str
      status: "complete" | "error"  -- never "generating": only ever archived once finalized
      sources: list[SourceDoc] | None
      created_at: datetime  -- when this version was superseded (archived), not originally
                                generated -- this codebase doesn't track a separate
                                generation-start timestamp per version, and "roughly when this
                                was the active answer" is enough for what this is used for
                                (a version list has nothing else to sort or label by yet).

    SourceDoc (embedded within a MessageDoc, same shape as the one already sent over SSE --
    see backend/rag/bridge.py's SourceChunk dataclass, which this mirrors field-for-field)
      chunk_id: int
      section: str
      page: int | None
      block_type: str
      snippet: str

    message_feedback -- a separate top-level collection, NOT embedded in a chat document (see
    db.py's get_feedback_collection docstring for why). One document per message that's ever
    been rated; a second rating on the same message overwrites (upsert on message_id) rather
    than appending a new document.
      _id: str            -- uuid4 hex, same id shape as everything else in this codebase
      message_id: str      -- which assistant message this rates (unique -- one feedback per message)
      chat_id: str          -- denormalized from the message for chat_id-scoped queries without a join
      user_id: str | None   -- who submitted it (plain reference, same convention as chats.user_id)
      rating: "up" | "down"
      reason: str | None    -- required by the frontend for a "down" rating, never sent for "up"
      comment: str | None   -- always optional
      created_at: datetime
"""
from datetime import datetime
from typing import Literal, TypedDict


class SourceDoc(TypedDict):
    chunk_id: int
    section: str
    page: int | None
    block_type: str
    snippet: str


class VersionDoc(TypedDict):
    content: str
    status: Literal["complete", "error"]
    sources: list[SourceDoc] | None
    created_at: datetime


class MessageDoc(TypedDict):
    id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    status: Literal["generating", "complete", "error"]
    sources: list[SourceDoc] | None
    versions: list[VersionDoc] | None


class ChatDoc(TypedDict):
    _id: str
    user_id: str | None
    title: str | None
    created_at: datetime
    messages: list[MessageDoc]


class FeedbackDoc(TypedDict):
    _id: str
    message_id: str
    chat_id: str
    user_id: str | None
    rating: Literal["up", "down"]
    reason: str | None
    comment: str | None
    created_at: datetime
