# LORE Retrieval Benchmark — Comparison & Regression Report

- **Baseline**: `existing_lore` (dataset v`1.0.0`)
- **Candidate**: `hybrid_graph_expansion` (dataset v`1.0.0`)
- **Common Queries**: `30`
- **Regression Gate**: **PASSED (NO REGRESSIONS)**

## 1. Metric Deltas

| Metric | Direction | Baseline | Candidate | Delta | Rel % | Status |
|---|---|---:|---:|---:|---:|---|
| `recall@1` | higher_is_better | 0.6778 | 0.6778 | +0.0000 | +0.00% | UNCHANGED |
| `recall@3` | higher_is_better | 0.8222 | 0.8222 | +0.0000 | +0.00% | UNCHANGED |
| `recall@5` | higher_is_better | 0.8333 | 0.8333 | +0.0000 | +0.00% | UNCHANGED |
| `recall@10` | higher_is_better | 0.8833 | 0.9167 | +0.0334 | +3.78% | IMPROVED |
| `recall@20` | higher_is_better | 0.8833 | 0.9167 | +0.0334 | +3.78% | IMPROVED |
| `precision@1` | higher_is_better | 0.8000 | 0.8000 | +0.0000 | +0.00% | UNCHANGED |
| `precision@3` | higher_is_better | 0.4055 | 0.4055 | +0.0000 | +0.00% | UNCHANGED |
| `precision@5` | higher_is_better | 0.2983 | 0.2983 | +0.0000 | +0.00% | UNCHANGED |
| `precision@10` | higher_is_better | 0.2617 | 0.2526 | -0.0091 | -3.48% | UNCHANGED |
| `mrr` | higher_is_better | 0.8375 | 0.8412 | +0.0037 | +0.44% | UNCHANGED |
| `map` | higher_is_better | 0.8060 | 0.8097 | +0.0037 | +0.46% | UNCHANGED |
| `ndcg@5` | higher_is_better | 0.8210 | 0.8210 | +0.0000 | +0.00% | UNCHANGED |
| `ndcg@10` | higher_is_better | 0.8355 | 0.8456 | +0.0101 | +1.21% | IMPROVED |
| `ndcg@20` | higher_is_better | 0.8355 | 0.8456 | +0.0101 | +1.21% | IMPROVED |
| `evidence_coverage` | higher_is_better | 0.9167 | 0.9167 | +0.0000 | +0.00% | UNCHANGED |
| `required_evidence_completeness` | higher_is_better | 0.8833 | 0.9167 | +0.0334 | +3.78% | IMPROVED |
| `positive_recall@5` | higher_is_better | 0.8846 | 0.8846 | +0.0000 | +0.00% | UNCHANGED |
| `positive_mrr` | higher_is_better | 0.8894 | 0.8937 | +0.0043 | +0.48% | UNCHANGED |
| `abstention_clean_rate` | higher_is_better | 0.5000 | 0.5000 | +0.0000 | +0.00% | UNCHANGED |
| `duplicate_rate` | lower_is_better | 0.0000 | 0.0000 | +0.0000 | n/a | UNCHANGED |
| `prohibited_leak_rate` | lower_is_better | 0.2000 | 0.1667 | -0.0333 | -16.65% | IMPROVED |
| `wrong_version_leak_rate` | lower_is_better | 0.0000 | 0.0000 | +0.0000 | n/a | UNCHANGED |
| `p50_latency_ms` | lower_is_better | 166.3000 | 67.5600 | -98.7400 | -59.37% | IMPROVED |
| `p95_latency_ms` | lower_is_better | 213.5600 | 90.2400 | -123.3200 | -57.74% | IMPROVED |
| `p99_latency_ms` | lower_is_better | 277.3200 | 104.0900 | -173.2300 | -62.47% | IMPROVED |
| `avg_latency_ms` | lower_is_better | 169.1500 | 67.3100 | -101.8400 | -60.21% | IMPROVED |

## 2. Regression Gate Violations

Zero metric regressions exceeded configured tolerances.

## 3. Per-Query Changes

| Query ID | Category | Logic | Direction | R@5 (Base -> Cand) | MRR (Base -> Cand) | Cmpl (Base -> Cand) | Wrong-Ver (Base -> Cand) |
|---|---|---|---|---:|---:|---:|---:|
| `GT-025` | `latest_version_queries` | `specific_version_required` | **improved** | 0.00 -> 0.00 | 0.00 -> 0.11 | 0.00 -> 1.00 | 0 -> 0 |

## 4. Step-by-Step Ablation Deltas

| Transition | dR@5 | dMRR | dnDCG@10 | dCompleteness | dWrongVerLeak |
|---|---:|---:|---:|---:|---:|
| `vector_only` -> `bm25_only` | +0.0500 | +0.0114 | +0.0273 | +0.0667 | +0.0000 |
| `bm25_only` -> `hybrid` | -0.0722 | -0.0133 | -0.0234 | -0.0667 | +0.0000 |
| `hybrid` -> `hybrid_rrf` | +0.0500 | +0.0019 | +0.0029 | +0.0167 | +0.0000 |
| `hybrid_rrf` -> `hybrid_reranker` | -0.0833 | -0.0595 | -0.0651 | +0.0000 | +0.0000 |
| `hybrid_reranker` -> `hybrid_contextual` | +0.0000 | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
| `hybrid_contextual` -> `hybrid_metadata_filter` | +0.0666 | +0.1329 | +0.1293 | +0.1500 | -0.1000 |
| `hybrid_metadata_filter` -> `hybrid_graph_expansion` | +0.0000 | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
| `hybrid_graph_expansion` -> `hybrid_rrf_weighted` | +0.0000 | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
| `hybrid_rrf_weighted` -> `hybrid_exact_match` | +0.0000 | +0.0000 | -0.0003 | +0.0000 | +0.0000 |
