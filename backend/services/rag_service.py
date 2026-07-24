import asyncio
import json
from dataclasses import asdict

import weaviate
from starlette.concurrency import run_in_threadpool

from backend.core.config import settings
from backend.rag import bridge
from backend.repositories import chat_repository
from backend.services import generation_registry


async def run_generation(
    client: weaviate.WeaviateClient,
    message_id: str,
    query: str,
    top_k: int = 5,
    model: str = "qwen",
    reasoning_mode: str = "concise",
    history: list[bridge.HistoryTurn] | None = None,
) -> None:
    """Runs as a detached asyncio.Task (started by the route handler, never
    awaited there) so it survives the triggering HTTP/SSE connection closing
    -- publishes to generation_registry instead of yielding to a response,
    and persists the final answer itself, regardless of whether any client
    is still subscribed. Opens its own DB session (the request-scoped one is
    gone by the time this outlives the request).

    `history` is the prior conversation turns for this chat (see
    chat_repository.get_history_before) -- threaded through to the LLM so a
    vague follow-up ("explain more") has something to refer to. A retrieval
    result below settings.relevance_threshold (including no evidence at all,
    previously a hardcoded short-circuit string with no LLM call) is always
    routed through the same fallback LLM call now: a real, history-aware
    model response (which can ask a clarifying question or answer
    conversationally) instead of a canned refusal, which is what "explain
    more" used to hit almost every time (a 2-word phrase scores ~0 against
    this CIS-Controls corpus). No DB session to open/close anymore -- pymongo's MongoClient is
    a pooled connection reused across the process (see repositories/db.py), unlike the old
    SQLAlchemy SessionLocal this replaced, which needed an explicit per-task session."""
    chunks: list[str] = []
    # Set only in RAG mode (see below) -- threaded into every finalize_message call so the
    # Sources panel/inline citations survive a reload instead of only ever existing transiently
    # in the SSE stream (which is all `generation_registry.publish(..., "sources", ...)` below
    # ever gave the frontend before this).
    sources_list: list[dict] | None = None
    try:
        result = await run_in_threadpool(bridge.retrieve_context, client, query, top_k)
        generate_stream = bridge.generate_stream_gemini if model == "gemini" else bridge.generate_stream_qwen

        if result is not None and result.max_score >= settings.relevance_threshold:
            generation_registry.publish(message_id, "mode", "rag")
            sources_list = [asdict(s) for s in result.sources]
            generation_registry.publish(message_id, "sources", json.dumps(sources_list))
            context = result.context
            system_prompt = bridge.CHAT_SYSTEM_PROMPT
        else:
            generation_registry.publish(message_id, "mode", "fallback")
            context = None
            system_prompt = bridge.FALLBACK_SYSTEM_PROMPT

        async for event_type, text in generate_stream(context, query, system_prompt, reasoning_mode, history=history):
            if event_type == "token":
                chunks.append(text)
                generation_registry.publish(message_id, "token", text)
            else:
                generation_registry.publish(message_id, "reasoning", text)

        await run_in_threadpool(
            chat_repository.finalize_message, message_id, "".join(chunks), "complete", sources_list
        )
    except asyncio.CancelledError:
        # User-requested stop (generation_registry.cancel()) -- keep whatever was generated so
        # far instead of losing it, then let the cancellation propagate as usual (don't swallow
        # it: this is a BaseException, not Exception, so the branch below never catches it).
        await run_in_threadpool(
            chat_repository.finalize_message, message_id, "".join(chunks), "complete", sources_list
        )
        raise
    except Exception as exc:
        generation_registry.publish(message_id, "error", str(exc))
        await run_in_threadpool(
            chat_repository.finalize_message, message_id, "".join(chunks), "error", sources_list
        )
    finally:
        generation_registry.mark_done(message_id)
