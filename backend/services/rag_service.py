from typing import AsyncIterator

import weaviate
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend.rag import bridge
from backend.repositories import chat_repository

NO_EVIDENCE_MESSAGE = (
    "NO RELEVANT EVIDENCE: retrieval found nothing sufficiently relevant to this question in the corpus."
)


async def stream_answer(
    client: weaviate.WeaviateClient,
    db: Session,
    chat_id: str,
    query: str,
    top_k: int = 5,
    model: str = "qwen",
) -> AsyncIterator[str]:
    """RAG orchestration: persist the user message, retrieve (threadpooled --
    sync/GPU-bound), stream the generated answer token-by-token (Qwen via
    Ollama or Gemini, per `model`), then persist the full assistant answer
    once streaming completes."""
    await run_in_threadpool(chat_repository.add_message, db, chat_id, "user", query)

    context = await run_in_threadpool(bridge.retrieve_context, client, query, top_k)
    if context is None:
        await run_in_threadpool(chat_repository.add_message, db, chat_id, "assistant", NO_EVIDENCE_MESSAGE)
        yield NO_EVIDENCE_MESSAGE
        return

    generate_stream = bridge.generate_stream_gemini if model == "gemini" else bridge.generate_stream_qwen

    chunks: list[str] = []
    async for token in generate_stream(context, query):
        chunks.append(token)
        yield token

    await run_in_threadpool(chat_repository.add_message, db, chat_id, "assistant", "".join(chunks))
