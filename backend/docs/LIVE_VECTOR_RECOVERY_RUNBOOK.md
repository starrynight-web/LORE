# LORE Enterprise — Live Vector Recovery Runbook (Approval-Gated)

> **CRITICAL BOUNDARY:** This runbook defines the future operator-approved recovery of LORE's live Qdrant vector store (`lore_chunks`) and `DocumentChunk.vector_id` pointers ONLY.
> It **MUST NOT** be combined with Django schema migrations or SQLite FTS5 (`knowledge_documentchunk_fts`) backfilling, which require a separate post-recovery maintenance step.
> **No step below may execute automatically without its corresponding explicit operator approval (`APPROVAL A` through `APPROVAL E`).**

---

## 1. Exact Target Paths & Verified Forensic Baseline

| Component | Target Path / Collection | Verified Live / Pre-Activation State |
| :--- | :--- | :--- |
| Canonical Database | `e:\LORE\backend\db.sqlite3` | `213,520,384` bytes (`SHA-256: d543a08df6bedead6900fffd503efe3f0e39f79c757576418a7f1a0d51bf6c58`) |
| Live Vector Store | `e:\LORE\backend\qdrant_storage` (`lore_chunks`) | `89,510,916` dir bytes (`storage.sqlite` mtime `1795976768.6457973`, SHA-256 `54442e4405eb68eee149c27694b7e47954ff77e8ec152ea3ec192fa85a1f5e20`) |
| Live Media Store | `e:\LORE\backend\media` | Preserved source uploads (`read-only` during recovery) |
| Reference Rehearsal Snapshot | `e:\LORE\backups\lore_pre_activation_20261130_224918` | `db.sqlite3` SHA-256 `534d9b...b1cc`, `storage.sqlite` SHA-256 `54442e...5e20` |
| Active Embedding Model & Config | `all-MiniLM-L6-v2` (`sentence-transformers`, `dim=384`, `l2_unit`, `cosine`, `cfg=2.0.0`) | Fingerprint ID: `fp-326e0d894de5e89d` |
| Workspaces / Documents / Chunks | `24` workspaces / `64` documents / `3,402` DB chunks | Qdrant total: `18,133` points (`11` canonical, `1,093` exact re-key, `2,121` truncated-payload manual review, `116` missing eligible, `55` non-searchable held, `6` pending_review excluded, `14,908` orphan candidates) |

---

## 2. Preflight Checklist (Before `APPROVAL A`)

1. **Maintenance Window & Writer Quiescence:**
   - Stop all Celery ingestion/refinement workers, Django dev/gunicorn HTTP servers, and scheduled connector syncs.
   - Verify no Python/Qdrant processes hold `e:\LORE\backend\qdrant_storage\.lock` or write locks on `e:\LORE\backend\db.sqlite3`.
2. **Recovery Lock:**
   - Create an exclusive maintenance lock file `e:\LORE\backups\LIVE_VECTOR_RECOVERY.lock` recording operator ID, UTC start timestamp, and PID. Reject concurrent runs if lock exists.
3. **Fresh Live Backup & Hash Verification:**
   - Copy `e:\LORE\backend\db.sqlite3`, `e:\LORE\backend\qdrant_storage`, and `e:\LORE\backend\media` into a brand-new timestamped backup directory `e:\LORE\backups\lore_pre_live_recovery_<YYYYMMDD_HHMMSS>\`.
   - Record SHA-256 checksums of BOTH live sources and copied backup files (`db.sqlite3` and `qdrant_storage\collection\lore_chunks\storage.sqlite`) and verify byte-for-byte equality.
   - Run `PRAGMA integrity_check;` and `PRAGMA foreign_key_check;` on the backup DB copy.
4. **Restore Rehearsal Evidence Confirmation:**
   - Confirm disposable clone rehearsal evidence ([rehearsal_results_p3_8.json](file:///C:/Users/Tecno/.gemini/antigravity/brain/2a15a2bd-c4ec-4d62-9adc-51d9056bf976/scratch/rehearsal_results_p3_8.json)) and `2,121` authoritative re-embedding validation passed prior to live execution.
5. **Live Path, Fingerprint, & Manifest Freeze:**
   - Confirm `settings.QDRANT_LOCAL_PATH == e:\LORE\backend\qdrant_storage` and `settings.QDRANT_URL == ""`.
   - Run `RecoveryManifestBuilder.build_manifest(sqlite_path=..., qdrant_path=..., include_valid_entries=True)` read-only against the fresh backup copy and freeze `manifest.json` + compute `manifest_sha256` via `compute_manifest_sha256`.
   - Verify full Qdrant pagination (`enumeration_complete == True`, `enumerated_count == expected_count`) and zero mapping collisions (`AMBIGUOUS == 0`). **STOP IMMEDIATELY if incomplete.**
6. **Inventory Verification:**
   - Confirm DB workspace count (`24`), collection point count (`18,133`), DB chunk count (`3,402`), and eligibility distribution match expected pre-recovery manifest.

---

## 3. Approval Checkpoints (`APPROVAL A` – `APPROVAL E`)

No recovery stage may execute without recording an explicit `ApprovalCheckpointRegistry.grant(...)` bound to the frozen `manifest_sha256`:

| Checkpoint | Authorizes | Mandatory Gate Before Proceeding |
| :--- | :--- | :--- |
| **`APPROVAL A`** | Maintenance window entry, writer quiescence, recovery lock creation, fresh live backup + SHA-256 verification, and frozen read-only manifest generation. | Fresh backup hashes match live storage; SQLite `integrity_check=ok`; `enumeration_complete=True`. |
| **`APPROVAL B`** | Canonical vector recovery on Stage 1 scope: re-keying `1,093` exact full-text split-ID points + selective re-embedding of `116` `READY_FOR_REEMBED` missing chunks + metadata enrichment of `11` canonical points if needed. | Re-key prechecks pass `100%` (1:1 DB+Qdrant, doc/ws/ver match, full SHA-256 match, dim=384, finite, unit norm); `116` missing chunks verified eligible. |
| **`APPROVAL C`** | Authoritative DB re-embedding of the `2,121` truncated-payload (`text[:300]`) book chunks using canonical `DocumentChunk.text` and active `all-MiniLM-L6-v2` (`fp-326e0d894de5e89d`), followed by verified removal of their legacy split-ID points. | `2,121` chunks validated (`text` non-empty, canonical UUID, valid workspace/doc/version); readback cosine parity & full `content_hash` verified BEFORE deleting legacy points. |
| **`APPROVAL D`** | Quarantine export & removal of `14,908` `ORPHAN_CANDIDATE` points using a frozen, reviewed orphan manifest (`orphan_quarantine_manifest.jsonl` preserving full payload + 384-d vectors). | Complete collection enumeration (`complete=True`), `0` DB doc matches, `0` DB `vector_id` references, reversible archive written & checksummed BEFORE deletion. |
| **`APPROVAL E`** | Final post-recovery reconciliation, `IndexHealthGate` clearance check, isolated benchmark confirmation, recovery lock release, and live serving unblocking (still prior to separate migration/FTS backfill change window). | `StoreReconciliationService.audit_readonly` & `IndexHealthGate.evaluate` return `HEALTHY` with `0` split IDs, `0` orphans, `0` missing searchable vectors, `55` held (`54` `DRAFT` + `1` `NEEDS_REVIEW`), `6` `PENDING_REVIEW` excluded. |

---

## 4. Exact 12-Step Execution Sequence & State Transitions

Every vector mutation executes strictly through `RecoveryOperationRecord` transitions:
`PENDING -> VALIDATED -> UPSERTED -> READBACK_VERIFIED -> OLD_POINT_REMOVAL_APPROVED -> OLD_POINT_REMOVED -> RECONCILED`
*(Failure at any step routes to `FAILED_VALIDATION`, `FAILED_UPSERT`, `FAILED_READBACK`, `FAILED_DELETE`, `ROLLBACK_REQUIRED`, or `MANUAL_REVIEW`. **Never remove an old point prior to `READBACK_VERIFIED` + `OLD_POINT_REMOVAL_APPROVED`.**)*

1. **Preserve Canonical Already-Valid (`11` chunks):** Confirm `str(DocumentChunk.id) == vector_id == pt.id == payload['chunk_id']`; stamp missing fingerprint metadata if approved without altering vectors (`CANONICAL_ALREADY_VALID`).
2. **Execute Exact Re-Key Recovery (`1,093` verified chunks — under `APPROVAL B`):**
   - Archive old points (`rekey_old_points_backup.jsonl`), upsert canonical points in batches (`<=100`) preserving validated vectors + canonical payloads (`text`, `content_hash`, `embedding_fingerprint`), readback verify (`max_abs_diff <= 1e-5`, `cos >= 0.999999`), commit `DocumentChunk.vector_id = canonical_id` inside SQLite transaction, and ONLY then delete verified `1,093` old legacy IDs.
3. **Execute Missing Vector Recovery (`116` eligible chunks — under `APPROVAL B`):**
   - Re-embed ONLY `READY_FOR_REEMBED` chunks (`approved=21`, `active=21`, `ready=51`, `superseded=17`, `future-effective=6`) via active `all-MiniLM-L6-v2` (`fp-326e0d894de5e89d`), upsert under canonical chunk UUID, readback verify dim/finite/norm/payload/workspace, and commit `DocumentChunk.vector_id = canonical_id`.
4. **Execute Authoritative DB Re-Embedding (`2,121` truncated-payload chunks — under `APPROVAL C`):**
   - Archive legacy split-ID points, embed authoritative DB `f"{contextual_header}\n---\n{text}"` with `all-MiniLM-L6-v2` (`fp-326e0d894de5e89d`), upsert under canonical chunk UUID with full untruncated `text` & `content_hash`, readback verify parity & metadata, commit `DocumentChunk.vector_id = canonical_id`, and ONLY then delete verified `2,121` old legacy IDs.
5. **Confirm Explicitly Held Non-Searchable (`55` chunks):** Verify `54` `DRAFT` + `1` `NEEDS_REVIEW` (`DOC-014`) hold `0` Qdrant vectors and remain separated under `held_breakdown`.
6. **Confirm Explicitly Excluded (`6` chunks):** Verify `pending_review` (`DOC-018`) holds `0` Qdrant vectors (`excluded_breakdown`).
7. **Execute Reversible Orphan Quarantine (`14,908` points — ONLY under `APPROVAL D`):**
   - Write full reversible archive (`orphan_quarantine_manifest.jsonl`, preserving `point_id`, `payload`, `vector`, `vec_sha256`, `schema_group`), verify SHA-256 of archive file, remove verified orphan IDs in batches, verify target count equals `3,341` (`11 + 1,093 + 116 + 2,121 = 3,341`).
8. **Run Full Reconciliation (`audit_readonly`):** Verify `0` split IDs, `0` payload mismatches, `0` wrong workspace/doc/version, `0` missing searchable vectors, `0` orphans, `0` unknown governance states across all `24` workspaces.
9. **Run Verification Retrieval Benchmark:** Execute non-mutating dense/hybrid checks verifying candidate resolution rate, `wrong_workspace_leakage == 0`, and abstention thresholds.
10. **Evaluate `IndexHealthGate` (`APPROVAL E`):** Confirm `status == 'HEALTHY'` and `IndexHealthGate.is_enterprise_ready(...) == (True, 'healthy')`. *(Note: global `/api/v1/health/ready/` assumes pending DB migrations/FTS5 are handled separately when readiness is evaluated under migrated schema).*
11. **Emit Final Signed Recovery Summary:** Record before/after hashes, manifest hashes, counts, and operator approvals; remove recovery lock.
12. **Rollback Decision Gate:** If Steps 8–10 show ANY failure, `UNKNOWN`, `INCOMPLETE`, `CORRUPTED`, cross-workspace leak, or vector loss, execute **Section 5 Rollback** immediately.

---

## 5. Rollback Triggers & Exact Procedure

**Mandatory Rollback Triggers:**
- Any batch verification reports `vectors_lost > 0` or vector parity failure (`cos < 0.999999` or `max_abs_diff > 1e-5`).
- Any canonical overwrite collision or cross-workspace payload mismatch occurs.
- `enumeration_complete == False` during post-recovery audit.
- Any post-recovery `split_identity_count > 0`, `missing_vectors_count > 0`, `wrong_workspace_count > 0`, or unapproved orphan retention occurs.

**Rollback Procedure (While Services Remain Quiesced):**
1. Keep maintenance lock active; ensure all writers remain stopped.
2. Restore pre-recovery snapshot cleanly:
   - Option A (Incremental Point-Level Restore for Orphan/Re-key stages): Replay `orphan_quarantine_manifest.jsonl` & `rekey_old_points_backup.jsonl` via `QdrantClient.upsert`, delete newly added canonical IDs if partial, and revert `DocumentChunk.vector_id` in SQLite from pre-recovery backup.
   - Option B (Deterministic Full Snapshot Restore — Recommended under P0 failure): Stop local Qdrant client, replace `e:\LORE\backend\db.sqlite3` and `e:\LORE\backend\qdrant_storage` atomically from verified backup `e:\LORE\backups\lore_pre_live_recovery_<YYYYMMDD_HHMMSS>\`, verify exact SHA-256 match against pre-recovery baseline, and run `audit_readonly` to confirm clean baseline restoration.
3. Keep serving blocked (`503`) until rollback integrity is verified.
