"""
LORE Enterprise — Reusable Index Health Gates.

Provides machine-readable and human-readable health evaluation for Qdrant/PGVector
and FTS5 without mutating data or relying on count-only checks.
"""

from __future__ import annotations

from datetime import datetime, timezone as dt_tz
from typing import Any, Dict, List, Optional

from django.db import connection

from apps.retrieval.embeddings import get_embedding_health
from apps.sources.reconciliation import (
    INDEX_STATUS_CORRUPTED,
    INDEX_STATUS_DEGRADED,
    INDEX_STATUS_HEALTHY,
    INDEX_STATUS_INCOMPLETE,
    INDEX_STATUS_UNKNOWN,
    StoreReconciliationService,
)


class IndexHealthGate:
    """Evaluates identity, compatibility, and completeness invariants before serving or activation."""

    @classmethod
    def _check_fts5_status(cls, workspace_id: Optional[str] = None) -> Dict[str, Any]:
        if connection.vendor != "sqlite":
            return {"vendor": connection.vendor, "fts5_applicable": False, "indexed_count": None}
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='knowledge_documentchunk_fts'"
                )
                if not cursor.fetchone():
                    return {"vendor": "sqlite", "fts5_applicable": True, "exists": False, "indexed_count": 0}
                if workspace_id:
                    cursor.execute(
                        "SELECT COUNT(*) FROM knowledge_documentchunk_fts WHERE workspace_id = %s",
                        [str(workspace_id)],
                    )
                else:
                    cursor.execute("SELECT COUNT(*) FROM knowledge_documentchunk_fts")
                cnt = int(cursor.fetchone()[0])
            return {"vendor": "sqlite", "fts5_applicable": True, "exists": True, "indexed_count": cnt}
        except Exception as ex:
            return {"vendor": "sqlite", "fts5_applicable": True, "exists": False, "error": str(ex)}

    @classmethod
    def evaluate(
        cls,
        *,
        workspace_id: Optional[str] = None,
        collection_name: str = "lore_chunks",
        max_orphan_ratio: float = 0.05,
        require_fingerprint_metadata: bool = False,
        allow_degraded_fallback: bool = False,
    ) -> Dict[str, Any]:
        audit = StoreReconciliationService.audit_readonly(
            workspace_id=workspace_id,
            collection_name=collection_name,
        )
        emb_health = get_embedding_health()
        fts_status = cls._check_fts5_status(workspace_id=workspace_id)

        metrics = audit.get("identity_metrics") or {}
        enum_complete = bool(audit.get("enumeration_complete", False))
        enumerated_cnt = int(audit.get("enumerated_point_count", 0))
        orphan_cnt = int(metrics.get("orphan_vectors_count", 0))
        orphan_ratio = round(orphan_cnt / max(enumerated_cnt, 1), 6) if enumerated_cnt > 0 else 0.0

        blocks: List[Dict[str, str]] = []

        if audit.get("enumeration_error") == "client_unavailable" and not allow_degraded_fallback:
            blocks.append({
                "code": "VECTOR_STORE_UNAVAILABLE",
                "severity": "P0",
                "message": "Vector store client unavailable without explicit degraded fallback declaration.",
            })
        elif not enum_complete:
            blocks.append({
                "code": "ENUMERATION_INCOMPLETE",
                "severity": "P1",
                "message": f"Incomplete vector enumeration: {audit.get('enumeration_error') or 'enumerated != expected'}.",
            })

        hard_id_checks = [
            ("split_identity_count", "SPLIT_CHUNK_VECTOR_IDENTITY", "DB DocumentChunk.id and vector_id disagree."),
            ("mismatched_point_payload_ids_count", "POINT_PAYLOAD_ID_MISMATCH", "Qdrant point.id disagrees with payload['chunk_id']."),
            ("duplicate_identity_count", "DUPLICATE_VECTOR_IDENTITY", "Multiple vector points reference the same canonical chunk."),
            ("wrong_workspace_count", "CROSS_WORKSPACE_VECTOR_LEAK", "Vector payload workspace_id disagrees with canonical DB workspace."),
            ("wrong_document_count", "WRONG_DOCUMENT_METADATA", "Vector payload document_id disagrees with canonical DB document."),
            ("wrong_version_count", "WRONG_DOCUMENT_VERSION", "Vector payload document_version disagrees with canonical DB version."),
            ("wrong_embedding_fingerprint_count", "INCOMPATIBLE_EMBEDDING_FINGERPRINT", "Vector embedding fingerprint does not match active index configuration."),
            ("parent_vector_violations_count", "PARENT_CHUNK_VECTOR_VIOLATION", "Parent structural chunk unexpectedly holds vector references."),
            ("non_searchable_indexed_count", "NON_SEARCHABLE_CHUNK_INDEXED", "Held, excluded, or unapproved chunks are present in vector index."),
            ("invalid_metadata_count", "INVALID_CHUNK_OR_DOC_METADATA", "Indexable chunks or documents contain invalid UUID, version, or empty text."),
            ("unknown_governance_count", "UNKNOWN_GOVERNANCE_STATE", "Unrecognized document or governance status failed closed."),
        ]
        for metric_key, code, msg in hard_id_checks:
            val = int(metrics.get(metric_key, 0))
            if val > 0:
                blocks.append({"code": code, "severity": "P0", "message": f"{msg} (count={val})"})

        missing_cnt = int(metrics.get("missing_vectors_count", 0))
        if missing_cnt > 0:
            blocks.append({
                "code": "MISSING_REQUIRED_VECTORS",
                "severity": "P1",
                "message": f"{missing_cnt} searchable canonical DB chunks have no vector point.",
            })

        if orphan_cnt > 0 and orphan_ratio > float(max_orphan_ratio):
            blocks.append({
                "code": "ORPHAN_RATIO_EXCEEDED",
                "severity": "P1",
                "message": f"Orphan vector ratio {orphan_ratio:.4f} ({orphan_cnt}/{enumerated_cnt}) exceeds policy max {max_orphan_ratio:.4f}.",
            })

        if require_fingerprint_metadata and enumerated_cnt > 0:
            # Verify enumerated points carry non-empty fingerprint via details or active store
            from apps.retrieval.vector_store import get_vector_store
            vstore = get_vector_store()
            fp_meta = vstore.get_collection_fingerprint(collection_name)
            if not fp_meta:
                blocks.append({
                    "code": "MISSING_COLLECTION_FINGERPRINT",
                    "severity": "P1",
                    "message": f"Collection '{collection_name}' lacks bound embedding fingerprint metadata.",
                })

        if blocks:
            # Determine strictest status aligned with reconciliation
            if not enum_complete or audit.get("enumeration_error") == "client_unavailable":
                status = INDEX_STATUS_UNKNOWN
            elif audit.get("status") == INDEX_STATUS_CORRUPTED or any(b["severity"] == "P0" for b in blocks):
                status = INDEX_STATUS_CORRUPTED
            elif audit.get("status") == INDEX_STATUS_INCOMPLETE or missing_cnt > 0:
                status = INDEX_STATUS_INCOMPLETE
            else:
                status = INDEX_STATUS_DEGRADED
        else:
            status = INDEX_STATUS_HEALTHY

        ready = (len(blocks) == 0 and status == INDEX_STATUS_HEALTHY)
        human_msg = (
            f"Index HEALTHY ({enumerated_cnt} points, {metrics.get('searchable_db_chunks', 0)} searchable chunks)."
            if ready
            else f"Index {status}: " + "; ".join(b["message"] for b in blocks[:5])
        )

        return {
            "ready_for_serving": ready,
            "enterprise_ready": ready,
            "status": status,
            "collection_name": collection_name,
            "workspace_id": workspace_id or "ALL",
            "enumeration_complete": enum_complete,
            "enumerated_point_count": enumerated_cnt,
            "orphan_ratio": orphan_ratio,
            "max_orphan_ratio": max_orphan_ratio,
            "blocks": blocks,
            "summary_message": human_msg,
            "identity_metrics": metrics,
            "eligibility_breakdown": audit.get("eligibility_breakdown") or {},
            "held_breakdown": audit.get("held_breakdown") or {},
            "excluded_breakdown": audit.get("excluded_breakdown") or {},
            "embedding_health_status": emb_health.get("status"),
            "fts5_status": fts_status,
            "evaluated_at": datetime.now(dt_tz.utc).isoformat(),
        }

    @classmethod
    def is_enterprise_ready(
        cls,
        report: Optional[Dict[str, Any]],
        *,
        allow_degraded_exception: bool = False,
    ) -> tuple[bool, str]:
        """
        Fail-closed enterprise readiness policy:
        - HEALTHY -> eligible (True)
        - DEGRADED -> blocked by default; permitted only with explicit allow_degraded_exception=True
        - CORRUPTED / INCOMPLETE / UNKNOWN / missing report -> blocked (False)
        """
        if not isinstance(report, dict) or not report:
            return False, "index_health_report_unavailable"
        st = str(report.get("status") or INDEX_STATUS_UNKNOWN).upper()
        if st == INDEX_STATUS_HEALTHY:
            return bool(report.get("ready_for_serving", False)), (
                "healthy" if report.get("ready_for_serving") else "healthy_status_without_serving_clearance"
            )
        if st == INDEX_STATUS_DEGRADED:
            if allow_degraded_exception:
                return True, "degraded_permitted_by_explicit_exception"
            return False, "degraded_blocked_by_default"
        if st in (INDEX_STATUS_CORRUPTED, INDEX_STATUS_INCOMPLETE, INDEX_STATUS_UNKNOWN):
            return False, f"blocked_status:{st}"
        return False, f"blocked_unrecognized_status:{st}"
