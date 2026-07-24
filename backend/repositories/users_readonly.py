"""The ONLY module in FastAPI allowed to touch the `users` collection -- and only to read it.
That collection is owned exclusively by the .NET auth service (see the root README's ownership
rule and db.py's docstring); every function below is a find_one, nothing else. If this file ever
grows an insert_one/update_one/delete_one call, that's a violation of the ownership rule.

_id in `users` is a Mongo ObjectId (.NET's MongoDB.Driver default) -- this is the one place
FastAPI has to know that, purely to parse the string id it already stores on chat documents
(chats.user_id) back into the type Mongo needs for the query.
"""
from bson import ObjectId
from bson.errors import InvalidId

from backend.repositories.db import get_users_collection_readonly


def get_user_public_info(user_id: str) -> dict | None:
    """Display-only fields (name/avatar) for showing alongside chat data -- never anything
    auth-related (no password/token fields exist on this side regardless)."""
    try:
        oid = ObjectId(user_id)
    except InvalidId:
        return None
    doc = get_users_collection_readonly().find_one(
        {"_id": oid}, {"displayName": 1, "avatarUrl": 1, "email": 1}
    )
    if doc is None:
        return None
    return {
        "id": str(doc["_id"]),
        "display_name": doc.get("displayName"),
        "avatar_url": doc.get("avatarUrl"),
        "email": doc.get("email"),
    }
