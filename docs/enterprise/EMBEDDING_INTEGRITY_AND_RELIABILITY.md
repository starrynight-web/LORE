# LORE Enterprise — Embedding Integrity, Reliability, and Semantic Quality

## 1. Architecture & Embedding Lifecycle

LORE's embedding lifecycle is governed by [`embeddings.py`](file:///e:/LORE/backend/apps/retrieval/embeddings.py) and [`vector_store.py`](file:///e:/LORE/backend/apps/retrieval/vector_store.py) across ingestion, quality refinement, vector indexing, retrieval, health monitoring, and UI observability:

1. **Configuration & Initialization ([`settings.py`](file:///e:/LORE/backend/lore_enterprise/settings.py), [`checks.py`](file:///e:/LORE/backend/lore_enterprise/checks.py))**
   - Configured via `EMBEDDING_PROVIDER` (default `'sentence-transformers'`), `EMBEDDING_MODEL_NAME` (default `'all-MiniLM-L6-v2'`), `EMBEDDING_MODEL_REVISION`, `EMBEDDING_DEVICE` (`'auto'`, `'cpu'`, `'cuda'`), `EMBEDDING_BATCH_SIZE` (default `32`), `EMBEDDING_CACHE_MAX_SIZE` (default `1024`), and `ALLOW_HASH_PROJECTION_FALLBACK` (default `False`).
   - `SentenceTransformerEmbeddingAdapter` maintains a thread-safe `_model_registry` keyed by `(model_name, model_revision, device)` protected by `_model_lock`, preventing stale model reuse across configuration changes.
   - `get_embedding_adapter()` tracks `(provider, model_name, revision, allow_fallback)` so configuration switches automatically rebind without silent model mismatch.

2. **Input Preparation & Multilingual / Long-Input Handling**
   - `prepare_embedding_text(text)` applies Unicode **NFC** normalization (`unicodedata.normalize("NFC", ...)`), strips unsafe C0 control/null bytes, preserves English, Bengali (`\u0980-\u09ff`), and mixed-script text, and raises `EmbeddingIntegrityError` on empty or whitespace-only strings (never returning a zero vector).
   - For inputs exceeding the model's `max_seq_length` (`256` tokens for `all-MiniLM-L6-v2`), overlapping token-window pooling encodes full document coverage and L2-renormalizes instead of silently dropping tail clauses.

3. **Vector Validation Gate (`validate_embedding_vector`, `validate_embedding_batch`)**
   - Enforces:
     - Exact dimensionality (`expected_dim`)
     - Finite numeric values (rejecting `NaN`, `+Inf`, `-Inf`)
     - Non-zero Euclidean norm (`norm > 1e-6`)
     - L2 unit normalization under `normalization_policy='l2_unit'` (`|norm - 1.0| <= 0.02`)
     - Batch item count parity (`len(vectors) == len(texts)`)
   - All single-text, batch, upsert, and query paths enforce this gate before touching Qdrant, `PGVectorStore`, or `CanonicalEntity`.

4. **Explicit Fallback Policy**
   - If the primary embedding provider fails to initialize and `ALLOW_HASH_PROJECTION_FALLBACK=False`, `get_embedding_adapter()` raises `EmbeddingConfigurationError` and marks `get_embedding_health()['status'] = 'unavailable'`.
   - If `ALLOW_HASH_PROJECTION_FALLBACK=True`, `HashProjectionEmbeddingAdapter` is explicitly marked `is_fallback=True`, `status='degraded'`, and blocked from mixing vectors or querying into incompatible neural collections (`EmbeddingCompatibilityError`).
   - During live retrieval ([`services.py`](file:///e:/LORE/backend/apps/retrieval/services.py), [`resilience.py`](file:///e:/LORE/backend/apps/retrieval/resilience.py)), runtime embedding failures or incompatible index fingerprints explicitly degrade that query to lexical-only fallback (`embedding_degraded=True`, `retrieval_mode='degraded_lexical_only'`) without tripping Qdrant's availability circuit breaker or searching with a zero vector.

5. **Collection Index Fingerprinting & Reindexing ([`vector_store.py`](file:///e:/LORE/backend/apps/retrieval/vector_store.py))**
   - Every vector collection binds an explicit `EmbeddingFingerprint`:
     - `provider`, `model_name`, `model_revision`, `dimensions`, `normalization_policy`, `similarity_metric`, `embedding_config_version`, `fingerprint_id`, `identity_key`
   - Persisted per local Qdrant directory (`.lore_index_fingerprints.json`) and in `lore_pgvector_index_fingerprints` for `PGVectorStore`, plus written into chunk point payloads during [`settlement.py`](file:///e:/LORE/backend/apps/ingestion/settlement.py), [`quality.py`](file:///e:/LORE/backend/apps/ingestion/quality.py), and [`reconciliation.py`](file:///e:/LORE/backend/apps/sources/reconciliation.py).
   - `QdrantVectorStore.recreate_collection_for_reindex(...)` explicitly purges all local Qdrant points via `PointIdsList` before calling `delete_collection` + `create_collection`, avoiding stale SQLite point retention during model upgrades.
   - `DocumentQualityService.compute_chunk_content_hash(...)` incorporates `provider`, `model_revision`, and `config_version` alongside `model_name` and `dimension` so model changes invalidate selective chunk caches cleanly.

6. **Observability, Readiness & UI Health**
   - `/api/v1/health/ready/` ([`urls.py`](file:///e:/LORE/backend/lore_enterprise/urls.py)) reports `dependencies.embedding_service` (`connected`, `degraded`, `incompatible_index`, or `unavailable`), HTTP `503` when unavailable/incompatible, `embedding_health`, and `index_compatibility`.
   - `/api/v1/health/telemetry/` ([`telemetry.py`](file:///e:/LORE/backend/apps/governance/telemetry.py)) surfaces `embedding_health` (status, active fingerprint, cache hit rate, provider/validation/compatibility counters) and folds `is_healthy` into SLO status.
   - [`OverviewView.tsx`](file:///e:/LORE/frontend/src/components/OverviewView.tsx) renders an `Embeddings` status indicator in Service Vitals reflecting degraded or unavailable state.

---

## 2. Verification & Before/After Benchmark Results

### Automated Tests (`pytest`)
- New integrity/quality test suite: [`test_embedding_integrity_and_quality.py`](file:///e:/LORE/backend/tests/test_embedding_integrity_and_quality.py) (`8` tests covering zero vectors, `NaN`, `Inf`, dimension/norm mismatches, empty text, partial batch failures, provider unavailability, degraded fallback telemetry, mixed-model rejection, reindexing, Bengali/English/mixed NFC normalization, >256-token window pooling, LRU cache, and multi-threaded safety).
- Regression suites verified alongside: [`test_hybrid_retrieval_reliability.py`](file:///e:/LORE/backend/tests/test_hybrid_retrieval_reliability.py), [`test_sequential_ingestion_pipeline.py`](file:///e:/LORE/backend/tests/test_sequential_ingestion_pipeline.py), and [`test_ground_truth_retrieval_eval.py`](file:///e:/LORE/backend/tests/test_ground_truth_retrieval_eval.py).

### Before / After Ground-Truth Benchmark (`existing_lore`, 30 Validated Queries)
Comparison between pre-repair baseline [`baseline_report_v1.json`](file:///e:/LORE/backend/benchmarks/retrieval_eval/reports/baseline_report_v1.json) and post-repair [`post_embedding_repair_v1.json`](file:///e:/LORE/backend/benchmarks/retrieval_eval/reports/post_embedding_repair_v1.json) recorded in [`post_embedding_comparison_v1.md`](file:///e:/LORE/backend/benchmarks/retrieval_eval/reports/post_embedding_comparison_v1.md):

- **Regression Gate**: `PASSED` (`has_regressions = False`, `0` regressions)
- `Recall@1`: `0.5611` → `0.5944` (`+0.0333`, `+5.93%`)
- `Recall@5`: `0.7833` → `0.8167` (`+0.0334`, `+4.26%`)
- `Recall@10` / `Recall@20`: `0.8500` → `0.8833` (`+0.0333`, `+3.92%`)
- `MRR`: `0.7542` → `0.7875` (`+0.0333`, `+4.42%`)
- `MAP`: `0.7155` → `0.7488` (`+0.0333`, `+4.65%`)
- `nDCG@10`: `0.7597` → `0.7930` (`+0.0333`, `+4.38%`)
- `Required Evidence Completeness`: `0.8500` → `0.8833` (`+0.0333`)
- `Abstention Clean Rate`: `0.0000` → `0.2500` (`+0.2500`)
- `Wrong-Version Leak Rate`: `0.0000` → `0.0000`

### Direct Microbenchmarks (`all-MiniLM-L6-v2` on CPU)
- Cold single-query encoding: `21.777 ms`
- Cached repeat-query lookup: `0.0214 ms` (`>1000x` speedup)
- 32-chunk uncached batch encoding (`batch_size=32`): `149.04 ms` (`~4.66 ms/chunk`)
- Long-text tail similarity (`651` tokens > `256` `max_seq_length`): raw truncated `0.1950` → overlapping window-pooled `0.2389` (`+22.5%` relative cosine improvement)

Default model `all-MiniLM-L6-v2` (`384`-dim) is preserved per policy; alternative models must prove statistically positive gains on [`seed_dataset_v1.json`](file:///e:/LORE/backend/benchmarks/retrieval_eval/data/seed_dataset_v1.json) before switching.
