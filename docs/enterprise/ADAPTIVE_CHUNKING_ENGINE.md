# LORE Enterprise — Evidence-Preserving Adaptive Chunking Engine (`v2.0.0`)

## 1. Overview

LORE's chunking subsystem ([`adaptive_chunker.py`](file:///e:/LORE/backend/apps/knowledge/adaptive_chunker.py), exposed via [`chunking.py`](file:///e:/LORE/backend/apps/knowledge/chunking.py)) replaces uniform fixed-token slicing and synthetic zero-based offsets with **structure-first, evidence-preserving, offset-traceable adaptive chunking** (`CHUNKER_VERSION = "2.0.0"`).

---

## 2. Document Archetypes & Strategy Recommendation

`AdaptiveChunkingEngine.classify_document_profile()` inspects file format, extraction provenance, layout signals, and script composition across PDFs, DOCX, Markdown, HTML, TXT, CSV, XLSX, PPTX, technical docs, policies, contracts, books, research papers, manuals, Q&A FAQs, tables, forms, scanned OCR documents, and multilingual (English / Bengali / mixed-script) documents, recommending a deterministic `ChunkStrategy`:

| Document Profile / Signals | Recommended Strategy | Why |
|---|---|---|
| Spreadsheets (`csv`, `xlsx`), pipe-table dense docs | `table_row` | Keeps headers, separators, and atomic rows paired across splits |
| Q&A documents (`Q1:` / `Question:` / `Answer:`) | `structural_section` | Keeps questions, answers, and follow-up bullets indivisible |
| Forms & Access Requests (`AR-YYYY-NNN`, key-value blocks) | `structural_section` | Preserves labeled form fields as single traceable units |
| Dense structured policies, contracts, specs, manuals, papers (`>165` tokens with headings) | `parent_child` | Indexes concise child clauses for precision while preserving complete parent rules & exceptions |
| Shorter structured / Markdown docs with headings | `structural_section` | Preserves hierarchy breadcrumb (`H1 > H2 > H3`) without over-splitting |
| Headerless OCR / scanned prose (`document_type='image'` or `extraction_type='ocr'`) | `token_window` | Applies bounded sentence-aligned token windows resilient to missing headings |
| Long unstructured prose without headings (`>300` tokens) | `semantic` | Breaks at multilingual sentence/topic similarity drops |
| Compact prose (`<=300` tokens) | `paragraph` | Preserves clean paragraph boundaries without overlap inflation |

---

## 3. Evidence Preservation Guards & Contextual Envelope

Every section parsed by `_parse_page_into_sections()` and `_extract_atomic_units()` enforces:

- **Hierarchy stack**: Tracks `L1 > L2 > L3` across Markdown headings, `Chapter` / `Article` / `Section` / `Clause` / `Slide` / `Sheet`, and Bengali `ধারা ৪.১`.
- **Exception & qualification binding**: Clauses beginning with `Exception:`, `Provided that`, `Unless`, `Subject to`, `Exclusions`, `Note:`, or Bengali `তবে শর্ত থাকে` automatically bind to their governing rule unit.
- **List & lead-in binding**: Lead-in sentences ending in `:` bind to their bullet/numbered list items.
- **Atomic code, formulas, definitions, Q&A, cross-references**: Fenced code blocks (` ``` `), math blocks (`$$...$$`, `\begin{equation}` + `Where ...` variable legends), `"Term" means ...` definitions, `Q:/A:` pairs, and short cross-reference directives (`See Section ...`) are kept intact.
- **Lean contextual envelope**: `_build_contextual_header()` encodes document ID/code/title, version, effective period, entity codes, hierarchical section path, parent section, table title, and page range (`p.X` or `pp.X-Y`) while omitting verbose workspace/UUID boilerplate.

---

## 4. Model-Aware Tokenization, Authentic Traceability & Migration

- **Tokenization (`count_model_tokens`)**: Uses the active SentenceTransformer tokenizer when loaded in `_model_registry`; falls back to a Unicode-script-aware WordPiece estimator adjusting for Bengali (`\u0980-\u09ff`) and CJK subword expansion (~1.4x tokens per char).
- **Authentic Source Offsets (`_resolve_source_offsets`, `verify_chunk_traceability`)**: Computes real `(char_offset_start, char_offset_end)` against normalized page text instead of `0..len` placeholders.
- **Schema Migration**: [`0006_documentchunk_adaptive_provenance.py`](file:///e:/LORE/backend/apps/knowledge/migrations/0006_documentchunk_adaptive_provenance.py) adds non-breaking provenance columns to `DocumentChunk`:
  - `page_end`
  - `parent_chunk` (nullable self-FK)
  - `chunk_level` (`'standard'`, `'parent'`, `'child'`)
  - `chunk_strategy`
  - `chunker_version`
- **Ingestion & Parent-Child Retrieval Parity**:
  - [`settlement.py`](file:///e:/LORE/backend/apps/ingestion/settlement.py) and [`quality.py`](file:///e:/LORE/backend/apps/ingestion/quality.py) persist parent shells alongside linked child chunks in SQL while indexing/verifying parity strictly across searchable `'standard'`/`'child'` vectors in Qdrant and FTS5 ([`reconciliation.py`](file:///e:/LORE/backend/apps/sources/reconciliation.py), [`lexical.py`](file:///e:/LORE/backend/apps/retrieval/lexical.py)).
  - `HybridRetrievalService.search()` Stage 4c ([`services.py`](file:///e:/LORE/backend/apps/retrieval/services.py)) promotes a child's `parent_chunk` selectively when `deep_context=True`, `budget > 800`, or the parent contains an exception/condition absent from the child, while exempting promoted parents from colliding on prefix deduplication against their own child.

---

## 5. Multi-Strategy Benchmark Results (`v2.0.0`, Identical Queries)

Evaluated across `10` queries spanning `6` document archetypes via [`chunking_eval.py`](file:///e:/LORE/backend/benchmarks/chunking_eval.py) ([`chunking_strategy_benchmark_v2.md`](file:///e:/LORE/backend/benchmarks/retrieval_eval/reports/chunking_strategy_benchmark_v2.md)):

| Strategy | Chunks (Parents) | Avg Chunk Tok | Dup Rate | R@1 | R@5 | MRR | nDCG@5 | Completeness | Ctx Prec | Ctx Rec | Avg Ctx Tok | Chunking (ms) | Query (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `structural_section` | 12 (0) | 81.0 | 0.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.5842 | 1.0000 | 404.8 | 25.24 | 0.717 |
| `paragraph` | 12 (0) | 81.0 | 0.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.5842 | 1.0000 | 404.8 | 19.37 | 0.472 |
| `token_window` | 12 (0) | 83.6 | 0.0000 | 0.9000 | 0.9000 | 0.9000 | 0.9000 | 1.0000 | 0.6283 | 1.0000 | 387.1 | 55.72 | 0.467 |
| `table_row` | 12 (0) | 81.0 | 0.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.5842 | 1.0000 | 404.8 | 15.86 | 0.633 |
| `semantic` | 13 (0) | 74.8 | 0.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.6244 | 1.0000 | 392.8 | 17.75 | 0.721 |
| `parent_child` | 13 (2) | 76.7 | 0.0128 | 0.9000 | 1.0000 | 0.9500 | 0.9631 | 1.0000 | 0.6246 | 1.0000 | 424.8 | 26.25 | 0.582 |
| `contextual` | 12 (0) | 81.0 | 0.0000 | 0.9000 | 1.0000 | 0.9500 | 0.9631 | 1.0000 | 0.5757 | 1.0000 | 479.2 | 20.63 | 0.524 |

### Winning Strategy by Category

| Document Category | Winning Strategy | R@1 | R@5 | MRR | Completeness | Context Precision |
|---|---|---:|---:|---:|---:|---:|
| `policy` | `parent_child` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| `multilingual` | `structural_section` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.8654 |
| `qa` | `structural_section` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.6454 |
| `technical_docs` | `semantic` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.6817 |
| `table` | `semantic` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.6361 |
| `contract` | `semantic` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.3846 |
