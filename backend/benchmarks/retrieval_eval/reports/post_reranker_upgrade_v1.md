# LORE Enterprise — Ground-Truth Retrieval Baseline Report

- **Benchmark Schema Version**: `1.0.0`
- **Dataset Version**: `1.0.0`
- **Dataset SHA-256**: `sha256:9d8f49cc58ffec003fedeb5397f528912f24234962b1cbc80772d33b4ee5cd3d`
- **Corpus Version**: `1.0.0`
- **Total Validated Queries**: `30` (all 20 required query categories)
- **Run Timestamp (UTC)**: `2026-11-29T18:21:48.932866+00:00`

## 1. Overall Experiment Leaderboard

| Experiment | R@1 | R@3 | R@5 | R@10 | R@20 | P@5 | MRR | MAP | nDCG@10 | Completeness | Wrong-Ver Leak | Prohibited Leak | Abstain Clean | Dup Rate | p50 (ms) | p95 (ms) | p99 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `existing_lore` | 0.6778 | 0.8222 | 0.8333 | 0.8833 | 0.8833 | 0.2983 | 0.8375 | 0.8060 | 0.8355 | 0.8833 | 0.0000 | 0.2000 | 0.5000 | 0.0000 | 166.30 | 213.56 | 277.32 |
| `vector_only` | 0.5778 | 0.7722 | 0.8222 | 0.8500 | 0.8500 | 0.2133 | 0.7678 | 0.7277 | 0.7746 | 0.7500 | 0.1000 | 0.3667 | 0.0000 | 0.0000 | 1.18 | 2.11 | 2.36 |
| `bm25_only` | 0.5444 | 0.8222 | 0.8722 | 0.9167 | 0.9167 | 0.3311 | 0.7792 | 0.7497 | 0.8019 | 0.8167 | 0.1000 | 0.3667 | 0.5000 | 0.0000 | 0.84 | 1.41 | 1.83 |
| `hybrid` | 0.5778 | 0.7889 | 0.8000 | 0.8500 | 0.8500 | 0.2133 | 0.7659 | 0.7364 | 0.7785 | 0.7500 | 0.1000 | 0.3667 | 0.0000 | 0.0000 | 1.87 | 8.46 | 78.50 |
| `hybrid_rrf` | 0.5778 | 0.7722 | 0.8500 | 0.8667 | 0.8667 | 0.2267 | 0.7678 | 0.7394 | 0.7814 | 0.7667 | 0.1000 | 0.3667 | 0.0000 | 0.0000 | 2.04 | 2.85 | 3.02 |
| `hybrid_reranker` | 0.5111 | 0.7222 | 0.7667 | 0.8000 | 0.8667 | 0.2067 | 0.7083 | 0.6798 | 0.7163 | 0.7667 | 0.1000 | 0.3667 | 0.0000 | 0.0000 | 4.40 | 5.38 | 6.30 |
| `hybrid_contextual` | 0.5111 | 0.7222 | 0.7667 | 0.8000 | 0.8667 | 0.2067 | 0.7083 | 0.6798 | 0.7163 | 0.7667 | 0.1000 | 0.3667 | 0.0000 | 0.0000 | 4.54 | 6.11 | 6.47 |
| `hybrid_metadata_filter` | 0.6778 | 0.8222 | 0.8333 | 0.9167 | 0.9167 | 0.2983 | 0.8412 | 0.8097 | 0.8456 | 0.9167 | 0.0000 | 0.1667 | 0.5000 | 0.0000 | 3.82 | 4.96 | 5.46 |
| `hybrid_graph_expansion` | 0.6778 | 0.8222 | 0.8333 | 0.9167 | 0.9167 | 0.2983 | 0.8412 | 0.8097 | 0.8456 | 0.9167 | 0.0000 | 0.1667 | 0.5000 | 0.0000 | 67.56 | 90.24 | 104.09 |
| `hybrid_rrf_weighted` | 0.6778 | 0.8222 | 0.8333 | 0.9167 | 0.9167 | 0.2983 | 0.8412 | 0.8097 | 0.8456 | 0.9167 | 0.0000 | 0.1667 | 0.5000 | 0.0000 | 4.18 | 5.44 | 6.11 |
| `hybrid_exact_match` | 0.6778 | 0.8222 | 0.8333 | 0.9167 | 0.9167 | 0.2983 | 0.8412 | 0.8089 | 0.8453 | 0.9167 | 0.0000 | 0.1667 | 0.5000 | 0.0000 | 9.82 | 13.45 | 14.58 |

## 2. Evidence Logic & Language Breakdown

| Dimension | Slice | N | `existing_lore` (R@5 / Cmpl) | `vector_only` (R@5 / Cmpl) | `bm25_only` (R@5 / Cmpl) | `hybrid_rrf` (R@5 / Cmpl) | `hybrid_metadata_filter` (R@5 / Cmpl) | `hybrid_graph_expansion` (R@5 / Cmpl) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Evidence Logic | `all_required` | 6 | 0.92 / 1.00 | 0.78 / 0.92 | 0.94 / 1.00 | 1.00 / 1.00 | 0.92 / 1.00 | 0.92 / 1.00 |
| Evidence Logic | `any_sufficient` | 15 | 0.93 / 1.00 | 1.00 / 1.00 | 0.93 / 1.00 | 1.00 / 1.00 | 0.93 / 1.00 | 0.93 / 1.00 |
| Evidence Logic | `multi_chunk_combine` | 2 | 0.75 / 0.75 | 1.00 / 1.00 | 0.75 / 0.75 | 0.75 / 1.00 | 0.75 / 0.75 | 0.75 / 0.75 |
| Evidence Logic | `must_abstain` | 4 | 0.50 / 0.50 | 0.00 / 0.00 | 0.50 / 0.50 | 0.00 / 0.00 | 0.50 / 0.50 | 0.50 / 0.50 |
| Evidence Logic | `specific_version_required` | 3 | 0.67 / 0.67 | 1.00 / 0.00 | 1.00 / 0.00 | 1.00 / 0.00 | 0.67 / 1.00 | 0.67 / 1.00 |
| Language | `bn` | 2 | 1.00 / 1.00 | 0.50 / 0.50 | 1.00 / 1.00 | 0.50 / 0.50 | 1.00 / 1.00 | 1.00 / 1.00 |
| Language | `bn-en` | 1 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| Language | `en` | 27 | 0.81 / 0.87 | 0.84 / 0.76 | 0.86 / 0.80 | 0.87 / 0.78 | 0.81 / 0.91 | 0.81 / 0.91 |

## 3. All 20 Query Categories (Recall@5 / Completeness)

| Category | N | `existing_lore` | `vector_only` | `bm25_only` | `hybrid_rrf` | `hybrid_metadata_filter` | `hybrid_graph_expansion` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `acronyms` | 1 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `bengali_and_english` | 2 | 0.75 / 1.00 | 0.75 / 0.75 | 1.00 / 1.00 | 1.00 / 1.00 | 0.75 / 1.00 | 0.75 / 1.00 |
| `conflicting_documents` | 1 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `exact_fact_retrieval` | 2 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `historical_version_queries` | 2 | 1.00 / 1.00 | 1.00 / 0.00 | 1.00 / 0.00 | 1.00 / 0.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `latest_version_queries` | 1 | 0.00 / 0.00 | 1.00 / 0.00 | 1.00 / 0.00 | 1.00 / 0.00 | 0.00 / 1.00 | 0.00 / 1.00 |
| `long_questions` | 1 | 1.00 / 1.00 | 0.67 / 1.00 | 0.67 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `missing_evidence` | 2 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 |
| `mixed_bengali_english` | 1 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `multi_hop_questions` | 2 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `multi_part_questions` | 2 | 1.00 / 1.00 | 0.75 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `negative_queries` | 2 | 1.00 / 1.00 | 0.00 / 0.00 | 1.00 / 1.00 | 0.00 / 0.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `numerical_retrieval` | 1 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `paraphrased_questions` | 1 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `policy_retrieval` | 2 | 0.50 / 1.00 | 1.00 / 1.00 | 0.50 / 1.00 | 1.00 / 1.00 | 0.50 / 1.00 | 0.50 / 1.00 |
| `semantic_retrieval` | 1 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `short_ambiguous_questions` | 2 | 0.75 / 0.75 | 1.00 / 1.00 | 0.75 / 0.75 | 0.75 / 1.00 | 0.75 / 0.75 | 0.75 / 0.75 |
| `synonyms` | 1 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `table_retrieval` | 1 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `technical_code_and_identifiers` | 2 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |

## 4. Observed Failures & Leaks in `existing_lore` Baseline

| Query ID | Category | Logic | Complete | R@5 | MRR | Wrong-Ver Leak | Prohibited Leak | Top Returned Docs |
|---|---|---|:---:|---:|---:|:---:|:---:|---|
| `GT-001` | `exact_fact_retrieval` | `any_sufficient` | 1.00 | 1.00 | 1.00 | No | Yes | `POL-TRV-V2, POL-TRV-V2, POL-TRV-V2, POL-TRV-V1` |
| `GT-005` | `synonyms` | `any_sufficient` | 1.00 | 1.00 | 1.00 | No | Yes | `POL-TRV-V2, POL-TRV-V2, MEMO-TRV-011, POL-TRV-V2` |
| `GT-010` | `long_questions` | `all_required` | 1.00 | 1.00 | 1.00 | No | Yes | `POL-SEC-041, POL-SEC-041, CONTR-CLB-01, ASM-CLB-002` |
| `GT-011` | `short_ambiguous_questions` | `multi_chunk_combine` | 0.50 | 0.50 | 1.00 | No | No | `ASM-CLB-002, WIKI-CLB-01, INV-CLB-2026, CONTR-CLB-01` |
| `GT-019` | `policy_retrieval` | `any_sufficient` | 1.00 | 0.00 | 0.12 | No | Yes | `POL-TRV-V2, POL-TRV-V2, MEMO-TRV-011, WIKI-CLB-01` |
| `GT-025` | `latest_version_queries` | `specific_version_required` | 0.00 | 0.00 | 0.00 | No | No | `POL-TRV-V2, POL-TRV-V2, MEMO-TRV-011, TECH-API-K8S` |
| `GT-027` | `missing_evidence` | `must_abstain` | 0.00 | 0.00 | 0.00 | No | Yes | `CONTR-CLB-01, ASM-CLB-002, POL-SEC-041, WIKI-CLB-01` |
| `GT-028` | `missing_evidence` | `must_abstain` | 0.00 | 0.00 | 0.00 | No | Yes | `POL-TRV-V2, POL-TRV-V2, POL-TRV-V2, POL-SEC-041` |

## 5. What Is Currently Impossible to Measure (Missing Ground Truth)

Live database snapshot (`E:\LORE\backend\db.sqlite3`, accessible=True): 24 workspaces, 64 documents, 3402 chunks, 51 chunks without char offsets, 0 labeled production queries.

### `GAP-01-PROD-CORPUS-LABELS` — Production Corpus Relevance Judgments
- **Why unmeasurable**: Live `db.sqlite3` contains 64 documents across 24 workspaces (3402 chunks), including large unannotated documents (such as uploaded books and connector mail), with 0 graded query-to-chunk relevance judgments attached to production UUIDs.
- **Impact**: True production Recall@K and MRR against real customer workspaces cannot be claimed; seed benchmark metrics only hold over the 17-document authored seed corpus until human annotations are created via `export-inventory`.
- **Remediation**: Export blind production chunk inventories via `annotation.py` / CLI `export-inventory` and collect dual-reviewed query-to-span annotations per workspace.

### `GAP-02-REAL-QUERY-LOGS` — Real User Query Distribution & Click/Feedback Logs
- **Why unmeasurable**: LORE stores zero curated production user-query benchmarks paired with domain-expert expected answers or positive/negative chunk labels (`labeled_prod_queries_count=0`).
- **Impact**: Traffic-weighted category priors (e.g., true share of Bengali queries vs table lookups vs short ambiguous queries in live usage) cannot be empirically estimated.
- **Remediation**: Log anonymized query traces + human SME relevance audits over stratified production samples.

### `GAP-03-OCR-PAGE-GROUND-TRUTH` — Scanned PDF & Visual Extraction Character Error Rate
- **Why unmeasurable**: While `benchmark_visual_extraction.py` checks synthetic fixtures, there are no human-transcribed verbatim text + bounding-box + cell-grid ground truths for scanned PDFs/images in live LORE storage.
- **Impact**: OCR drop-off, Bengali glyph corruption (e.g., Bijoy/ANSI legacy PDF encodings), and complex multi-page table split losses during ingestion cannot be isolated from downstream retrieval failure.
- **Remediation**: Pair scanned PDFs/images with verbatim human page transcriptions & table cell JSON ground truth.

### `GAP-04-CHAR-SPAN-LOCATIONS` — Character-Offset Provenance in Existing Persisted Chunks
- **Why unmeasurable**: In live `db.sqlite3`, 51 of 3402 persisted chunks have invalid or empty character offsets (`char_offset_end <= char_offset_start`).
- **Impact**: Sub-chunk span precision/recall cannot be evaluated on historical live chunks until re-chunked with deterministic span preservation.
- **Remediation**: Preserve source page character offsets during chunking and re-index target workspaces.

### `GAP-05-LARGE-SCALE-ANN-NOISE` — Large-Scale Distractor Interference & Latency Under Load
- **Why unmeasurable**: The validated seed benchmark contains 17 curated documents (~27 chunks), whereas large corpora (10k–1M chunks) exhibit hubness, false-positive near-duplicates, and Qdrant HNSW approximate recall loss.
- **Impact**: Observed Precision@K, p95 latency, and candidate_pool cutoff behavior on the seed corpus represent a clean functional floor rather than high-distractor stress conditions.
- **Remediation**: Combine human-annotated hard distractors from large corpora (e.g., 1,000+ distractor chunks) with negative relevance labels into benchmark dataset v2.0.

### `GAP-06-MULTI-ROLE-RBAC-TRUTH` — Granular Role/Department Permission Leakage Matrices
- **Why unmeasurable**: There is no ground-truth ACL test matrix mapping real `User` roles, groups, and document-level `DocumentPermission` entries to allowed/forbidden query answers across tenants.
- **Impact**: Cross-role confidential document leakage in mixed-privilege workspaces requires dedicated role-annotated security ground truth beyond draft/status suppression.
- **Remediation**: Add role-parameterized `GroundTruthCase` cohorts (`viewer`, `member`, `admin`) with explicit prohibited document lists per role.

### `GAP-07-FAITHFULNESS-SEPARATION` — End-to-End Answer Faithfulness vs Retrieval Quality
- **Why unmeasurable**: This benchmark intentionally isolates retrieval from LLM answer generation to avoid circularity. Measuring answer hallucination or citation misalignment requires a separate human-labeled claim dataset.
- **Impact**: High Recall@5 / Completeness proves the right evidence reached the prompt builder, NOT that downstream synthesis honored abstention or cited accurately.
- **Remediation**: Pair this retrieval evaluator with an independent human-labeled claim-attribution & abstention audit.
