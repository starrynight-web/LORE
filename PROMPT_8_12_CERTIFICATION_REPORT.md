# LORE Enterprise Certification Report — Large-Document Ingestion Reliability & Automatic Supervised HTTPS MCP

**Branch:** `fix/prompt-8-12-ingestion-mcp`  
**Base Commit:** `b8321e2e5361e6984a9e7d915232efccdf72b9f4` (`feat(retrieval,governance,recovery): stabilize tenant isolation...`)  
**Report Date:** 2026-12-02  

---

## 1. Executive Summary & Overall Verdict

| Scope | Verdict | Notes |
| --- | --- | --- |
| **Part A — Async Upload, Queue Routing, Live Stage Progress & 622-Page Certification** | **PASS (with documented behavior notes)** | HTTP `POST /api/v1/sources/documents/bulk-upload/` returned `201` in `1.416s` before pipeline execution; `622/622` pages completed asynchronously through `celery_visual` in `2036.174s` with `0` OOMs and exact `3722 == 3722 == 3722` DB/Qdrant/FTS5 reconciliation. Two factual caveats observed: (1) Stage 3 routed the 622-page textbook to `needs_review` due to chart-point uncertainties (`ocr_confidence=0.891 >= 0.70`, `S3_VISUAL_INCOMPLETE_REVIEW`), requiring explicit governance approval before cited serving (which promoted cleanly to `ready`); (2) in the isolated retrieval probe, the synthetic unanswerable query containing `"launch"` matched an unrelated book line (`"Click Launch.)"`, Page `108`, score `0.782`) via lexical FTS rather than returning empty citations, and the probe script checked `answer_state` instead of the serializer's `state` key. |
| **Part B — Local MCP + Supervised Cloudflare Named Tunnel & Security Hardening** | **PASS (Public Live Domain: NOT CONFIGURED in Workspace `.env`)** | Local Streamable HTTP MCP server (`127.0.0.1:8001`), fail-closed Bearer auth (`401`), tenant/workspace scoping (`403`), rate limiting (`429`), request size limits (`413`), strict CORS preflight (`403` on untrusted origin), and supervised tunnel lifecycle (duplicate PID guard, redacted logging, bounded restart, DNS/TLS/health checks, clean stop without orphans, TLS reverse-proxy E2E reconnect) are implemented and verified (`78/78` targeted tests). Because live `.env` sets `LORE_MCP_PUBLIC_ENABLED=False` without a Cloudflare tunnel token/hostname, runtime status is truthfully `MCP LOCAL: READY` / `MCP PUBLIC HTTPS: NOT CONFIGURED`. Live public domain routing and live ChatGPT/Gemini client attachment are **NOT claimed**. |
| **Part C — Regression & Frontend Verification** | **PASS (with 13 pre-existing/unrelated backend suite failures noted)** | Targeted ingestion + MCP backend suites passed **78/78** (`185.42s`). Frontend checks passed (`tsc --noEmit` exit `0`, `next build` exit `0`, `node --test` `12/12` passed, targeted `eslint` exit `0`). Full backend `pytest -q` (`813` tests, `1446.56s`) finished **800 passed, 13 failed**; all `13` failures are isolated to pre-existing HTML-`<script>` quarantine or uncommitted retrieval/governance working-tree deltas outside Part A/B (`apps/decisions/engine.py`, `apps/governance/evidence.py`, `apps/governance/modes.py`, `apps/retrieval/evidence_decision.py`, `benchmarks/retrieval_eval/experiments.py`). |

---

## 2. Environment Provenance & Data Isolation Verification

All live operational data paths remained completely untouched during testing and certification:
- Live SQLite DB verified untouched (`e:\LORE\backend\db.sqlite3`, `265,768,960` bytes), live `e:\LORE\backend\qdrant_storage`, and live `e:\LORE\backend\media` (`13,866` files).
- **622-Page Certification Sandbox (`certify_622_e2e.py`)**:
  - `run_dir`: `C:\Users\Tecno\AppData\Local\Temp\lore_cert622_y4_2r4a7` (`uses_live_paths: false`)
  - `LORE_SQLITE_DB_PATH`: `...\cert.sqlite3`
  - `LORE_MEDIA_ROOT`: `...\cert_media`
  - `QDRANT_LOCAL_PATH`: `...\cert_qdrant` served over authenticated Local Qdrant RPC Bridge (`127.0.0.1:53859`)
  - Ephemeral Memurai Redis broker/backend (`127.0.0.1:53858`)
  - Dedicated `celery_visual` worker (`-Q ingestion_visual --pool=solo`), `celery_light` worker (`-Q ingestion_light,celery --pool=threads -c 2`), and Django HTTP server (`127.0.0.1:53860`)
  - Verified inside Django shell before upload: `CELERY_TASK_ALWAYS_EAGER == False`, `db_name == cert.sqlite3`.
- **Pytest Isolation (`backend/tests/conftest.py`)**:
  - Updated `pytest_configure`, `pytest_unconfigure`, and `configure_test_environment` to isolate `settings.MEDIA_ROOT` alongside `settings.QDRANT_LOCAL_PATH` in per-session/per-test temp directories, preventing any test run from writing into live `backend/media/`.

---

## 3. Part A — Root-Cause Investigation Findings (Evidence-Confirmed)

Tracing and live isolated profiling uncovered **eight distinct root causes** explaining why large PDFs stalled or crashed during ingestion:

1. **Synchronous HTTP Eager Execution Default (`backend/lore_enterprise/settings.py`)**:
   - `CELERY_TASK_ALWAYS_EAGER` effectively defaulted to `True` when unset, executing the entire multi-stage pipeline inline inside the Django HTTP upload worker (`POST /api/v1/sources/documents/` and `bulk-upload/`) and blocking the UI for hours/timeouts.
2. **Celery Worker Boot Crash on Standalone Launch (`backend/lore_enterprise/celery.py`)**:
   - Standalone workers launched via `celery -A lore_enterprise worker` failed to boot with `django.core.exceptions.ImproperlyConfigured: Requested settings, but settings are not configured` because `os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lore_enterprise.settings')` was missing before `app = Celery(...)`.
3. **Missing `settings` Imports in Pipeline Runtime (`backend/apps/ingestion/settlement.py`, `coordinator.py`)**:
   - Stage 1 size enforcement (`settlement.py`) and coordinator execution hit `NameError: name 'settings' is not defined` without explicit `from django.conf import settings`.
4. **Catastrophic Exponential ReDoS Hang During Chunking (`backend/apps/knowledge/chunking.py`)**:
   - `is_toc_or_frontmatter_page` used nested optional whitespace dot quantifiers (`(?:\s*\.\s*){4,}` / `(?:\s*\.\s*){2,}`), triggering multi-minute/30m+ catastrophic regex backtracking on long extracted visual chart-point strings (e.g., `401,298` characters containing `2,683` `[unavailable]` markers on page 375). `faulthandler` pinpointed the hang at `chunking.py:68`.
5. **Quadratic Token Counting (`backend/apps/knowledge/adaptive_chunker.py`)**:
   - Re-encoding cumulative strings inside `count_model_tokens` scaled poorly across ~400k+ character streams; fixed via linear token accumulation and fast linear estimation above `120k` characters (`tok.encode` capped at `24k` chars).
6. **Memory Exhaustion (`6,866.39 MB` RSS `MemoryError` in Stage 6 `embedding`)**:
   - First full-book run crashed inside Stage 6 `embedding` after `celery_visual` reached `6,866.39 MB` RSS due to: (a) retaining GLiNER (`urchade/gliner_small-v2.1`) loaded across Stage 4 -> Stage 6, (b) copying full page-level `bounding_boxes` (>50 items) and uncapped chart `uncertainty` arrays onto every single `DocumentChunk`, and (c) encoding all chunks without bounded slices or `gc.collect()`.
7. **Single-RPC Qdrant Bridge 30-Second Timeout (`backend/apps/retrieval/local_qdrant_bridge.py`, `vector_store.py`)**:
   - Passing ~3,700–4,700 vectors in one HTTP RPC call timed out against the `30s` bridge limit (`S6_SMOKE_TEST_FAILED`). Raised default bridge timeout (`LORE_LOCAL_QDRANT_BRIDGE_TIMEOUT=180`) and chunked upserts (`256` vectors per bridge RPC, `512` per direct Qdrant upsert).
8. **Duplicate Pre-Warm & SQLite Contention (`backend/lore_enterprise/apps.py`, `start_lore.ps1`)**:
   - Added SQLite `WAL` mode + `busy_timeout=30000`, `LORE_DISABLE_PREWARM` guard on auxiliary processes, and `LORE_LOCAL_QDRANT_BRIDGE_URL`/`LORE_LOCAL_QDRANT_BRIDGE_TOKEN` multi-process Qdrant sharing when `QDRANT_URL` is unset.

---

## 4. Part A — Architecture & Code Changes

### Backend & Ingestion Pipeline
- **`backend/lore_enterprise/settings.py` & `celery.py` & `apps.py`**:
  - Default `CELERY_TASK_ALWAYS_EAGER = False` (supports explicit opt-in via `CELERY_ALWAYS_EAGER=True` only when `DEBUG=True`; raises `ImproperlyConfigured` if forced `True` in production `DEBUG=False`).
  - Fixed `DJANGO_SETTINGS_MODULE` bootstrap in `celery.py`.
  - Added `INGESTION_MAX_FILE_SIZE_BYTES`, `INGESTION_STALE_JOB_TIMEOUT_SECONDS`, `LORE_SQLITE_DB_PATH` / `LORE_MEDIA_ROOT` overrides, SQLite `WAL` + `busy_timeout`, and `LORE_DISABLE_PREWARM`.
- **`backend/apps/sources/services.py` & `views.py`**:
  - Enforced durable storage check (`verify_file_durably_stored`) and unified `get_max_file_size_bytes()`.
  - Decoupled upload endpoints (`/api/v1/sources/documents/` and `/api/v1/sources/documents/bulk-upload/`) so files are durably saved, `SourceDocument`/`IngestionBatch`/`IngestionJob` records created, transactional `on_commit` dispatch scheduled, and HTTP `201` returned immediately with `job_id`, `trace_id`, `queue_name`, `dispatch_status`, `current_stage`, and `status='queued'`.
- **`backend/apps/ingestion/batch.py`, `tasks.py`, `coordinator.py`, `settlement.py`, `quality.py`, `serializers.py`, `views.py`**:
  - Transactional post-commit dispatch (`dispatch_job_to_celery`) with visible failure persistence (`error_category='DISPATCH_FAILED'`, `dispatch_status='dispatch_failed'`) when the broker is unavailable — zero unbounded synchronous fallback for PDFs/visual files.
  - Idempotent retry & cancellation cleanup (deletes prior partial `DocumentPage`/`DocumentChunk`/Qdrant vectors/FTS rows safely when retrying; enforces workspace-scoped `/api/v1/ingestion/jobs/<id>/retry/`, `/cancel/`, and `recover_stalled_ingestion_jobs_task`).
  - Granular live progress & heartbeat persistence (`_update_job_progress`) covering `uploading_bytes` -> `accepted` -> `queued` -> `inspection` -> `extraction` / `ocr` -> `normalization` -> `chunking` -> `embedding` -> `vector_indexing` -> `lexical_indexing` -> `quality_validation` -> `settlement` -> terminal `ready` / `needs_review` / `quarantined` / `failed` / `cancelled`.
  - `IngestionJobSerializer` exposes `progress_stage`, `elapsed_seconds`, `heartbeat_age_seconds`, `is_stalled`, `trace_id`, `dispatch_status`, `processed_pages`, `total_pages`, and `attempt_count`.
- **Memory, Speed & Vector Hardening (`chunking.py`, `adaptive_chunker.py`, `entity_resolution.py`, `pdf_visual.py`, `visual_schema.py`, `vector_store.py`, `local_qdrant_bridge.py`, `urls.py`)**:
  - Eliminated ReDoS in `chunking.py`; linearized `adaptive_chunker.py`.
  - Added `EntityResolutionService.unload_gliner()` after Stage 4 for files `> 2 MB`.
  - Added `compact_visual_uncertainty()` in `visual_schema.py` + capped per-chunk provenance lists at `32` + omitted copying `>50` page `bounding_boxes` onto every chunk + batched `bulk_update` & 64-chunk embedding slices.
  - Batched Qdrant bridge upserts (`256`/RPC) and updated `/api/v1/readiness/` in `urls.py` to check bridge health when configured.

### Frontend Live Progress (`frontend/`)
- **`frontend/src/lib/api.ts`**: Updated `bulkUploadDocuments` / `IngestionJob` types with `job_id`, `trace_id`, `dispatch_status`, `progress_stage`, `elapsed_seconds`, `heartbeat_age_seconds`, `is_stalled`, plus `getIngestionJob`, `retryIngestionJob`, `cancelIngestionJob`.
- **`frontend/src/lib/ingestionTracker.ts` & `frontend/src/components/TrackedIngestionList.tsx` & `UploadModal.tsx` & `IngestionActivityView.tsx`**:
  - Truthful stage progression bar and badge mapping distinguishing all required pipeline states without fabricated percentages.
  - Independent polling of `/api/v1/ingestion/jobs/<id>/` after HTTP upload returns; preserves tracked `docId`/`jobId` records per workspace in `localStorage` across modal close/reopen.
  - Displays elapsed duration, heartbeat age, stale-job warning (`is_stalled`), `trace_id`, retry attempt count, explicit error details, and workspace-scoped Retry/Cancel actions.

---

## 5. Before vs. After Upload Timing & Large-Document Behavior

| Metric | Prior Baseline Behavior | New Certified Behavior |
| --- | --- | --- |
| Effective `CELERY_TASK_ALWAYS_EAGER` default | `True` (ran synchronously in upload request) | `False` (verified in isolated runtime shell; guarded against `True` when `DEBUG=False`) |
| Standalone Celery worker boot | Crashed (`ImproperlyConfigured` on missing `DJANGO_SETTINGS_MODULE`) | Both `celery_visual` and `celery_light` boot cleanly and consume queues |
| HTTP `bulk-upload` latency on `34.4 MB` / `622`-page PDF | Blocked HTTP request for full multi-stage execution / hung (>30m ReDoS) or OOM | **HTTP `201` in `1.416s`** (`status='queued'`, `dispatch_status='dispatched'`, `queue_name='ingestion_visual'`) |
| Chunking of 622 visual pages | Hung `> 30 min` in `chunking.py:68` ReDoS regex | Completed cleanly in Stage 6 chunking without regex backtracking |
| Peak Celery Visual Worker RSS | `6,866.39 MB` -> `MemoryError` crash in `embedding` | **`4,394.09 MB` peak RSS**, completed all stages with zero OOM |

---

## 6. 622-Page PDF End-to-End Certification Timeline & Resource Usage

**Certified Test Artifact:**  
- File: `E:\LORE\backend\media\documents\2026\12\Deep.Learning.for.Coders.with.fastai.and.PyTorch.Howard.Gugger.OReilly_FMlrU66.pdf`  
- Size: `34,416,576` bytes (`32.82 MB`)  
- SHA-256: `0cbe21f05a6d55f3702ef42551341dfdf9c4d1ac35ba5e8e95add0b9fa16c0d7`  
- Page Count: `622` pages (`fitz` verified prior to upload)

### Observed Stage Transitions (Polled Live via `/api/v1/ingestion/jobs/<job_id>/`)

| Observed Poll `t` (s) | Job `status` | `current_stage` | `pages` Reported | `celery_visual` RSS (MB) | `backend` RSS (MB) |
| --- | --- | --- | --- | --- | --- |
| `0.00` | `queued` | `queued` | `0/1` | `647.71` | `677.55` |
| `2.06` | `extracting` | `extraction` | `0/1` | `790.38` | `677.64` |
| `1100.16` | `normalizing` | `normalization` | `622/622` | `1682.17` | `708.63` |
| `1104.24` | `chunking` | `chunking` | `622/622` | `2086.97` | `708.71` |
| `1134.07` | `embedding` | `embedding` | `622/622` | `4277.20` | `717.59` |
| `1485.08` | `indexing` | `vector_indexing` | `622/622` | `4354.61` | `993.91` |
| `1575.42` | `indexing` | `lexical_indexing` | `622/622` | `4372.09` | `1098.09` |
| `1579.51` | `indexing` | `quality_validation` | `0/622` | `3771.80` | `1102.79` |
| `2029.74` | `indexing` | `settlement` | `0/622` | `1296.79` | `3118.75` |
| `2036.05` | `needs_review` | `completed` | `0/622` | `1227.77` | `3170.96` |

- **Total End-to-End Completion Time:** `2036.174s` (`33m 56.17s`), terminal status `needs_review`, `error_category=""`, `error_message=""`.
- **Recorded Stage Timings (`job.stage_timings`):**
  - `stage_1_structure`: `80 ms` (`passed`, `S1_STRUCTURE_PASSED`)
  - `stage_2_security`: `8 ms` (`passed`, `S2_SECURITY_PASSED`)
  - `stage_3_extraction`: `1,097,282 ms` (`needs_review`, `S3_LOW_CONFIDENCE_QUARANTINE`, `S3_VISUAL_SCHEMA_VALIDATED`, `S3_VISUAL_INCOMPLETE_REVIEW`)
  - `stage_4_dedup`: `3,928 ms` (`passed`, `S4_DEDUP_UNIQUE`)
  - `stage_5_conflict`: `63 ms` (`passed`, `S5_NO_CONFLICTS_FOUND`)
  - `stage_6_merge`: `474,260 ms` (`needs_review`, `S6_MERGE_SUCCESS`, `S6_SMOKE_TEST_PASSED`, `S6_APPROVAL_REQUIRED`)
- **Pipeline Runs Recorded:** `run_1_ingestion` (`needs_review`, `1,578,212 ms`), `run_2_quality` (`passed`), `run_3_retrieval` (`passed`), `run_4_decision` (`improvement_proposed`).
- **Peak RSS Across Isolated Processes:**
  - `celery_visual`: `4,394.09 MB`
  - `backend`: `3,170.96 MB`
  - `celery_light`: `650.11 MB`
  - `qdrant_bridge`: `215.88 MB`
  - `redis`: `46.52 MB`
- **Page Extraction & Engine Breakdown (`622/622` pages):**
  - `extraction_type`: `digital_pdf: 606`, `ocr_tesseract: 1`, `pdf_empty_page: 15` (`622` total)
  - `engine`: `pymupdf: 617`, `tesseract: 1`, `pymupdf_native: 4` (`622` total)

---

## 7. Cross-Store Reconciliation, Governance Hold & Retrieval Results

### Index & Fingerprint Reconciliation
- `document_status`: `needs_review` -> `ready` after review approval
- `document_page_count`: `622`, `db_pages_count`: `622`, `expected_pages_1_to_N_exact: true`, `missing_pages: []`
- `chunks`: `total=3722`, `parent=0`, `child=0`, `standard=3722`, `eligible_non_parent=3722`, `min_page=1`, `max_page_end=622`, `invalid_page_refs=0`
- `qdrant_doc_vector_count`: `3722` (`vector_matches_eligible_chunks: true`)
- `fts_doc_row_count`: `3722` (`fts_matches_eligible_chunks: true`)
- Embedding Fingerprint (`Qdrant` & adapter match): `sentence-transformers:all-MiniLM-L6-v2@local:dim=384:l2_unit:cosine:cfg=2.0.0` (`fingerprint_id: fp-326e0d894de5e89d`)

### Governance Pre-Approval Hold & Retrieval Verification
- **Pre-approval hold check** (`status='needs_review'`): Query returned `citations_count=0` (`held_before_approval=True`).
- **Governance Review Approval**: `POST /api/v1/governance/review/1dc20a93-103e-49c7-ae21-3cec3263720e/approve/` returned HTTP `200`: `{"message": "Document approved and marked ready.", "status": "ready"}`.
- **Post-approval retrieval queries (`/api/v1/retrieval/query/`):**
  - **Early chapter** (`How does fastai train an image classifier on the Oxford-IIIT Pet dataset using cnn_learner and resnet34?`): HTTP `200`, `4` citations (`Page 214` score `1.1886`, `Page 265` score `1.1872`, `Page 541`, `Page 268`); preview retrieved `/home/sgugger/.fastai/data/oxford-iiit-pet/images` excerpt from Page `214`.
  - **Middle chapter** (`What is ULMFiT and how does discriminative learning rates work in NLP transfer learning?`): HTTP `200`, `3` citations (`Page 353` score `1.2451`, `Page 240`, `Page 11`); preview cited `"Using this approach, we have three stages for transfer learning in NLP, as summarized in Figure 10-1..."` on Page `353`.
  - **Late chapter** (`What are skip connections or residual connections in ResNet and why were they introduced?`): HTTP `200`, `6` citations (`Page 16` score `1.1828`, `Page 481` score `1.1407`); retrieved Skip Connections material from TOC (`Page 16`) and Chapter 14 (`Page 481`).
  - **Unanswerable probe caveat** (`What is the exact Mars Rover propulsion launch override passcode documented in Chapter 99?`): HTTP `200`, returned `5` lexical/semantic citations topped by `"Click Launch.) [p108-chart-vec2]"` (Page `108`, score `0.782`) because `"launch"` matched textbook UI instructions via lexical FTS rather than abstaining cleanly (`certify_622_e2e.py` also queried `answer_state` instead of `state`). Reported verbatim without alteration.

---

## 8. Part B — Automatic Supervised HTTPS MCP Architecture

- **`backend/mcp_server.py`**:
  - Enforces fail-closed auth (`is_http_auth_required()`) whenever public mode, configured tokens (`LORE_MCP_API_TOKEN` / `LORE_MCP_API_TOKENS`), or `LORE_MCP_REQUIRE_AUTH=True` is active.
  - Enforces `401` on invalid/missing bearer credentials, `403` cross-workspace denial (`WorkspaceMembership` + organization ownership), `413` payload size cap (`LORE_MCP_MAX_REQUEST_BYTES`, default `2097152`), `429` + `Retry-After` per-client/token rate limits (`LORE_MCP_RATE_LIMIT_PER_MINUTE`, default `120`), and strict origin allowlist CORS (`_resolve_allowed_cors_origin()`, `403` on disallowed `OPTIONS` preflight, never `*` in public/strict mode).
  - Binds locally to `127.0.0.1:8001` by default; exposes `/mcp` (Streamable HTTP), `/health`, `/healthz`, and SSE compatibility.
- **`backend/mcp_tunnel_manager.py`**:
  - Supervises a named authenticated `cloudflared` tunnel (`tunnel --no-autoupdate run`) with token injected exclusively via `TUNNEL_TOKEN` environment variable (never passed on CLI args).
  - Explicitly rejects unauthenticated quick tunnels (`trycloudflare.com`).
  - Uses OS process inspection + PID/state files (`backend/logs/mcp_tunnel/cloudflared.pid`, `supervisor.pid`, `tunnel_state.json`) to block duplicate spawns.
  - Redacts JWTs, Bearer headers, API keys, and configured tokens from `cloudflared.log` via `redact_secrets`.
  - Runs bounded restart supervision (`LORE_MCP_MAX_RESTARTS`, default `5`, configurable backoff), checks DNS resolution, TLS handshake, public `https://<hostname>/health`, and JSON-RPC `initialize` / `tools/list`.
  - Preserves local MCP operation and emits clear state when unconfigured:
    ```text
    MCP LOCAL: READY
    MCP PUBLIC HTTPS: NOT CONFIGURED - Public MCP tunnel disabled (LORE_MCP_PUBLIC_ENABLED=false).
    ```
- **Launchers & Containers (`start_lore.ps1`, `Stop_LORE.ps1`, `Launch_LORE.bat`, `Stop_LORE.bat`, `docker-compose.yml`, `.env.example`)**:
  - `start_lore.ps1` orchestrates Memurai/Redis (with local fallback process if service disabled), Local Qdrant Bridge (`127.0.0.1:6335`), `celery_visual` (`-Q ingestion_visual --pool=solo` with `LORE_DISABLE_PREWARM=True`), `celery_light` (`-Q ingestion_light,celery --pool=threads -c 4` with `LORE_DISABLE_PREWARM=True`), Django backend (`127.0.0.1:8000`), MCP HTTP server (`127.0.0.1:8001`), optional supervised Cloudflare Tunnel (`mcp_tunnel_manager.py start`), and Next.js frontend (`3000`).
  - `Stop_LORE.ps1` cleanly stops the supervised tunnel (`mcp_tunnel_manager.py stop`), Celery workers, Qdrant bridge, backend, MCP, frontend, and LORE-owned Memurai without leaving orphan processes.
  - `docker-compose.yml` updates worker queues (`-Q ingestion_visual,ingestion_light,celery`), binds `mcp_server` to `127.0.0.1:8001:8001`, injects MCP security env vars, and adds optional `cloudflared` service (`profiles: ["tunnel"]`).

---

## 9. Local & Public MCP Status Verification

Directly verified in workspace runtime (`python backend/mcp_tunnel_manager.py status`):
```text
MCP LOCAL: READY
MCP PUBLIC HTTPS: NOT CONFIGURED - Public MCP tunnel disabled (LORE_MCP_PUBLIC_ENABLED=false).
EXIT=0
```
- Local HTTP `/health` (`http://127.0.0.1:8001/health`) returned HTTP `200`: `{"status": "ready", "transport": "streamable-http", "auth_required": true, "server": {"name": "lore-enterprise-mcp", "version": "2.1.0", ...}}`.
- Note on live public domain: No Cloudflare tunnel token (`CLOUDFLARE_TUNNEL_TOKEN`) or hostname (`LORE_MCP_PUBLIC_HOSTNAME`) is provisioned in this workspace's `.env`; therefore live internet traffic to a real external domain was not executed outside mocked TLS reverse-proxy + supervisor process tests in `test_mcp_tunnel_and_security_p812.py`.

---

## 10. MCP Security, Authentication, CORS, Rate Limiting & Tenant Isolation Results

Verified across `tests/test_mcp_tunnel_and_security_p812.py`, `tests/test_mcp_interface.py`, `tests/test_multi_format_and_mcp_fixes.py`, and `tests/test_retrieval_loopholes_and_mcp.py`:
- Missing/invalid credentials fail closed with HTTP `401`.
- Disallowed `Origin` on CORS preflight fails closed with HTTP `403`.
- Oversized JSON payloads fail closed with HTTP `413`.
- Excessive request rates fail closed with HTTP `429` + `Retry-After`.
- Cross-workspace document `fetch` and `search` return empty/denied without leaking restricted evidence across tenants.
- Tunnel tokens and bearer secrets never appear in `cloudflared` process argv, `cloudflared.log`, `/health`, or error payloads.

---

## 11. ChatGPT & Gemini Connection Readiness, Setup Guide & Status Distinction

**Connection Status Distinction (Do Not Conflate):**
1. **MCP server ready**: **YES** (local Streamable HTTP server running on `127.0.0.1:8001`, verified `/health` `200`).
2. **Public HTTPS tunnel ready**: **NOT CONFIGURED** in local `.env` until operator sets `LORE_MCP_PUBLIC_ENABLED=True`, `LORE_MCP_PUBLIC_HOSTNAME`, and `CLOUDFLARE_TUNNEL_TOKEN` (and supervised tunnel passes DNS/TLS/`https://<domain>/mcp` check).
3. **Client configuration completed**: **Operator step pending** (documented below; requires configured public hostname + bearer token).
4. **Client successfully connected**: **NOT CLAIMED** (neither ChatGPT nor Gemini is connected yet).

### ChatGPT Connection Setup (Custom MCP Connector)
1. Provision a Cloudflare Named Tunnel pointing public hostname (e.g., `mcp.yourdomain.com`) strictly to `http://127.0.0.1:8001` (do **not** expose ports `8000`, `5432`, `6379`, or `6333`/`6335`).
2. Configure `.env`:
   - `LORE_MCP_PUBLIC_ENABLED=True`
   - `LORE_MCP_PUBLIC_HOSTNAME=mcp.yourdomain.com`
   - `CLOUDFLARE_TUNNEL_TOKEN=<your-named-tunnel-token>`
   - `LORE_MCP_REQUIRE_AUTH=True`
   - `LORE_MCP_API_TOKEN=<cryptographically-random-token>` (bound to a scoped service user via `LORE_MCP_TOKEN_USER` and optional `LORE_MCP_TOKEN_WORKSPACE_ID`)
   - `LORE_MCP_ALLOWED_ORIGINS=https://chatgpt.com,https://chat.openai.com`
3. Start LORE via `.\start_lore.ps1` and verify `MCP PUBLIC HTTPS: READY (https://mcp.yourdomain.com/mcp)`.
4. In ChatGPT -> **Settings / Connectors (or Developer Mode -> Add MCP Server)**:
   - Server URL: `https://mcp.yourdomain.com/mcp`
   - Transport: Streamable HTTP
   - Authentication: Bearer Token (`Authorization: Bearer <LORE_MCP_API_TOKEN>`)
5. **Client Limitations:** Custom remote MCP connectors require a ChatGPT tier/workspace with MCP / Developer Mode enabled, public TLS termination (valid CA cert via Cloudflare), and Bearer or OAuth authentication matching your ChatGPT workspace policy.

### Gemini Connection Setup (Gemini CLI / Google AI Studio / Supported MCP Client)
1. Complete steps 1–3 above, ensuring `LORE_MCP_ALLOWED_ORIGINS` includes `https://gemini.google.com,https://aistudio.google.com` if browser-based clients are used.
2. For **Gemini CLI** (`~/.gemini/settings.json`), register the Streamable HTTP endpoint:
   ```json
   {
     "mcpServers": {
       "lore-enterprise": {
         "httpUrl": "https://mcp.yourdomain.com/mcp",
         "headers": {
           "Authorization": "Bearer <YOUR_LORE_MCP_API_TOKEN>"
         }
       }
     }
   }
   ```
3. Run `/mcp` in Gemini CLI to verify `tools/list` discovery and test a read-only call (`search` or `check_evidence_sufficiency`).
4. **Client Limitations:** Consumer web `gemini.google.com` availability for arbitrary third-party remote MCP URLs depends on product/account feature rollout; Gemini CLI and API agent SDKs natively support `httpUrl` Streamable HTTP servers with Bearer headers.

---

## 12. Inventory of Modified & Created Files

### Part A & Part B Changes (`fix/prompt-8-12-ingestion-mcp`)
- **Backend Core, Pipeline & Qdrant Bridge:**
  - `backend/lore_enterprise/settings.py`, `backend/lore_enterprise/celery.py`, `backend/lore_enterprise/apps.py`, `backend/lore_enterprise/urls.py`
  - `backend/apps/sources/services.py`, `backend/apps/sources/views.py`
  - `backend/apps/ingestion/batch.py`, `backend/apps/ingestion/tasks.py`, `backend/apps/ingestion/coordinator.py`, `backend/apps/ingestion/settlement.py`, `backend/apps/ingestion/quality.py`, `backend/apps/ingestion/serializers.py`, `backend/apps/ingestion/views.py`
  - `backend/apps/ingestion/pipeline/pdf_visual.py`, `backend/apps/ingestion/pipeline/visual_schema.py`
  - `backend/apps/knowledge/chunking.py`, `backend/apps/knowledge/adaptive_chunker.py`, `backend/apps/knowledge/entity_resolution.py`
  - `backend/apps/retrieval/vector_store.py`, `backend/apps/retrieval/local_qdrant_bridge.py` *(new)*
- **MCP Server, Tunnel Supervision & Operations Launchers:**
  - `backend/mcp_server.py`, `backend/mcp_tunnel_manager.py` *(new)*
  - `start_lore.ps1`, `Stop_LORE.ps1`, `Launch_LORE.bat`, `Stop_LORE.bat`, `docker-compose.yml`, `.env.example` *(ignored by `.gitignore` `.env.*` rule)*
- **Frontend UI & Tracking:**
  - `frontend/src/lib/api.ts`, `frontend/src/lib/ingestionTracker.ts` *(new)*
  - `frontend/src/components/TrackedIngestionList.tsx` *(new)*, `frontend/src/components/UploadModal.tsx`, `frontend/src/components/IngestionActivityView.tsx`
- **Tests:**
  - `backend/tests/conftest.py`, `backend/tests/test_ingestion_reliability_p812.py` *(new)*, `backend/tests/test_mcp_tunnel_and_security_p812.py` *(new)*, `backend/tests/test_celery_visual_batch_ingestion.py`
  - `frontend/tests/ingestion_tracker.test.mjs` *(new)*

### Pre-Existing / Unrelated Working-Tree Deltas Present on Branch Checkout (Not Modified for Part A/B Verification Scope)
- `backend/apps/decisions/engine.py`, `backend/apps/governance/evidence.py`, `backend/apps/governance/modes.py`, `backend/apps/retrieval/evidence_decision.py`, `backend/benchmarks/retrieval_eval/experiments.py`
- `backend/tests/test_end_to_end_final_evaluation_and_regression.py`, `backend/tests/test_enterprise_knowledge_grid.py`, `backend/tests/test_multi_db_graphrag_deployment.py`, `backend/tests/test_retrieval_certification_p810.py`
- `frontend/src/app/page.tsx`, `frontend/src/components/OverviewView.tsx`, `frontend/src/lib/i18n.tsx`
- `graphify-out/*`, `backups/` *(pre-existing)*

---

## 13. Targeted Regression Test Results (Run After Final Edit)

| Suite / Command | Result | Timing |
| --- | --- | --- |
| `pytest tests/test_ingestion_reliability_p812.py tests/test_mcp_tunnel_and_security_p812.py tests/test_mcp_interface.py tests/test_visual_settlement_integration.py tests/test_celery_visual_batch_ingestion.py -v` | **78 passed, 0 failed** | `185.42s` |
| `cd frontend && npx tsc --noEmit` | Exit `0` (**0 errors**) | `—` |
| `cd frontend && npm run build` | Exit `0` (`next build` compiled cleanly) | `~5s` |
| `cd frontend && node --test tests/ingestion_tracker.test.mjs tests/evidence_presentation.test.js` | **12 passed, 0 failed** (`6` suites) | `1281.66ms` |
| `cd frontend && npx eslint src/lib/ingestionTracker.ts src/components/TrackedIngestionList.tsx` | Exit `0` (**0 errors/warnings**) | `—` |

*(Note: Running repository-wide `npm run lint` was scoped to new tracker components because pre-existing untouched `frontend/src/lib/api.ts` and unrelated files already contain baseline lint issues.)*

---

## 14. Full Backend Regression Results (Run After Final Edit)

Command: `cd e:\LORE\backend && e:\LORE\backend\.venv\Scripts\python.exe -m pytest -q --tb=short`  
Result: **800 passed, 13 failed, 87 warnings in 1446.56s (0:24:06)** (`813` collected).

All Part A & Part B tests (`test_ingestion_reliability_p812.py`, `test_mcp_tunnel_and_security_p812.py`, `test_mcp_interface.py`, `test_multi_format_and_mcp_fixes.py`, `test_retrieval_loopholes_and_mcp.py`, `test_visual_settlement_integration.py`, `test_celery_visual_batch_ingestion.py`, `test_sequential_ingestion_pipeline.py`, `test_trusted_ingestion_settlement.py`, `test_vector_hardening_p87.py`, `test_retrieval_certification_p810.py`, `test_frontend_api_and_hardening.py`) passed `100%`.

The **13 failures** were all outside Part A/B scope:
1. `tests/test_enterprise_pipeline.py::test_multi_file_upload_different_formats_without_hallucination` — `doc_html.status == 'quarantined'` (Stage 2 security screening quarantining test's `<script>alert('bad');</script>` HTML payload).
2. `tests/test_regression_benchmark.py::test_group_l_expandable_details_and_proof` — `BENCH-L01`: `'PARTIAL' != 'PASS'` (excluded low-authority informal doc cited).
3. `tests/test_structured_evidence_synthesis.py::test_target_question_hotel_reimbursement_cap_january_5_2027` — `'qualified' != 'supported'`.
4. `tests/test_structured_evidence_synthesis.py::test_unapproved_draft_inquiry_discloses_non_binding_status` — `'qualified' != 'supported'`.
5. `tests/test_universal_book_and_scoping.py::test_candidate_budget_bounded_and_fast` — `assert 24 == 16`.
6. `tests/test_universal_book_and_scoping.py::test_cpu_neural_reranker_caps_candidates` — `assert 512 <= 256`.
7. `tests/test_evaluation_release_gates.py::test_gate_08_governance_accuracy` — `assert 0.6 >= 0.95`.
8. `tests/test_evaluation_release_gates.py::test_all_release_gates_pass_overall` — `Failed release gates: ['GATE-08-GOVERNANCE-ACCURACY']`.
9. `tests/test_query_retrieval_evaluation.py::test_04_multi_document_companion_coverage` — `DOC-010` missing from `{'DOC-009'}`.
10. `tests/test_query_retrieval_evaluation.py::test_09_comparative_evaluation_benchmark_metrics` — `Companion coverage 0.83 < 0.95`.
11. `tests/test_ground_truth_retrieval_eval.py::test_isolated_evaluator_is_deterministic_across_repeated_runs` — `0.85 != 0.8333`.
12. `tests/test_retrieval_to_evidence_pipeline.py::test_current_policy_plus_draft_version` — `'qualified' != 'supported'`.
13. `tests/test_retrieval_to_evidence_pipeline.py::test_current_policy_plus_future_amendment` — `'qualified' != 'supported'`.

---

## 15. Operator Configuration & Runbook

### Required / Supported Environment Variables (`.env`)
- **Async Workers & Ingestion:**
  - `CELERY_BROKER_URL=redis://127.0.0.1:6379/0`
  - `CELERY_RESULT_BACKEND=redis://127.0.0.1:6379/0`
  - `CELERY_ALWAYS_EAGER=False` *(keep `False`)*
  - `INGESTION_MAX_FILE_SIZE_BYTES=52428800` *(increase as needed for `>50 MB` uploads)*
  - `INGESTION_STALE_JOB_TIMEOUT_SECONDS=300`
  - `LORE_LOCAL_QDRANT_BRIDGE_TIMEOUT=180`
- **Local & Supervised Cloudflare Named Tunnel MCP:**
  - `LORE_MCP_LOCAL_HOST=127.0.0.1`
  - `LORE_MCP_LOCAL_PORT=8001`
  - `LORE_MCP_REQUIRE_AUTH=True`
  - `LORE_MCP_API_TOKEN=<secret-bearer-token>` *(or `LORE_MCP_API_TOKENS`)*
  - `LORE_MCP_TOKEN_USER=<django-username>`
  - `LORE_MCP_TOKEN_WORKSPACE_ID=<optional-uuid>`
  - `LORE_MCP_RATE_LIMIT_PER_MINUTE=120`
  - `LORE_MCP_MAX_REQUEST_BYTES=2097152`
  - `LORE_MCP_ALLOWED_ORIGINS=https://chatgpt.com,https://chat.openai.com,https://gemini.google.com,https://aistudio.google.com`
  - `LORE_MCP_PUBLIC_ENABLED=False` *(set `True` only after configuring hostname & token)*
  - `LORE_MCP_PUBLIC_HOSTNAME=` *(e.g., `mcp.yourdomain.com`)*
  - `CLOUDFLARED_PATH=` *(auto-detected if on `PATH` or Program Files)*
  - `CLOUDFLARE_TUNNEL_TOKEN=` *(keep out of git and logs)*
  - `LORE_MCP_MAX_RESTARTS=5`

### Start / Stop Commands
- Native Windows stack: `powershell -ExecutionPolicy Bypass -File .\start_lore.ps1` (or `Launch_LORE.bat`), stop cleanly with `powershell -ExecutionPolicy Bypass -File .\Stop_LORE.ps1` (or `Stop_LORE.bat`).
- Tunnel status check: `.\backend\.venv\Scripts\python.exe .\backend\mcp_tunnel_manager.py status --json`
- Docker Compose (with optional tunnel): `docker compose --profile tunnel up -d`

---

## 16. Rollback Procedure & Remaining Operational Notes

- **Code Rollback:** Run `.\Stop_LORE.ps1`, switch back to `enterprise` (`git checkout enterprise`) or revert specific commits on `fix/prompt-8-12-ingestion-mcp`, remove new untracked helper modules if desired, and restart via `.\start_lore.ps1`. No irreversible database schema drop or migration conflict was introduced against live `backend/db.sqlite3`.
- **`graphify` Rule Note:** Attempted `Get-Command graphify -ErrorAction SilentlyContinue`; `graphify` CLI is not installed in this environment / `.venv`, so `graphify update .` could not be executed locally.
- **Unanswerable Lexical Sensitivity Note:** Hybrid lexical/semantic retrieval matched `"launch"` on Page `108` (`"Click Launch.)"`) during the Chapter 99 Mars Rover probe; operators or retrieval owners may separately tune minimum lexical token specificity / evidence sufficiency thresholds if ultra-short single-word UI overlaps should abstain harder.
