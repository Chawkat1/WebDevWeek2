import json
from dataclasses import asdict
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
) -> AsyncIterator[tuple[str, str]]:
    """RAG orchestration: persist the user message, retrieve (threadpooled --
    sync/GPU-bound), stream the generated answer token-by-token (Qwen via
    Ollama or Gemini, per `model`), then persist the full assistant answer
    once streaming completes. Yields (event_name, data) tuples: a "sources"
    event once (the retrieved chunks' metadata, JSON-encoded) right after a
    successful retrieval, then a "token" event per generated token."""
    await run_in_threadpool(chat_repository.add_message, db, chat_id, "user", query)

    result = await run_in_threadpool(bridge.retrieve_context, client, query, top_k)
    if result is None:
        await run_in_threadpool(chat_repository.add_message, db, chat_id, "assistant", NO_EVIDENCE_MESSAGE)
        yield ("token", NO_EVIDENCE_MESSAGE)
        return

    context, sources = result
    yield ("sources", json.dumps([asdict(s) for s in sources]))

    generate_stream = bridge.generate_stream_gemini if model == "gemini" else bridge.generate_stream_qwen

    chunks: list[str] = []
    async for token in generate_stream(context, query):
        chunks.append(token)
        yield ("token", token)

    await run_in_threadpool(chat_repository.add_message, db, chat_id, "assistant", "".join(chunks))
