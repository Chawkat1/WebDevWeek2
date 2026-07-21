"""Bridge into rag_setup's existing, already-tuned pipeline (see
rag_setup/CLAUDE.md for the full history behind retrieve()/generate()) --
adds rag_setup/ to sys.path and reuses its pieces directly instead of
reimplementing or relocating that code.

retrieve_context() reuses retrieve()'s hybrid search + generate()'s
MIN_SCORE short-circuit and _format_context() as-is, and additionally
builds a SourceChunk per retrieved object (chunk_id/section/page/block_type/
snippet) for the frontend's source panel -- the breadcrumb-joining logic is
duplicated locally rather than reaching into _format_context()'s internals.
generate_stream_qwen()
is new: generate() itself calls Ollama with stream=False via urllib and
returns one blocking string, which doesn't fit an SSE endpoint, so this
streams the same request/prompt over httpx with stream=True instead.
generate_stream_gemini() is a second generation backend, added for the
frontend's model picker -- same SYSTEM_PROMPT/TEMPERATURE, via the
google-genai SDK (already bypass-installed in rag_setup's venv for
DeepEval's GeminiModel judge in phase7_evaluate/evaluate.py, but this is the
first direct use of the raw SDK here). phase6_generate/generate.py is not
modified.
"""
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import AsyncIterator

RAG_SETUP_DIR = Path(__file__).resolve().parent.parent.parent / "rag_setup"
if str(RAG_SETUP_DIR) not in sys.path:
    sys.path.insert(0, str(RAG_SETUP_DIR))

import httpx
import weaviate
from google import genai
from google.genai import types as genai_types

from phase5_retrieve.retrieve import retrieve
from phase6_generate.generate import (
    MIN_SCORE,
    OLLAMA_HOST,
    OLLAMA_MODEL,
    SYSTEM_PROMPT,
    TEMPERATURE,
    _format_context,
)

from backend.core.config import settings

__all__ = ["SourceChunk", "retrieve_context", "generate_stream_qwen", "generate_stream_gemini"]

GEMINI_MODEL = "gemini-2.5-flash"  # matches phase7_evaluate/evaluate.py's GEMINI_MODEL

_gemini_client: genai.Client | None = None


@dataclass
class SourceChunk:
    chunk_id: int
    section: str
    page: int | None
    block_type: str
    snippet: str


def retrieve_context(
    client: weaviate.WeaviateClient, query: str, top_k: int = 5
) -> tuple[str, list[SourceChunk]] | None:
    """Sync (GPU/network-bound) -- run this via run_in_threadpool from async
    code. Returns (formatted context string, source metadata per chunk), or
    None if retrieval came back empty/all-low-score (same threshold
    generate() uses)."""
    response = retrieve(client, query, top_k=top_k)
    if not response.objects or max(obj.metadata.score for obj in response.objects) < MIN_SCORE:
        return None

    context = _format_context(response.objects)

    sources = []
    for obj in response.objects:
        section_path = obj.properties.get("section_path", [])
        breadcrumb = " > ".join(p for p in section_path if p) or "(no heading)"
        text = obj.properties.get("text", "")
        sources.append(
            SourceChunk(
                chunk_id=obj.properties.get("chunk_index"),
                section=breadcrumb,
                page=obj.properties.get("page_start"),
                block_type=obj.properties.get("block_type", "text"),
                snippet=text[:140],
            )
        )

    return context, sources


async def generate_stream_qwen(
    context: str,
    query: str,
    model: str = OLLAMA_MODEL,
    ollama_host: str = OLLAMA_HOST,
) -> AsyncIterator[str]:
    """Streams Ollama's answer token-by-token for an already-retrieved
    context. Same system prompt / temperature as generate()."""
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Context:\n\n{context}\n\nQuestion: {query}"},
        ],
        "stream": True,
        "options": {"temperature": TEMPERATURE},
    }

    async with httpx.AsyncClient(timeout=120) as http_client:
        async with http_client.stream("POST", f"{ollama_host}/api/chat", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.strip():
                    continue
                chunk = json.loads(line)
                content = chunk.get("message", {}).get("content", "")
                if content:
                    yield content
                if chunk.get("done"):
                    break


def _get_gemini_client() -> genai.Client:
    global _gemini_client
    if _gemini_client is None:
        if not settings.google_api_key:
            raise RuntimeError(
                "GOOGLE_API_KEY is not set in rag_setup/.env -- cannot use the Gemini model."
            )
        _gemini_client = genai.Client(api_key=settings.google_api_key)
    return _gemini_client


async def generate_stream_gemini(context: str, query: str) -> AsyncIterator[str]:
    """Streams Gemini's answer token-by-token for an already-retrieved
    context. Same system prompt / temperature as the Qwen path."""
    client = _get_gemini_client()
    contents = f"Context:\n\n{context}\n\nQuestion: {query}"
    config = genai_types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        temperature=TEMPERATURE,
    )
    stream = await client.aio.models.generate_content_stream(
        model=GEMINI_MODEL,
        contents=contents,
        config=config,
    )
    async for chunk in stream:
        if chunk.text:
            yield chunk.text
