"""Phase 4 -- Store (2.4)

Stores each chunk's ColBERT multi-vector (one row per token -- ragged, varies
per chunk) into Weaviate's native multi-vector index. These are
"self-provided" vectors: pylate already computed them in Phase 3, so this
collection uses Configure.MultiVectors.self_provided() rather than one of
Weaviate's own vectorizer/inference modules.

Server version note: native multi-vector support needs Weaviate >=1.29/1.30,
and the MUVERA encoding CLAUDE.md's Architecture table mentions (used at
retrieval time in Phase 2.5) needs >=1.31. The `1.27.0` image originally
pinned in CLAUDE.md predates multi-vector support entirely -- bump to at
least 1.31, e.g. the current stable `1.38.4`:

    docker run -p 8080:8080 -p 50051:50051 cr.weaviate.io/semitechnologies/weaviate:1.38.4

Every run recreates the collection from scratch (drops it if it already
exists) rather than upserting -- matches how every other phase script
regenerates its output file wholesale rather than updating it incrementally.

Run directly from a WSL terminal, with the Weaviate container above already
running:

    uv run --no-sync python phase4_store/store.py
"""
import sys
from pathlib import Path

import numpy as np
import weaviate
from weaviate.classes.config import Configure, DataType, Property
from weaviate.util import generate_uuid5

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.schema import Chunk

INTERIM_DIR = Path(__file__).resolve().parent.parent / "data" / "interim"
COLLECTION_NAME = "CISControlsChunk"
VECTOR_NAME = "colbert"


def load_vectors(path: str | Path) -> list[np.ndarray]:
    with np.load(path) as data:
        return [data[str(i)] for i in range(len(data.files))]


def _create_collection(client: weaviate.WeaviateClient) -> None:
    if client.collections.exists(COLLECTION_NAME):
        client.collections.delete(COLLECTION_NAME)
    client.collections.create(
        COLLECTION_NAME,
        vector_config=[Configure.MultiVectors.self_provided(name=VECTOR_NAME)],
        properties=[
            Property(name="text", data_type=DataType.TEXT),
            Property(name="section_path", data_type=DataType.TEXT_ARRAY),
            Property(name="page_start", data_type=DataType.INT),
            Property(name="page_end", data_type=DataType.INT),
            Property(name="source_doc_id", data_type=DataType.TEXT),
            Property(name="chunk_index", data_type=DataType.INT),
            Property(name="block_type", data_type=DataType.TEXT),
        ],
    )


def store_chunks(client: weaviate.WeaviateClient, chunks: list[Chunk], vectors: list[np.ndarray]) -> None:
    """
    Recreates CISControlsChunk and batch-inserts every chunk with its
    per-token ColBERT vector as a named ("colbert") self-provided multi-vector.
    """
    _create_collection(client)
    collection = client.collections.get(COLLECTION_NAME)

    with collection.batch.fixed_size(batch_size=64) as batch:
        for chunk, vector in zip(chunks, vectors):
            uuid = generate_uuid5(f"{chunk.source_doc_id}-{chunk.chunk_index}")
            batch.add_object(
                properties={
                    "text": chunk.text,
                    "section_path": chunk.section_path,
                    "page_start": chunk.page_start,
                    "page_end": chunk.page_end,
                    "source_doc_id": chunk.source_doc_id,
                    "chunk_index": chunk.chunk_index,
                    "block_type": chunk.block_type,
                },
                uuid=uuid,
                vector={VECTOR_NAME: vector.tolist()},
            )

    failed = collection.batch.failed_objects
    if failed:
        print(f"WARNING: {len(failed)}/{len(chunks)} objects failed to insert")
        for f in failed[:5]:
            print(" ", f)


def inspect(client: weaviate.WeaviateClient, expected_count: int) -> None:
    """Sanity-check before moving to Retrieve: did every chunk make it in, and
    does a fetched object's vector round-trip with the right per-token shape?"""
    collection = client.collections.get(COLLECTION_NAME)

    stored_count = collection.aggregate.over_all(total_count=True).total_count
    print(f"{stored_count} objects stored in '{COLLECTION_NAME}' (expected {expected_count})")
    if stored_count != expected_count:
        print("-> mismatch: check the WARNING above for failed_objects")
    print()

    sample = collection.query.fetch_objects(limit=3, include_vector=True)
    for obj in sample.objects:
        vec = obj.vector.get(VECTOR_NAME, [])
        section_path = obj.properties.get("section_path", [])
        breadcrumb = " > ".join(p for p in section_path if p) or "(no heading)"
        n_tokens = len(vec)
        dim = len(vec[0]) if vec else 0
        print(f"--- chunk_index={obj.properties.get('chunk_index')} [{obj.properties.get('block_type')}] "
              f"| {breadcrumb} | vector: {n_tokens} tokens x {dim} dims")
        print(str(obj.properties.get("text", ""))[:200])
        print()


if __name__ == "__main__":
    chunks = Chunk.load_all(INTERIM_DIR / "02_chunks.json")
    vectors = load_vectors(INTERIM_DIR / "03_embedded.npz")
    assert len(chunks) == len(vectors), f"chunk/vector count mismatch: {len(chunks)} vs {len(vectors)}"

    client = weaviate.connect_to_local()
    try:
        store_chunks(client, chunks, vectors)
        inspect(client, expected_count=len(chunks))
    finally:
        client.close()
