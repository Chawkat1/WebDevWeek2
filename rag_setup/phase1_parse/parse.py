"""Phase 1 -- Parse (2.1)

Runs MinerU (pipeline backend, GPU-accelerated) on a PDF and returns typed,
page-numbered blocks -- including multi-level heading levels, needed for
hierarchical chunking in Phase 2.

Backend note (2026-07-16): originally ran on vlm-engine, but that backend's
title detection is a flat is-this-a-heading classifier -- it emitted every
heading as text_level=1 (confirmed via MinerU's own raw model.json, which
carries no font-size signal at all), and even mistagged Table-of-Contents
lines as headings. Switched to pipeline, which does real font-size-based
multi-level heading clustering and doesn't have either problem -- see
data/interim/01_parsed_vlm.json for the old vlm-engine output, kept as
reference.

Run directly from a WSL terminal (not a Jupyter kernel -- kernel subprocesses
were failing NVML/GPU init in this environment):

    uv run python phase1_parse/parse.py
"""
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.schema import ParsedDoc

# Only matters if backend is switched back to vlm-engine: vLLM's FlashInfer sampler
# JIT-compiles a CUDA kernel via nvcc at first use, and this WSL environment has the
# GPU driver/runtime but not the CUDA Toolkit (nvcc), so that JIT build fails. Disabling
# it falls back to vLLM's PyTorch-native sampler. The pipeline backend doesn't invoke
# vLLM at all, so this is currently a no-op -- left in place in case vlm-engine returns.
os.environ.setdefault("VLLM_USE_FLASHINFER_SAMPLER", "0")

SOURCE_PDF = Path(__file__).resolve().parent.parent / "data" / "CIS_Controls__v8__Critical_Security_Controls__2023_08.pdf"
INTERIM_DIR = Path(__file__).resolve().parent.parent / "data" / "interim"
OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output"


def parse_document(file_path: str, backend: str = "pipeline") -> ParsedDoc:
    """
    Runs MinerU on a PDF and returns a structured object with
    typed blocks (text, table, formula, image) and page numbers.
    No chunking happens here.
    """
    file_path = Path(file_path)
    doc_output_dir = OUTPUT_DIR / file_path.stem

    cmd = [
        "mineru",
        "-p", str(file_path),
        "-o", str(OUTPUT_DIR),
        "-b", backend,
    ]
    # This is a multi-minute GPU job (VLM/pipeline engine startup + 80+ pages), so stream
    # MinerU's progress live instead of going silent until the end -- but also tee it to a
    # log file, since terminal scrollback is easy to lose and warnings are worth keeping.
    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    log_path = INTERIM_DIR / f"mineru_{backend}.log"
    with open(log_path, "w", encoding="utf-8") as log_file:
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        for line in process.stdout:
            print(line, end="")
            log_file.write(line)
        process.wait()
    if process.returncode != 0:
        raise RuntimeError(f"MinerU failed (exit {process.returncode}) -- see {log_path}.")

    # MinerU nests output under a parse-method subfolder (e.g. "vlm") whose exact name
    # isn't part of the public API, so locate the files instead of hardcoding the path.
    # Picking the most-recently-modified match (not just the first) matters once more
    # than one backend has been run against the same PDF -- rglob's iteration order is
    # not guaranteed to prefer the run that just happened.
    try:
        md_path = max(doc_output_dir.rglob(f"{file_path.stem}.md"), key=lambda p: p.stat().st_mtime)
        content_list_path = max(
            doc_output_dir.rglob(f"{file_path.stem}_content_list.json"), key=lambda p: p.stat().st_mtime
        )
    except ValueError:
        found = list(doc_output_dir.rglob("*")) if doc_output_dir.exists() else []
        raise RuntimeError(
            f"MinerU reported success but expected output files were not found under "
            f"{doc_output_dir}. Found instead: {found}"
        )

    markdown = md_path.read_text(encoding="utf-8")
    blocks = json.loads(content_list_path.read_text(encoding="utf-8"))

    return ParsedDoc(
        markdown=markdown,
        blocks=blocks,
        source_path=str(file_path),
        output_dir=str(md_path.parent),
    )


def inspect(doc: ParsedDoc) -> None:
    """Sanity checks before trusting this as input to chunking: what block types did
    MinerU find, did it detect the section/subsection headings CIS Controls v8 uses
    (needed for hierarchical chunking), and did tables come through structured rather
    than as garbled text."""
    print(f"{len(doc.blocks)} blocks total")
    print(f"output written under: {doc.output_dir}\n")

    type_counts = Counter(b["type"] for b in doc.blocks)
    print("Block type counts:", dict(type_counts))

    pages = {b["page_idx"] for b in doc.blocks}
    print(f"Pages covered: {min(pages)}-{max(pages)} ({len(pages)} distinct page indices)\n")

    headings = [b for b in doc.blocks if b.get("text_level")]
    print(f"{len(headings)} headings detected out of {len(doc.blocks)} blocks")
    for b in headings[:60]:
        indent = "  " * (b["text_level"] - 1)
        print(f"{indent}[L{b['text_level']} p{b['page_idx']}] {b['text']}")
    print()

    tables = [b for b in doc.blocks if b["type"] == "table"]
    print(f"{len(tables)} tables detected")
    if tables:
        sample = tables[0]
        print("Sample table keys:", list(sample.keys()))
        print("Sample table HTML (first 500 chars):\n", sample.get("table_body", "")[:500])

    print("\n--- markdown preview ---")
    print(doc.markdown[:1500])


if __name__ == "__main__":
    doc = parse_document(str(SOURCE_PDF))
    inspect(doc)

    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    out_path = INTERIM_DIR / "01_parsed.json"
    doc.save(out_path)
    print(f"\nSaved parsed doc -> {out_path}")