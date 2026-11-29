# LORE Adaptive Chunking — Multi-Strategy Benchmark Report

- **Chunker Version**: `2.0.0`
- **Queries Evaluated**: `10` across `6` document archetypes
- **Generated (UTC)**: `2026-11-29T14:51:19.636153+00:00`

## 1. Strategy Leaderboard (Identical Queries)

| Strategy | Chunks (Parents) | Avg Chunk Tok | Dup Rate | R@1 | R@5 | MRR | nDCG@5 | Completeness | Ctx Prec | Ctx Rec | Avg Ctx Tok | Chunking (ms) | Query (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `structural_section` | 12 (0) | 81.0 | 0.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.5842 | 1.0000 | 404.8 | 25.79 | 0.472 |
| `paragraph` | 12 (0) | 81.0 | 0.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.5842 | 1.0000 | 404.8 | 17.76 | 0.459 |
| `token_window` | 12 (0) | 83.6 | 0.0000 | 0.9000 | 0.9000 | 0.9000 | 0.9000 | 1.0000 | 0.6283 | 1.0000 | 387.1 | 42.32 | 0.461 |
| `table_row` | 12 (0) | 81.0 | 0.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.5842 | 1.0000 | 404.8 | 13.40 | 0.453 |
| `semantic` | 13 (0) | 74.8 | 0.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.6244 | 1.0000 | 392.8 | 16.56 | 0.495 |
| `parent_child` | 13 (2) | 76.7 | 0.0128 | 0.9000 | 1.0000 | 0.9500 | 0.9631 | 1.0000 | 0.6246 | 1.0000 | 424.8 | 23.49 | 0.735 |
| `contextual` | 12 (0) | 81.0 | 0.0000 | 0.9000 | 1.0000 | 0.9500 | 0.9631 | 1.0000 | 0.5757 | 1.0000 | 479.2 | 17.84 | 0.499 |

## 2. Best Strategy by Document Category

| Document Category | Top Performing Strategy | R@1 | R@5 | MRR | Completeness | Ctx Prec |
|---|---|---:|---:|---:|---:|---:|
| `contract` | `semantic` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.3846 |
| `multilingual` | `structural_section` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.8654 |
| `policy` | `parent_child` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| `qa` | `structural_section` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.6454 |
| `table` | `semantic` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.6361 |
| `technical_docs` | `semantic` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.6817 |
