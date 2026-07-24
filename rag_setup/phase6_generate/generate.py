"""Phase 6 -- Generate (2.7)

Context + query -> answer, via Qwen3 4B served locally through Ollama (no
API key, no data leaves the machine). Reuses Phase 5's retrieve() directly
rather than re-implementing retrieval -- same hybrid search + alpha
selection, no separate retrieval logic here.

Ollama runs on the Windows host, not inside WSL (confirmed 2026-07-16 via
`ollama list` -- only shows the model on the Windows side; exact tag is
"qwen3:4b", not assumed). This script runs inside WSL (via `uv run`, like
every other phase) and reaches Ollama over the Windows host's WSL-visible
IP, not "localhost" -- see _default_ollama_host() for why plain localhost
doesn't work here and how that IP is found. Confirmed working end-to-end.

No new dependency added for the Ollama call: urllib.request (stdlib) is
used directly rather than requests/httpx, since pyproject.toml/uv.lock are
off-limits per project convention and neither of those was already a
natural fit to add just for one POST call.

Prompt design (2026-07-16, revised beyond a plain "answer only from
context" instruction): per-claim citation, not end-of-answer citation
dumps -- every sentence cites the specific chunk id backing it, so a
citation is load-bearing (verifiable against a specific chunk) rather than
decorative (just gesturing at "the context" in general). Abstention is
graded into three shapes (enough/partial/no evidence), not a binary
found/not-found -- this corpus makes partial matches common (a query about
one safeguard often retrieves topically-adjacent-but-different ones, e.g.
6.4 vs. 12.7 both being about remote access), and a binary instruction
would push the model to either overclaim a partial match as a full answer
or refuse an answerable question outright. _format_context() exposes each
chunk's stable id (chunk_index) and block_type explicitly (tables are
terser/more structured than prose by construction -- telling the model
that up front should reduce it inventing prose elaboration that isn't
actually in the source table row). temperature=0.1 is pinned explicitly in
the Ollama request rather than left at whatever Qwen3's default is, since
a fact-lookup system should minimize response variance. generate() also
short-circuits before calling the LLM at all if retrieval comes back empty
or all-low-score, rather than sending a weak context and hoping the prompt
instruction alone prevents hallucination -- MIN_SCORE is a placeholder
pending golden-set calibration, not a measured threshold.

Run directly from a WSL terminal, with Weaviate already running/populated
(Phases 4-5) and Ollama already running on Windows:

    uv run --no-sync python phase6_generate/generate.py
"""
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

import weaviate

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from phase5_retrieve.retrieve import retrieve


def _default_ollama_host() -> str:
    """
    Ollama runs on the Windows host, not inside WSL (see module docstring),
    and by default binds to 127.0.0.1 only -- unreachable from WSL2's
    separate network namespace regardless of hostname (confirmed 2026-07-16:
    `Get-NetTCPConnection` on Windows showed LocalAddress=127.0.0.1). Once
    Ollama is rebound to 0.0.0.0 (OLLAMA_HOST=0.0.0.0:11434 on Windows +
    restart), WSL reaches it via the Windows host's WSL-visible IP -- NOT
    "localhost", and NOT /etc/resolv.conf's nameserver either (tried that
    first; it's DNS config, and on this network it points to a corporate
    DNS server, not the WSL2 host gateway -- confirmed wrong: nameserver
    was 10.255.255.254, but the actual reachable Windows host IP was
    172.18.160.1). WSL2's *default route* is the reliable source instead --
    that's fundamental to how WSL2 NAT networking works, not something a
    DNS policy can override. An explicit OLLAMA_HOST env var always wins;
    the default-route gateway is the WSL-specific fallback; plain localhost
    is the last resort (correct if this ever runs outside WSL).
    """
    if "OLLAMA_HOST" in os.environ:
        return os.environ["OLLAMA_HOST"]
    try:
        result = subprocess.run(
            ["ip", "route", "show", "default"], capture_output=True, text=True, timeout=5, check=True
        )
        gateway = result.stdout.split()[2]  # "default via <gateway> dev eth0 ..."
        return f"http://{gateway}:11434"
    except (subprocess.SubprocessError, FileNotFoundError, IndexError):
        return "http://localhost:11434"


OLLAMA_HOST = _default_ollama_host()
OLLAMA_MODEL = "qwen3:4b"
TEMPERATURE = 0.1  # fact-lookup system -- minimize variance, not left at Qwen3's default

# Below this max score across all retrieved chunks, treat it as "no relevant evidence" and
# skip the LLM call entirely -- placeholder pending golden-set calibration, not measured.
MIN_SCORE = 0.3

SYSTEM_PROMPT = (
    "You are a security compliance assistant answering questions about the CIS Critical "
    "Security Controls v8, using ONLY the numbered context chunks provided below.\n\n"
    "CITATION RULE: cite the chunk id in brackets after EVERY factual claim, not just once "
    'at the end -- e.g. "Enterprises must maintain an asset inventory [12]." A sentence '
    "stating a fact with no citation is not acceptable.\n\n"
    "EVIDENCE RULE: classify the available evidence before answering, and shape your "
    "answer accordingly -- do not treat this as a binary found/not-found decision:\n"
    "- ENOUGH EVIDENCE: the context directly answers the question -- answer normally, "
    "fully cited.\n"
    "- PARTIAL EVIDENCE: the context discusses a related topic but not the exact thing "
    'asked (e.g. it covers a different, adjacent safeguard) -- say so explicitly '
    '("the context discusses related X but not this exact Y"), then share what IS '
    "supported, cited.\n"
    "- NO RELEVANT EVIDENCE: the context has nothing relevant -- say so plainly. Do not "
    "guess or pad the answer."
)


def _format_context(chunks) -> str:
    parts = []
    for obj in chunks:
        section_path = obj.properties.get("section_path", [])
        breadcrumb = " > ".join(p for p in section_path if p) or "(no heading)"
        page = obj.properties.get("page_start")
        block_type = obj.properties.get("block_type", "text")
        chunk_id = obj.properties.get("chunk_index")
        text = obj.properties.get("text", "")
        type_tag = f" [{block_type.upper()}]" if block_type != "text" else ""
        parts.append(f"[chunk {chunk_id}]{type_tag} {breadcrumb}, p.{page}\n{text}")
    return "\n\n---\n\n".join(parts)


def generate(
    client: weaviate.WeaviateClient,
    query: str,
    top_k: int = 5,
    model: str = OLLAMA_MODEL,
    ollama_host: str = OLLAMA_HOST,
) -> str:
    """
    Retrieves top_k chunks for `query` via Phase 5's hybrid retrieve() (same
    alpha-selection logic, not reimplemented). If retrieval comes back empty
    or every chunk scores below MIN_SCORE, returns a fixed "no relevant
    evidence" answer without calling the LLM at all -- a weak/empty context
    isn't something a prompt instruction alone should be trusted to catch.
    Otherwise asks Qwen3 4B, through Ollama's /api/chat, to answer using
    only that context (see module docstring for the per-claim-citation and
    graded-abstention prompt design).
    """
    response = retrieve(client, query, top_k=top_k)
    if not response.objects or max(obj.metadata.score for obj in response.objects) < MIN_SCORE:
        return "NO RELEVANT EVIDENCE: retrieval found nothing sufficiently relevant to this question in the corpus."

    context = _format_context(response.objects)

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Context:\n\n{context}\n\nQuestion: {query}"},
        ],
        "stream": False,
        "options": {"temperature": TEMPERATURE},
    }
    req = urllib.request.Request(
        f"{ollama_host}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        result = json.loads(resp.read())
    return result["message"]["content"]


def inspect(client: weaviate.WeaviateClient) -> None:
    """Sanity-check before trusting this as the pipeline's answer step: does
    a hand-picked query produce a coherent, context-grounded answer -- one
    general question, one exact-lookup question (Phase 5's alpha selection
    should route these differently under the hood), and one that should
    plausibly retrieve topically-adjacent-but-not-exact safeguards (the
    PARTIAL EVIDENCE case -- does the model say so instead of overclaiming
    or forcing a binary found/not-found answer)."""
    sample_queries = [
        "What are the safeguards for maintaining an inventory of enterprise assets?",
        "Require MFA for remote network access",
        "What safeguard requires biometric authentication for remote access?",
    ]
    for query in sample_queries:
        print(f"Query: {query!r}\n")
        answer = generate(client, query)
        print(answer)
        print("\n---\n")


if __name__ == "__main__":
    client = weaviate.connect_to_local()
    try:
        inspect(client)
    finally:
        client.close()
