# LORE Retrieval Benchmark — Comparison & Regression Report

- **Baseline**: `existing_lore` (dataset v`1.0.0`)
- **Candidate**: `hybrid_graph_expansion` (dataset v`1.0.0`)
- **Common Queries**: `30`
- **Regression Gate**: **PASSED (NO REGRESSIONS)**

## 1. Metric Deltas

| Metric | Direction | Baseline | Candidate | Delta | Rel % | Status |
|---|---|---:|---:|---:|---:|---|
| `recall@1` | higher_is_better | 0.5611 | 0.5611 | +0.0000 | +0.00% | UNCHANGED |
| `recall@3` | higher_is_better | 0.7556 | 0.7889 | +0.0333 | +4.41% | IMPROVED |
| `recall@5` | higher_is_better | 0.7833 | 0.8167 | +0.0334 | +4.26% | IMPROVED |
| `recall@10` | higher_is_better | 0.8500 | 0.8833 | +0.0333 | +3.92% | IMPROVED |
| `recall@20` | higher_is_better | 0.8500 | 0.8833 | +0.0333 | +3.92% | IMPROVED |
| `precision@1` | higher_is_better | 0.7000 | 0.7000 | +0.0000 | +0.00% | UNCHANGED |
| `precision@3` | higher_is_better | 0.3333 | 0.3722 | +0.0389 | +11.67% | IMPROVED |
| `precision@5` | higher_is_better | 0.2289 | 0.2789 | +0.0500 | +21.84% | IMPROVED |
| `precision@10` | higher_is_better | 0.1851 | 0.2222 | +0.0371 | +20.04% | IMPROVED |
| `mrr` | higher_is_better | 0.7542 | 0.7694 | +0.0152 | +2.02% | IMPROVED |
| `map` | higher_is_better | 0.7155 | 0.7307 | +0.0152 | +2.12% | IMPROVED |
| `ndcg@5` | higher_is_better | 0.7373 | 0.7583 | +0.0210 | +2.85% | IMPROVED |
| `ndcg@10` | higher_is_better | 0.7597 | 0.7793 | +0.0196 | +2.58% | IMPROVED |
| `ndcg@20` | higher_is_better | 0.7597 | 0.7793 | +0.0196 | +2.58% | IMPROVED |
| `evidence_coverage` | higher_is_better | 0.8500 | 0.8833 | +0.0333 | +3.92% | IMPROVED |
| `required_evidence_completeness` | higher_is_better | 0.8500 | 0.8833 | +0.0333 | +3.92% | IMPROVED |
| `positive_recall@5` | higher_is_better | 0.9038 | 0.9038 | +0.0000 | +0.00% | UNCHANGED |
| `positive_mrr` | higher_is_better | 0.8702 | 0.8494 | -0.0208 | -2.39% | UNCHANGED |
| `abstention_clean_rate` | higher_is_better | 0.0000 | 0.2500 | +0.2500 | n/a | IMPROVED |
| `duplicate_rate` | lower_is_better | 0.0000 | 0.0000 | +0.0000 | n/a | UNCHANGED |
| `prohibited_leak_rate` | lower_is_better | 0.1667 | 0.1667 | +0.0000 | +0.00% | UNCHANGED |
| `wrong_version_leak_rate` | lower_is_better | 0.0000 | 0.0000 | +0.0000 | n/a | UNCHANGED |
| `p50_latency_ms` | lower_is_better | 134.6500 | 78.0100 | -56.6400 | -42.06% | IMPROVED |
| `p95_latency_ms` | lower_is_better | 152.2400 | 96.3200 | -55.9200 | -36.73% | IMPROVED |
| `p99_latency_ms` | lower_is_better | 164.7100 | 100.5800 | -64.1300 | -38.94% | IMPROVED |
| `avg_latency_ms` | lower_is_better | 130.7100 | 79.6200 | -51.0900 | -39.09% | IMPROVED |

## 2. Regression Gate Violations

Zero metric regressions exceeded configured tolerances.

## 3. Per-Query Changes

| Query ID | Category | Logic | Direction | R@5 (Base -> Cand) | MRR (Base -> Cand) | Cmpl (Base -> Cand) | Wrong-Ver (Base -> Cand) |
|---|---|---|---|---:|---:|---:|---:|
| `GT-001` | `exact_fact_retrieval` | `any_sufficient` | **regressed** | 1.00 -> 1.00 | 1.00 -> 0.50 | 1.00 -> 1.00 | 0 -> 0 |
| `GT-029` | `negative_queries` | `must_abstain` | **improved** | 0.00 -> 1.00 | 0.00 -> 1.00 | 0.00 -> 1.00 | 0 -> 0 |

## 4. Step-by-Step Ablation Deltas

| Transition | dR@5 | dMRR | dnDCG@10 | dCompleteness | dWrongVerLeak |
|---|---:|---:|---:|---:|---:|
| `vector_only` -> `bm25_only` | -0.6722 | -0.6267 | -0.6101 | -0.0278 | +0.0000 |
| `bm25_only` -> `hybrid` | +0.1667 | +0.1171 | +0.2198 | +0.0445 | +0.0000 |
| `hybrid` -> `hybrid_rrf` | +0.3055 | +0.1178 | +0.0885 | +0.0000 | +0.0000 |
| `hybrid_rrf` -> `hybrid_reranker` | +0.1111 | +0.3179 | +0.2453 | +0.0000 | +0.0000 |
| `hybrid_reranker` -> `hybrid_contextual` | +0.0000 | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
| `hybrid_contextual` -> `hybrid_metadata_filter` | +0.0834 | +0.0755 | +0.0612 | +0.1166 | -0.1000 |
| `hybrid_metadata_filter` -> `hybrid_graph_expansion` | +0.0000 | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
