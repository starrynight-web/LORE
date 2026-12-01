import logging
from collections import defaultdict
from typing import Dict, Any, Optional, List, Set

from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.knowledge.models import DocumentChunk
from apps.knowledge.graph_adapters import get_graph_store
from apps.retrieval.embeddings import get_embedding_adapter, get_embedding_health, validate_embedding_batch
from apps.retrieval.vector_store import get_vector_store, normalize_uuid_str
from apps.sources.models import SourceDocument
from apps.sources.eligibility import (
    ELIGIBILITY_ARCHIVED,
    ELIGIBILITY_DRAFT,
    ELIGIBILITY_EXPLICITLY_EXCLUDED,
    ELIGIBILITY_FUTURE_EFFECTIVE,
    ELIGIBILITY_INVALID_METADATA,
    ELIGIBILITY_MANUAL_REVIEW,
    ELIGIBILITY_NEEDS_REVIEW,
    ELIGIBILITY_PENDING_REVIEW,
    ELIGIBILITY_SEARCHABLE_INDEXABLE,
    ELIGIBILITY_SUPERSEDED,
    classify_chunk_eligibility,
    classify_document_eligibility,
)

logger = logging.getLogger(__name__)

INDEX_STATUS_HEALTHY = "HEALTHY"
INDEX_STATUS_DEGRADED = "DEGRADED"
INDEX_STATUS_CORRUPTED = "CORRUPTED"
INDEX_STATUS_INCOMPLETE = "INCOMPLETE"
INDEX_STATUS_UNKNOWN = "UNKNOWN"

SEARCHABLE_DOC_STATUSES = frozenset({"ready", "approved", "active", "superseded", "future-effective", "future_effective"})
NON_SEARCHABLE_DOC_STATUSES = frozenset({"quarantined", "failed", "deleted", "uploaded", "pending_review", "queued", "draft", "needs_review", "archived", "missing"})


class StoreReconciliationService:
    """
    Enterprise Data Store Reconciliation Service (Identity-Aware).
    Compares canonical Django DB chunk/document/workspace/version records against
    active vector storage via full paginated enumeration and set-based identity checks.
    Read-only by default (`fix=False`).
    """

    @classmethod
    def _build_canonical_payloads(cls, doc: SourceDocument, doc_chunks: List[DocumentChunk], embedder, embed_fp: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
        doc_id_str = str(doc.id)
        return [
            {
                "chunk_id": str(c.id),
                "document_id": doc_id_str,
                "rule_id": getattr(c, "rule_id", "") or getattr(doc, "document_code", "") or "",
                "document_code": getattr(doc, "document_code", "") or "",
                "document_version": doc.current_version_number,
                "document_title": doc.title,
                "organization_id": str(doc.organization_id),
                "workspace_id": str(doc.workspace_id),
                "collection_id": str(doc.collection_id) if doc.collection_id else "",
                "page_number": c.page_number,
                "page_end": getattr(c, "page_end", c.page_number),
                "section_identifier": getattr(c, "section_identifier", "") or "",
                "chunk_level": getattr(c, "chunk_level", "standard"),
                "parent_chunk_id": str(c.parent_chunk_id) if getattr(c, "parent_chunk_id", None) else "",
                "language": "bn" if any("\u0980" <= ch <= "\u09ff" for ch in (c.text or "")) else "en",
                "document_type": doc.document_type,
                "document_status": getattr(doc, "governance_status", "") or doc.status or "ready",
                "effective_from": doc.effective_from.isoformat() if doc.effective_from else "",
                "effective_to": doc.effective_to.isoformat() if doc.effective_to else "",
                "heading_path": c.heading_path,
                "authority_level": doc.authority_level,
                "embedding_fingerprint": (embed_fp or {}).get("fingerprint_id", ""),
                "embedding_provider": getattr(embedder, "provider_name", ""),
                "embedding_model": getattr(embedder, "model_name", ""),
                "embedding_model_revision": getattr(embedder, "model_revision", "local"),
                "embedding_provenance": "AUTHORITATIVE_REEMBED",
                "reembedded_from_db": True,
                "text": (c.text or "")[:300],
            }
            for c in doc_chunks
        ]

    @classmethod
    def _repair_document_vectors(cls, vstore, collection_name: str, doc: SourceDocument, pg_chunks: List[DocumentChunk]) -> None:
        doc_id_str = str(doc.id)
        embedder = get_embedding_adapter()
        embed_fp = embedder.get_fingerprint_dict() if hasattr(embedder, "get_fingerprint_dict") else None
        embed_texts = [f"{c.contextual_header}\n---\n{c.text}" for c in pg_chunks]
        vectors = validate_embedding_batch(
            embedder.embed_batch(embed_texts),
            expected_count=len(pg_chunks),
            expected_dim=int(getattr(embedder, "dimension", 384)),
            normalization_policy=(embed_fp or {}).get("normalization_policy", "l2_unit"),
        )
        ids = [str(c.id) for c in pg_chunks]
        payloads = cls._build_canonical_payloads(doc, pg_chunks, embedder, embed_fp)

        vstore.delete_document_chunks(collection_name, doc_id_str)
        try:
            vstore.upsert_chunks(
                collection_name=collection_name,
                vectors=vectors,
                payloads=payloads,
                ids=ids,
                embedding_fingerprint=embed_fp,
                validate_canonical=True,
                chunks=pg_chunks,
            )
        except TypeError:
            vstore.upsert_chunks(
                collection_name=collection_name,
                vectors=vectors,
                payloads=payloads,
                ids=ids,
            )

        for idx, c in enumerate(pg_chunks):
            c.vector_id = ids[idx]
            c.save(update_fields=["vector_id"])

        try:
            from apps.retrieval.lexical import SqliteFullTextSearchBackend
            SqliteFullTextSearchBackend.sync_document_chunks_to_fts(doc_id_str, pg_chunks)
        except Exception as fts_ex:
            logger.warning("Reconcile FTS sync failed for doc %s: %s", doc_id_str, fts_ex)

        try:
            from apps.retrieval.cache import TenantSafeCacheService
            TenantSafeCacheService.invalidate_document(str(doc.workspace_id), doc_id_str)
        except Exception:
            pass

        AuditEvent.objects.create(
            organization=doc.organization,
            workspace=doc.workspace,
            event_type="store_reconciled",
            target_type="document",
            target_id=doc_id_str,
            details={
                "action": "reindexed_missing_or_corrupted_vectors",
                "postgres_chunk_count": len(pg_chunks),
            },
        )

    @classmethod
    def audit_readonly(
        cls,
        workspace_id: Optional[str] = None,
        collection_name: str = "lore_chunks",
        *,
        expected_fingerprint: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Pure read-only identity-aware audit across DB chunks and full enumerated vector collection."""
        return cls.reconcile(
            workspace_id=workspace_id,
            fix=False,
            collection_name=collection_name,
            expected_fingerprint=expected_fingerprint,
        )

    @classmethod
    def reconcile(
        cls,
        workspace_id: Optional[str] = None,
        fix: bool = False,
        collection_name: str = "lore_chunks",
        *,
        expected_fingerprint: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Cross-store audit (and optional explicit repair when `fix=True`) between Django DB,
        active vector store, and active graph store using full paginated set-based identity checks.
        """
        vstore = get_vector_store()
        gstore = get_graph_store()
        norm_ws_scope = normalize_uuid_str(workspace_id) if workspace_id else ""

        if expected_fingerprint is None:
            try:
                emb_health = get_embedding_health()
                expected_fingerprint = (emb_health.get("active_fingerprint") or {}).get("fingerprint_id") or None
            except Exception:
                expected_fingerprint = None

        # 1. Load canonical documents & chunks in scope first so cross-workspace drift on our docs/chunks is visible
        all_doc_qs = SourceDocument.objects.all()
        if norm_ws_scope:
            all_doc_qs = all_doc_qs.filter(workspace_id=norm_ws_scope)

        all_docs_by_id: Dict[str, SourceDocument] = {normalize_uuid_str(d.id): d for d in all_doc_qs}

        chunk_qs = DocumentChunk.objects.select_related("document", "document_version").order_by("chunk_index")
        if norm_ws_scope:
            chunk_qs = chunk_qs.filter(workspace_id=norm_ws_scope)

        chunks_by_doc: Dict[str, List[DocumentChunk]] = defaultdict(list)
        all_db_chunks_by_id: Dict[str, DocumentChunk] = {}
        searchable_db_ids: Set[str] = set()
        chunk_elig_by_id: Dict[str, Any] = {}
        eligibility_counts: Dict[str, int] = defaultdict(int)
        invalid_metadata_records: List[Dict[str, Any]] = []
        unknown_governance_records: List[Dict[str, Any]] = []
        parent_vector_violations: List[Dict[str, Any]] = []

        for c in chunk_qs:
            cid = normalize_uuid_str(c.id)
            did = normalize_uuid_str(c.document_id)
            all_db_chunks_by_id[cid] = c
            chunks_by_doc[did].append(c)

            doc_status = str(getattr(c.document, "status", "") or "").lower()
            doc_gov_status = str(getattr(c.document, "governance_status", "") or "").lower()
            ver_num = (
                c.document_version.version_number
                if getattr(c, "document_version", None)
                else getattr(c.document, "current_version_number", 1)
            )
            is_parent = str(getattr(c, "chunk_level", "standard") or "standard").lower() == "parent"
            c_vid = normalize_uuid_str(getattr(c, "vector_id", ""))
            if is_parent and c_vid:
                parent_vector_violations.append({
                    "chunk_id": cid,
                    "vector_id": c_vid,
                    "document_id": did,
                    "workspace_id": normalize_uuid_str(c.workspace_id),
                    "reason": "db_parent_chunk_has_non_empty_vector_id",
                })
            elig = classify_chunk_eligibility(
                chunk_id=c.id,
                doc_id=c.document_id,
                workspace_id=c.workspace_id,
                chunk_level=getattr(c, "chunk_level", "standard"),
                text=getattr(c, "text", ""),
                status=doc_status,
                governance_status=doc_gov_status,
                version_number=ver_num,
            )
            chunk_elig_by_id[cid] = elig
            eligibility_counts[elig.category] += 1
            if elig.requires_vector_index:
                searchable_db_ids.add(cid)
            elif elig.category == ELIGIBILITY_INVALID_METADATA:
                invalid_metadata_records.append({
                    "chunk_id": cid,
                    "document_id": did,
                    "workspace_id": normalize_uuid_str(c.workspace_id),
                    "reason": elig.reason,
                })
            elif elig.category == ELIGIBILITY_MANUAL_REVIEW:
                unknown_governance_records.append({
                    "chunk_id": cid,
                    "document_id": did,
                    "workspace_id": normalize_uuid_str(c.workspace_id),
                    "reason": elig.reason,
                })

        # 2. Full paginated vector enumeration (unscoped in Qdrant so cross-workspace payload drift on DB chunks is caught)
        if hasattr(vstore, "enumerate_collection_points"):
            enum_res = vstore.enumerate_collection_points(
                collection_name,
                workspace_id=None,
                with_vectors=False,
            )
        else:
            enum_res = {"points": [], "enumerated_count": 0, "expected_count": 0, "complete": False, "error": "enumeration_unsupported"}

        raw_enumerated_points = enum_res.get("points") or []
        enumeration_complete = bool(enum_res.get("complete", False))
        if norm_ws_scope:
            enumerated_points = [
                pt for pt in raw_enumerated_points
                if (
                    normalize_uuid_str((pt.get("payload") or {}).get("workspace_id")) == norm_ws_scope
                    or normalize_uuid_str(pt.get("id")) in all_db_chunks_by_id
                    or normalize_uuid_str((pt.get("payload") or {}).get("document_id")) in all_docs_by_id
                )
            ]
        else:
            enumerated_points = raw_enumerated_points

        # Index enumerated points by normalized IDs and document IDs
        pts_by_id: Dict[str, Dict[str, Any]] = {}
        pts_by_payload_cid: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        pts_by_doc: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        mismatched_point_payload_ids: List[Dict[str, str]] = []
        duplicate_identity_records: List[Dict[str, Any]] = []
        wrong_embedding_fingerprint: List[Dict[str, Any]] = []

        for pt in enumerated_points:
            pid = normalize_uuid_str(pt.get("id"))
            pl = pt.get("payload") or {}
            pl_cid = normalize_uuid_str(pl.get("chunk_id"))
            pl_doc = normalize_uuid_str(pl.get("document_id"))
            pl_ws = normalize_uuid_str(pl.get("workspace_id"))
            pts_by_id[pid] = pt
            if pl_cid:
                pts_by_payload_cid[pl_cid].append(pt)
            if pl_doc:
                pts_by_doc[pl_doc].append(pt)

            if not pl_cid or pl_cid != pid:
                mismatched_point_payload_ids.append({
                    "point_id": pid,
                    "payload_chunk_id": pl_cid or "<MISSING>",
                    "document_id": pl_doc,
                    "workspace_id": pl_ws,
                })
            if str(pl.get("chunk_level") or "").lower() == "parent":
                parent_vector_violations.append({
                    "point_id": pid,
                    "document_id": pl_doc,
                    "workspace_id": pl_ws,
                    "reason": "payload_chunk_level_parent_indexed",
                })
            pt_fp = str(pl.get("embedding_fingerprint") or "")
            if expected_fingerprint and pt_fp and pt_fp != expected_fingerprint:
                wrong_embedding_fingerprint.append({
                    "point_id": pid,
                    "document_id": pl_doc,
                    "workspace_id": pl_ws,
                    "found_fingerprint": pt_fp,
                    "expected_fingerprint": expected_fingerprint,
                })

        for cid_key, plist in pts_by_payload_cid.items():
            if len(plist) > 1:
                duplicate_identity_records.append({
                    "canonical_chunk_id": cid_key,
                    "point_ids": [normalize_uuid_str(p.get("id")) for p in plist],
                })

        missing_vectors: List[Dict[str, str]] = []
        split_identity: List[Dict[str, str]] = []
        wrong_document: List[Dict[str, str]] = []
        wrong_workspace: List[Dict[str, str]] = []
        wrong_version: List[Dict[str, Any]] = []
        non_searchable_indexed: List[Dict[str, str]] = []
        mismatches: List[Dict[str, Any]] = []

        total_docs_checked = 0
        healthy_docs = 0
        fixed_count = 0
        document_explanations: List[Dict[str, Any]] = []
        ws_explanations: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))

        for doc_id_str, doc in all_docs_by_id.items():
            doc_status = str(doc.status or "").lower()
            doc_gov = str(getattr(doc, "governance_status", "") or "").lower()
            doc_ws_str = normalize_uuid_str(doc.workspace_id)
            doc_elig = classify_document_eligibility(
                doc_id=doc.id,
                workspace_id=doc.workspace_id,
                status=doc_status,
                governance_status=doc_gov,
                version_number=doc.current_version_number,
            )
            doc_chunks = chunks_by_doc.get(doc_id_str, [])
            searchable_chunks = [
                c for c in doc_chunks
                if chunk_elig_by_id.get(normalize_uuid_str(c.id)) and chunk_elig_by_id[normalize_uuid_str(c.id)].requires_vector_index
            ]
            doc_pts = pts_by_doc.get(doc_id_str, [])

            ws_explanations[doc_ws_str]["total_documents"] += 1
            ws_explanations[doc_ws_str][f"doc_{doc_elig.category.lower()}"] += 1
            ws_explanations[doc_ws_str]["total_chunks"] += len(doc_chunks)

            document_explanations.append({
                "document_id": doc_id_str,
                "workspace_id": doc_ws_str,
                "title": doc.title,
                "status": doc_status,
                "governance_status": doc_gov,
                "eligibility_category": doc_elig.category,
                "requires_vector_index": doc_elig.requires_vector_index,
                "reason": doc_elig.reason,
                "total_chunks": len(doc_chunks),
                "required_index_chunks": len(searchable_chunks),
                "qdrant_points": len(doc_pts),
            })

            if doc_elig.fail_closed_block:
                if doc_elig.category == ELIGIBILITY_MANUAL_REVIEW and not any(u["document_id"] == doc_id_str for u in unknown_governance_records):
                    unknown_governance_records.append({
                        "chunk_id": None,
                        "document_id": doc_id_str,
                        "workspace_id": doc_ws_str,
                        "reason": doc_elig.reason,
                    })
                elif doc_elig.category == ELIGIBILITY_INVALID_METADATA and not any(u["document_id"] == doc_id_str for u in invalid_metadata_records):
                    invalid_metadata_records.append({
                        "chunk_id": None,
                        "document_id": doc_id_str,
                        "workspace_id": doc_ws_str,
                        "reason": doc_elig.reason,
                    })
                mismatches.append({
                    "document_id": doc_id_str,
                    "workspace_id": doc_ws_str,
                    "title": doc.title,
                    "postgres_chunk_count": len(doc_chunks),
                    "vector_chunk_count": len(doc_pts),
                    "qdrant_vector_count": len(doc_pts),
                    "status": doc.status,
                    "reason": doc_elig.reason,
                    "fixed": False,
                })
                total_docs_checked += 1
                continue

            if not doc_elig.requires_vector_index:
                if doc_pts:
                    non_searchable_indexed.append({
                        "document_id": doc_id_str,
                        "workspace_id": doc_ws_str,
                        "eligibility_category": doc_elig.category,
                        "status": doc_status,
                        "governance_status": doc_gov,
                        "vector_count": len(doc_pts),
                    })
                continue

            total_docs_checked += 1
            expected_ids = {normalize_uuid_str(c.id) for c in searchable_chunks}
            doc_pt_ids = {normalize_uuid_str(p.get("id")) for p in doc_pts}

            doc_missing = sorted(expected_ids - doc_pt_ids)
            doc_split: List[str] = []
            doc_wrong_ws: List[str] = []
            doc_wrong_doc: List[str] = []
            doc_wrong_ver: List[str] = []
            doc_payload_mismatch: List[str] = []

            doc_ws_str = normalize_uuid_str(doc.workspace_id)

            for c in searchable_chunks:
                cid = normalize_uuid_str(c.id)
                c_vid = normalize_uuid_str(getattr(c, "vector_id", ""))
                if c_vid and c_vid != cid:
                    doc_split.append(cid)
                    split_identity.append({
                        "chunk_id": cid,
                        "db_vector_id": c_vid,
                        "document_id": doc_id_str,
                        "workspace_id": doc_ws_str,
                    })
                elif not c_vid and cid in pts_by_id:
                    doc_split.append(cid)
                    split_identity.append({
                        "chunk_id": cid,
                        "db_vector_id": "<EMPTY>",
                        "document_id": doc_id_str,
                        "workspace_id": doc_ws_str,
                    })

                pt = pts_by_id.get(cid)
                if pt:
                    pl = pt.get("payload") or {}
                    pl_cid = normalize_uuid_str(pl.get("chunk_id"))
                    pl_doc = normalize_uuid_str(pl.get("document_id"))
                    pl_ws = normalize_uuid_str(pl.get("workspace_id"))
                    pl_ver = pl.get("document_version")
                    exp_ver = c.document_version.version_number if c.document_version else doc.current_version_number

                    if pl_cid != cid:
                        doc_payload_mismatch.append(cid)
                    if pl_doc != doc_id_str:
                        doc_wrong_doc.append(cid)
                        wrong_document.append({"chunk_id": cid, "expected_doc": doc_id_str, "found_doc": pl_doc})
                    if pl_ws != doc_ws_str:
                        doc_wrong_ws.append(cid)
                        wrong_workspace.append({"chunk_id": cid, "expected_ws": doc_ws_str, "found_ws": pl_ws})
                    if pl_ver is not None and exp_ver is not None and int(pl_ver) != int(exp_ver):
                        doc_wrong_ver.append(cid)
                        wrong_version.append({"chunk_id": cid, "expected_ver": int(exp_ver), "found_ver": pl_ver})

            for m_cid in doc_missing:
                missing_vectors.append({
                    "chunk_id": m_cid,
                    "document_id": doc_id_str,
                    "workspace_id": doc_ws_str,
                    "status": doc_status,
                })

            doc_fp_bad = [x for x in wrong_embedding_fingerprint if x.get("document_id") == doc_id_str]
            has_identity_defect = bool(
                doc_missing
                or doc_split
                or doc_wrong_ws
                or doc_wrong_doc
                or doc_wrong_ver
                or doc_payload_mismatch
                or doc_fp_bad
                or (len(doc_pts) != len(searchable_chunks))
                or (len(searchable_chunks) == 0)
            )

            if not has_identity_defect:
                healthy_docs += 1
            else:
                reason = "zero_chunks_in_postgres" if len(searchable_chunks) == 0 else (
                    "split_identity_mismatch" if doc_split else (
                        "payload_identity_or_metadata_mismatch"
                        if (doc_payload_mismatch or doc_wrong_ws or doc_wrong_doc or doc_wrong_ver or doc_fp_bad)
                        else "vector_count_or_id_mismatch"
                    )
                )
                mismatch_info = {
                    "document_id": doc_id_str,
                    "workspace_id": doc_ws_str,
                    "title": doc.title,
                    "postgres_chunk_count": len(searchable_chunks),
                    "vector_chunk_count": len(doc_pts),
                    "qdrant_vector_count": len(doc_pts),
                    "missing_chunk_count": len(doc_missing),
                    "split_identity_count": len(doc_split),
                    "status": doc.status,
                    "reason": reason,
                    "fixed": False,
                }
                if fix and len(searchable_chunks) > 0:
                    try:
                        cls._repair_document_vectors(vstore, collection_name, doc, searchable_chunks)
                        mismatch_info["fixed"] = True
                        fixed_count += 1
                    except Exception as err:
                        logger.exception("Failed to repair vector discrepancy for doc %s: %s", doc_id_str, err)
                        mismatch_info["repair_error"] = str(err)
                mismatches.append(mismatch_info)

        # 3. Check points referencing wrong workspace or missing documents (Orphans / Cross-Workspace)
        orphan_vectors: List[Dict[str, Any]] = []
        orphan_doc_groups: Dict[str, List[str]] = defaultdict(list)

        for pt in enumerated_points:
            pid = normalize_uuid_str(pt.get("id"))
            pl = pt.get("payload") or {}
            pl_doc = normalize_uuid_str(pl.get("document_id"))
            pl_ws = normalize_uuid_str(pl.get("workspace_id"))

            if norm_ws_scope and pl_ws and pl_ws != norm_ws_scope:
                wrong_workspace.append({"point_id": pid, "expected_ws": norm_ws_scope, "found_ws": pl_ws})

            if pl_doc not in all_docs_by_id:
                # Document missing in DB (or outside scoped workspace when unscoped)
                if norm_ws_scope and pl_ws != norm_ws_scope:
                    continue
                orphan_doc_groups[pl_doc or "<MISSING_DOC_ID>"].append(pid)
                orphan_vectors.append({
                    "point_id": pid,
                    "document_id": pl_doc or "<MISSING>",
                    "workspace_id": pl_ws or "<MISSING>",
                    "reason": "document_missing_or_inactive_in_postgres",
                })
            elif pid not in all_db_chunks_by_id:
                # Document exists in DB, yet this point ID has no matching canonical chunk row
                dbd = all_docs_by_id[pl_doc]
                dbd_elig = classify_document_eligibility(
                    doc_id=dbd.id,
                    workspace_id=dbd.workspace_id,
                    status=dbd.status,
                    governance_status=getattr(dbd, "governance_status", ""),
                    version_number=dbd.current_version_number,
                )
                if dbd_elig.requires_vector_index:
                    orphan_doc_groups[pl_doc].append(pid)
                    orphan_vectors.append({
                        "point_id": pid,
                        "document_id": pl_doc,
                        "workspace_id": pl_ws,
                        "reason": "stale_chunk_uuid_not_in_db",
                    })

        orphans_output: List[Dict[str, Any]] = []
        for o_doc_id, o_pids in orphan_doc_groups.items():
            # When scoping to one workspace, verify doc truly absent globally before deleting
            is_globally_absent = True
            if o_doc_id and o_doc_id != "<MISSING_DOC_ID>":
                is_globally_absent = not SourceDocument.objects.filter(id=o_doc_id).exists()
            orphan_info = {
                "document_id": o_doc_id,
                "orphan_point_count": len(o_pids),
                "globally_absent": is_globally_absent,
                "reason": "document_missing_or_inactive_in_postgres",
                "fixed": False,
            }
            if fix and o_doc_id != "<MISSING_DOC_ID>" and is_globally_absent:
                try:
                    vstore.delete_document_chunks(collection_name, o_doc_id)
                    orphan_info["fixed"] = True
                    fixed_count += 1
                    logger.info("Purged orphaned vectors in %s for doc %s", vstore.__class__.__name__, o_doc_id)
                except Exception as oerr:
                    logger.exception("Failed to purge orphan doc %s: %s", o_doc_id, oerr)
                    orphan_info["purge_error"] = str(oerr)
            orphans_output.append(orphan_info)

        # Also catch cross-workspace vectors matching an existing DB chunk owned by another workspace
        for pid, pt in pts_by_id.items():
            if pid in all_db_chunks_by_id:
                chk = all_db_chunks_by_id[pid]
                pl_ws = normalize_uuid_str((pt.get("payload") or {}).get("workspace_id"))
                if pl_ws != normalize_uuid_str(chk.workspace_id) and not any(w.get("chunk_id") == pid for w in wrong_workspace):
                    wrong_workspace.append({
                        "chunk_id": pid,
                        "expected_ws": normalize_uuid_str(chk.workspace_id),
                        "found_ws": pl_ws,
                    })

        # 4. Determine explicit collection status (never HEALTHY if enumeration incomplete or any ID/governance violation exists)
        has_corruption = bool(
            split_identity
            or mismatched_point_payload_ids
            or wrong_workspace
            or wrong_document
            or wrong_version
            or wrong_embedding_fingerprint
            or parent_vector_violations
            or duplicate_identity_records
            or invalid_metadata_records
            or unknown_governance_records
        )
        if not enumeration_complete:
            overall_status = INDEX_STATUS_UNKNOWN
        elif has_corruption:
            overall_status = INDEX_STATUS_CORRUPTED
        elif missing_vectors:
            overall_status = INDEX_STATUS_INCOMPLETE
        elif orphan_vectors or non_searchable_indexed:
            overall_status = INDEX_STATUS_DEGRADED
        else:
            overall_status = INDEX_STATUS_HEALTHY

        held_draft_cnt = eligibility_counts.get(ELIGIBILITY_DRAFT, 0)
        held_needs_review_cnt = eligibility_counts.get(ELIGIBILITY_NEEDS_REVIEW, 0)
        held_archived_cnt = eligibility_counts.get(ELIGIBILITY_ARCHIVED, 0)
        excluded_pending_cnt = eligibility_counts.get(ELIGIBILITY_PENDING_REVIEW, 0)
        excluded_other_cnt = eligibility_counts.get(ELIGIBILITY_EXPLICITLY_EXCLUDED, 0)

        return {
            "status": overall_status,
            "enumeration_complete": enumeration_complete,
            "enumeration_error": enum_res.get("error"),
            "enumerated_point_count": len(enumerated_points),
            "expected_point_count": enum_res.get("expected_count", len(enumerated_points)),
            "total_documents_checked": total_docs_checked,
            "healthy_documents": healthy_docs,
            "mismatches": mismatches,
            "orphans": orphans_output,
            "fixed_count": fixed_count,
            "vector_backend": vstore.__class__.__name__,
            "graph_backend": gstore.__class__.__name__,
            "timestamp": timezone.now().isoformat(),
            "eligibility_breakdown": dict(eligibility_counts),
            "held_breakdown": {
                "DRAFT": held_draft_cnt,
                "NEEDS_REVIEW": held_needs_review_cnt,
                "ARCHIVED": held_archived_cnt,
                "total_held": held_draft_cnt + held_needs_review_cnt + held_archived_cnt,
            },
            "excluded_breakdown": {
                "PENDING_REVIEW": excluded_pending_cnt,
                "EXPLICITLY_EXCLUDED": excluded_other_cnt,
                "total_excluded": excluded_pending_cnt + excluded_other_cnt,
            },
            "workspace_explanations": {k: dict(v) for k, v in ws_explanations.items()},
            "document_explanations": document_explanations[:200],
            "identity_metrics": {
                "searchable_db_chunks": len(searchable_db_ids),
                "searchable_indexable_chunks": eligibility_counts.get(ELIGIBILITY_SEARCHABLE_INDEXABLE, 0),
                "superseded_indexable_chunks": eligibility_counts.get(ELIGIBILITY_SUPERSEDED, 0),
                "future_effective_indexable_chunks": eligibility_counts.get(ELIGIBILITY_FUTURE_EFFECTIVE, 0),
                "held_non_searchable_chunks": held_draft_cnt + held_needs_review_cnt + held_archived_cnt,
                "explicitly_excluded_chunks": excluded_pending_cnt + excluded_other_cnt,
                "invalid_metadata_count": len(invalid_metadata_records),
                "unknown_governance_count": len(unknown_governance_records),
                "missing_vectors_count": len(missing_vectors),
                "orphan_vectors_count": len(orphan_vectors),
                "split_identity_count": len(split_identity),
                "duplicate_identity_count": len(duplicate_identity_records),
                "mismatched_point_payload_ids_count": len(mismatched_point_payload_ids),
                "wrong_document_count": len(wrong_document),
                "wrong_workspace_count": len(wrong_workspace),
                "wrong_version_count": len(wrong_version),
                "wrong_embedding_fingerprint_count": len(wrong_embedding_fingerprint),
                "parent_vector_violations_count": len(parent_vector_violations),
                "non_searchable_indexed_count": len(non_searchable_indexed),
            },
            "details": {
                "missing_vectors": missing_vectors[:100],
                "orphan_vectors": orphan_vectors[:100],
                "split_identity": split_identity[:100],
                "duplicate_identity": duplicate_identity_records[:100],
                "mismatched_point_payload_ids": mismatched_point_payload_ids[:100],
                "wrong_document": wrong_document[:100],
                "wrong_workspace": wrong_workspace[:100],
                "wrong_version": wrong_version[:100],
                "wrong_embedding_fingerprint": wrong_embedding_fingerprint[:100],
                "parent_vector_violations": parent_vector_violations[:100],
                "non_searchable_indexed": non_searchable_indexed[:100],
                "invalid_metadata": invalid_metadata_records[:100],
                "unknown_governance": unknown_governance_records[:100],
            },
        }
