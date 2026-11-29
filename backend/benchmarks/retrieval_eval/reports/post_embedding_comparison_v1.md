# LORE Retrieval Benchmark — Comparison & Regression Report

- **Baseline**: `existing_lore` (dataset v`1.0.0`)
- **Candidate**: `existing_lore` (dataset v`1.0.0`)
- **Common Queries**: `30`
- **Regression Gate**: **PASSED (NO REGRESSIONS)**

## 1. Metric Deltas

| Metric | Direction | Baseline | Candidate | Delta | Rel % | Status |
|---|---|---:|---:|---:|---:|---|
| `recall@1` | higher_is_better | 0.5611 | 0.5944 | +0.0333 | +5.93% | IMPROVED |
| `recall@3` | higher_is_better | 0.7556 | 0.7889 | +0.0333 | +4.41% | IMPROVED |
| `recall@5` | higher_is_better | 0.7833 | 0.8167 | +0.0334 | +4.26% | IMPROVED |
| `recall@10` | higher_is_better | 0.8500 | 0.8833 | +0.0333 | +3.92% | IMPROVED |
| `recall@20` | higher_is_better | 0.8500 | 0.8833 | +0.0333 | +3.92% | IMPROVED |
| `precision@1` | higher_is_better | 0.7000 | 0.7333 | +0.0333 | +4.76% | IMPROVED |
| `precision@3` | higher_is_better | 0.3333 | 0.3667 | +0.0334 | +10.02% | IMPROVED |
| `precision@5` | higher_is_better | 0.2289 | 0.2667 | +0.0378 | +16.51% | IMPROVED |
| `precision@10` | higher_is_better | 0.1851 | 0.2235 | +0.0384 | +20.75% | IMPROVED |
| `mrr` | higher_is_better | 0.7542 | 0.7875 | +0.0333 | +4.42% | IMPROVED |
| `map` | higher_is_better | 0.7155 | 0.7488 | +0.0333 | +4.65% | IMPROVED |
| `ndcg@5` | higher_is_better | 0.7373 | 0.7706 | +0.0333 | +4.52% | IMPROVED |
| `ndcg@10` | higher_is_better | 0.7597 | 0.7930 | +0.0333 | +4.38% | IMPROVED |
| `ndcg@20` | higher_is_better | 0.7597 | 0.7930 | +0.0333 | +4.38% | IMPROVED |
| `evidence_coverage` | higher_is_better | 0.8500 | 0.8833 | +0.0333 | +3.92% | IMPROVED |
| `required_evidence_completeness` | higher_is_better | 0.8500 | 0.8833 | +0.0333 | +3.92% | IMPROVED |
| `positive_recall@5` | higher_is_better | 0.9038 | 0.9038 | +0.0000 | +0.00% | UNCHANGED |
| `positive_mrr` | higher_is_better | 0.8702 | 0.8702 | +0.0000 | +0.00% | UNCHANGED |
| `abstention_clean_rate` | higher_is_better | 0.0000 | 0.2500 | +0.2500 | n/a | IMPROVED |
| `duplicate_rate` | lower_is_better | 0.0000 | 0.0000 | +0.0000 | n/a | UNCHANGED |
| `prohibited_leak_rate` | lower_is_better | 0.1667 | 0.1667 | +0.0000 | +0.00% | UNCHANGED |
| `wrong_version_leak_rate` | lower_is_better | 0.0000 | 0.0000 | +0.0000 | n/a | UNCHANGED |
| `p50_latency_ms` | lower_is_better | 134.6500 | 147.6700 | +13.0200 | +9.67% | UNCHANGED |
| `p95_latency_ms` | lower_is_better | 152.2400 | 173.4200 | +21.1800 | +13.91% | UNCHANGED |
| `p99_latency_ms` | lower_is_better | 164.7100 | 202.3300 | +37.6200 | +22.84% | UNCHANGED |
| `avg_latency_ms` | lower_is_better | 130.7100 | 146.8400 | +16.1300 | +12.34% | UNCHANGED |

## 2. Regression Gate Violations

Zero metric regressions exceeded configured tolerances.

## 3. Per-Query Changes

| Query ID | Category | Logic | Direction | R@5 (Base -> Cand) | MRR (Base -> Cand) | Cmpl (Base -> Cand) | Wrong-Ver (Base -> Cand) |
|---|---|---|---|---:|---:|---:|---:|
| `GT-029` | `negative_queries` | `must_abstain` | **improved** | 0.00 -> 1.00 | 0.00 -> 1.00 | 0.00 -> 1.00 | 0 -> 0 |
