"""Shared dataclasses passed between pipeline phases, plus JSON load/save helpers.

Each phase script writes its output to data/interim/ as JSON (or JSON + a
companion .npz for the embedding vectors, which are ragged per-chunk and too
large to serialize as text efficiently). The next phase's script reads that
file back into these dataclasses -- no shared Python process, no notebook.
"""
import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class ParsedDoc:
    markdown: str
    blocks: list[dict]  # each block: type, text/content, page_idx, bbox, optional text_level (heading level)
    source_path: str
    output_dir: str

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(asdict(self)), encoding="utf-8")

    @staticmethod
    def load(path: str | Path) -> "ParsedDoc":
        return ParsedDoc(**json.loads(Path(path).read_text(encoding="utf-8")))


@dataclass
class Chunk:
    text: str
    section_path: list[str]  # heading breadcrumb, e.g. ["Governance", "5.1 Establish..."]
    page_start: int
    page_end: int
    source_doc_id: str
    chunk_index: int
    block_type: str  # "text" | "table" | "image" | "chart" | "code"

    @staticmethod
    def save_all(chunks: list["Chunk"], path: str | Path) -> None:
        Path(path).write_text(json.dumps([asdict(c) for c in chunks]), encoding="utf-8")

    @staticmethod
    def load_all(path: str | Path) -> list["Chunk"]:
        return [Chunk(**d) for d in json.loads(Path(path).read_text(encoding="utf-8"))]


@dataclass
class EmbeddedChunk:
    chunk: Chunk
    vector: list[list[float]]  # one row per token -- late-interaction, not a single pooled vector