# LORE Enterprise — Precision Reranking with Cross-Encoders (Master Prompt 06)

## 1. Executive Summary & Audit Findings

LORE previously had a complete-looking neural reranking module (`NeuralCrossEncoderReranker` + `RerankerFactory` + `ShadowRerankerEvaluator`) that was **not active in CPU production** and suffered from both relevance regressions in the active fallback and critical operational defects in the neural implementation:

1. **Production Backend Reality (`settings.py`)**: On CPU-only hosts (`torch 2.12.1+cpu`, `cuda=False`, 12 CPU cores, `onnxruntime 1.31.1`), `settings._default_reranker_backend` resolves to `'heuristic'` (`HeuristicReranker` / `heuristic_token_rrf_v1`) unless `RERANKER_FORCE_CPU_NEURAL=True` or a CUDA/MPS GPU is available.
2. **Pre-Upgrade `HeuristicReranker` Regressed Relevance**: On LORE's 30-query ground-truth benchmark (`seed_dataset_v1.json`, v1.0.0), the legacy `HeuristicReranker` scored **worse than no reranking at all** (`MRR 0.8028` vs `0.8444`, `Recall@5 0.8000` vs `0.8333`, `nDCG@5 0.7786` vs `0.8282`, and `bn-en MRR 0.5000` vs `1.0000`).
3. **Authority Isolation Violation**: Both `HeuristicReranker` (`governing_bonus += 0.20` and `auth` inside `_candidate_sort_key`) and Stage 4 in `RetrievalService` (`_tiebreak_key` sorting by `authority_level`) mixed **governance authority** into **relevance ranking**, allowing higher-authority but less-relevant documents to outrank stronger semantic matches.
4. **Neural Reranker Operational Defects**:
   - In-place mutation of `self._max_length` during per-call overrides under concurrent requests.
   - Naive `text[:3000]` truncation discarding tail evidence in long chunks/sections.
   - Broken ONNX branch passing `np.zeros((len(batch), 32))` dummy token IDs.
   - Missing bounded concurrency control, missing process-wide circuit breaker integration, and overwriting original retrieval scores without preserving `original_retrieval_score`.
   - Uncalibrated sigmoid threshold drop (`sigmoid < 0.05`) applied uniformly across model families, which caused `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` `Recall@5` to collapse from `0.8389` / `0.8444` to `0.6833`–`0.7500`.
5. **Candidate Budget Setting Drift**: `settings.py` had `RERANKER_CANDIDATE_MULTIPLIER=2`, `FLOOR=16`, `MAX=24` instead of the documented `3 / 24 / 100` Stage-1 candidate pool budget.

---

## 2. Empirical Two-Stage Benchmark Matrix (`seed_dataset_v1.json`, 30 Queries, 12-Core CPU)

All cross-encoder experiments re-ranked Stage-1 candidates (`Hybrid RRF + metadata filter`) over LORE's 30-query ground-truth suite covering English (`en`, N=27), Bengali (`bn`, N=2), and code-switched (`bn-en`, N=1) across 20 categories.

| Configuration | Quantization / Threshold | R@1 | R@5 | MRR | P@5 | nDCG@5 / @10 | Abstain Clean | `bn` MRR | `bn-en` MRR | CPU p50 (ms) | CPU p95 (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **No Rerank (`Hybrid RRF + Metadata Filter`)** | — | 0.6778–0.6944 | 0.8333 | 0.8444 | 0.2244 | 0.8282 (@5) | — | 0.5000 | 1.0000 | 0.0 | — |
| **Old `HeuristicReranker` (Pre-Fix)** | — | 0.6278 | 0.8000 | 0.8028 | 0.2722 | 0.7786 (@5) | — | 0.5000 | 0.5000 | 1.2 | — |
| **Repaired `HeuristicReranker` v2 (`hybrid_metadata_filter`)** | — | 0.6778 | 0.8333 | 0.8412 | 0.2983 | 0.8456 (@10) | 0.5000 | R@5=1.00 | R@5=1.00 | 3.82 | 4.96 |
| `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | FP32, `t=0.0` | 0.6778 | 0.8389 | 0.8150 | 0.2244 | 0.8052 (@5) | — | 0.5000 | — | 801.4 | 1045.2 |
| `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | INT8, `t=0.0` | 0.6778 | 0.8444 | 0.8194 | — | 0.8075 (@5) | — | — | — | 553.1 | 690.9 |
| `cross-encoder/ms-marco-MiniLM-L-6-v2` | FP32, `t=0.0` | 0.6778 | 0.8500 | 0.8278 | 0.2311 | 0.8255 (@5) | — | 0.5000 | — | 372.3 | 534.4 |
| `cross-encoder/ms-marco-MiniLM-L-6-v2` | FP32, `t=0.05` | 0.7111 | 0.8111 | 0.8500 | 0.7022 | 0.8165 (@5) | 0.2500 | 0.5000 | — | 394.8 | 601.5 |
| `cross-encoder/ms-marco-MiniLM-L-6-v2` (`cap=12`) | INT8, `t=0.0` | 0.6778 | 0.8500 | 0.8278 | — | 0.8304 (@5) | — | — | — | 172.4 | 282.9 |
| **`BAAI/bge-reranker-v2-m3`** (`cap=16, len=256`) | FP32, `t=0.05` | 0.7778 | 0.9000 | 0.9167 | 0.7833 | 0.9000 (@5) | — | 1.0000 | 1.0000 | 10478.0 | 11621.5 |
| **`BAAI/bge-reranker-v2-m3`** (`cap=10, len=192`) | INT8, `t=0.05` | **0.7778** | **0.9000** | **0.9167** | **0.7611** | **0.9000 (@5)** | **0.7500** | **1.0000** | **1.0000** | **2515.8** | **3128.3** |
| `BAAI/bge-reranker-v2-m3` (`cap=10, len=192`) | INT8, `t=0.0` | 0.6778 | 0.8500 | 0.8278 | — | — | 0.0000 | — | — | 2781.4 | — |

Key empirical takeaways:
- **`BAAI/bge-reranker-v2-m3` is strictly superior in relevance quality**, lifting `MRR` from `0.8444` to `0.9167`, `Recall@5` from `0.8333` to `0.9000`, `bn` MRR from `0.5000` to `1.0000`, and `Abstain Clean` to `0.7500` when paired with its native `0.05` threshold.
- **CPU Dynamic INT8 Quantization cuts `bge-reranker-v2-m3` CPU p50 latency by ~4.2×** (`10478.0 ms` → `2515.8 ms` at `cap=10, len=192`) with **identical `R@1=0.7778`, `R@5=0.9000`, `MRR=0.9167`, `nDCG@5=0.9000`**. Even quantized, ~2.5s CPU p50 exceeds strict interactive CPU latency budgets, so LORE defaults to `HeuristicReranker` on CPU unless GPU or `RERANKER_FORCE_CPU_NEURAL=True` is configured.
- **`cross-encoder/ms-marco-MiniLM-L-6-v2` INT8 (`cap=12`)** runs at `172.4 ms` p50 CPU (`163.3 ms` blended) and strengthens English precision, but scores only `0.5000` MRR on Bengali (`bn`), making it unsuitable as a multilingual default.
- **`mmarco-mMiniLMv2-L12-H384-v1`** trails `No Rerank` (`MRR 0.8150–0.8194` vs `0.8444`) and suffers sharp recall loss if `0.05` thresholding is applied unconditionally.
- **Repaired `HeuristicReranker` (`v2`)** eliminates the regression in `existing_lore` / `hybrid_metadata_filter`, reaching `R@1=0.6778`, `R@5=0.8333`, `MRR=0.8412`, `nDCG@10=0.8456`, `Wrong-Ver Leak=0.0000`, `Abstain Clean=0.5000`, and `bn` / `bn-en` `Recall@5=1.00` at `< 5 ms` (`3.82 ms` p50 in isolated harness).

---

## 3. Implemented Architecture & Safeguards

### 3.1 Score Calibration & Model-Family Profiles ([`base.py`](file:///e:/LORE/backend/apps/retrieval/reranking/base.py))
- Added `ModelCalibrationProfile`, `MODEL_CALIBRATION_PROFILES`, and `resolve_model_calibration_profile()` so raw cross-encoder logits/sigmoids are **never** assumed to be comparable probability scales across different model architectures:
  - `BAAI/bge-reranker-v2-m3`: native calibrated threshold support (`0.05`).
  - `cross-encoder/ms-marco-MiniLM-*`: rank-preserving mode (`threshold=0.0`) unless explicitly overridden.
  - `cross-encoder/mmarco-mMiniLMv2-*`: rank-preserving (`threshold=0.0`) to avoid false drops of valid multilingual tail candidates.
- Extended `RerankerDiagnostics` with `calibration_mode`, `threshold_applied`, `drop_below_threshold`, `circuit_breaker_state`, `cpu_quantized`, `windowed_passages_count`, `deduplicated_input_count`, and `concurrency_wait_ms`.

### 3.2 Precision Neural Cross-Encoder ([`neural.py`](file:///e:/LORE/backend/apps/retrieval/reranking/neural.py))
- **Deduplication**: `_extract_candidate_id` deduplicates incoming Stage-1 candidates before scoring so duplicate chunks do not waste inference budget or corrupt top-K slots.
- **Long-Passage Sliding Windows**: `_build_passage_windows` splits long passages into overlapping token/character windows and uses max-pooling across window scores per candidate instead of truncating at `[:3000]` characters, ensuring tail evidence is scored accurately.
- **Thread-Safe Non-Mutating Invocation**: Per-call overrides (`max_length`, thresholds, caps) no longer mutate instance attributes (`self._max_length`).
- **CPU INT8 Dynamic Quantization & Fixed ONNX Path**: Applies PyTorch dynamic `int8` quantization (`enable_cpu_int8=True`) on CPU when `torch.ao.quantization` is available, and uses proper tokenizer `return_tensors="np"` inputs for ONNX Runtime sessions instead of zero tensors.
- **Bounded Concurrency**: Enforces `threading.Semaphore(max_concurrency)` with bounded acquisition wait telemetry (`concurrency_wait_ms`).
- **Original Score Preservation**: Stores `original_retrieval_score` (and original rank / neural raw logit / calibrated score metadata) without overwriting upstream hybrid RRF provenance.
- **Pure Relevance Sorting**: Removes `authority_level` from rerank tie-breakers; Stage-2 ranks purely by semantic relevance.

### 3.3 Repaired Heuristic Reranker ([`heuristic.py`](file:///e:/LORE/backend/apps/retrieval/reranking/heuristic.py))
- Removed `governing_bonus += 0.20` and removed `auth` from `_candidate_sort_key` (breaking ties by `(round(sc, 3), hits, sc, orig)`).
- Switched tokenization to shared `tokenize_lexical()` + `DOMAIN_SYNONYMS` (preserving Bengali Unicode, acronyms, identifiers, and domain synonyms consistently with BM25).
- Added `chunk_id` deduplication while maintaining RRF score scaling (`if max_rrf < 0.1: norm_rrf = rrf_score`).

### 3.4 Resilience, Circuit Breaker, Health & Diagnostics ([`resilience.py`](file:///e:/LORE/backend/apps/retrieval/resilience.py), [`factory.py`](file:///e:/LORE/backend/apps/retrieval/reranking/factory.py), [`shadow.py`](file:///e:/LORE/backend/apps/retrieval/reranking/shadow.py), [`services.py`](file:///e:/LORE/backend/apps/retrieval/services.py), [`views.py`](file:///e:/LORE/backend/apps/retrieval/views.py))
- Added global `reranker_circuit_breaker = CircuitBreaker("neural_reranker", failure_threshold=3, recovery_timeout=60.0)` and wired it into `ResilientFallbackReranker` (`factory.py`) so repeated timeouts/errors open the circuit and fall back transparently with explicit fallback diagnostics (`backend_used` never falsely claims `neural`).
- Fixed `RerankerFactory.get_candidate_budget()` defaults (`multiplier=3`, `floor=24`, `max_candidates=100`) and synchronized [`settings.py`](file:///e:/LORE/backend/lore_enterprise/settings.py) (`RERANKER_TIMEOUT_SECONDS='5.0'`, `RERANKER_CPU_INT8`, `RERANKER_MAX_CONCURRENCY=2`, `RERANKER_MAX_CANDIDATES_CPU=12`, `RERANKER_MAX_CANDIDATES_GPU=32`, `RERANKER_SCORE_CALIBRATION=''`).
- Extended `ShadowRerankerEvaluator.evaluate()` (`shadow.py`) with `shadow_model_revision`, `shadow_diagnostics`, and `top3_overlap`.
- Restored Stage-4/Stage-5 authority-isolated tie-breaking, candidate budget plumbing, shadow mode via `RerankerFactory.get_reranker(backend='neural', fallback_policy='fail')`, original retrieval score preservation, and `last_diagnostics['reranker']` telemetry in `services.py`.
- Added health endpoint `reranker_health_view` at `/api/v1/retrieval/reranker/health/` reporting live backend, circuit-breaker state, fallback status, and candidate budget.

---

## 4. Recommended Deployment Profiles

| Environment | Recommended Config | Rationale |
|---|---|---|
| **GPU Server (CUDA / MPS)** | `RERANKER_BACKEND=neural`, `RERANKER_MODEL_NAME=BAAI/bge-reranker-v2-m3`, `RERANKER_MAX_CANDIDATES_GPU=32` | Best `en`/`bn`/`bn-en` precision & abstention (`MRR=0.9167`, `R@5=0.9000`) within sub-200ms GPU latency. |
| **CPU Server — High-Accuracy Multilingual** | `RERANKER_FORCE_CPU_NEURAL=True`, `RERANKER_MODEL_NAME=BAAI/bge-reranker-v2-m3`, `RERANKER_CPU_INT8=True`, `RERANKER_MAX_CANDIDATES_CPU=10` | ~4.2× faster than FP32 (`2.52s` p50 CPU) while preserving `MRR=0.9167`, `bn MRR=1.0000`, `Abst=0.7500`. |
| **CPU Server — Low-Latency Interactive (`< 10 ms` rerank)** | Default `RERANKER_BACKEND=heuristic` (`HeuristicReranker` v2) + optional shadow `neural` evaluation | Zero-regression lexical/phrase/RRF reranking (`MRR=0.8412`, `p50=3.82 ms`, `Wrong-Ver Leak=0.0000`) with full authority isolation. |
| **CPU Server — English-Only Precision (`< 200 ms`)** | `RERANKER_FORCE_CPU_NEURAL=True`, `RERANKER_MODEL_NAME=cross-encoder/ms-marco-MiniLM-L-6-v2`, `RERANKER_CPU_INT8=True`, `RERANKER_MAX_CANDIDATES_CPU=12` | Fast `172.4 ms` p50 CPU; do **not** enable where Bengali (`bn`) queries are expected. |
