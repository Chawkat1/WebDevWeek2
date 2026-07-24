"""Verifies (never issues) the .NET auth service's JWTs. Shared-secret HS256 was chosen over
RS256/JWKS for this phase -- see the root README's "JWT verification" section for the tradeoff;
short version: one shared secret in both services' env files is simpler to stand up and verify
in one pass than hosting/caching a JWKS endpoint, and is an explicitly offered option in the
architecture spec.

This is a plain FastAPI dependency, not ASGI middleware -- it runs once, before the route body
(or the SSE generator) starts, and never touches the response body/stream. That's deliberate:
middleware that wraps the whole request/response cycle is exactly the kind of thing that can
accidentally buffer a streaming response, and this must not (see chat.py's /stream endpoint and
the SSE-integrity requirement in the architecture doc).
"""
from typing import NamedTuple

import jwt
from fastapi import Header, HTTPException

from backend.core.config import settings


class CurrentUser(NamedTuple):
    user_id: str
    email: str | None


def _decode(token: str) -> dict:
    try:
        return jwt.decode(
            token,
            settings.jwt_signing_secret,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        # Covers bad signature, malformed token, wrong issuer, missing required claims --
        # deliberately one generic 401 for all of these rather than distinguishing them, so a
        # tampered token doesn't leak which specific check it failed.
        raise HTTPException(status_code=401, detail="Invalid token")


async def get_current_user(authorization: str | None = Header(default=None)) -> CurrentUser:
    """FastAPI dependency -- `Depends(get_current_user)` on any route that must be tied to a
    logged-in user. Missing header, malformed header, expired token, or bad signature all reject
    with a clean 401 before any route/repository code runs -- no partial processing."""
    if authorization is None or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or malformed Authorization header")
    token = authorization.removeprefix("Bearer ").strip()
    payload = _decode(token)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Token missing subject claim")
    return CurrentUser(user_id=user_id, email=payload.get("email"))


async def get_current_user_id(authorization: str | None = Header(default=None)) -> str:
    """Thin wrapper for routes that only need the id, not the full CurrentUser."""
    user = await get_current_user(authorization)
    return user.user_id
