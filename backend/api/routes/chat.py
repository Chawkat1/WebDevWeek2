import weaviate
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse
from starlette.concurrency import run_in_threadpool

from backend.api.deps import get_db, get_weaviate_client
from backend.repositories import chat_repository
from backend.schemas.chat import ChatRequest
from backend.services.rag_service import stream_answer

router = APIRouter()


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    client: weaviate.WeaviateClient = Depends(get_weaviate_client),
    db: Session = Depends(get_db),
):
    chat = await run_in_threadpool(chat_repository.get_chat, db, payload.chat_id)
    if chat is None:
        raise HTTPException(status_code=404, detail="Chat not found")

    async def event_generator():
        try:
            async for event_name, data in stream_answer(
                client, db, payload.chat_id, payload.message, payload.top_k, payload.model
            ):
                yield {"event": event_name, "data": data}
            yield {"event": "done", "data": ""}
        except Exception as exc:
            yield {"event": "error", "data": str(exc)}

    return EventSourceResponse(event_generator())
