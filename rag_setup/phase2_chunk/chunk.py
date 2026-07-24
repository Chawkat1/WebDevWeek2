"""Phase 2 -- Chunk (2.2)

Hierarchical chunking, driven directly by MinerU's block types from Phase 1 --
not a re-parse of the Markdown. Walks doc.blocks in order, tracks the current
heading path from text_level, and treats headings as hard section breaks.
Within a section, running text is split further only if it exceeds chunk_size
tokens; tables, images, charts, and code blocks are kept as single atomic
chunks (splitting an HTML table mid-row would corrupt it). Running
headers/footers/page numbers (MinerU types header/footer/page_number/
aside_text/page_footnote) are dropped as noise.

Interim tokenizer note: chunk_size/overlap are counted with tiktoken
(cl100k_base) as a placeholder proxy for ColBERT's own tokenizer. Default
chunk_size=220 (2026-07-16, revised down from an initial guess of 512, then up
from an overshoot of 150): ColBERT's real document_length measured at 300
tokens (its own tokenizer), and real tokens run consistently higher than
tiktoken's count for this content -- 220 targets comfortably under 300 while
staying inside the ~200-512 range that's generally considered healthy for
retrieval chunks, rather than needlessly starving them.

Safeguard self-containment (2026-07-16): CIS Controls' Safeguards tables
mostly bundle a header row with several data rows into one MinerU table
block, but occasionally emit a lone data row as its own single-row table
block immediately followed by a separate descriptive paragraph as its own
"text" block. Read alone, that paragraph never mentions which safeguard it
describes. Fixed two ways:
  - Multi-row table blocks are split into one chunk per safeguard entry (a
    row starting with a number like "3.7" starts a new entry; a following
    row with no such number -- MinerU sometimes wraps a safeguard's
    description across two <tr>s -- is treated as a continuation of the
    same entry), with the header row prepended to every entry.
  - A standalone single-row table's identifying "<number> <title>" is
    tracked and prepended to the very next "text" block, so the paragraph
    that follows a bare "3.7 | Establish and Maintain a Data Classification
    Scheme | ..." row now opens with "3.7 Establish and Maintain a Data
    Classification Scheme" instead of reading as an unattributed paragraph.
Both paths keep the underlying table row/chunk too (per-safeguard structured
facts like IG level and security function are exactly the kind of detail a
RAG system should keep queryable, not just fold into prose).

Boilerplate/fragment cleanup (2026-07-16): a handful of MinerU "text" blocks
are page furniture that isn't caught by the type-based drop list above --
e.g. a lone "Version 8" title-page fragment, or a "SAFEGUARDS TOTAL / 12 /
7/12 / IG3 12/12" stat-widget whose pieces MinerU emits as separate text
blocks. After the main pass, chunk_document() drops/merges short "text"
chunks: fewer than ~5 words, or no run of 3+ lowercase letters anywhere (a
label/stat block, not a sentence), is dropped outright; 5-19 words is merged
into the nearest compatible neighbor (same section) instead, since a real
but too-short fragment still carries content worth keeping attached to
something.

Run directly from a WSL terminal:

    uv run python phase2_chunk/chunk.py
"""
import re
import sys
from collections import Counter
from pathlib import Path

import tiktoken
from langchain_text_splitters import RecursiveCharacterTextSplitter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.schema import Chunk, ParsedDoc

INTERIM_DIR = Path(__file__).resolve().parent.parent / "data" / "interim"

SAFEGUARD_ID_RE = re.compile(r"^\d+\.\d+")


def _table_rows(table_html: str) -> list[str]:
    return re.findall(r"<tr>.*?</tr>", table_html, flags=re.DOTALL)


def _table_cells(row_html: str) -> list[str]:
    cells = re.findall(r"<td[^>]*>(.*?)</td>", row_html, flags=re.DOTALL)
    return [re.sub(r"<[^>]+>", "", c).strip() for c in cells]


def _first_table_row(table_html: str) -> str:
    match = re.search(r"<tr>.*?</tr>", table_html, flags=re.DOTALL)
    return match.group(0) if match else ""


def _row_char_len(row_html: str) -> int:
    return sum(len(c) for c in _table_cells(row_html))


def _looks_like_header_row(row: str, data_rows: list[str]) -> bool:
    """
    Not every multi-row table has a header row -- e.g. the glossary table's
    first row is already real data ("Administrator accounts | Dedicated
    accounts..."), not column labels. Column headers ("NUMBER", "ASSET TYPE",
    ...) run noticeably shorter than the data rows below them; calibrated
    against this doc's real safeguards-table header (~61 chars vs. ~175 avg
    for its data rows) and the glossary's non-header first row (~356 chars
    vs. ~385 avg for the rows after it) -- a >=2x gap cleanly separates them.
    """
    sample = [r for r in data_rows[:5] if r]
    if not sample:
        return False
    avg_data_len = sum(_row_char_len(r) for r in sample) / len(sample)
    return avg_data_len > 0 and _row_char_len(row) < avg_data_len * 0.5


def _row_id_and_title(row_html: str) -> str:
    """
    Extracts a plain "<number> <title>" string from a safeguard table row, e.g.
    "3.7 Establish and Maintain a Data Classification Scheme" -- used to prefix
    the descriptive paragraph that follows a standalone single-row table block,
    since that paragraph otherwise never states which safeguard it describes.
    The ID isn't always in the same column (see the has_id_row note in
    chunk_document below), so this checks the first two cells rather than
    assuming cells[0].
    """
    cells = _table_cells(row_html)
    if not cells:
        return ""
    for i, cell in enumerate(cells[:2]):
        cell = cell.strip()
        if not SAFEGUARD_ID_RE.match(cell):
            continue
        if len(cell.split(None, 1)) > 1:
            return cell  # id and title already combined in this cell
        if i + 1 < len(cells) and cells[i + 1].strip():
            return f"{cell} {cells[i + 1].strip()}".strip()
        return cell
    return cells[0].strip()


def _visual_block_text(block: dict, caption_key: str, footnote_key: str) -> str:
    parts = [
        *block.get(caption_key, []),
        block.get("content", ""),
        *block.get(footnote_key, []),
    ]
    return "\n".join(p for p in parts if p)


def _looks_like_noise(text: str) -> bool:
    """Digit/label-heavy fragments (stat widgets like 'SAFEGUARDS TOTAL / 12 /
    7/12 / IG3 12/12') read as noise regardless of length -- no run of 3+
    lowercase letters anywhere means there's no real prose content to lose."""
    return not re.search(r"[a-z]{3,}", text)


def _clean_short_fragments(chunks: list[Chunk], drop_words: int = 5, merge_words: int = 20) -> list[Chunk]:
    """
    Drops or merges short/noise "text" chunks after the main pass: MinerU
    emits some page furniture (stat widgets, stray title fragments) as
    ordinary text blocks that the type-based noise filter in the main loop
    never sees. Tables/images/code are left alone -- they're already
    self-contained by construction, and shortness there is expected (a
    per-safeguard table entry is legitimately compact).
    """
    result: list[Chunk] = []
    pending_text: str | None = None
    pending_pages: list[int] = []

    for c in chunks:
        if c.block_type != "text":
            result.append(c)
            continue

        word_count = len(c.text.split())
        is_noise = word_count < drop_words or _looks_like_noise(c.text)
        is_short = is_noise or word_count < merge_words

        if is_noise:
            continue  # unrecoverable page furniture -- drop outright

        if is_short:
            if result and result[-1].block_type == "text" and result[-1].section_path == c.section_path:
                prev = result[-1]
                prev.text = f"{prev.text}\n\n{c.text}".strip()
                prev.page_end = max(prev.page_end, c.page_end)
            else:
                pending_text = f"{pending_text}\n\n{c.text}".strip() if pending_text else c.text
                pending_pages.extend([c.page_start, c.page_end])
            continue

        if pending_text:
            c.text = f"{pending_text}\n\n{c.text}".strip()
            c.page_start = min(c.page_start, *pending_pages)
            pending_text, pending_pages = None, []

        result.append(c)

    for i, c in enumerate(result):
        c.chunk_index = i
    return result


def chunk_document(parsed_doc: ParsedDoc, chunk_size: int = 220, overlap: int = 30) -> list[Chunk]:
    """
    Hierarchical chunking: MinerU headings (text_level) are hard section
    breaks; running text within a section is further split on a token
    budget. Tables/images/charts/code are kept as single atomic chunks.
    """
    splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
        encoding_name="cl100k_base",
        chunk_size=chunk_size,
        chunk_overlap=overlap,
    )
    source_doc_id = Path(parsed_doc.source_path).stem
    chunks: list[Chunk] = []
    heading_path: list[str] = []

    def flush(text: str, pages: list[int], block_type: str) -> None:
        text = text.strip()
        if not text or not pages:
            return
        pieces = splitter.split_text(text) if block_type == "text" else [text]
        for piece in pieces:
            if not piece.strip():
                continue
            chunks.append(Chunk(
                text=piece,
                section_path=list(heading_path),
                page_start=min(pages),
                page_end=max(pages),
                source_doc_id=source_doc_id,
                chunk_index=len(chunks),
                block_type=block_type,
            ))

    buffer_text = ""
    buffer_pages: list[int] = []

    # See module docstring ("Safeguard self-containment") for what these track.
    last_table_header_row: str | None = None
    pending_safeguard_prefix: str | None = None

    for block in parsed_doc.blocks:
        btype = block.get("type")
        page_idx = block.get("page_idx", 0)

        if btype == "text" and block.get("text_level"):
            flush(buffer_text, buffer_pages, "text")
            buffer_text, buffer_pages = "", []
            last_table_header_row = None
            pending_safeguard_prefix = None

            level = block["text_level"]
            heading_path[:] = heading_path[: level - 1]
            while len(heading_path) < level - 1:
                heading_path.append("")
            heading_path.append(block.get("text", ""))
            continue

        if btype == "table":
            flush(buffer_text, buffer_pages, "text")
            buffer_text, buffer_pages = "", []
            caption = " ".join(block.get("table_caption", []))
            footnote = " ".join(block.get("table_footnote", []))
            # table_body is a dict key MinerU sometimes emits as JSON null (extraction
            # failure) rather than omitting -- `.get(key, "")` only applies the default
            # when the key is absent, not when its value is None, so normalize explicitly.
            body = block.get("table_body") or ""

            if body.count("<tr>") > 1:
                rows = _table_rows(body)
                if _looks_like_header_row(rows[0], rows[1:]):
                    header_row, data_rows = rows[0], rows[1:]
                else:
                    header_row, data_rows = "", rows  # e.g. the glossary table: no header row at all
                last_table_header_row = header_row or None

                # The safeguard ID isn't always in the same column -- e.g. the appendix's
                # "Controls and Safeguards Index" table has an extra leading CONTROL-number
                # column, so a row's safeguard ID lands in cells[1] whenever cells[0] is used
                # for that instead. Check the first two cells rather than assuming a fixed
                # position.
                def _has_id(cells: list[str]) -> bool:
                    return any(SAFEGUARD_ID_RE.match(c) for c in cells[:2])

                has_id_row = any(_has_id(cells) for row in data_rows if (cells := _table_cells(row)))

                entries: list[list[str]] = []
                for row in data_rows:
                    cells = _table_cells(row)
                    if not any(c.strip() for c in cells):
                        continue  # pure visual spacer row -- no content to keep
                    # Safeguard-style tables: a new numbered row starts a new entry, an
                    # unnumbered row continues the previous one (MinerU sometimes wraps a
                    # description across two <tr>s). Tables with no numbering signal at all
                    # (e.g. the glossary) have no continuation-row convention to detect --
                    # split one row per entry instead.
                    starts_new = _has_id(cells) if has_id_row else True
                    if starts_new or not entries:
                        entries.append([row])
                    else:
                        entries[-1].append(row)

                for entry_rows in entries:
                    entry_html = f"<table>{header_row}{''.join(entry_rows)}</table>"
                    entry_text = "\n".join(p for p in (caption, entry_html, footnote) if p)
                    flush(entry_text, [page_idx], "table")

                # A single-row entry has no embedded continuation/description row of its
                # own, so (like the standalone single-row case below) its description may
                # arrive as a separate following "text" block -- track it the same way. A
                # multi-row entry already carries its own description via continuation
                # rows (e.g. CIS's 3.1-3.4 bundle), so no prefix is needed for whatever
                # unrelated content follows.
                if entries and len(entries[-1]) == 1:
                    pending_safeguard_prefix = _row_id_and_title(entries[-1][0]) or None
                else:
                    pending_safeguard_prefix = None
                continue

            pending_safeguard_prefix = _row_id_and_title(body) or None
            if body and last_table_header_row and last_table_header_row not in body:
                inner = body.removeprefix("<table>").removesuffix("</table>")
                body = f"<table>{last_table_header_row}{inner}</table>"

            table_text = "\n".join(p for p in (caption, body, footnote) if p)
            flush(table_text, [page_idx], "table")
            continue

        if btype in ("image", "chart"):
            flush(buffer_text, buffer_pages, "text")
            buffer_text, buffer_pages = "", []
            caption_key, footnote_key = f"{btype}_caption", f"{btype}_footnote"
            visual_text = _visual_block_text(block, caption_key, footnote_key)
            flush(visual_text, [page_idx], btype)
            continue

        if btype == "code":
            flush(buffer_text, buffer_pages, "text")
            buffer_text, buffer_pages = "", []
            caption = " ".join(block.get("code_caption", []))
            body = block.get("code_body", "")
            code_text = "\n".join(p for p in (caption, body) if p)
            flush(code_text, [page_idx], "code")
            continue

        if btype in ("text", "equation"):
            if not buffer_text and pending_safeguard_prefix:
                buffer_text = pending_safeguard_prefix + "\n"
                pending_safeguard_prefix = None
            buffer_text += block.get("text", "") + "\n\n"
            buffer_pages.append(page_idx)
        elif btype == "list":
            items = block.get("list_items", [])
            buffer_text += "\n".join(f"- {i}" for i in items) + "\n\n"
            buffer_pages.append(page_idx)
        # everything else (header, footer, page_number, aside_text, page_footnote,
        # ref_text, phonetic, discarded, ...) is page furniture / noise -- skipped.

    flush(buffer_text, buffer_pages, "text")
    return _clean_short_fragments(chunks)


def inspect(chunks: list[Chunk], chunk_size: int = 220) -> None:
    """Sanity-check before moving to embedding: are section breadcrumbs sensible
    (not empty/garbled), is the token-size distribution reasonable relative to
    chunk_size, and do a couple of sample chunks read as coherent,
    self-contained passages."""
    enc = tiktoken.get_encoding("cl100k_base")
    token_counts = [len(enc.encode(c.text)) for c in chunks]

    print(f"{len(chunks)} chunks")
    print("Block type counts:", dict(Counter(c.block_type for c in chunks)))
    print(f"Token count -- min {min(token_counts)}, max {max(token_counts)}, "
          f"avg {sum(token_counts)/len(token_counts):.0f}")
    over_budget = sum(1 for t in token_counts if t > chunk_size)
    print(f"Chunks over the {chunk_size}-token budget: {over_budget} (expected: only atomic tables/images/etc.)\n")

    for c in chunks[:5] + chunks[len(chunks) // 2 : len(chunks) // 2 + 3]:
        breadcrumb = " > ".join(p for p in c.section_path if p) or "(no heading)"
        print(f"--- chunk {c.chunk_index} [{c.block_type}] p{c.page_start}-{c.page_end} | {breadcrumb}")
        print(c.text[:300])
        print()


if __name__ == "__main__":
    doc = ParsedDoc.load(INTERIM_DIR / "01_parsed.json")
    chunks = chunk_document(doc)
    inspect(chunks, chunk_size=220)

    out_path = INTERIM_DIR / "02_chunks.json"
    Chunk.save_all(chunks, out_path)
    print(f"Saved chunks -> {out_path}")
