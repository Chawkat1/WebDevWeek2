import asyncio

import weaviate
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse
from starlette.concurrency import run_in_threadpool

from backend.api.deps import get_db, get_weaviate_client
from backend.rag import bridge
from backend.repositories import chat_repository
from backend.repositories.db import SessionLocal
from backend.schemas.chat import ChatRequest, EditMessageRequest, RegenerateRequest
from backend.services import generation_registry
from backend.services.rag_service import run_generation

router = APIRouter()


@router.get("/health")
async def health():
    return {"status": "ok"}


def _fallback_title(message: str, max_words: int = 6) -> str:
    words = message.split()
    title = " ".join(words[:max_words])
    return title + "..." if len(words) > max_words else title


async def _generate_and_save_title(chat_id: str, message: str) -> None:
    """Runs as a FastAPI BackgroundTask -- after the response has fully sent,
    so it never delays a visible token. Opens its own DB session since the
    request-scoped one (Depends(get_db)) is already closed by the time
    background tasks run."""
    try:
        title = await bridge.generate_title(message)
    except Exception:
        title = _fallback_title(message)

    db = SessionLocal()
    try:
        chat_repository.update_chat_title(db, chat_id, title)
    finally:
        db.close()


def _start_generation(
    client: weaviate.WeaviateClient,
    message_id: str,
    query: str,
    top_k: int,
    model: str,
    reasoning_mode: str,
    history: list[tuple[str, str]] | None = None,
) -> None:
    """Shared by the initial send, regenerate, and edit-and-resubmit flows --
    creates the registry session and fires generation as a detached task
    that outlives this request (see run_generation's own docstring)."""
    generation_registry.create_session(message_id)
    task = asyncio.create_task(
        run_generation(client, message_id, query, top_k, model, reasoning_mode, history)
    )
    generation_registry.set_task(message_id, task)


@router.post("/chat")
async def send_chat_message(
    payload: ChatRequest,
    background_tasks: BackgroundTasks,
    client: weaviate.WeaviateClient = Depends(get_weaviate_client),
    db: Session = Depends(get_db),
):
    """Persists the user message and an empty "generating" assistant
    placeholder, then fires generation as a detached asyncio.Task that is
    NOT awaited here and is not a child of this request's cancel scope --
    it keeps running (and will still persist its result) even if this
    request's connection closes. Returns immediately; the actual answer is
    consumed by subscribing to GET /api/messages/{message_id}/stream."""
    chat = await run_in_threadpool(chat_repository.get_chat, db, payload.chat_id)
    if chat is None:
        raise HTTPException(status_code=404, detail="Chat not found")

    if not chat.messages:
        background_tasks.add_task(_generate_and_save_title, payload.chat_id, payload.message)

    user_message = await run_in_threadpool(
        chat_repository.add_message, db, payload.chat_id, "user", payload.message
    )
    history = await run_in_threadpool(chat_repository.get_history_before, db, payload.chat_id, user_message)
    assistant_message = await run_in_threadpool(
        chat_repository.add_message, db, payload.chat_id, "assistant", "", "generating"
    )

    _start_generation(
        client,
        assistant_message.id,
        payload.message,
        payload.top_k,
        payload.model,
        payload.reasoning_mode,
        [(m.role, m.content) for m in history],
    )

    return {"chat_id": payload.chat_id, "message_id": assistant_message.id}


@router.post("/messages/{message_id}/regenerate")
async def regenerate_message(
    message_id: str,
    payload: RegenerateRequest,
    client: weaviate.WeaviateClient = Depends(get_weaviate_client),
    db: Session = Depends(get_db),
):
    """Re-runs generation for an existing assistant message under the same
    id, so the frontend just re-subscribes to the same stream URL."""
    message = await run_in_threadpool(chat_repository.get_message, db, message_id)
    if message is None or message.role != "assistant":
        raise HTTPException(status_code=404, detail="Message not found")

    user_message = await run_in_threadpool(
        chat_repository.get_preceding_user_message, db, message.chat_id, message_id
    )
    if user_message is None:
        raise HTTPException(status_code=400, detail="No preceding question to regenerate from")

    history = await run_in_threadpool(chat_repository.get_history_before, db, message.chat_id, user_message)
    await run_in_threadpool(chat_repository.reset_message_for_regeneration, db, message_id)
    _start_generation(
        client,
        message_id,
        user_message.content,
        payload.top_k,
        payload.model,
        payload.reasoning_mode,
        [(m.role, m.content) for m in history],
    )

    return {"message_id": message_id}


@router.put("/messages/{message_id}")
async def edit_message(
    message_id: str,
    payload: EditMessageRequest,
    client: weaviate.WeaviateClient = Depends(get_weaviate_client),
    db: Session = Depends(get_db),
):
    """Edits a user message, discards everything that followed it in the
    chat (no multi-turn context is threaded into the LLM prompt today, so
    this only affects what's stored/shown), and starts a fresh answer under
    a new assistant message id."""
    message = await run_in_threadpool(chat_repository.get_message, db, message_id)
    if message is None or message.role != "user":
        raise HTTPException(status_code=404, detail="Message not found")

    history = await run_in_threadpool(chat_repository.get_history_before, db, message.chat_id, message)
    await run_in_threadpool(chat_repository.update_message_content, db, message_id, payload.content)
    await run_in_threadpool(chat_repository.delete_messages_after, db, message.chat_id, message_id)

    assistant_message = await run_in_threadpool(
        chat_repository.add_message, db, message.chat_id, "assistant", "", "generating"
    )
    _start_generation(
        client,
        assistant_message.id,
        payload.content,
        payload.top_k,
        payload.model,
        payload.reasoning_mode,
        [(m.role, m.content) for m in history],
    )

    return {"chat_id": message.chat_id, "message_id": assistant_message.id}


@router.post("/messages/{message_id}/stop", status_code=204)
async def stop_generation(message_id: str):
    generation_registry.cancel(message_id)


@router.get("/messages/{message_id}/stream")
async def stream_message(message_id: str, db: Session = Depends(get_db)):
    """Pure subscriber -- never triggers generation itself. Replays whatever
    an in-memory generation_registry session already has (catch-up for a
    reconnect), then live-streams anything new until done. If there's no
    in-memory session at all (already cleaned up, or a fresh page load long
    after completion), falls back to the persisted message so a stale
    reconnect still shows the full answer instead of hanging."""
    if not generation_registry.has_session(message_id):
        message = await run_in_threadpool(chat_repository.get_message, db, message_id)
        if message is None:
            raise HTTPException(status_code=404, detail="Message not found")

        async def replay_persisted():
            if message.status == "error":
                yield {"event": "error", "data": message.content or "Generation failed."}
            else:
                yield {"event": "token", "data": message.content}
            yield {"event": "done", "data": ""}

        return EventSourceResponse(replay_persisted())

    async def event_generator():
        try:
            async for event_name, data in generation_registry.subscribe(message_id):
                yield {"event": event_name, "data": data}
            yield {"event": "done", "data": ""}
        except Exception as exc:
            yield {"event": "error", "data": str(exc)}

    return EventSourceResponse(event_generator())
