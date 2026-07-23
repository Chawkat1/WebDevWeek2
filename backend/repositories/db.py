"""Single shared MongoDB instance, split by strict collection ownership with .NET's auth
service -- see the root README's "MongoDB ownership" section for the full rule. FastAPI:
  - owns `chats` exclusively (reads AND writes) -- see chat_repository.py, the only module
    that touches this collection.
  - has READ-ONLY access to `users` (to display name/avatar alongside chat data) -- see
    users_readonly.py, which contains find_one calls and nothing else. Grep that file for
    insert_one/update_one/delete_one to confirm this boundary if it's ever in doubt.

pymongo (sync driver), not motor, to match this codebase's existing pattern of a sync DB layer
invoked via `run_in_threadpool` (same reasoning that applied to SQLAlchemy before this Mongo
migration -- every route already awaits repository calls through a threadpool, so keeping the
driver sync changes nothing about the calling convention at any call site).
"""
import logging

from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import PyMongoError

from backend.core.config import settings

logger = logging.getLogger("backend.mongo")

_client: MongoClient | None = None


def get_client() -> MongoClient:
    global _client
    if _client is None:
        _client = MongoClient(settings.mongo_uri)
    return _client


def get_database() -> Database:
    return get_client()[settings.mongo_db_name]


def get_chats_collection() -> Collection:
    return get_database()["chats"]


def get_feedback_collection() -> Collection:
    """A separate top-level collection (not embedded in a chat document), unlike `sources` --
    feedback is the kind of data that's naturally queried/aggregated across chats (e.g. "show all
    thumbs-down feedback this month"), which would mean scanning every chat document if it were
    buried inside each message subarray instead. Still exclusively FastAPI's, same as `chats`."""
    return get_database()["message_feedback"]


def get_users_collection_readonly() -> Collection:
    """Only users_readonly.py should call this -- see that module's docstring."""
    return get_database()["users"]


def init_db() -> None:
    """Idempotent, safe to call on every startup -- Mongo creates collections lazily on first
    write, this just ensures the indexes FastAPI's own queries depend on exist.

    Also fails loudly and logs exactly which instance was reached: this project's local dev
    setup has a real, confirmed failure mode (see the root README's "MongoDB ownership" section)
    where a native Windows process and a WSL process can each resolve "localhost:<port>" to a
    *different* MongoDB server without either side ever raising an error -- both connections
    succeed, both look correct in isolation, and the two services silently end up looking at two
    different databases. A vague timeout deep inside some unrelated request, discovered only by
    manually cross-referencing `docker ps`/`tasklist`/`netstat` output, is a bad way to find that
    out. Logging the resolved server address and both collections' current document counts at
    startup means a mismatch (e.g. `users` reads back empty right after a login the other service
    just confirmed) is visible immediately, in the very first log lines, on every single restart --
    not something that only surfaces after a confusing debugging session."""
    client = get_client()
    try:
        server_info = client.admin.command("ping")
        address = client.address
    except PyMongoError as exc:
        raise RuntimeError(
            f"Cannot reach MongoDB at {settings.mongo_uri!r} -- refusing to start. "
            f"If this URI ever changes, confirm with the .NET auth service's Mongo:ConnectionString "
            f"that both point at the exact same instance (see root README's ownership section)."
        ) from exc

    chats = get_chats_collection()
    chats.create_index("user_id")
    chats.create_index("created_at")

    feedback = get_feedback_collection()
    feedback.create_index("message_id", unique=True)
    feedback.create_index("chat_id")

    users_seen_readonly = get_users_collection_readonly().estimated_document_count()
    logger.info(
        "Mongo OK: %r -> resolved server %s, db=%r (chats=%d docs, users=%d docs [read-only]). "
        "ping=%s",
        settings.mongo_uri,
        address,
        settings.mongo_db_name,
        chats.estimated_document_count(),
        users_seen_readonly,
        server_info,
    )
