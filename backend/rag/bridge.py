"""Bridge into rag_setup's existing, already-tuned pipeline (see
rag_setup/CLAUDE.md for the full history behind retrieve()/generate()) --
adds rag_setup/ to sys.path and reuses its pieces directly instead of
reimplementing or relocating that code.

retrieve_context() reuses retrieve()'s hybrid search and generate()'s
_format_context() as-is, and additionally builds a SourceChunk per retrieved
object (chunk_id/section/page/block_type/snippet) for the frontend's source
panel -- the breadcrumb-joining logic is duplicated locally rather than
reaching into _format_context()'s internals. It now returns the max
retrieval score too (RetrievalResult), so the caller can distinguish "no
evidence at all" (below generate.py's own MIN_SCORE) from "some weak match,
not confident enough for a strict RAG-only answer" (below
settings.relevance_threshold) -- the latter is new: rag_service.py routes it
to FALLBACK_SYSTEM_PROMPT instead of forcing generate.py's strict
context-only SYSTEM_PROMPT onto genuinely out-of-scope questions.

generate_stream_qwen() is new: generate() itself calls Ollama with
stream=False via urllib and returns one blocking string, which doesn't fit
an SSE endpoint, so this streams the same request/prompt over httpx with
stream=True instead. generate_stream_gemini() is a second generation
backend, added for the frontend's model picker -- same TEMPERATURE, via the
google-genai SDK (already bypass-installed in rag_setup's venv for
DeepEval's GeminiModel judge in phase7_evaluate/evaluate.py, but this is the
first direct use of the raw SDK here). generate_title() also uses Gemini
specifically (not Qwen) so chat-title generation never competes with Ollama's
single concurrent generation slot. phase6_generate/generate.py is not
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

__all__ = [
    "SourceChunk",
    "RetrievalResult",
    "CHAT_SYSTEM_PROMPT",
    "FALLBACK_SYSTEM_PROMPT",
    "retrieve_context",
    "generate_stream_qwen",
    "generate_stream_gemini",
    "generate_title",
]

# A prior turn, for threading conversation history into the LLM's messages array.
HistoryTurn = tuple[str, str]  # (role, content) -- role is "user" or "assistant"

# "gemini-2.5-flash" (what phase7_evaluate/evaluate.py's GEMINI_MODEL still uses) started
# 404ing for this API key/project as of 2026-07-22 ("no longer available to new users" --
# confirmed via a live test against the real API, not assumed). "-latest" tracks whatever
# Google currently recommends instead of hardcoding a version that can go stale the same way.
GEMINI_MODEL = "gemini-flash-latest"

# Sampling bounds -- previously unset (library defaults), now explicit for a chat assistant:
# TOP_P narrows sampling without being fully greedy. MAX_TOKENS bounds worst-case response
# length/latency -- 1024 was too low: confirmed live (2026-07-22) that qwen3:4b spends part of
# its output budget on an internal "thinking" field (separate from the visible "content" field
# generate_stream_qwen reads) before producing any visible answer, and for this system prompt's
# citation/evidence-classification rules, thinking alone ran past 1000 tokens without finishing --
# num_predict=1024 cut generation off entirely inside thinking, so "content" stayed empty the
# whole time (finalized as an empty "complete" message, not an error -- the request itself
# succeeded, it just never got to the visible answer). 4096 leaves real headroom for both.
TOP_P = 0.9
MAX_TOKENS = 4096

# Reasoning-mode sampling for Qwen specifically (Gemini has no such concept, keeps TEMPERATURE/
# TOP_P above unchanged). "concise" sets think=False -- confirmed live (2026-07-22) this does NOT
# reduce actual generation time (Qwen3 reasons the same amount either way), it just relocates that
# reasoning from Ollama's separate "thinking" field into "content" itself, wrapped in a literal
# "<think>...</think>" marker -- generate_stream_qwen strips it so raw reasoning never leaks into
# the visible answer, but the wait before the first visible token is the same as "detailed" mode.
REASONING_MODE_OPTIONS = {
    "concise": {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "think": False},
    "detailed": {"temperature": 0.6, "top_p": 0.95, "top_k": 20, "think": True},
}
THINK_END_MARKER = "</think>"

# Shared by both prompts below -- added 2026-07-22 after a confirmed bug: a vague follow-up
# like "explain more" retrieves ~nothing from this corpus (it's not a CIS-Controls question at
# all), which used to short-circuit to a hardcoded technical-sounding refusal string with no LLM
# call and no awareness that it was even a follow-up (see rag_service.py's history threading,
# added the same fix). This rule is what actually stops that once the model IS being called with
# real conversation history -- without it, the model still has no instruction to expand/clarify
# rather than give a bare one-liner.
TONE_RULE = (
    "\n\nTONE RULE: stay professional, warm, and helpful at all times -- never terse, never "
    "curt, never a bare one-line refusal. If a follow-up is vague (e.g. \"explain more\", "
    "\"no explain\", \"go on\"), do not give a dismissive one-line answer -- either ask one "
    "brief clarifying question, or expand on the single most relevant point from your previous "
    "answer in this conversation. If what's being asked truly isn't supported by the "
    "context or your knowledge, explain why in one clear sentence and suggest a next step -- "
    "never just stop there."
)

# SYSTEM_PROMPT itself (imported from generate.py) is deliberately left untouched -- it's also
# used by rag_setup's own DeepEval golden-set evaluation, and changing it would move that
# baseline for an unrelated reason. This chat-specific variant is what the chat endpoints
# actually use for RAG-mode answers instead of the raw import.
CHAT_SYSTEM_PROMPT = SYSTEM_PROMPT + TONE_RULE

# No context-citation rules -- this path answers general-knowledge questions the RAG corpus
# doesn't cover, routed here by rag_service.py when retrieval confidence is below
# settings.relevance_threshold (but the query wasn't so irrelevant it hit MIN_SCORE's "no
# evidence" short-circuit). Kept local to bridge.py rather than added to generate.py, which
# stays a pure RAG-context-only prompt for rag_setup's own scripts/evaluation.
FALLBACK_SYSTEM_PROMPT = (
    "You are a helpful, knowledgeable assistant. Answer the user's question directly and "
    "accurately using your own general knowledge. Be concise and factual." + TONE_RULE
)

_gemini_client: genai.Client | None = None


@dataclass
class SourceChunk:
    chunk_id: int
    section: str
    page: int | None
    block_type: str
    snippet: str


@dataclass
class RetrievalResult:
    context: str
    sources: list[SourceChunk]
    max_score: float


def retrieve_context(
    client: weaviate.WeaviateClient, query: str, top_k: int = 5
) -> RetrievalResult | None:
    """Sync (GPU/network-bound) -- run this via run_in_threadpool from async
    code. Returns None if retrieval came back empty/all-low-score (same
    MIN_SCORE threshold generate() uses -- "no evidence at all")."""
    response = retrieve(client, query, top_k=top_k)
    if not response.objects:
        return None

    max_score = max(obj.metadata.score for obj in response.objects)
    if max_score < MIN_SCORE:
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

    return RetrievalResult(context=context, sources=sources, max_score=max_score)


async def generate_stream_qwen(
    context: str | None,
    query: str,
    system_prompt: str = SYSTEM_PROMPT,
    reasoning_mode: str = "concise",
    model: str = OLLAMA_MODEL,
    ollama_host: str = OLLAMA_HOST,
    history: list[HistoryTurn] | None = None,
) -> AsyncIterator[tuple[str, str]]:
    """Streams Ollama's answer as (event_type, text) pairs -- event_type is
    "reasoning" for the model's internal thinking (never persisted as the
    answer, just shown live while it's in progress) or "token" for the real,
    visible answer. `context=None` (the fallback path) sends just the
    question, no RAG context wrapper. `history` threads prior (role,
    content) turns from this chat into the messages array ahead of the
    current question, so a vague follow-up like "explain more" has
    something to refer to (previously no conversation history was threaded
    into the LLM prompt at all -- every message was answered as a cold,
    standalone question, which combined with a hardcoded no-evidence
    refusal was the actual root cause of dismissive-sounding replies; see
    rag_service.py and the TONE_RULE prompt addition).

    `reasoning_mode` picks Qwen-specific sampling + Ollama's think flag (see
    REASONING_MODE_OPTIONS). In "detailed" mode Ollama returns reasoning in
    its own separate `message.thinking` field, forwarded live as it arrives.
    In "concise" mode (`think=False`), Qwen3 still reasons the same amount,
    but relocates that reasoning into `message.content` itself wrapped in a
    literal "<think>...</think>" marker -- forwarding raw pre-</think> text
    live as "reasoning" events (instead of the previous approach of silently
    accumulating the entire thing into one buffer and dumping whatever
    trailed the marker in a single chunk once found) means the SSE stream
    never actually goes silent during reasoning, even though the *visible
    answer* still can't start until </think> appears (that latency is
    Qwen3's own reasoning time, not something this stripping logic can
    hide). Only a small rolling `tail` (shorter than the marker) is held
    back at any point, just enough to catch the marker if it's split across
    two stream chunks -- not the whole reasoning text."""
    user_content = f"Context:\n\n{context}\n\nQuestion: {query}" if context is not None else f"Question: {query}"
    mode = REASONING_MODE_OPTIONS.get(reasoning_mode, REASONING_MODE_OPTIONS["concise"])
    messages = [{"role": "system", "content": system_prompt}]
    for role, text in history or []:
        messages.append({"role": role, "content": text})
    messages.append({"role": "user", "content": user_content})
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "think": mode["think"],
        "options": {
            "temperature": mode["temperature"],
            "top_p": mode["top_p"],
            "top_k": mode["top_k"],
            "num_predict": MAX_TOKENS,
        },
        # Keeps the model resident in GPU memory for 30min after use instead of Ollama's 5min
        # default -- measured live (this session, 2026-07-22): a cold reload costs ~215s of
        # time-to-first-token, dwarfing actual generation time. Highest-impact latency fix here.
        "keep_alive": "30m",
    }

    hide_reasoning = not mode["think"]
    tail = ""
    revealed = not hide_reasoning
    marker_len = len(THINK_END_MARKER)

    async with httpx.AsyncClient(timeout=120) as http_client:
        async with http_client.stream("POST", f"{ollama_host}/api/chat", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.strip():
                    continue
                chunk = json.loads(line)
                message = chunk.get("message", {})

                thinking = message.get("thinking", "")
                if thinking:
                    yield ("reasoning", thinking)

                content = message.get("content", "")
                if content:
                    if revealed:
                        yield ("token", content)
                    else:
                        tail += content
                        idx = tail.find(THINK_END_MARKER)
                        if idx != -1:
                            revealed = True
                            remainder = tail[idx + marker_len:]
                            tail = ""
                            if remainder:
                                yield ("token", remainder)
                        else:
                            # Forward everything except a trailing slice no longer than the
                            # marker itself, so a </think> split across this chunk and the next
                            # is still caught -- this is what keeps reasoning streaming live
                            # instead of sitting in one buffer until the marker is found.
                            safe_len = max(0, len(tail) - (marker_len - 1))
                            if safe_len:
                                yield ("reasoning", tail[:safe_len])
                                tail = tail[safe_len:]
                if chunk.get("done"):
                    if not revealed and tail:
                        # No </think> marker ever appeared (model skipped reasoning this time) --
                        # release the held-back tail as the answer instead of silently dropping it.
                        yield ("token", tail)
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


async def generate_stream_gemini(
    context: str | None,
    query: str,
    system_prompt: str = SYSTEM_PROMPT,
    reasoning_mode: str = "concise",
    history: list[HistoryTurn] | None = None,
) -> AsyncIterator[tuple[str, str]]:
    """Streams Gemini's answer as ("token", text) pairs -- same yield shape
    as generate_stream_qwen so rag_service.py can consume either uniformly;
    Gemini has no separate reasoning-stream concept, so only "token" is ever
    produced here. `reasoning_mode` is accepted (call-signature parity) but
    unused. `history` threads prior (role, content) turns -- Gemini's chat
    format uses "model", not "assistant", for its own turns."""
    client = _get_gemini_client()
    user_content = f"Context:\n\n{context}\n\nQuestion: {query}" if context is not None else f"Question: {query}"
    contents = [
        genai_types.Content(role="model" if role == "assistant" else "user", parts=[genai_types.Part(text=text)])
        for role, text in history or []
    ]
    contents.append(genai_types.Content(role="user", parts=[genai_types.Part(text=user_content)]))
    config = genai_types.GenerateContentConfig(
        system_instruction=system_prompt,
        temperature=TEMPERATURE,
        top_p=TOP_P,
        max_output_tokens=MAX_TOKENS,
    )
    stream = await client.aio.models.generate_content_stream(
        model=GEMINI_MODEL,
        contents=contents,
        config=config,
    )
    async for chunk in stream:
        if chunk.text:
            yield ("token", chunk.text)


async def generate_title(message: str) -> str:
    """Short 3-6 word chat title from the first user message, via Gemini --
    deliberately not Qwen/Ollama, so this never queues behind Ollama's single
    concurrent generation slot. Raises on any failure (missing API key,
    request error); caller (the background title task) falls back to a
    truncated version of the message itself."""
    client = _get_gemini_client()
    config = genai_types.GenerateContentConfig(
        system_instruction=(
            "Generate a short, plain 3-6 word title summarizing the user's question below. "
            "No punctuation at the end, no quotes, no markdown -- just the title text."
        ),
        temperature=0.3,
        # Confirmed live (2026-07-22): this model spends part of its output budget on internal
        # thinking before the visible title, so 20 tokens produced empty content (finish_reason
        # MAX_TOKENS, no text at all). 300 leaves headroom for that plus the actual short title.
        max_output_tokens=300,
    )
    response = await client.aio.models.generate_content(
        model=GEMINI_MODEL,
        contents=message,
        config=config,
    )
    title = (response.text or "").strip().strip('"')
    if not title:
        raise RuntimeError("Gemini returned an empty title")
    return title
