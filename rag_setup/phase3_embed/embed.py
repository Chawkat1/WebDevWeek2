"""Phase 3 -- Embed (2.3)

ColBERT (late-interaction) via pylate. Each chunk gets one embedding vector
per token (default 128 dims/token for this model), not one vector for the
whole chunk -- vectors are ragged (token count varies per chunk), so they're
stored in a companion .npz keyed by chunk_index rather than plain JSON.
Encoding is asymmetric: documents use is_query=False (document prefix [D], no
padding); queries (Phase 2.5 Retrieve) must use is_query=True (query prefix
[Q], padded) -- using the wrong mode silently produces mismatched vectors, not
an error.

Default model: lightonai/GTE-ModernColBERT-v1. Not independently re-verified
against the live Hugging Face Hub from here -- if it fails to download/load,
check huggingface.co/lightonai for the current pylate-compatible ModernColBERT
checkpoint name and swap it in.

Per the reference guide's tip ("include a title/breadcrumb so a chunk is
self-explanatory in isolation"), the section breadcrumb is prepended only for
embedding -- chunk.text itself stays clean for storage/citation/generation.

Run directly from a WSL terminal:

    uv run python phase3_embed/embed.py
"""
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.schema import Chunk

INTERIM_DIR = Path(__file__).resolve().parent.parent / "data" / "interim"
DEFAULT_COLBERT_MODEL = "lightonai/GTE-ModernColBERT-v1"

# Loading a ColBERT model onto the GPU is expensive; cache by name so Phase 2.5
# (Retrieve) can reuse the same loaded model for query-mode encoding later.
_colbert_models: dict[str, object] = {}


def _get_colbert_model(model_name: str):
    from pylate import models
    if model_name not in _colbert_models:
        _colbert_models[model_name] = models.ColBERT(model_name_or_path=model_name)
    return _colbert_models[model_name]


def _embedding_text(chunk: Chunk) -> str:
    # Prefix with the section breadcrumb for embedding only -- chunk.text itself
    # (used for storage/citation/generation) stays the clean original.
    breadcrumb = " > ".join(p for p in chunk.section_path if p)
    return f"{breadcrumb}\n{chunk.text}" if breadcrumb else chunk.text


def embed_chunks(chunks: list[Chunk], model_name: str = DEFAULT_COLBERT_MODEL) -> list[np.ndarray]:
    """
    Encodes each chunk with a ColBERT (late-interaction) model in document
    mode: one embedding vector per token, not a single pooled vector. Query
    text must be encoded separately with is_query=True (Phase 2.5 Retrieve)
    -- ColBERT encoding is asymmetric. Returns one array per chunk (ragged:
    token count varies).
    """
    model = _get_colbert_model(model_name)
    texts = [_embedding_text(c) for c in chunks]
    return model.encode(
        texts,
        is_query=False,
        batch_size=16,
        show_progress_bar=True,
    )


def pad_documents(vectors: list[np.ndarray]) -> tuple[torch.Tensor, torch.Tensor]:
    """
    ColBERT vectors are ragged (one row per token, token count varies per chunk),
    but pylate's colbert_scores expects a uniform (batch, max_tokens, dim) tensor
    plus a mask marking real vs. padded positions -- it has no padding utility of
    its own. Phase 2.5 (Retrieve) will need this same padding for any brute-force
    or pre-Weaviate scoring, not just this preview.
    """
    max_len = max(v.shape[0] for v in vectors)
    dim = vectors[0].shape[1]
    padded = torch.zeros(len(vectors), max_len, dim, dtype=torch.float32)
    mask = torch.zeros(len(vectors), max_len, dtype=torch.float32)
    for i, v in enumerate(vectors):
        n_tokens = v.shape[0]
        padded[i, :n_tokens] = torch.from_numpy(v)
        mask[i, :n_tokens] = 1.0
    return padded, mask


def save_vectors(vectors: list[np.ndarray], path: str | Path) -> None:
    np.savez(path, **{str(i): v for i, v in enumerate(vectors)})


def load_vectors(path: str | Path) -> list[np.ndarray]:
    with np.load(path) as data:
        return [data[str(i)] for i in range(len(data.files))]


def inspect(chunks: list[Chunk], vectors: list[np.ndarray], model_name: str = DEFAULT_COLBERT_MODEL) -> None:
    """Three checks: does the per-token multi-vector shape/normalization look
    right, how many chunks actually exceed ColBERT's real document_length
    budget (measured with its own tokenizer, not tiktoken), and -- as a
    preview of Phase 2.5 -- does brute-force ColBERT scoring surface a
    plausibly relevant chunk for a sample query."""
    model = _get_colbert_model(model_name)

    print(f"{len(vectors)} chunks embedded on device: {model.device}")
    sample = vectors[0]
    print(f"Example vector shape: {sample.shape[0]} tokens x {sample.shape[1]} dims\n")

    # Per-token shape + normalization sanity check.
    for vec, c in list(zip(vectors, chunks))[:3]:
        n_tokens, dim = vec.shape
        norm0 = float(np.linalg.norm(vec[0]))
        print(f"chunk {c.chunk_index} [{c.block_type}]: {n_tokens} tokens x {dim} dims, "
              f"first-token norm={norm0:.3f} (expect ~1.0, embeddings are normalized)")
    print()

    # Phase 2 sized chunks with tiktoken (interim proxy); measure against ColBERT's
    # real tokenizer + document_length now that the model is actually chosen.
    real_lengths = [len(model.tokenizer.encode(_embedding_text(c))) for c in chunks]
    over_budget_chunks = [c for c, l in zip(chunks, real_lengths) if l > model.document_length]

    print(f"ColBERT document_length={model.document_length} tokens (its own tokenizer)")
    print(f"{len(over_budget_chunks)}/{len(chunks)} chunks exceed it and will be silently truncated at encode time")
    print(f"Real token length -- min {min(real_lengths)}, max {max(real_lengths)}, "
          f"avg {sum(real_lengths)/len(real_lengths):.0f}")
    if over_budget_chunks:
        over_budget_types = Counter(c.block_type for c in over_budget_chunks)
        print(f"Over-budget breakdown by block_type: {dict(over_budget_types)}")
        print("-> table/image overflow is expected (atomic, can't split without corrupting them). "
              "If a meaningful share of 'text' chunks are over budget too, re-run Phase 2's "
              "chunk_document with a smaller chunk_size (e.g. ~140-150), then re-run Phase 3.")
    print()

    # Preview of Phase 2.5 Retrieve: brute-force ColBERT MaxSim scoring (no Weaviate
    # index yet) over ALL chunks for one sample query, to eyeball whether the
    # embeddings are semantically sane before building the real retrieval stage.
    from pylate import scores as colbert_scores_module

    sample_query = "What are the safeguards for maintaining an inventory of enterprise assets?"
    query_vector = model.encode([sample_query], is_query=True)[0]
    documents_embeddings, documents_mask = pad_documents(vectors)

    sims = colbert_scores_module.colbert_scores(
        queries_embeddings=[query_vector],
        documents_embeddings=documents_embeddings,
        documents_mask=documents_mask,
    )[0]

    ranked = sorted(zip(chunks, sims.tolist()), key=lambda x: x[1], reverse=True)
    print(f"Query: {sample_query!r}\n")
    for c, score in ranked[:3]:
        breadcrumb = " > ".join(p for p in c.section_path if p) or "(no heading)"
        print(f"score={score:.2f} [{c.block_type}] | {breadcrumb}")
        print(c.text[:250])
        print()


if __name__ == "__main__":
    chunks = Chunk.load_all(INTERIM_DIR / "02_chunks.json")
    vectors = embed_chunks(chunks)
    inspect(chunks, vectors)

    out_path = INTERIM_DIR / "03_embedded.npz"
    save_vectors(vectors, out_path)
    print(f"Saved embeddings -> {out_path}")