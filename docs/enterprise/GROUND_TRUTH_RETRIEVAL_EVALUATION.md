# LORE Enterprise — Ground-Truth Retrieval Evaluation System

> Repeatable, deterministic, non-circular ground-truth retrieval benchmark measuring LORE's retrieval layer separately from LLM answer generation.

---

## 1. Benchmark Architecture

The evaluation system lives in [`backend/benchmarks/retrieval_eval/`](file:///e:/LORE/backend/benchmarks/retrieval_eval/__init__.py) and executes completely isolated from live workspace data (`backend/db.sqlite3` and `backend/qdrant_storage` are never mutated):

```
corpus_manifest (JSON) + GroundTruthDataset (SHA-256 checksummed JSON)
   │
   ▼  CorpusAnnotationWorkflow.validate_dataset_against_corpus()
      - Verifies dataset SHA-256 checksum
      - Verifies every doc_key, chunk_key, page, and section exists in corpus
      - Verifies every EvidenceSpan.exact_quote matches chunk text[start:end] verbatim
      - Rejects generated_from_model_output=True (no circular LLM ground truth)
   │
   ▼  IsolatedCorpusEnvironment (temp SQLite DB + temp qdrant_plain + temp qdrant_ctx)
      - Seeds workspaces, collections, documents, versions, chunks, FTS5 tables,
        and KnowledgeRelationship graph edges deterministically (UUID5 keys)
   │
   ▼  run_benchmark_suite() across 9 reproducible experiments
      1. existing_lore          (HybridRetrievalService production defaults: limit=8, budget=800)
      2. vector_only            (Dense cosine similarity on plain chunk text)
      3. bm25_only              (Pure SQLite FTS5 BM25 on plain chunk text)
      4. hybrid                 (Normalized 0.5/0.5 linear score blend)
      5. hybrid_rrf             (Reciprocal Rank Fusion k=60)
      6. hybrid_reranker        (Hybrid + RRF + HeuristicReranker)
      7. hybrid_contextual      (Hybrid + RRF + Reranker on contextual-header embeddings & FTS5)
      8. hybrid_metadata_filter (+ strict status, collection, version/supersession, as_of gates)
      9. hybrid_graph_expansion (+ BoundedGraphTraversalService depth=2, max_nodes=12)
   │
   ▼  Pure Retrieval-Only Metrics + Run Comparator + Unmeasurable Gaps Audit
      - Machine-readable JSON + Markdown baseline & comparison reports
      - CI/pytest regression suite (`backend/tests/test_ground_truth_retrieval_eval.py`)
```

### Module Inventory

- [`schema.py`](file:///e:/LORE/backend/benchmarks/retrieval_eval/schema.py): Pydantic v2 contract (`BENCHMARK_SCHEMA_VERSION = "1.0.0"`), all 20 `QueryCategory` values, 5 `EvidenceLogic` modes, span offset checks, SHA-256 integrity methods, JSON schema export.
- [`seed_builder.py`](file:///e:/LORE/backend/benchmarks/retrieval_eval/seed_builder.py): Generates the authored 17-document / 23-chunk / 5-graph-edge seed corpus and manually curated 30-query dataset (`GT-001`..`GT-030`) covering all 20 categories and all 5 evidence logic behaviors.
- [`annotation.py`](file:///e:/LORE/backend/benchmarks/retrieval_eval/annotation.py): Extensible workflow (`export_corpus_inventory_for_annotation`, `validate_dataset_against_corpus`, `build_and_validate_case_from_quote`, `diff_datasets`).
- [`metrics.py`](file:///e:/LORE/backend/benchmarks/retrieval_eval/metrics.py): Retrieval-only metrics (`Recall@{1,3,5,10,20}`, `Precision@{1,3,5,10,20}`, `nDCG@{5,10,20}`, `MRR`, `MAP`, `evidence_coverage`, `required_evidence_completeness`, `duplicate_rate`, `prohibited_leak_rate`, `wrong_version_leak_rate`, `abstention_clean_rate`, `p50`/`p95`/`p99` latency).
- [`experiments.py`](file:///e:/LORE/backend/benchmarks/retrieval_eval/experiments.py): `IsolatedCorpusEnvironment` and all 9 experiment pipelines.
- [`comparator.py`](file:///e:/LORE/backend/benchmarks/retrieval_eval/comparator.py): Directional metric diffing, regression threshold enforcement, category/language/logic breakdowns, and step-by-step ablation comparisons.
- [`reports.py`](file:///e:/LORE/backend/benchmarks/retrieval_eval/reports.py): Markdown & JSON renderers plus read-only production DB gap inspection (`audit_unmeasurable_capabilities`).
- [`cli.py`](file:///e:/LORE/backend/benchmarks/retrieval_eval/cli.py): Subcommands `materialize`, `validate`, `export-inventory`, `run`, `compare`, and `audit-unmeasurable`.

---

## 2. Evaluation Data Model & Evidence Logic

Each `GroundTruthCase` record specifies:

- `query_id`, `query`, `expected_answer`
- `required_evidence_document_ids`, `required_evidence_chunk_ids`
- `required_evidence_source_spans`: `doc_key`, `chunk_key`, `document_version`, `page_number`, `section_identifier`, `char_offset_start`, `char_offset_end`, `exact_quote`, graded `relevance_grade` (`1`–`3`)
- `prohibited_document_ids`, `prohibited_chunk_ids`
- `relevant_page_numbers`, `relevant_section_identifiers`
- `query_category` (all 20 required categories), `language` (`en`, `bn`, `bn-en`), `difficulty` (`easy`, `medium`, `hard`, `adversarial`)
- `expected_retrieval_behavior` (`evidence_logic`, `target_version`, `as_of`, `collection_scope`, `allowed_statuses`, `min_authority_rank`)
- `expected_abstention_behavior` (`abstain_required`, `max_expected_active_hits`, `reason`)
- `annotations` (`annotator`, `validated_by`, `validated_at`, `rationale`, `manually_verified_against_source=True`, `generated_from_model_output=False`)
- `benchmark_version`

### Distinguishing Evidence Logic Semantics

| Evidence Logic Mode | Completeness / Recall Rule | Version & Abstention Enforcement |
|---|---|---|
| `any_sufficient` | Complete (`1.0`) if at least 1 required chunk is retrieved; `MRR` & `Recall@K` reward hitting any listed valid option | Draft/archived leaks flagged in `prohibited_leak_rate` |
| `all_required` | Partial credit `matched / required`; `1.0` only when every required chunk is retrieved | Ensures companion contracts/assessments/steps are not dropped |
| `multi_chunk_combine` | Requires synthesizing across >=2 distinct chunks (`matched / required`) | Tracks partial multi-chunk failures separately from single-fact recall |
| `specific_version_required` | Only chunks matching `target_version` earn recall credit; superseded/wrong versions trigger `wrong_version_leak_detected=True` and `completeness=0.0` | Directly separates topic similarity from version correctness |
| `must_abstain` | Success requires active retrieved hits `<= max_expected_active_hits` (typically `0`); violating hits fail `abstention_clean` | Prevents over-claiming high recall when the corpus lacks the answer |

---

## 3. Dataset Annotation & Versioning Workflow

1. **Export a blind inventory** (containing zero model answers) for human SMEs:
   ```powershell
   backend\.venv\Scripts\python.exe -m benchmarks.retrieval_eval.cli export-inventory --output path\to\inventory.json
   ```
2. **Author cases anchored to verbatim source substrings** via `CorpusAnnotationWorkflow.build_and_validate_case_from_quote(...)`, which computes `char_offset_start` and `char_offset_end` directly against the corpus text.
3. **Validate checksum, coverage, and span integrity**:
   ```powershell
   backend\.venv\Scripts\python.exe -m benchmarks.retrieval_eval.cli validate --dataset backend\benchmarks\retrieval_eval\data\seed_dataset_v1.json
   ```
4. **Materialize schema & seed artifacts**:
   - [`seed_corpus_v1.json`](file:///e:/LORE/backend/benchmarks/retrieval_eval/data/seed_corpus_v1.json)
   - [`seed_dataset_v1.json`](file:///e:/LORE/backend/benchmarks/retrieval_eval/data/seed_dataset_v1.json) (`sha256:9d8f49cc58ffec003fedeb5397f528912f24234962b1cbc80772d33b4ee5cd3d`)
   - [`schema_v1.json`](file:///e:/LORE/backend/benchmarks/retrieval_eval/data/schema_v1.json)

---

## 4. Initial Baseline & Ablation Results (`v1.0.0`, 30 Queries)

Observed results saved in [`baseline_report_v1.json`](file:///e:/LORE/backend/benchmarks/retrieval_eval/reports/baseline_report_v1.json) and [`baseline_report_v1.md`](file:///e:/LORE/backend/benchmarks/retrieval_eval/reports/baseline_report_v1.md):

| Experiment | R@1 | R@5 | R@10 | R@20 | P@5 | MRR | MAP | nDCG@10 | Completeness | Wrong-Ver Leak | Prohibited Leak | Abstain Clean | p50 (ms) | p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `existing_lore` | 0.5611 | 0.7833 | 0.8500 | 0.8500 | 0.2289 | 0.7542 | 0.7155 | 0.7597 | 0.8500 | 0.0000 | 0.1667 | 0.0000 | 134.65 | 152.24 |
| `vector_only` | 0.5778 | 0.8222 | 0.8500 | 0.8500 | 0.2133 | 0.7678 | 0.7277 | 0.7746 | 0.7500 | 0.1000 | 0.3667 | 0.0000 | 15.88 | 24.13 |
| `bm25_only` | 0.0167 | 0.1500 | 0.3833 | 0.8222 | 0.0700 | 0.1411 | 0.1384 | 0.1645 | 0.7222 | 0.1000 | 0.3000 | 0.0000 | 0.78 | 0.97 |
| `hybrid` | 0.0833 | 0.3167 | 0.8000 | 0.8667 | 0.0733 | 0.2582 | 0.2649 | 0.3843 | 0.7667 | 0.1000 | 0.3667 | 0.0000 | 15.34 | 24.03 |
| `hybrid_rrf` | 0.1111 | 0.6222 | 0.8222 | 0.8667 | 0.1667 | 0.3760 | 0.3511 | 0.4728 | 0.7667 | 0.1000 | 0.3667 | 0.0000 | 13.99 | 20.40 |
| `hybrid_reranker` | 0.4944 | 0.7333 | 0.8667 | 0.8667 | 0.2000 | 0.6939 | 0.6578 | 0.7181 | 0.7667 | 0.1000 | 0.3667 | 0.0000 | 16.13 | 22.41 |
| `hybrid_contextual` | 0.4944 | 0.7333 | 0.8667 | 0.8667 | 0.2000 | 0.6939 | 0.6578 | 0.7181 | 0.7667 | 0.1000 | 0.3667 | 0.0000 | 16.46 | 23.24 |
| `hybrid_metadata_filter` | 0.5611 | 0.8167 | 0.8833 | 0.8833 | 0.2789 | 0.7694 | 0.7307 | 0.7793 | 0.8833 | 0.0000 | 0.1667 | 0.2500 | 13.90 | 18.16 |
| `hybrid_graph_expansion` | 0.5611 | 0.8167 | 0.8833 | 0.8833 | 0.2789 | 0.7694 | 0.7307 | 0.7793 | 0.8833 | 0.0000 | 0.1667 | 0.2500 | 78.01 | 96.32 |

### Key Empirical Insights

1. **Governance filtering drives accuracy and compliance**: Unfiltered dense retrieval (`vector_only`) achieves `Recall@5 = 0.8222` on raw topic matching, yet scores `0.00` completeness on `specific_version_required` (`Wrong-Ver Leak = 0.1000`, `Prohibited Leak = 0.3667`). Adding strict metadata/version/status filtering (`hybrid_metadata_filter`) drops `Wrong-Ver Leak` to `0.0000`, cuts `Prohibited Leak` from `0.3667` to `0.1667`, raises `Completeness` from `0.7667` to `0.8833`, and improves `nDCG@10` to `0.7793`.
2. **Existing LORE misses `must_abstain` and hits GraphRAG's 100 ms budget**: `existing_lore` returns active hits on all 4 negative/missing-evidence queries (`Abstain Clean = 0.0000`), and its default `graph_timeout_ms=100.0` tripped repeatedly (`100.6`–`110.4 ms`) during SQLite ORM traversal, contributing to `p50 = 134.65 ms` vs `13.90 ms` in `hybrid_metadata_filter`.
3. **Pure BM25 (`bm25_only`) struggles at strict top-1/top-5**: Unmodified FTS5 `bm25()` over short queries/Bengali/paraphrases yields `Recall@5 = 0.1500` (`MRR = 0.1411`), though `RRF` (`0.6222`) + `HeuristicReranker` (`0.7333`) + strict metadata filters (`0.8167`) recover early precision.
4. **Comparison (`existing_lore` vs `hybrid_graph_expansion`)** ([`comparison_report_v1.md`](file:///e:/LORE/backend/benchmarks/retrieval_eval/reports/comparison_report_v1.md)): Zero regressions triggered; `Recall@5` improved `+0.0334`, `Precision@5` improved `+0.0500` (`+21.84%`), `Completeness` improved `+0.0333`, `Abstain Clean` improved `+0.2500`, and `p50` latency dropped `-42.06%`.

---

## 5. Running Benchmarks & Regression Tests

Run the full 9-experiment suite (materializing reports under `backend/benchmarks/retrieval_eval/reports/`):

```powershell
cd e:\LORE\backend
.venv\Scripts\python.exe -m benchmarks.retrieval_eval.cli run
```

Compare two benchmark runs with a non-zero exit code on regression:

```powershell
.venv\Scripts\python.exe -m benchmarks.retrieval_eval.cli compare `
  --baseline benchmarks\retrieval_eval\reports\baseline_report_v1.json `
  --candidate path\to\candidate_report.json `
  --fail-on-regression
```

Run the regression suite:

```powershell
.venv\Scripts\python.exe -m pytest tests\test_ground_truth_retrieval_eval.py -v
```

---

## 6. What Is Currently Impossible to Measure Due to Missing Ground Truth

Documented in [`unmeasurable_gaps_v1.json`](file:///e:/LORE/backend/benchmarks/retrieval_eval/reports/unmeasurable_gaps_v1.json):

- `GAP-01-PROD-CORPUS-LABELS`: Live [`db.sqlite3`](file:///e:/LORE/backend/db.sqlite3) holds 64 documents across 24 workspaces (3,402 chunks) with 0 curated query-to-chunk relevance judgments attached to production UUIDs.
- `GAP-02-REAL-QUERY-LOGS`: Zero curated production user query benchmarks paired with SME ground truth exist.
- `GAP-03-OCR-PAGE-GROUND-TRUTH`: No human-transcribed verbatim page text or table-cell ground truth exists for scanned PDFs/images (including Bengali legacy fonts) in live storage.
- `GAP-04-CHAR-SPAN-LOCATIONS`: 51 of 3,402 persisted live chunks lack valid character offsets (`char_offset_end <= char_offset_start`), blocking sub-chunk span localization on live chunks without re-indexing.
- `GAP-05-LARGE-SCALE-ANN-NOISE`: The validated seed corpus contains 17 authored documents (23 chunks); large-scale distractor hubness and HNSW recall degradation across 10k+ chunks cannot yet be measured.
- `GAP-06-MULTI-ROLE-RBAC-TRUTH`: No multi-role (`viewer`/`member`/`admin`) ACL ground-truth matrix exists to measure cross-role confidential leakage under authenticated `User` scopes.
- `GAP-07-FAITHFULNESS-SEPARATION`: Retrieval evaluation intentionally excludes answer generation; downstream LLM hallucination and citation faithfulness require an independent claim-level ground-truth dataset.
