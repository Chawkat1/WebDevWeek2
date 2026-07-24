"""Phase 5 -- Retrieve (2.5)

Query -> top-k candidates via Weaviate **hybrid search**: ColBERT multi-vector
search fused with BM25 keyword search, not vector search alone. Reuses Phase
3's ColBERT model loader (_get_colbert_model/DEFAULT_COLBERT_MODEL) rather
than re-implementing it, but encodes the query in **query mode**
(is_query=True) -- asymmetric from Phase 3's document-mode encoding; using
the wrong mode silently produces mismatched vectors, not an error.

Why hybrid, not vector-only (2026-07-16): a real miss surfaced this --
safeguard "6.4 Require MFA for Remote Network Access" never appeared in the
top-10 for a natural-language query that should obviously match it. Root
cause: roughly half this corpus is compact, label-like table rows (safeguard
number + title + a few structured fields), not prose -- ColBERT's semantic
matching is measurably weaker on that kind of terse, lexical content than on
full paragraphs, while a query containing "MFA" or a safeguard's exact title
words is precisely what BM25 keyword search is strong at. Since roughly half
the corpus is exactly this kind of content, this isn't a one-off -- hybrid
is the retrieval *policy* here, not a fallback for edge cases.
Alpha is picked per-query, not hard-coded (2026-07-16, from a manual 4-point
sweep -- alpha 0.2/0.35/0.5/0.65 -- against the 6.4 miss and the
already-good 1.1 inventory query): 6.4 was present but ranked 15/20 at the
default alpha=0.5, meaning this was a fusion-weight problem, not a recall
problem -- the retriever *architecture* (hybrid) was already right; only the
mix needed adjusting for this query type. `looks_like_exact_lookup()` +
`choose_alpha()` distinguish exact-match-style queries (a safeguard number
like "6.4"/"what is 5.2", or an acronym like "MFA") from broader conceptual
questions, using ALPHA_LOOKUP=0.2 for the former (biases toward BM25 --
these queries expect a literal safeguard number/title/acronym to surface)
and ALPHA_GENERAL=0.5 for the latter (this corpus's exact-match-heavy
nature -- many numbered safeguards, table-like rows -- justifies leaning
further toward keyword recall than a generic RAG corpus would need). Both
values are kept in the pipeline rather than collapsing to one universal
alpha; `retrieve()`'s `alpha` parameter still overrides the heuristic when
given explicitly (e.g. for sweeps like the one that produced these
numbers). An earlier version of `looks_like_exact_lookup()` also
special-cased short queries (<=6 words) as lookups -- dropped after
checking it against "what does Control 6 cover?" and "how does access
control help?" (both short, both genuinely conceptual, both would have been
misclassified). Unvalidated beyond the queries in this file's `inspect()` --
confirm/adjust once a real golden set exists.

No reranking here: Phase 2.6 is still an empirically-decided toggle,
deferred to golden-set evaluation. Reranking can only reorder candidates
that already made it into the retrieved set -- it can't fix a recall miss
like 6.4's, which is what hybrid search addresses instead.

Run directly from a WSL terminal, with Weaviate already running and Phase 4
already storing data:

    uv run --no-sync python phase5_retrieve/retrieve.py
"""
import re
import sys
from pathlib import Path

import weaviate
from weaviate.classes.query import HybridFusion, MetadataQuery

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from phase3_embed.embed import DEFAULT_COLBERT_MODEL, _get_colbert_model
from phase4_store.store import COLLECTION_NAME, VECTOR_NAME

# Weaviate's own hybrid() default is alpha=0.75 (biased toward vector search) -- both
# values below are a deliberate departure from that default, not just from each other,
# given how exact-match-heavy this corpus is (see module docstring).
ALPHA_LOOKUP = 0.2   # exact lookups (safeguard number, acronym) -- bias toward BM25
ALPHA_GENERAL = 0.5  # broader conceptual questions -- still more keyword-weighted than default

# RELATIVE_SCORE has been Weaviate's own default fusion algorithm since v1.24 (we're on
# 1.38.4), but pinned explicitly rather than left implicit -- a version bump changing the
# default out from under this alpha tuning would silently invalidate the sweep in the
# module docstring.
FUSION_TYPE = HybridFusion.RELATIVE_SCORE

_SAFEGUARD_NUMBER_RE = re.compile(r"\b\d+\.\d+\b")
_ACRONYM_RE = re.compile(r"\b[A-Z]{2,5}\b")


def looks_like_exact_lookup(query: str) -> bool:
    """
    True for a safeguard number ("6.4", "what is 5.2", "safeguard 1.1") or an
    acronym ("MFA"). NOT triggered by short-but-conceptual questions like
    "what does Control 6 cover?" or "how does access control help?" -- a bare
    control number with no decimal point, or a title-case word like
    "Control", doesn't match either pattern. An earlier version of this also
    special-cased short queries (<=6 words), which wrongly caught both of
    those conceptual examples -- dropped for exactly that reason.
    """
    return bool(_SAFEGUARD_NUMBER_RE.search(query) or _ACRONYM_RE.search(query))


def choose_alpha(query: str) -> float:
    """See module docstring for the sweep that justified these two values."""
    if looks_like_exact_lookup(query):
        return ALPHA_LOOKUP
    return ALPHA_GENERAL


def retrieve(
    client: weaviate.WeaviateClient,
    query: str,
    top_k: int = 10,
    alpha: float | None = None,
    model_name: str = DEFAULT_COLBERT_MODEL,
):
    """
    Classifies `query` (exact lookup vs. broad conceptual question) to pick
    alpha unless one is given explicitly (e.g. for a sweep), encodes the
    query in query mode ([Q]-prefixed, padded -- see module docstring), and
    runs Weaviate hybrid search: BM25 over chunk text (the `query` string)
    fused with ColBERT multi-vector search (`vector`) against the "colbert"
    named vector Phase 4 stored. Returns the top_k chunks with score/metadata.
    """
    alpha = alpha if alpha is not None else choose_alpha(query)

    model = _get_colbert_model(model_name)
    query_vector = model.encode([query], is_query=True)[0]

    collection = client.collections.get(COLLECTION_NAME)
    return collection.query.hybrid(
        query=query,
        vector=query_vector.tolist(),
        target_vector=VECTOR_NAME,
        alpha=alpha,
        fusion_type=FUSION_TYPE,
        limit=top_k,
        return_metadata=MetadataQuery(score=True, explain_score=True),
    )


def inspect(client: weaviate.WeaviateClient) -> None:
    """Sanity-check before trusting this as Phase 2.7's retrieval step: do a
    couple of hand-picked queries surface plausible, on-topic chunks -- and,
    specifically, does the exact-lookup case that vector-only search missed
    (safeguard 6.4) now show up with hybrid search."""
    sample_queries = [
        "What are the safeguards for maintaining an inventory of enterprise assets?",
        "How should an enterprise handle multi-factor authentication for remote access?",
        "Require MFA for remote network access",
        "what does Control 6 cover?",
        "how does access control help?",
    ]

    for query in sample_queries:
        print(f"Query: {query!r} (alpha={choose_alpha(query)})\n")
        response = retrieve(client, query, top_k=5)
        for obj in response.objects:
            section_path = obj.properties.get("section_path", [])
            breadcrumb = " > ".join(p for p in section_path if p) or "(no heading)"
            print(f"score={obj.metadata.score:.4f} [{obj.properties.get('block_type')}] | {breadcrumb}")
            print(str(obj.properties.get("text", ""))[:250])
            print()
        print("---\n")


if __name__ == "__main__":
    client = weaviate.connect_to_local()
    try:
        inspect(client)
    finally:
        client.close()
