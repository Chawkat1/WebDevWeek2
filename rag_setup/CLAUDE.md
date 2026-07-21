# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Starter/teaching project for an "Internal Ship Program" RAG (Retrieval-Augmented Generation) track.
It builds the **ingestion half** of a RAG pipeline entirely with local, open-source models (no API
keys, no data leaving the machine):

```
PDF → 2.1 Parse → 2.2 Chunk → 2.3 Embed → 2.4 Store → 2.5 Retrieve → 2.6 Rerank → 2.7 Generate
```

**As of 2026-07-16, the pipeline moved off the Jupyter notebook to plain per-phase scripts**, run
directly in a WSL terminal — see "Notebook → scripts migration" below for why. The real work now
lives in `phase1_parse/`, `phase2_chunk/`, `phase3_embed/` (and future `phase4_store/`, etc.), not
in `main.py` (`main.py` is an unrelated `uv init` placeholder that just prints a greeting — don't
confuse it with the pipeline). `notebooks/01_RAG_setup.ipynb` still exists with the original,
proven-out Phase 1–3 code but is no longer edited or run — kept only as reference until the user
decides to delete it.

`Plan/` holds the design docs driving this build: `functions.txt` (signature-level plan for every
pipeline function, kept in sync with decisions as they're made), `RAG_Pipeline_Reference_Guide.pdf`
(general RAG background), and `image.png` (target architecture diagram — note it has a numbering
typo, two boxes both labeled "2.7"; `functions.txt` and this doc use the corrected 2.5/2.6/2.7).

## Environment — read before touching parsing/embedding code

- **Everything runs inside WSL**, in the same project directory (mounted from Windows), using the
  same `.venv`/`uv.lock` the notebook used. `pyproject.toml`/`uv.lock` changes are off-limits per
  explicit user instruction — work within the already-installed deps.
- **GPU is available and expected to be used**: local RTX 5080 (16GB VRAM) + Core i9 Ultra. MinerU's
  `pipeline` backend and the eventual ColBERT/Qwen3 models should run on GPU, not fall back to CPU.
- **Notebook → scripts migration (2026-07-16):** running Phase 1 (`parse_document`, which shells
  out to `mineru`) from inside the Jupyter kernel failed with `Can't initialize NVML` /
  `RuntimeError: Device string must not be empty` — PyTorch/vLLM couldn't see the GPU at all *from
  that kernel's subprocess*, a different and more fundamental failure than the known `nvcc`
  JIT issue below (it never got far enough to hit that). This looked like a kernel-process
  environment issue (e.g. `LD_LIBRARY_PATH` not inherited the same way a login shell gets it), not
  a system-wide GPU problem. Rather than debug the kernel's environment, the user decided to drop
  the Jupyter dependency entirely and run each phase as a plain script from a WSL terminal instead
  (`uv run python phase1_parse/parse.py`, etc.) — simpler, and sidesteps the kernel-subprocess
  environment question altogether. **This has not yet been confirmed to fix the GPU-visibility
  issue** — that's the first thing to check when the user runs the new scripts.
- **Known gotcha, currently dormant since the backend switch below:** this WSL environment has the
  NVIDIA driver/CUDA runtime but not the full CUDA Toolkit (`nvcc`). MinerU's `vlm-engine` backend
  (no longer used — see Architecture) ran on vLLM, which JIT-compiles a FlashInfer sampling kernel
  via `nvcc` on first use; that failed with `Could not find nvcc and default cuda_home=
  '/usr/local/cuda' doesn't exist`. The `pipeline` backend doesn't invoke vLLM at all, so this
  doesn't currently bite, but `phase1_parse/parse.py` still sets `VLLM_USE_FLASHINFER_SAMPLER=0`
  defensively in case `vlm-engine` is ever used again.
- I do not have direct execution access to the user's WSL shell from here. Treat script edits as
  needing the user to actually run them (`uv run python phase<N>_.../....py`) — don't assume a run
  succeeded just because the code was written correctly.
- **`pylate` (ColBERT library) is installed but NOT declared anywhere** — the user ran
  `uv pip install pylate` directly into `.venv`, deliberately bypassing `pyproject.toml`/`uv.lock`
  per the no-changes constraint above. This means **a future `uv sync` will silently remove it**
  (uv prunes anything not in `pyproject.toml`). If `import pylate` starts failing after a `uv sync`,
  this is why — rerun `uv pip install pylate` (same WSL venv) rather than assuming something broke.
- **`deepeval` (Phase 7 Evaluate) is installed the same bypass way as `pylate`** — `uv pip install
  deepeval` directly into `.venv`, not declared in `pyproject.toml`/`uv.lock`. Same risk: a future
  `uv sync` silently removes it; reinstall the same way if `import deepeval` starts failing.
  **`deepeval.models.OllamaModel` also needs the separate `ollama` Python package** (`uv pip install
  ollama`, same bypass — confirmed 2026-07-16 via `DeepEvalError: OllamaModel requires the `ollama`
  package`). This is unrelated to the Ollama *application* already running on Windows for Phase 6 —
  it's a Python client library `OllamaModel` calls internally, installed separately in the WSL venv.
  **Same pattern hits `deepeval.models.GeminiModel`, needing `google-genai`** (`uv pip install
  google-genai`, confirmed 2026-07-17 via `DeepEvalError: GeminiModel requires the `google.genai`
  package`) — not yet installed as of writing; the Gemini-judge path in `phase7_evaluate/evaluate.py`
  is blocked on this until it is.
- **`sentence-transformers` must stay pinned to `5.3.0`, and `uv run` needs `--no-sync` to respect
  that pin (2026-07-16, found while debugging Phase 3):** whatever `pyproject.toml`/`uv.lock`
  resolves for `sentence-transformers` (currently `5.5.1`) breaks `pylate`'s custom Dense-module
  loading — `pylate`'s `modules.json` declares its Dense layer as `pylate.models.Dense.Dense`, but
  under `5.5.1` that type resolution fails silently and it falls back to loading a plain
  `sentence_transformers.models.Dense`, which then hits `KeyError: 'activation_function'` inside
  `pylate/models/Dense.py`'s `from_sentence_transformers` (confirmed by wrapping that method and
  observing it never even gets called under `5.3.0` — the module loads correctly as pylate's own
  Dense from the start). Fix: `uv pip install "sentence-transformers==5.3.0"`, then **always invoke
  Phase 3 (and anything else touching `pylate`) as `uv run --no-sync python phase3_embed/embed.py`**
  — plain `uv run` re-syncs the venv against the lockfile first and silently reinstalls `5.5.1`,
  undoing the pin every time. **Confirmed 2026-07-16 that this bites even from an unrelated plain
  `uv run` call**: running `uv run python phase2_chunk/chunk.py` (no `--no-sync`, and `chunk.py`
  doesn't even import `sentence-transformers`) still re-synced the whole venv as a side effect and
  silently reverted the pin, so the very next `uv run --no-sync python phase3_embed/embed.py` hit
  the same `KeyError` again — `--no-sync` only protects its own invocation, it doesn't undo damage
  from an earlier plain `uv run`. Safest going forward: use `--no-sync` on **every** `uv run` in
  this project, not just Phase 3's, and re-run `uv pip install "sentence-transformers==5.3.0"`
  first if the pin has already been clobbered. If this starts failing again with the same
  `KeyError`, check `sentence_transformers.__version__` first before re-debugging from scratch.
- **Ollama runs on the Windows host, not WSL, and needs `OLLAMA_HOST=0.0.0.0:11434` to be reachable
  from Phase 6 (2026-07-16):** confirmed via `ollama list` (only shows the model on Windows) and
  `Get-NetTCPConnection -LocalPort 11434` (showed `LocalAddress=127.0.0.1`, loopback-only). Unlike
  Docker Desktop (which sets up its own WSL-integration proxy), a native Windows process bound to
  `127.0.0.1` is NOT automatically reachable from WSL2's separate network namespace via `localhost`
  — connections get refused instantly (WSL's own loopback has nothing listening on that port, not a
  routing/timeout issue). Fix, on Windows: `setx OLLAMA_HOST "0.0.0.0:11434"`, then fully quit and
  relaunch Ollama (it's two user processes, `ollama.exe` + `ollama app.exe` — no Windows Service to
  restart) so the new binding takes effect. `phase6_generate/generate.py`'s `_default_ollama_host()`
  then reaches it via the Windows host's WSL-visible IP. **First attempt used `/etc/resolv.conf`'s
  `nameserver` entry for that IP — wrong on this network**: this machine's WSL nameserver is a
  corporate DNS server (`10.255.255.254`, domain `darbeirut.com`), not the WSL2 host gateway; the
  actual reachable IP (confirmed via `Get-NetIPAddress` on Windows, interface `vEthernet (WSL (Hyper-V
  firewall))`) was `172.18.160.1` instead. Switched to parsing `ip route show default`'s gateway
  instead, which reflects WSL2's actual network routing (unaffected by DNS policy, unlike
  `/etc/resolv.conf`) — more reliable in general, not just a fix for this one network. An explicit
  `OLLAMA_HOST` env var still overrides both if ever needed.
- **FastAPI backend added 2026-07-21, same bypass-install pattern as `pylate`/`deepeval`/`ollama`/
  `google-genai` above**: `fastapi`, `uvicorn`, `sse-starlette`, `httpx` installed via `uv pip
  install` directly into this `.venv`, not declared in `pyproject.toml`/`uv.lock` — a future `uv
  sync` will silently remove them too. The backend itself lives outside this folder, at
  `../backend/` (sibling to `rag_setup/`), and imports `retrieve()`/`generate()`'s pieces via
  `sys.path` injection from `backend/rag/bridge.py` rather than this folder importing anything back
  — `rag_setup/` itself is untouched by the backend's existence. Run it with `uv run --no-sync
  uvicorn backend.main:app --reload --app-dir ..` from inside `rag_setup/` (needs `--no-sync` for
  the same `sentence-transformers==5.3.0` pin reason as every other command here, since retrieval
  still goes through `phase5_retrieve.retrieve`, which loads the ColBERT model).
- **`sqlalchemy` added 2026-07-21, same bypass pattern**, for the backend's chat/message
  persistence (`backend/repositories/`) — a sqlite file at `backend/data/app.db`. Sync engine, not
  `aiosqlite`, since every DB call is already `run_in_threadpool`'d from async route/service code,
  same as the Weaviate client. Also not declared in `pyproject.toml`/`uv.lock`.

## Commands

Dependency management uses `uv` (reads `pyproject.toml` + `uv.lock`) — **do not modify
`pyproject.toml`/`uv.lock`** unless explicitly asked; work within what's already installed:

```bash
uv sync                                       # install/sync deps into .venv (rarely needed -- venv already built)
uv run --no-sync python phase1_parse/parse.py # Phase 1: parse the sample PDF -> data/interim/01_parsed.json
uv run --no-sync python phase2_chunk/chunk.py # Phase 2: chunk it -> data/interim/02_chunks.json
uv run --no-sync python phase3_embed/embed.py # Phase 3: embed it -> data/interim/03_embedded.npz
uv run --no-sync python phase4_store/store.py # Phase 4: store it -> Weaviate (must be running, see below)
```

`--no-sync` on every invocation, not just Phase 3's — see the `sentence-transformers` pin note
above; a plain `uv run` on *any* phase silently reverts it via a full venv re-sync, even for a
script that doesn't touch `sentence-transformers` at all.

Run these **from a WSL terminal**, not a Jupyter kernel — see "Notebook → scripts migration" above.
Each phase script reads the previous phase's output from `data/interim/` and writes its own; there
is no shared Python process between phases. Common dataclasses (`ParsedDoc`, `Chunk`,
`EmbeddedChunk`) live in `common/schema.py`. There is no test suite, lint config, or build step in
this repo — verification happens by running the scripts and reading their printed inspection output.

### Vector store (Weaviate)

Stage 2.4 stores embeddings in Weaviate. Run it via Docker:

```bash
docker run -p 8080:8080 -p 50051:50051 cr.weaviate.io/semitechnologies/weaviate:1.38.4
```

**Tag bumped 2026-07-16** from the originally-pinned `1.27.0`, which predates multi-vector support
entirely. Confirmed via Weaviate's own docs/release notes: native multi-vector collections
(`Configure.MultiVectors`) need >=1.29/1.30, and MUVERA encoding (what Architecture's 2.5 Retrieve
row refers to as "MUVERA-encoded HNSW") needs >=1.31 specifically (shipped June 2025). `1.38.4` was
the current stable tag on Docker Hub as of this check — comfortably past both minimums.
`weaviate-client>=4.21.2` (already in `pyproject.toml`) supports `Configure.MultiVectors` from
client `4.16.0` onward, so no dependency change was needed.

## Architecture

Pipeline stages and the confirmed tool for each (see `Plan/functions.txt` for full signatures):

| Stage | Purpose | Tool |
|-------|---------|------|
| 2.1 Parse | PDF → typed blocks (text/table/formula/image) + heading levels | `mineru` CLI, `pipeline` backend (GPU) |
| 2.2 Chunk | Typed blocks → retrieval-sized chunks, **hierarchical by section** | `langchain-text-splitters`, driven by MinerU's block hierarchy |
| 2.3 Embed | Chunks → **per-token** vectors (late-interaction, not single pooled vectors) | ColBERT via `pylate`, model `lightonai/GTE-ModernColBERT-v1` |
| 2.4 Store | Multi-vectors → searchable DB | `weaviate-client` (direct, not `langchain-weaviate` — see below) + Weaviate (native multi-vector index) |
| 2.5 Retrieve | Query → top-k candidates | Weaviate **hybrid search** (ColBERT multi-vector ANN + BM25, fused) — not vector-only, see below |
| 2.6 Rerank | Optional precision pass over candidates | bge-reranker cross-encoder — **on/off toggle, decided empirically** (see below), not an assumed step |
| 2.7 Generate | Context + query → answer | Qwen3 4B via Ollama |
| Evaluate | Score pipeline output against a golden set | DeepEval (Faithfulness, Answer Relevancy, Contextual Precision/Recall/Relevancy), local Ollama judge |

**Parsing (2.1) is settled on MinerU**, not `langchain-unstructured` — chosen specifically for
better header/bold detection, which hierarchical chunking (2.2) depends on. **Backend is `pipeline`,
not `vlm-engine`** (switched 2026-07-16): `vlm-engine`'s title detection turned out to be a flat
is-this-a-heading classifier — every heading came back `text_level=1` with no font-size signal at
all (confirmed via MinerU's raw `model.json`), and it even mistagged Table-of-Contents lines as
headings. `pipeline` (classic DocLayout-YOLO + OCR, font-size-based heading clustering) produces
real multi-level hierarchy on the same PDF (10×L1 chapters, 94×L2 sub-sections) with no TOC
mistagging — see `data/interim/01_parsed_vlm.json` for the old `vlm-engine` output, kept as
reference. `parse_document()` in `phase1_parse/parse.py` shells out to the `mineru` CLI and returns
a `ParsedDoc` (`markdown` string + `blocks: list[dict]`, each with `type`, `text`/`content`,
`page_idx`, `bbox`, and `text_level` on headings). It locates MinerU's output files by globbing
under `output/<pdf-stem>/` and picking the most-recently-modified match rather than assuming a
fixed subfolder name or trusting glob iteration order, since MinerU nests output under an internal
parse-method folder (e.g. `pipeline` → `auto/`, `vlm-engine` → `vlm/`) that isn't part of its
public API, and re-running with a different backend leaves both subfolders present. MinerU's
terminal output is now also teed to `data/interim/mineru_<backend>.log` (not just streamed) so
warnings survive past scrollback. LangChain's role in this project is orchestration (splitters,
embedding wrapper, Weaviate integration) — not parsing.

**Chunking (2.2) is implemented**: `chunk_document()` in `phase2_chunk/chunk.py` walks
`doc.blocks` directly (not a re-parse of the Markdown), treating `text_level` headings as hard
section breaks and accumulating a breadcrumb `section_path` per chunk. Running text is further
split with `RecursiveCharacterTextSplitter` counted via `tiktoken` (`cl100k_base`) as an **interim**
token-size proxy, default `chunk_size=220`/`overlap=30` (2026-07-16: 512→150 was an overshoot in the
other direction — 220 targets comfortably under ColBERT's real 300-token budget while staying in
the ~200-512 range generally considered healthy for retrieval chunks; see Embedding below). Page
furniture (`header`/`footer`/`page_number`/`aside_text`/`page_footnote`/`ref_text`) is dropped as
noise by omission.

**Table handling was substantially reworked 2026-07-16, driven by a user-supplied chunking rubric**
(token budget, self-containment, one-focused-topic, breadcrumb/metadata, no dangling references —
see that session's chat for the full rubric). Tables are never kept as one giant atomic chunk
anymore; `chunk_document()` always splits a multi-row table block into one chunk per entry:
  - A row starting with a safeguard-style ID (`^\d+\.\d+`, checked against the first *two* cells —
    the ID isn't always in the same column, e.g. the appendix's "Controls and Safeguards Index"
    table has an extra leading CONTROL-number column that pushes the safeguard ID from cells[0] to
    cells[1] on some rows) starts a new entry; a row with no such ID is a continuation of the
    previous entry (MinerU sometimes wraps a safeguard's description across two `<tr>`s).
  - If *no* row in the table has an ID at all (e.g. the glossary table), there's no
    continuation-row convention to detect, so it falls back to one entry per row.
  - Whether row 0 is a real header or already real data is detected by relative length
    (`_looks_like_header_row`): a genuine header runs noticeably shorter than the data rows below
    it (~61 vs ~175 avg chars, calibrated against the real Safeguards table); the glossary table's
    "row 0" is comparable in length to what follows (~356 vs ~385 avg) and is correctly *not*
    treated as a header, since it's already a real glossary entry.
  - Each entry chunk keeps the header prepended (or none, if there wasn't one) — self-contained,
    right-sized, still queryable as structured facts (IG level, security function, etc.), which
    is deliberately *not* collapsed into prose, per the rubric's "don't delete all tables" point.

**Self-containment for safeguard descriptions (2026-07-16)**: a standalone single-row table (no
embedded continuation row of its own) is very often followed by a separate "text" block describing
it — e.g. a bare `3.7 | Establish a Data Classification Scheme | Data | Identify` row followed by
"Establish and maintain an overall data classification scheme...", with nothing in the paragraph
itself saying which safeguard it's about. `chunk_document()` tracks a `pending_safeguard_prefix`
(the row's plain "`<number> <title>`", via `_row_id_and_title()`) set whenever a table entry has no
continuation row, and prepends it to the very next "text" block's buffer — so that paragraph now
opens with `"3.7 Establish and Maintain a Data Classification Scheme"` instead of reading as an
unattributed fragment. Applies uniformly to both the main-body Safeguards tables and the appendix
index (no longer specially left alone — the appendix now gets the same header/prefix treatment
as everywhere else; true redundancy between the two is still deferred to a future dedup pass, not
addressed here).

**Boilerplate/short-fragment cleanup (2026-07-16)**: some MinerU "text" blocks are page furniture
that isn't caught by the type-based drop list above — e.g. a lone `"Version 8"` title-page
fragment, or a `"SAFEGUARDS TOTAL / 12 / 7/12 / IG3 12/12"` stat-widget whose pieces MinerU emits
as separate text blocks. `_clean_short_fragments()` runs as a final pass over the assembled chunks
(table/image/code chunks are exempt — a compact per-safeguard table entry is legitimately short by
design): a "text" chunk under ~5 words, or with no run of 3+ lowercase letters anywhere (a
label/stat block, not a sentence, per `_looks_like_noise()`), is dropped outright; 5-19 words gets
merged into the nearest compatible neighbor (same `section_path`) instead of being dropped, since a
real but too-short fragment still carries content worth keeping attached to something.

**Embedding (2.3) is implemented**: `embed_chunks()` in `phase3_embed/embed.py` encodes each chunk
with `pylate`'s `ColBERT` model (default `lightonai/GTE-ModernColBERT-v1`, **not independently
re-verified against the live HF Hub** — if it fails to load, check huggingface.co/lightonai for the
current checkpoint name) in **document mode** (`is_query=False`), producing one ragged vector per
chunk — one row per token, not a single pooled vector. Because the vectors are ragged (token count
varies per chunk), they're persisted as a companion `data/interim/03_embedded.npz` (keyed by
`chunk_index`) rather than inline in the chunk JSON. Queries must be encoded separately with
`is_query=True` (asymmetric; using the wrong mode silently produces mismatched vectors, no error).
The loaded model is cached in `_colbert_models` by name so Phase 2.5 (Retrieve) can reuse it. The
section breadcrumb (`Chunk.section_path`) is prepended only for embedding, not stored in
`chunk.text`. See the Environment section above for the `sentence-transformers==5.3.0` /
`uv run --no-sync` requirement — without it, model loading fails with `KeyError:
'activation_function'`. **Truncation issue found, chunk_size retuned twice (2026-07-16)**:
ColBERT's real `document_length` measured at 300 tokens (its own tokenizer, via `embed.py`'s
`inspect()`) — under the original `chunk_size=512`, 71/244 chunks exceeded it (34 table, 37
**text** — 26% of all text chunks), enough to matter. First fix (`chunk_size=150`) undershot a
user-supplied rubric calling for chunks generally in the ~200-512 range; retuned to `chunk_size=220`
alongside the broader table/self-containment rework (see Chunking above). `inspect()`'s over-budget
breakdown prints by `block_type` so table/image overflow (expected, atomic, can't be shrunk) can be
told apart from text overflow. **Confirmed fixed 2026-07-16**: final real run came back 12/644
over budget, all `table`, zero `text` (down from 37/244 text chunks, 26%, before the rework).
`pad_documents()` in `embed.py` pads the ragged per-chunk vectors into a uniform tensor + mask
before scoring — `pylate`'s `colbert_scores` requires this explicitly and has no padding utility of
its own; Phase 2.5 (Retrieve) will need the same helper for any brute-force or pre-Weaviate scoring.

**Store (2.4) is implemented, and *not* using `langchain-weaviate`** despite what the Architecture
table originally planned: `langchain-weaviate`'s `WeaviateVectorStore` is built around LangChain's
standard one-embedding-per-document abstraction and has no solid native multi-vector/ColBERT
support (confirmed via an open upstream feature request for named-vector support, plus community
discussion noting ColBERT's ragged, variable-token-count vectors don't fit that abstraction
cleanly). `store_chunks()` in `phase4_store/store.py` instead uses the `weaviate-client` Python SDK
directly: `Configure.MultiVectors.self_provided(name="colbert")` declares a self-provided (not
vectorizer-generated) named multi-vector on the `CISControlsChunk` collection, and each chunk is
inserted via `batch.add_object(..., vector={"colbert": vector.tolist()})` — the object's other
`Chunk` fields (`section_path`, `page_start`/`page_end`, `source_doc_id`, `chunk_index`,
`block_type`) are stored as plain properties alongside it. Every run drops and recreates the
collection from scratch (matches every other phase's "regenerate the output wholesale" pattern
rather than upserting). Object UUIDs are `generate_uuid5(f"{source_doc_id}-{chunk_index}")`, so
re-running is idempotent regardless. Needs the Weaviate container (see Vector store above) already
running, and — like every other phase script now — `uv run --no-sync`.

**Retrieve (2.5) is implemented as hybrid search, not vector-only (changed 2026-07-16)**:
`retrieve()` in `phase5_retrieve/retrieve.py` was originally pure `near_vector` (ColBERT multi-vector
ANN only), matching the original architecture plan. A concrete miss during manual spot-checking
changed that: the query *"How should an enterprise handle multi-factor authentication for remote
access?"* never returned safeguard **6.4 "Require MFA for Remote Network Access"** even at
`top_k=10` out of 644 chunks. Root cause, confirmed by inspecting every chunk mentioning "6.4":
there is no prose paragraph for that safeguard anywhere in the corpus — only terse table rows (one
of them additionally garbled, its continuation row bleeding in "Require MFA for Administrative
Access" from safeguard 6.5, a raw MinerU/PDF table-overflow artifact). A natural-language question
embeds very differently from a compact label like `"Require MFA for Remote Network Access | Users
| Protect | ● ●"`, and since roughly half this corpus is exactly this kind of table-row content
(not prose), this isn't a one-off — it's a structural weak point for vector-only search across the
whole table-heavy corpus, not just this safeguard. `retrieve()` now uses
`collection.query.hybrid(query=..., vector=..., target_vector="colbert", alpha=...)`, fusing BM25
(strong on exact acronyms/titles/numbers) with ColBERT multi-vector search (strong on semantic
paraphrase). **This is now the default retrieval policy for this corpus, not a fallback.**

**Alpha is picked per-query, not one hard-coded value (2026-07-16)**: a manual 4-point sweep
(alpha 0.2/0.35/0.5/0.65) against the 6.4 miss and the already-good 1.1 inventory query found 6.4
present but ranked 15/20 at the default alpha=0.5 — a fusion-*weight* problem, not a recall problem
(the hybrid architecture itself was already right; only the mix needed adjusting for this query
type). `looks_like_exact_lookup()` + `choose_alpha()` in `retrieve.py` distinguish exact-match-style
queries (a safeguard number like "6.4"/"what is 5.2", or an acronym like "MFA" — regex-based, not a
classifier) from broader conceptual questions: `ALPHA_LOOKUP=0.2` for the former (biases toward
BM25), `ALPHA_GENERAL=0.5` for the latter (balanced) — leaning further toward keyword recall than a
generic RAG corpus would need, justified by how much of this corpus is numbered safeguards and
table rows rather than prose. **Caught and fixed before shipping**: an earlier version also
special-cased short queries (<=6 words) as lookups, which would have misclassified genuinely
conceptual questions like "what does Control 6 cover?" and "how does access control help?" (both
short, neither an exact-match lookup) — dropped once checked against those examples. Both alpha
values are kept in the pipeline rather than collapsing to one universal alpha; `retrieve()`'s
`alpha` parameter still overrides the heuristic when passed explicitly (used for the sweep itself).
Unvalidated beyond the queries in `retrieve.py`'s `inspect()` — confirm/adjust once a real golden
set exists. **Correction**: earlier notes here said `alpha=0.5` was "Weaviate's own default" — it
is not. Verified default is `alpha=0.75` (biased toward vector search), meaning `ALPHA_GENERAL=0.5`
is itself already a deliberate departure from the platform default, on top of `ALPHA_LOOKUP=0.2`
being a further departure from that. Also pinned `fusion_type=HybridFusion.RELATIVE_SCORE`
explicitly in the `hybrid()` call (it's Weaviate's own default fusion algorithm since v1.24, but
left implicit it would silently ride along with whatever a future Weaviate version changes it to —
pinning keeps the alpha sweep's numbers reproducible against a fixed algorithm). The 6.4 case
should be one of its first golden-set examples, specifically because reranking (2.6) can only
reorder candidates already retrieved — it can't fix a recall miss like this one, which is why
hybrid search (and now alpha selection) was addressed before reranking rather than deferred
alongside it.

**Adaptive top_k + retrieval-time appendix dedup: tried, then reverted (2026-07-17)**. The first
real golden-set run showed Contextual Precision was actually fine (80% pass) while Contextual
Relevancy was the real weak metric (20% pass — e.g. the 6.4 lookup query's top result was correct,
but 2 of the remaining candidates were near-duplicate adjacent safeguards 6.3/6.5 sharing the same
"Require MFA for..." phrasing). Since this meant our own reranking rule ("build only if Precision is
weak") didn't fire, and reranking can't move Relevancy anyway (it only reorders already-retrieved
candidates; Relevancy scores the *composition* of the set, not its order), two more targeted fixes
were implemented instead: `choose_top_k()` (fewer candidates for exact-lookup queries) and
`_dedup_appendix_duplicates()` (drop a retrieved appendix chunk when its main-body counterpart for
the same safeguard is already in the result set). **Reverted before being measured** — the very next
run hit an unrelated blocker (`GeminiModel` needs the separate `google-genai` package, same pattern
as the earlier `ollama` package miss — see Environment section), and the user chose to stop iterating
on retrieval rather than chase another dependency fix mid-flow. `retrieve.py`/`generate.py`/
`evaluate.py` are back to their pre-2026-07-17 state (fixed `top_k=5`, no adaptive top_k, no
appendix dedup). The `golden_set.json` `partial_evidence` exclusion fix (previous entry, confirmed
correct by real data independent of this) was kept. If revisited later: the diagnosis above (Precision
fine, Relevancy is the real gap, reranking doesn't address it) still holds and doesn't need
re-deriving — only the code was reverted, not the reasoning.

**Reranking (2.6) is still a toggle, not a given**: since ColBERT already does token-level matching
at retrieval time, a cross-encoder rerank pass has less guaranteed marginal value than after a
plain bi-encoder. Decide whether to keep it by running `evaluate_pipeline` once with reranking on
and once off over the same golden set — don't assume it from first principles. Unlike the
hybrid-search decision above, this one *is* still deferred to measurement, because reranking only
affects ordering of already-retrieved candidates, not recall.

**Generate (2.7) is implemented as `phase6_generate/generate.py` (2026-07-16)**: Qwen3 4B via
Ollama, tag confirmed as exactly `qwen3:4b` via `ollama list` (not assumed). **Ollama runs on the
Windows host, not inside WSL** — see the `OLLAMA_HOST`/`ip route show default` gotcha in the
Environment section above for how `generate()` actually reaches it. `generate()` calls Phase 5's
`retrieve()` directly (same hybrid search + alpha selection, not reimplemented) to get context
chunks, and calls Ollama's `/api/chat` endpoint (`stream=False`) via `urllib.request` — no new
dependency added since stdlib already covers one POST call and `pyproject.toml`/`uv.lock` stay
off-limits per the standing project convention.

**Prompt design went beyond a plain "answer only from context" instruction (2026-07-16)**, per a
user-supplied rubric on RAG answer quality:
  - **Per-claim citation, not end-of-answer citation dumps** — the system prompt requires every
    sentence to cite the specific chunk id backing it (`_format_context()` gives each chunk a
    stable `[chunk N]` id plus a `[TABLE]`/etc. tag when it isn't prose), so citations are
    verifiable against a specific chunk rather than a decorative gesture at "the context."
  - **Graded abstention (enough/partial/no evidence), not binary found/not-found** — this corpus
    makes partial matches common (a query about one safeguard often retrieves a topically-adjacent
    but different one, e.g. 6.4 vs. 12.7, both about remote access); a binary instruction would
    push the model to either overclaim a partial match or refuse an answerable question outright.
  - **`temperature=0.1` pinned explicitly** in the Ollama request rather than left at whatever
    Qwen3's default is — a fact-lookup system should minimize response variance.
  - **Pre-generation guard**: `generate()` short-circuits with a fixed "no relevant evidence"
    answer, without calling the LLM at all, if retrieval comes back empty or every chunk scores
    below `MIN_SCORE=0.3` — a placeholder pending golden-set calibration, not a measured threshold,
    but a weak/empty context shouldn't rely on the prompt instruction alone to avoid hallucinating.
  - `inspect()`'s three sample queries now cover all three evidence categories: a general question
    (enough evidence), the 6.4 MFA lookup (enough evidence, exact match), and a biometric-remote-
    access question (expected partial evidence — the corpus covers MFA/remote-access safeguards but
    not biometrics specifically).

**Evaluate is implemented as `phase7_evaluate/evaluate.py` (2026-07-16)**: DeepEval's RAG metrics
(Faithfulness, Answer Relevancy, Contextual Recall/Precision/Relevancy) scored against a
hand-curated golden set (`data/golden_set.json`, 6 examples — see that file for the taxonomy: exact
lookup, safeguard-by-number, conceptual/broad, partial evidence, out-of-scope, procedural). Each
entry's `expected_output` is human-written (drafted by Claude, **not yet reviewed/confirmed by the
user** as of writing — treat as draft ground truth until confirmed); `actual_output` and
`retrieval_context` are populated at run time by actually calling Phase 5/6, never hardcoded.
**Judge model defaults to local Qwen3 4B via Ollama** (`deepeval.models.OllamaModel`, a built-in
class — no custom `DeepEvalBaseLLM` subclass needed), reusing Phase 6's `OLLAMA_HOST`/`OLLAMA_MODEL`
— this was a deliberate check before building this phase at all, since DeepEval defaults to OpenAI
as its judge and this project's whole premise is local-only/no-API-keys. Known methodological
caveat: the local judge is the *same model* as the generator (Qwen3 4B), which risks the judge
sharing the generator's blind spots rather than catching them independently — accepted as the
practical tradeoff for staying fully local; revisit if scores look suspiciously generous.

**Gemini judge added as an opt-in (2026-07-16)**: the local judge kept timing out even after
sequential execution (`AsyncConfig(run_async=False)` — DeepEval's default concurrent execution
assumes a scalable cloud API, but a single local model on one GPU can only serve one request at a
time, so concurrent calls just queued and blew past the timeout) and generous timeout overrides
(`DEEPEVAL_PER_ATTEMPT_TIMEOUT_SECONDS_OVERRIDE=600`, `DEEPEVAL_PER_TASK_TIMEOUT_SECONDS_OVERRIDE=
900`, set via `os.environ.setdefault()` in the script itself). A 4B model doing multi-step judge
reasoning per metric is genuinely slow on this hardware. `_judge_model()` now switches to Gemini
(`GeminiModel`, model `gemini-2.5-flash` — corrected 2026-07-16 from an initial `-pro`, which is
slower and has a stingier free tier; `-flash` is plenty for judging) if `GOOGLE_API_KEY` is set via
a new `.env` file (gitignored — `.gitignore` already covered `.env`/`.env.*` before this,
`.env.example` documents the variable), loaded with `python-dotenv` (already available
transitively, no new dependency). **This is a deliberate, scoped exception to "no data leaves the
machine"**: retrieved chunks + generated answers get sent to Google's API for judging when this
path is used. The actual RAG pipeline (Phases 1-6) is unaffected either way — this only changes who
grades the answers, not how they're produced. Falls back to the local Ollama judge automatically if
the key isn't set. With Gemini available, `ACTIVE_METRICS` was restored from the debugging-only
2-metric subset back to all 5.

**Retrieval-metric applicability + per-category reporting, corrected twice against real run data
(2026-07-16/17)**: first pass only excluded `ContextualRecallMetric` for the out-of-scope golden
(GDPR). Second pass generalized to all three retrieval metrics (Recall/Precision/Relevancy all
assume retrieved context should be relevant to the input, untrue for a correctly-functioning
refusal). The **first real run** then proved a THIRD case existed that neither pass had caught:
`partial_evidence` (biometric question) also scored Contextual Recall 0.00, for the identical
reason as GDPR — its `expected_output` contains an absence-claim sentence with no positive chunk to
trace to. Final mechanism: `golden_set.json` entries carry a per-golden `"exclude_metrics"` list
(not a blanket boolean) — GDPR excludes all three retrieval metrics, `partial_evidence` excludes
only `contextual_recall` (Precision/Relevancy stayed in because they scored meaningfully — 0.70 and
non-zero — and genuinely evaluate whether the best-available fallback evidence was retrieved and
ranked well, which is exactly what a partial-evidence query should be judged on). `evaluate_
pipeline()` groups test cases by their exact applicable-metric set and runs one `evaluate()` call
per group. Results are reported **per query type**, not one blended pass rate
(`_print_category_summary()`).

**First real golden-set run results (2026-07-17, Gemini 2.5 Flash judge)**: `out_of_scope` and
`procedural` passed cleanly (2/2 and 5/5 applicable metrics). Aggregate across the other 5:
Faithfulness 100%, Answer Relevancy 100%, Contextual Precision 80%, Contextual Recall 60%,
**Contextual Relevancy only 20%** (the real weak spot — see the adaptive top_k/dedup entry above,
which this result directly caused). Two genuine findings, not measurement noise:
  - **`"What is control 1.1?"` is a confirmed real retrieval miss** (0.00 across Recall/Relevancy/
    Precision) — likely because bare short numeric tokens like "1.1" are weak BM25 keys in this
    corpus (common across many safeguard/IG labels, so low term-rarity weight), unlike a
    distinctive term like "MFA". `looks_like_exact_lookup()` correctly routes this query to
    BM25-biased search; the weakness is in what BM25 itself can do with a token this generic. Not
    yet fixed — noted in `golden_set.json`'s `why` field for this entry.
  - One judge reason for this case referenced "Einstein and the Nobel Prize" — unrelated to this
    corpus and almost certainly the judge (Gemini) leaking a stock illustrative example from
    DeepEval's internal metric prompt template under a weak/near-empty retrieved context, rather
    than describing real retrieved content. Worth being skeptical of individual judge *reason text*
    even when the *scores* are corroborated by multiple independent metrics (as they were here).

This is also where the Phase 2.6 reranking toggle gets decided — and the real data changed the
plan: our own rule was "build reranking only if Precision is weak while Recall/Faithfulness are
strong," but Precision was actually fine (80%) and Relevancy was the weak metric instead, which
reranking can't mechanically fix (it only reorders already-retrieved candidates; Relevancy scores
the composition of the set, not its order) — so reranking was deliberately NOT built yet in favor
of the adaptive top_k/dedup fixes above, which target the actual observed problem. DeepEval's
`Synthesizer.generate_goldens_from_docs()` could expand this golden set to 20-30 examples later,
but per the "start small, expand later" plan, that's deferred until the 6 hand-curated ones are
fully clean — and any synthetic goldens would need the same human review before being trusted as
ground truth, per DeepEval's own guidance.

The sample document processed throughout is `data/CIS_Controls__v8__Critical_Security_Controls__2023_08.pdf`
(CIS Controls v8 security guidelines, 82 pages, table-heavy).

## Current status / where to resume

**GPU issue is resolved (2026-07-16).** It traced to the RTX 5080 (Laptop) GPU showing
`ConfigManagerErrorCode 43` on the Windows host (`nvidia-smi` failing there too, misleadingly with
an "insufficient permissions" message) — a driver/power-state fault, not a notebook/WSL/pipeline
code issue. The user installed a Windows Update (driver `592.01`, CUDA 13.1) and `nvidia-smi` now
succeeds cleanly on both the Windows host and inside WSL.

**Phase 1 (Parse) has been run successfully**, first with `vlm-engine`, then with `pipeline` after
inspecting the output revealed a real quality problem (see Architecture § Parsing above for the
full comparison) — `pipeline` is now the confirmed backend and `data/interim/01_parsed.json` holds
its output (1125→852 blocks after switching; 82 pages; 107 tables; 10 L1 / 94 L2 headings). The old
`vlm-engine` output is kept at `data/interim/01_parsed_vlm.json` for reference. No warnings in the
`pipeline` run's log (`data/interim/mineru_pipeline_20260716.log`).

**Phases 1-3 are all confirmed done and re-run for real (2026-07-16)**, including the table/
self-containment rework and the `chunk_size=220` retune. Final Phase 2 output: 644 chunks
(`text`: 189, `table`: 455), token range 19-424 (tiktoken-counted). Final Phase 3 result: only
**12/644 chunks over ColBERT's 300-token budget, all `table`, zero `text`** (down from 37 text
chunks / 26% before the rework) — real token range 38-472, avg 129. The sample query's top result
now reads `"1.1 Establish and Maintain Detailed Enterprise Asset Inventory\nEstablish and
maintain..."`, confirming the self-containment prefix fix is working end-to-end, not just in local
verification. `data/interim/02_chunks.json` and `03_embedded.npz` both hold this final data.
Deliberately not addressed (per the rubric discussion): near-duplicate chunks between the main-body
Safeguards tables and the "Controls and Safeguards Index" appendix — deferred to a future dedup
pass, judged lower priority than the fixes above.

**Phase 4 (Store) is implemented and confirmed working (2026-07-16)**: `phase4_store/store.py` ran
successfully against a real Weaviate `1.38.4` container — `inspect()` confirmed 644/644 objects
stored in `CISControlsChunk`, with sample objects' vectors and properties (table headers, section
breadcrumbs) round-tripping correctly. One local environment note: the user hit a `docker run`
port conflict from leftover containers created by earlier attempts (one auto-named, from a run
without `--name`) — resolved by `docker rm -f` on the old containers and starting one fresh, named,
detached (`-d`) container. Since `store_chunks()` always drops and recreates the collection from
scratch, there was no state worth preserving in the old containers.

**Phase 5 (Retrieve) is implemented, went through four real iterations (2026-07-16)**, each run for
real against live Weaviate, not just locally verified: (1) `near_vector`-only — worked well for
prose-style queries (enterprise-inventory query returned excellent, on-topic results), but missed
safeguard 6.4 entirely for a natural-language MFA/remote-access query even at `top_k=10`; (2)
rewritten to `collection.query.hybrid(...)` at a fixed `alpha=0.5` — still missed 6.4 in the top-5,
though a top-20 audit found it at rank 15, proving this was a fusion-weight problem, not a recall
problem; (3) added a first alpha-selection heuristic — exact-match-style queries get `alpha=0.2`,
general questions get `alpha=0.5`; (4) caught a real bug in that heuristic before it shipped (see
Architecture § Retrieve — the short-query fallback misclassified genuinely conceptual questions)
and fixed it, landing on the current `looks_like_exact_lookup()`/`choose_alpha()` split. **The final
version was confirmed against live Weaviate (2026-07-16), plus two follow-up refinements**: explicit
`fusion_type=HybridFusion.RELATIVE_SCORE` (was implicit before) and a correction to earlier notes
here — Weaviate's real default `alpha` is `0.75` (vector-biased), not `0.5` as previously stated, so
`ALPHA_GENERAL=0.5` is itself already a deliberate departure from the platform default, not a
neutral one. Final `inspect()` run: all 5 sample queries classified correctly (both conceptual
questions got `alpha=0.5`, not misclassified as lookups) and **the MFA lookup-phrased query's top
result is now safeguard 6.4 with a perfect score of 1.0** — the original recall gap is fully
resolved for that phrasing. The natural-language MFA phrasing still doesn't surface 6.4 (expected —
vocabulary gap between "multi-factor authentication" and "MFA", not something alpha tuning fixes).
Phase 5 is done.

One environment note from this session: `wsl --shutdown` (used earlier to fix a stale WSL GPU
passthrough — see the GPU section above, this was a different, session-specific issue, not a
recurrence of the Code 43 driver fault) also disrupted Docker Desktop's WSL integration, stopping
the Weaviate container. Fixed with `docker start weaviate`; Phase 4 needed a re-run afterward since
the container came back empty. Worth remembering if Weaviate connection errors recur after a WSL
restart.

**Phase 6 (Generate) is implemented and confirmed working (2026-07-16)**, after resolving the
Windows/WSL networking gotcha documented in the Environment section above (Ollama rebound to
`0.0.0.0`, `_default_ollama_host()` switched from the unreliable `/etc/resolv.conf` nameserver trick
to parsing `ip route show default`'s gateway). Both `inspect()` sample queries produced coherent,
context-grounded, cited answers on the first successful run: the inventory query correctly
enumerated safeguards 1.1/1.4/1.5 with a page citation, and the MFA lookup query correctly
identified safeguard 6.4 by name — the same safeguard that took a full backend switch (Phase 1),
chunking rework (Phase 2), and hybrid-search-plus-alpha-tuning effort (Phase 5) to make reliably
retrievable in the first place. **This is effectively a full end-to-end pipeline validation**: PDF
→ parse → chunk → embed → store → retrieve → generate all confirmed working together, not just
individually.

**Prompt design then went through one more revision, confirmed working (2026-07-16, same
session)**: per-claim citation, graded (enough/partial/no evidence) abstention, explicit chunk ids
+ block_type in context, pinned `temperature=0.1`, and a pre-generation low-score guard — see
Architecture § Generate above for the full reasoning. Re-run confirmed all three: inventory query
cited each of 1.1/1.4/1.5 individually (per-claim, not one dump — not strictly per-sentence within
a safeguard's paragraph, but per-distinct-claim, which is the substance of the requirement); MFA
lookup cited 6.4 from both its chunk sources (`[237, 501]`); and — the clearest validation — the
biometric-authentication query correctly produced a PARTIAL EVIDENCE answer ("discusses related MFA
for remote access but not this exact requirement") instead of overclaiming a match or flatly
refusing. Phase 6 is done.

**Phase 7 (Evaluate) has one complete real run (2026-07-17)** — `deepeval` + `ollama` Python
packages installed, Gemini 2.5 Flash wired up as judge after the local Qwen3 4B judge proved too
slow (timeouts even sequential + extended timeouts). That run's results and the two real findings
(control-1.1 miss, Relevancy as the actual weak metric — not reranking-fixable) are in Architecture
§ Evaluate above; it drove the `partial_evidence` golden-set fix, which **is applied and stands**.
It also drove an adaptive top_k / appendix dedup change to `retrieve.py`, which was implemented,
then **reverted before being measured** when the next run hit a separate blocker (`GeminiModel`
needs `google-genai`, not yet installed) and the user chose to stop iterating on retrieval rather
than chase another dependency fix mid-session — see Architecture § Retrieve for the revert
rationale and the preserved diagnosis (it doesn't need re-deriving if picked up again later).
**As of now, the golden-set fix has never been measured against a real run** (the run that would
have tested it hit the `google-genai` blocker before completing) — that's the actual next step,
not a re-run of the reverted retrieval changes.

Next steps, in order:
1. To get a clean read on the `partial_evidence` fix: either `uv pip install google-genai` and
   re-run with Gemini, or switch `_judge_model()` back to the local Ollama path (slower, but no
   new dependency). Either way, this run is only testing the golden-set correction — `retrieve.py`
   is back to its pre-2026-07-17 state, so Contextual Relevancy is expected to still read ~20%,
   unchanged from the first run.
2. `control 1.1`-style bare-number lookups are still an open, unaddressed gap (see Architecture §
   Evaluate) — nothing has targeted this yet.
3. The Relevancy-vs-Precision diagnosis from the first run still holds (Precision was fine, so
   reranking wouldn't have been the right move) even though the top_k/dedup fix built on it was
   reverted — if retrieval-quality work resumes, that reasoning doesn't need re-deriving, and the
   reverted `choose_top_k()`/`_dedup_appendix_duplicates()` approach is still a reasonable starting
   point if picked back up.
4. Reranking (2.6) remains deliberately not built — no data yet shows a Precision-specific gap.
5. Consider expanding the golden set via `Synthesizer.generate_goldens_from_docs()` once the 6
   hand-curated examples are confirmed working (human-review any synthetic goldens before trusting
   them, per DeepEval's own guidance).

`notebooks/01_RAG_setup.ipynb` still holds the original notebook version of Phases 1–3 — left in
place as reference/history but no longer edited or run. Ask the user before deleting it.
