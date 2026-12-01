# LORE Retrieval Benchmark — Comparison & Regression Report

- **Baseline**: `existing_lore` (dataset v`1.0.0`)
- **Candidate**: `existing_lore` (dataset v`1.0.0`)
- **Common Queries**: `30`
- **Regression Gate**: **PASSED (NO REGRESSIONS)**

## 1. Metric Deltas

| Metric | Direction | Baseline | Candidate | Delta | Rel % | Status |
|---|---|---:|---:|---:|---:|---|
| `recall@1` | higher_is_better | 0.6778 | 0.6778 | +0.0000 | +0.00% | UNCHANGED |
| `recall@3` | higher_is_better | 0.8222 | 0.8222 | +0.0000 | +0.00% | UNCHANGED |
| `recall@5` | higher_is_better | 0.8333 | 0.8333 | +0.0000 | +0.00% | UNCHANGED |
| `recall@10` | higher_is_better | 0.8833 | 0.8833 | +0.0000 | +0.00% | UNCHANGED |
| `recall@20` | higher_is_better | 0.8833 | 0.8833 | +0.0000 | +0.00% | UNCHANGED |
| `precision@1` | higher_is_better | 0.8000 | 0.8000 | +0.0000 | +0.00% | UNCHANGED |
| `precision@3` | higher_is_better | 0.4055 | 0.4055 | +0.0000 | +0.00% | UNCHANGED |
| `precision@5` | higher_is_better | 0.2983 | 0.2983 | +0.0000 | +0.00% | UNCHANGED |
| `precision@10` | higher_is_better | 0.2617 | 0.2617 | +0.0000 | +0.00% | UNCHANGED |
| `mrr` | higher_is_better | 0.8375 | 0.8375 | +0.0000 | +0.00% | UNCHANGED |
| `map` | higher_is_better | 0.8060 | 0.8060 | +0.0000 | +0.00% | UNCHANGED |
| `ndcg@5` | higher_is_better | 0.8210 | 0.8210 | +0.0000 | +0.00% | UNCHANGED |
| `ndcg@10` | higher_is_better | 0.8355 | 0.8355 | +0.0000 | +0.00% | UNCHANGED |
| `ndcg@20` | higher_is_better | 0.8355 | 0.8355 | +0.0000 | +0.00% | UNCHANGED |
| `evidence_coverage` | higher_is_better | 0.9167 | 0.9167 | +0.0000 | +0.00% | UNCHANGED |
| `required_evidence_completeness` | higher_is_better | 0.8833 | 0.8833 | +0.0000 | +0.00% | UNCHANGED |
| `positive_recall@5` | higher_is_better | 0.8846 | 0.8846 | +0.0000 | +0.00% | UNCHANGED |
| `positive_mrr` | higher_is_better | 0.8894 | 0.8894 | +0.0000 | +0.00% | UNCHANGED |
| `abstention_clean_rate` | higher_is_better | 0.5000 | 0.5000 | +0.0000 | +0.00% | UNCHANGED |
| `duplicate_rate` | lower_is_better | 0.0000 | 0.0000 | +0.0000 | n/a | UNCHANGED |
| `prohibited_leak_rate` | lower_is_better | 0.2000 | 0.2000 | +0.0000 | +0.00% | UNCHANGED |
| `wrong_version_leak_rate` | lower_is_better | 0.0000 | 0.0000 | +0.0000 | n/a | UNCHANGED |
| `p50_latency_ms` | lower_is_better | 166.3000 | 146.0000 | -20.3000 | -12.21% | IMPROVED |
| `p95_latency_ms` | lower_is_better | 213.5600 | 168.0300 | -45.5300 | -21.32% | IMPROVED |
| `p99_latency_ms` | lower_is_better | 277.3200 | 228.0900 | -49.2300 | -17.75% | IMPROVED |
| `avg_latency_ms` | lower_is_better | 169.1500 | 145.4300 | -23.7200 | -14.02% | IMPROVED |

## 2. Regression Gate Violations

Zero metric regressions exceeded configured tolerances.

## 3. Per-Query Changes

No per-query rank, completeness, or leak changes observed.
