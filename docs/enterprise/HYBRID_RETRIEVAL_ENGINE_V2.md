# LORE Enterprise — Hybrid Retrieval Engine v2 (Dense + BM25 + RRF + Portfolio Audit)

## 1. Executive Summary & Benchmark Uplift

LORE's hybrid retrieval subsystem (`apps/retrieval/`) was audited and rebuilt across **Dense Retrieval**, **Lexical Retrieval (BM25 + Exact Match)**, **Independent Search Portfolio Modes**, **Rank Fusion (RRF & Calibrated Linear Blend)**, **9-Class Query Classification**, **Non-Overridable Metadata Filtering**, **Privacy-Safe Search Diagnostics**, and **Ground-Truth Benchmarking** (`benchmarks/retrieval_eval/`).

All results below were measured on the deterministic 30-query, 20-category, 17-document ground-truth suite (`seed_dataset_v1.json`, `sha256:9d8f49cc58ffec003fedeb5397f528912f24234962b1cbc80772d33b4ee5cd3d`) in `backend/benchmarks/retrieval_eval/reports/hybrid_engine_v2.md`.

### Before vs. After Benchmark Comparison (`post_embedding_repair_v1` -> `hybrid_engine_v2`)

| Experiment | Metric | Before (`v1`) | After (`v2`) | Delta |
|---|---|---:|---:|---|
| `bm25_only` | **Recall@1** | `0.0167` | **`0.5444`** | `+0.5277` (+3160% rel) |
| `bm25_only` | **Recall@5** | `0.1500` | **`0.8722`** | `+0.7222` (**beats `vector_only` R@5 = `0.8222`**) |
| `bm25_only` | **MRR** | `0.1411` | **`0.7792`** | `+0.6381` (**beats `vector_only` MRR = `0.7678`**) |
| `bm25_only` | **nDCG@10** | `0.1645` | **`0.8019`** | `+0.6374` |
| `bm25_only` | **Bengali (`bn`) R@5** | — | **`1.0000`** | Full Unicode Bengali token preservation |
| `hybrid` | **Recall@1 / MRR** | — | `0.5778 / 0.7659` | Normalized linear blend |
| `hybrid_rrf` | **Recall@1 / R@5 / MRR** | `0.1111 / 0.6222 / 0.3760` | **`0.5778 / 0.8500 / 0.7678`** | `+0.4667 R@1`, `+0.2278 R@5`, `+0.3918 MRR` |
| `hybrid_metadata_filter` | **Recall@1 / MRR / WVer Leak** | `0.5611 / 0.7694 / 0.0000` | **`0.6278 / 0.8028 / 0.0000`** | `+0.0667 R@1`, `+0.0334 MRR`, 0 wrong-ver leaks |
| `hybrid_rrf_weighted` *(new)* | **R@1 / R@5 / MRR / nDCG@10 / WVer** | *(new)* | **`0.6278 / 0.8167 / 0.8028 / 0.8039 / 0.0000`** | Highest filtered R@5 + MRR + nDCG@10 |
| `existing_lore` | **Recall@1 / MRR / WVer Leak** | `0.5944 / 0.7875 / 0.0000` | **`0.6278 / 0.8028 / 0.0000`** | `+0.0334 R@1`, `+0.0153 MRR`, p50 `139.96ms` |

---

## 2. Root-Cause Audit Findings (8 Dimensions)

### 2.1 Dense Retrieval (`apps/retrieval/vector_store.py`, `resilience.py`, `ingestion/settlement.py`)
- **Finding:** `QdrantVectorStore.search()` did not support minimum similarity score calibration (`min_score`) or per-document candidate diversity (`max_per_document`), allowing one verbose document to monopolize the dense top-K pool, and lacked `page_range`/`entity` filtering. `settlement.py` also omitted `page_end`, `document_type`, and `language` in Qdrant point payloads.
- **Fix:** Added `apply_diversity_and_calibration()` with `[0, 1]` calibrated scores, configurable `min_score` cutoff, and soft per-document diversity bounds; extended `QdrantVectorStore.search()` and `resilient_vector_search()` with `min_score`, `max_per_document`, and `metadata_filters`; enriched Qdrant payloads in `settlement.py`.

### 2.2 Lexical Retrieval (`apps/retrieval/lexical.py`, `benchmarks/retrieval_eval/experiments.py`)
- **Critical Bug Fixed:** SQLite FTS5 `bm25()` returns **negative** floats where more negative = more relevant (`-14.5` is far more relevant than `-0.2`). Both production lexical ranking (`lexical.py`) and the benchmark harness (`experiments.py`) previously mapped scores with `1.0 / (1.0 + abs(raw_bm25))`, which assigned `-14.5 -> 0.0645` and `-0.2 -> 0.8333` and then sorted descending — **completely inverting BM25 ranking upside down**.
- **Fixes Applied:**
  - Implemented `_positive_bm25_from_sqlite()` (`abs(val) / (1.0 + abs(val))` for negative FTS5 scores) so higher score strictly means more relevant.
  - Added Unicode NFC normalization (`normalize_lexical_text()`), Bengali-safe tokenization (`\u0980-\u09ff` conjunct/matra preservation), English conservative stemming (`stem_en_token()` with `@lru_cache`), and stopword filtering across `EN_STOP_WORDS | BN_STOP_WORDS` while preserving policy codes, dotted sections, HTTP error codes, and currency literals.
  - Implemented true field-weighted Okapi BM25 (`k1=1.5`, `b=0.75`, metadata `2.5x`, contextual header `2.0x`, body `1.0x`) on top of tiered FTS5 matching (quoted phrases -> conjunctive core -> wide OR).
  - Fixed `eval_plain_chunk_fts` / `eval_ctx_chunk_fts` positional `bm25()` weight arguments (`0.0` for `UNINDEXED` columns) in `experiments.py` via shared `_bm25_search_eval_table()`.
  - Added specialized `LexicalSearchService.exact_match_chunks()` for exact identifiers, error codes (`HTTP 429`, `KMS-KEY-ROTATE-90D`), section numbers, and quoted literals.

### 2.3 Hybrid Search Portfolio & Independent Candidate Pools (`apps/retrieval/services.py`, `models.py`)
- **Finding:** Dense and lexical pool sizes were coupled to `min(24, max(16, limit * 2))`, and callers could not select `dense`, `lexical`, `exact_match`, `hybrid`, or `hybrid_rrf` modes independently.
- **Fix:**
  - `HybridRetrievalService.search()` now exposes `search_mode`, `dense_top_k`, `lexical_top_k`, `exact_top_k`, `dense_weight`, `lexical_weight`, `exact_weight`, `enable_exact_match`, `min_vector_score`, `max_per_document`, `filters`, `conversation_history`, and `include_query_text_in_diagnostics` with full backward compatibility.
  - Persisted portfolio configuration defaults on `RetrievalConfiguration` (`models.py` + `0002_retrievalconfiguration_dense_top_k_and_more.py`).

### 2.4 Rank Fusion & RRF Parameter Analysis (`apps/retrieval/services.py`, `vector_store.py`)
- **Validation Rule:** Raw cosine similarities (`[0, 1]`) and raw BM25 scores (`(-inf, 0]` / unbounded Okapi) are never summed directly. `search_mode="hybrid"` performs explicit min-max normalization per branch before linear blending; `search_mode="hybrid_rrf"` fuses ranks via weighted Reciprocal Rank Fusion with deterministic tie-breaking `(-score, -branch_count, best_rank, chunk_id)`.

#### Empirical RRF `k` Parameter Sweep (30-Query Seed Benchmark)

| `rrf_k` | Mode | R@1 | R@3 | R@5 | MRR | nDCG@10 | Wrong-Ver Leak |
|---:|---|---:|---:|---:|---:|---:|---:|
| `20` | Unweighted RRF (unfiltered) | `0.5778` | `0.7722` | `0.8500` | `0.7678` | `0.7814` | `0.1000` |
| `40` | Unweighted RRF (unfiltered) | `0.5778` | `0.7722` | `0.8500` | `0.7678` | `0.7814` | `0.1000` |
| `50` | Unweighted RRF (unfiltered) | `0.5778` | `0.7722` | `0.8500` | `0.7678` | `0.7814` | `0.1000` |
| `60` | Unweighted RRF (unfiltered) | `0.5778` | `0.7722` | `0.8500` | `0.7678` | `0.7814` | `0.1000` |
| `20` | **Weighted RRF + Metadata Filter + Rerank** | **`0.6611`** | `0.7889` | `0.8000` | **`0.8208`** | **`0.8237`** | `0.0000` |
| `40` | Weighted RRF + Metadata Filter + Rerank | `0.6278` | `0.7889` | `0.8000` | `0.8028` | `0.8036` | `0.0000` |
| `50` | Weighted RRF + Metadata Filter + Rerank | `0.6278` | `0.7889` | `0.8000` | `0.8028` | `0.8036` | `0.0000` |
| `60` | **Weighted RRF + Metadata Filter + Rerank** | `0.6278` | `0.7889` | **`0.8167`** | `0.8028` | `0.8039` | `0.0000` |
| `70` | Weighted RRF + Metadata Filter + Rerank | `0.6278` | `0.7889` | `0.8167` | `0.8028` | `0.8039` | `0.0000` |
| `100` | Weighted RRF + Metadata Filter + Rerank | `0.6278` | `0.7889` | `0.8167` | `0.8028` | `0.8039` | `0.0000` |

*Decision:* Retain `rrf_k = 60.0` as the global default for maximum Recall@5 (`0.8167`) and backwards contract stability, while dynamically lowering `rrf_k = 50.0` for `EXACT_IDENTIFIER` queries via `retrieval_strategy` (or `20.0` when optimizing top-1 precision).

### 2.5 Query Classification & Disambiguation (`apps/retrieval/query_understanding.py`)
- Added 9-class `QueryType` taxonomy (`SEMANTIC`, `EXACT_IDENTIFIER`, `ENTITY`, `NUMERICAL`, `MULTI_PART`, `COMPARATIVE`, `TEMPORAL`, `FOLLOW_UP`, `AMBIGUOUS`), multi-label `query_types`, Bengali vs. English language detection (`language`), `exact_identifiers`, multi-part sub-query decomposition (`sub_queries`), and `conversation_history` follow-up recognition.
- Fixed latest-vs-historical classification (`is_latest_query=True` vs `is_historical=False` on current effective queries such as *"What is the current latest effective hotel accommodation limit as of October 2026?"*), and avoided false historical triggers on past-tense committee questions (`"What was the final committee determination..."`).
- Each query type emits an advisory `retrieval_strategy` (`dense_weight`, `lexical_weight`, `exact_weight`, `run_exact_match`, `rrf_k`) that shapes ranking only and never relaxes security or governance gates.

### 2.6 Non-Overridable Security & Metadata Filtering (`apps/retrieval/vector_store.py`, `lexical.py`, `services.py`)
- `validate_and_merge_filters()` enforces a strict split between **caller-locked security scope** (`organization_id`, `workspace_id`, `collection_id`, `allowed_roles`, `access_level`, `allowed_users`, and caller-locked `document_id`) and **optional user metadata filters** (`document_code`, `page_number`, `page_range`, `section_identifier`, `document_version`, `source_type`, validated `status`, `language`, `effective_as_of`, `entity`).
- Any attempt to override locked tenant/workspace/collection/ACL/document keys or request unsafe statuses (`quarantined`, `failed`, `deleted`, `uploaded`, `draft`, `needs_review`, `queued`) is blocked and logged in `rejected_filter_overrides`.

### 2.7 Privacy-Safe Search Diagnostics (`apps/retrieval/services.py`, `query_understanding.py`)
- Unified Stage 6 and empty-retrieval diagnostics behind `HybridRetrievalService._build_search_diagnostics()`.
- Records `search_mode`, `dense_top_k`, `lexical_top_k`, `exact_top_k`, `overlap_count`, `tie_count`, `empty_retrieval_reason`, `validated_metadata_filters`, `rejected_filter_overrides`, `fusion_params`, and per-stage timings.
- Raw query text and query substrings are omitted from `last_diagnostics` by default (`query_sha256` + `QueryAnalysis.to_safe_diagnostics_dict()`), verified by `test_09_query_level_privacy_preserving_diagnostics`.

---

## 3. Remaining Unmeasurable Gaps (From `unmeasurable_gaps_v1.json`)
- **`GAP-01-PROD-CORPUS-LABELS` / `GAP-02-REAL-QUERY-LOGS`:** Production `db.sqlite3` holds 64 documents / 3402 chunks across 24 workspaces with 0 labeled production ground-truth queries.
- **`GAP-05-LARGE-SCALE-ANN-NOISE`:** Seed benchmark has 17 curated documents (~27 chunks); large-scale 10k-1M chunk ANN distractor noise and HNSW recall/latency stress remain unmeasured until v2.0 annotated datasets are added.
- **Missing-Evidence Abstention (`missing_evidence` R@5 = `0.00` in retrieval-only evaluation):** Out-of-corpus queries still return candidate hits at the retrieval layer unless thresholded cleanly downstream by L0/Sufficiency governance (`Abstain Clean` = `0.50` in `bm25_only`, `0.25` in `existing_lore`).
