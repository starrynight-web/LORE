"""
LORE Enterprise — Read-Only Recovery Manifest Engine.

Inspects a canonical Django database (or read-only SQLite snapshot) and Qdrant
collection (via read-only / isolated copy) to produce a non-mutating, auditable
recovery plan. Does NOT contain an execution path.
"""

from __future__ import annotations

import hashlib
import math
import shutil
import sqlite3
import tempfile
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone as dt_tz
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from apps.retrieval.embeddings import (
    ALL_PROVENANCE_TIERS,
    PROVENANCE_UNKNOWN,
    classify_point_provenance,
    get_embedding_health,
)
from apps.retrieval.vector_store import get_vector_store, normalize_uuid_str
from apps.sources.eligibility import (
    ELIGIBILITY_INVALID_METADATA,
    ELIGIBILITY_MANUAL_REVIEW,
    classify_chunk_eligibility,
)


ACTION_CANONICAL_VALID = "CANONICAL_ALREADY_VALID"
ACTION_REKEY_CANDIDATE = "REKEY_CANDIDATE"
ACTION_REEMBED_REQUIRED = "REEMBED_REQUIRED"
ACTION_ORPHAN_CANDIDATE = "ORPHAN_CANDIDATE"
ACTION_QUARANTINE_CANDIDATE = "QUARANTINE_CANDIDATE"
ACTION_AMBIGUOUS = "AMBIGUOUS"
ACTION_EXCLUDED = "EXCLUDED"
ACTION_HELD_NON_SEARCHABLE = "HELD_NON_SEARCHABLE"
ACTION_MANUAL_REVIEW = "MANUAL_REVIEW"


def _file_sha256(path: Path) -> str:
    if not path.exists() or not path.is_file():
        return "UNAVAILABLE"
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            blk = fh.read(1024 * 1024)
            if not blk:
                break
            h.update(blk)
    return h.hexdigest()


def _text_prefix_sha(text: str) -> str:
    return hashlib.sha256((text or "")[:300].strip().encode("utf-8")).hexdigest()


def _text_full_sha(text: str) -> str:
    return hashlib.sha256((text or "").strip().encode("utf-8")).hexdigest()


def _validate_vector_math(vec: Any, expected_dim: int = 384) -> Tuple[bool, str]:
    if not isinstance(vec, (list, tuple)) or len(vec) != expected_dim:
        actual = len(vec) if isinstance(vec, (list, tuple)) else None
        return False, f"invalid_dimension:{actual}!={expected_dim}"
    if not all(isinstance(x, (int, float)) and math.isfinite(float(x)) for x in vec):
        return False, "non_finite_vector_values"
    norm = math.sqrt(sum(float(x) * float(x) for x in vec))
    if norm < 1e-8:
        return False, "zero_norm_vector"
    if abs(norm - 1.0) > 0.02:
        return False, f"unnormalized_norm:{norm:.4f}"
    return True, "ok"


class RecoveryManifestBuilder:
    """Strictly read-only recovery planner (no execution methods)."""

    @classmethod
    def _load_db_from_sqlite_ro(cls, sqlite_path: Path, workspace_id: Optional[str]) -> Tuple[str, Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
        db_hash = _file_sha256(sqlite_path)
        conn = sqlite3.connect(f"file:{sqlite_path.as_posix()}?mode=ro", uri=True)
        try:
            cur = conn.cursor()
            docs: Dict[str, Dict[str, Any]] = {}
            for row in cur.execute("""
                SELECT id, workspace_id, organization_id, status, governance_status, current_version_number
                FROM sources_sourcedocument
            """).fetchall():
                did = normalize_uuid_str(row[0])
                wid = normalize_uuid_str(row[1])
                if workspace_id and wid != normalize_uuid_str(workspace_id):
                    continue
                docs[did] = {
                    "document_id": did,
                    "workspace_id": wid,
                    "organization_id": normalize_uuid_str(row[2]),
                    "status": str(row[3] or "").lower(),
                    "governance_status": str(row[4] or "").lower(),
                    "current_version_number": int(row[5] or 1),
                }

            chunk_cols = {r[1] for r in cur.execute("PRAGMA table_info(knowledge_documentchunk);").fetchall()}
            chunk_level_expr = "c.chunk_level" if "chunk_level" in chunk_cols else "'standard'"
            sql = f"""
                SELECT c.id, c.document_id, c.workspace_id, c.vector_id, c.text, c.content_hash,
                       {chunk_level_expr}, v.version_number
                FROM knowledge_documentchunk c
                LEFT JOIN sources_documentversion v ON c.document_version_id = v.id
            """
            chunks: Dict[str, Dict[str, Any]] = {}
            for row in cur.execute(sql).fetchall():
                wid = normalize_uuid_str(row[2])
                if workspace_id and wid != normalize_uuid_str(workspace_id):
                    continue
                cid = normalize_uuid_str(row[0])
                did = normalize_uuid_str(row[1])
                doc_info = docs.get(did, {})
                ver_num = int(row[7]) if row[7] is not None else int(doc_info.get("current_version_number", 1))
                txt = str(row[4] or "")
                chunks[cid] = {
                    "chunk_id": cid,
                    "document_id": did,
                    "workspace_id": wid,
                    "vector_id": normalize_uuid_str(row[3]),
                    "text_len": len(txt),
                    "text_empty": not bool(txt.strip()),
                    "text_full_sha": _text_full_sha(txt),
                    "text_prefix_sha": _text_prefix_sha(txt),
                    "content_hash": str(row[5] or "") or _text_full_sha(txt),
                    "chunk_level": str(row[6] or "standard").lower(),
                    "version_number": ver_num,
                    "doc_status": doc_info.get("status", "unknown"),
                    "doc_gov_status": doc_info.get("governance_status", ""),
                }
        finally:
            conn.close()
        return db_hash, docs, chunks

    @classmethod
    def _load_db_from_orm(cls, workspace_id: Optional[str]) -> Tuple[str, Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
        from django.conf import settings
        from apps.knowledge.models import DocumentChunk
        from apps.sources.models import SourceDocument

        db_name = str(settings.DATABASES["default"].get("NAME", ""))
        db_hash = _file_sha256(Path(db_name)) if db_name and db_name != ":memory:" else "IN_MEMORY_DB"

        doc_qs = SourceDocument.objects.all()
        if workspace_id:
            doc_qs = doc_qs.filter(workspace_id=workspace_id)
        docs: Dict[str, Dict[str, Any]] = {}
        for d in doc_qs:
            did = normalize_uuid_str(d.id)
            docs[did] = {
                "document_id": did,
                "workspace_id": normalize_uuid_str(d.workspace_id),
                "organization_id": normalize_uuid_str(d.organization_id),
                "status": str(d.status or "").lower(),
                "governance_status": str(getattr(d, "governance_status", "") or "").lower(),
                "current_version_number": int(d.current_version_number or 1),
            }

        chunk_qs = DocumentChunk.objects.select_related("document", "document_version").all()
        if workspace_id:
            chunk_qs = chunk_qs.filter(workspace_id=workspace_id)
        chunks: Dict[str, Dict[str, Any]] = {}
        for c in chunk_qs:
            cid = normalize_uuid_str(c.id)
            did = normalize_uuid_str(c.document_id)
            doc_info = docs.get(did, {})
            ver_num = int(c.document_version.version_number) if c.document_version else int(doc_info.get("current_version_number", 1))
            txt = str(c.text or "")
            chunks[cid] = {
                "chunk_id": cid,
                "document_id": did,
                "workspace_id": normalize_uuid_str(c.workspace_id),
                "vector_id": normalize_uuid_str(getattr(c, "vector_id", "")),
                "text_len": len(txt),
                "text_empty": not bool(txt.strip()),
                "text_full_sha": _text_full_sha(txt),
                "text_prefix_sha": _text_prefix_sha(txt),
                "content_hash": str(getattr(c, "content_hash", "") or "") or _text_full_sha(txt),
                "chunk_level": str(getattr(c, "chunk_level", "standard") or "standard").lower(),
                "version_number": ver_num,
                "doc_status": doc_info.get("status", "unknown"),
                "doc_gov_status": doc_info.get("governance_status", ""),
            }
        return db_hash, docs, chunks

    @classmethod
    def _enumerate_qdrant_snapshot_ro(cls, qdrant_path: Path, workspace_id: Optional[str]) -> Tuple[str, Dict[str, Any]]:
        storage_sqlite = qdrant_path / "collection" / "lore_chunks" / "storage.sqlite"
        q_hash = _file_sha256(storage_sqlite) if storage_sqlite.exists() else "UNAVAILABLE"

        tmp_dir = Path(tempfile.mkdtemp(prefix="lore_manifest_qdrant_ro_"))
        try:
            tmp_q = tmp_dir / "qdrant"
            shutil.copytree(qdrant_path, tmp_q, ignore=shutil.ignore_patterns(".lock"))
            from qdrant_client import QdrantClient
            from qdrant_client.http import models as rest_models

            qc = QdrantClient(path=str(tmp_q))
            try:
                flt = None
                if workspace_id:
                    flt = rest_models.Filter(
                        must=[rest_models.FieldCondition(key="workspace_id", match=rest_models.MatchValue(value=str(workspace_id)))]
                    )
                expected = int(getattr(qc.count(collection_name="lore_chunks", count_filter=flt, exact=True), "count", 0))
                pts = []
                offset = None
                seen = set()
                while True:
                    batch, next_offset = qc.scroll(
                        collection_name="lore_chunks",
                        scroll_filter=flt,
                        limit=250,
                        offset=offset,
                        with_payload=True,
                        with_vectors=True,
                    )
                    for pt in batch:
                        pid = str(pt.id)
                        if pid in seen:
                            continue
                        seen.add(pid)
                        pts.append({
                            "id": pid,
                            "payload": dict(pt.payload or {}),
                            "vector": list(pt.vector) if pt.vector is not None else None,
                        })
                    if next_offset is None:
                        break
                    offset = next_offset
                complete = (len(pts) == expected)
                return q_hash, {
                    "points": pts,
                    "enumerated_count": len(pts),
                    "expected_count": expected,
                    "complete": complete,
                    "error": None if complete else f"enumerated {len(pts)} != {expected}",
                }
            finally:
                qc.close()
        except Exception as ex:
            return q_hash, {"points": [], "enumerated_count": 0, "expected_count": -1, "complete": False, "error": str(ex)}
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    @classmethod
    def build_manifest(
        cls,
        *,
        sqlite_path: Optional[Path] = None,
        qdrant_path: Optional[Path] = None,
        workspace_id: Optional[str] = None,
        expected_fingerprint: Optional[str] = None,
        expected_dim: int = 384,
        snapshot_id: str = "",
        collection_name: str = "lore_chunks",
        require_explicit_fingerprint: bool = False,
        include_valid_entries: bool = True,
    ) -> Dict[str, Any]:
        """
        Builds a deterministic, non-sensitive, read-only recovery manifest classifying
        every canonical chunk and enumerated Qdrant point.
        """
        norm_ws = normalize_uuid_str(workspace_id) if workspace_id else None
        if sqlite_path is not None:
            db_hash, docs, chunks = cls._load_db_from_sqlite_ro(Path(sqlite_path), norm_ws)
        else:
            db_hash, docs, chunks = cls._load_db_from_orm(norm_ws)

        if expected_fingerprint is None:
            try:
                emb_h = get_embedding_health()
                expected_fingerprint = (emb_h.get("active_fingerprint") or {}).get("fingerprint_id") or None
            except Exception:
                expected_fingerprint = None

        if qdrant_path is not None:
            q_hash, enum_res = cls._enumerate_qdrant_snapshot_ro(Path(qdrant_path), norm_ws)
        else:
            vstore = get_vector_store()
            storage_path = getattr(vstore, "_storage_path", None)
            q_hash = (
                _file_sha256(Path(storage_path) / "collection" / collection_name / "storage.sqlite")
                if storage_path else "IN_MEMORY_OR_REMOTE"
            )
            if hasattr(vstore, "enumerate_collection_points"):
                enum_res = vstore.enumerate_collection_points(
                    collection_name, workspace_id=norm_ws, with_vectors=True
                )
            else:
                enum_res = {"points": [], "enumerated_count": 0, "expected_count": -1, "complete": False, "error": "enumeration_unsupported"}

        enum_complete = bool(enum_res.get("complete", False))
        points = enum_res.get("points") or []

        manifest_id = f"rec-{uuid.uuid4().hex[:12]}"
        audit_ts = datetime.now(dt_tz.utc).isoformat()
        src_snap = snapshot_id or ("LIVE_STORAGE" if sqlite_path is None else str(sqlite_path))

        pts_by_id: Dict[str, Dict[str, Any]] = {}
        pts_by_doc_txt: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
        chunks_by_doc_txt: Dict[Tuple[str, str], List[str]] = defaultdict(list)
        chunks_by_vid: Dict[str, List[str]] = defaultdict(list)

        for cid, chk in chunks.items():
            chunks_by_doc_txt[(chk["document_id"], chk["text_prefix_sha"])].append(cid)
            if chk["vector_id"]:
                chunks_by_vid[chk["vector_id"]].append(cid)

        for pt in points:
            pid = normalize_uuid_str(pt.get("id"))
            pl = pt.get("payload") or {}
            pl_doc = normalize_uuid_str(pl.get("document_id"))
            pts_by_id[pid] = pt
            txt_sha = _text_prefix_sha(str(pl.get("text") or ""))
            if pl_doc:
                pts_by_doc_txt[(pl_doc, txt_sha)].append(pt)

        # Track point IDs accounted for during DB chunk matching
        accounted_point_ids = set()
        entries: List[Dict[str, Any]] = []
        action_counts = Counter({
            ACTION_CANONICAL_VALID: 0,
            ACTION_REKEY_CANDIDATE: 0,
            ACTION_REEMBED_REQUIRED: 0,
            ACTION_ORPHAN_CANDIDATE: 0,
            ACTION_QUARANTINE_CANDIDATE: 0,
            ACTION_AMBIGUOUS: 0,
            ACTION_EXCLUDED: 0,
            ACTION_HELD_NON_SEARCHABLE: 0,
            ACTION_MANUAL_REVIEW: 0,
        })

        provenance_counts = Counter({t: 0 for t in ALL_PROVENANCE_TIERS})

        def _add_entry(
            *,
            doc_id: str,
            ws_id: str,
            chunk_id: str,
            old_vid: str,
            target_vid: str,
            action: str,
            content_hash: str,
            emb_fp: str,
            confidence: float,
            evidence: str,
            risk: str,
            required_approval: bool,
            validation_status: str,
        ) -> None:
            action_counts[action] += 1
            pt_ref = pts_by_id.get(old_vid) if old_vid else None
            if pt_ref:
                prov_info = classify_point_provenance(
                    pt_ref.get("payload") or {},
                    pt_ref.get("vector"),
                    expected_fingerprint=expected_fingerprint,
                    expected_dim=expected_dim,
                )
            else:
                prov_info = {
                    "provenance_tier": PROVENANCE_UNKNOWN,
                    "cryptographic_encoder_verified": False,
                }
            prov_tier = prov_info["provenance_tier"]
            provenance_counts[prov_tier] += 1
            if action == ACTION_CANONICAL_VALID and not include_valid_entries:
                return
            entries.append({
                "manifest_id": manifest_id,
                "audit_timestamp": audit_ts,
                "source_snapshot_identifier": src_snap,
                "db_hash": db_hash,
                "qdrant_snapshot_identifier": q_hash,
                "canonical_document_id": doc_id,
                "workspace_id": ws_id,
                "canonical_chunk_id": chunk_id,
                "old_vector_id": old_vid,
                "proposed_target_vector_id": target_vid,
                "proposed_action": action,
                "content_hash": content_hash,
                "embedding_fingerprint": emb_fp or "UNKNOWN",
                "embedding_provenance": prov_tier,
                "cryptographic_encoder_verified": bool(prov_info["cryptographic_encoder_verified"]),
                "mapping_confidence": round(confidence, 4),
                "evidence": evidence,
                "risk": risk,
                "required_approval": required_approval,
                "validation_status": validation_status,
            })

        # 1. Classify every DB chunk via authoritative eligibility policy
        for cid, chk in chunks.items():
            did = chk["document_id"]
            wid = chk["workspace_id"]
            c_vid = chk["vector_id"]
            elig = classify_chunk_eligibility(
                chunk_id=cid,
                doc_id=did,
                workspace_id=wid,
                chunk_level=chk["chunk_level"],
                text=("" if chk.get("text_empty") else "non_empty"),
                status=chk["doc_status"],
                governance_status=chk.get("doc_gov_status", ""),
                version_number=chk["version_number"],
            )

            if elig.fail_closed_block:
                pt_direct = pts_by_id.get(cid) or (pts_by_id.get(c_vid) if c_vid else None)
                p_id = normalize_uuid_str(pt_direct.get("id")) if pt_direct else ""
                if p_id:
                    accounted_point_ids.add(p_id)
                _add_entry(
                    doc_id=did, ws_id=wid, chunk_id=cid, old_vid=p_id, target_vid="",
                    action=ACTION_MANUAL_REVIEW, content_hash=chk["content_hash"],
                    emb_fp=str((pt_direct.get("payload") or {}).get("embedding_fingerprint") or "") if pt_direct else "",
                    confidence=0.2,
                    evidence=f"eligibility_fail_closed:{elig.category}:{elig.reason}",
                    risk="HIGH", required_approval=True, validation_status="ELIGIBILITY_MANUAL_REVIEW",
                )
                continue

            if not elig.requires_vector_index:
                pt_direct = pts_by_id.get(cid) or (pts_by_id.get(c_vid) if c_vid else None)
                if pt_direct:
                    p_id = normalize_uuid_str(pt_direct.get("id"))
                    accounted_point_ids.add(p_id)
                    _add_entry(
                        doc_id=did, ws_id=wid, chunk_id=cid, old_vid=p_id, target_vid="",
                        action=ACTION_QUARANTINE_CANDIDATE, content_hash=chk["content_hash"],
                        emb_fp=str((pt_direct.get("payload") or {}).get("embedding_fingerprint") or ""),
                        confidence=1.0, evidence=f"ineligible_chunk_indexed:{elig.category}:{elig.reason}",
                        risk="LOW", required_approval=True, validation_status="VERIFIED_INELIGIBLE",
                    )
                elif elig.is_intentionally_held:
                    _add_entry(
                        doc_id=did, ws_id=wid, chunk_id=cid, old_vid="", target_vid="",
                        action=ACTION_HELD_NON_SEARCHABLE, content_hash=chk["content_hash"],
                        emb_fp="", confidence=1.0,
                        evidence=f"intentionally_held:{elig.category}:{elig.reason}",
                        risk="NONE", required_approval=False, validation_status=f"HELD_{elig.category}",
                    )
                else:
                    _add_entry(
                        doc_id=did, ws_id=wid, chunk_id=cid, old_vid="", target_vid="",
                        action=ACTION_EXCLUDED, content_hash=chk["content_hash"],
                        emb_fp="", confidence=1.0,
                        evidence=f"legitimately_excluded:{elig.category}:{elig.reason}",
                        risk="NONE", required_approval=False, validation_status="EXCLUDED_OK",
                    )
                continue

            # Searchable DB chunk
            direct_pt = pts_by_id.get(cid)
            if direct_pt:
                accounted_point_ids.add(cid)
                pl = direct_pt.get("payload") or {}
                pl_cid = normalize_uuid_str(pl.get("chunk_id"))
                pl_doc = normalize_uuid_str(pl.get("document_id"))
                pl_ws = normalize_uuid_str(pl.get("workspace_id"))
                pl_ver = pl.get("document_version")
                pt_fp = str(pl.get("embedding_fingerprint") or "")
                vec_ok, vec_reason = _validate_vector_math(direct_pt.get("vector"), expected_dim=expected_dim)
                fp_ok = (not expected_fingerprint or not pt_fp or pt_fp == expected_fingerprint) and (not require_explicit_fingerprint or bool(pt_fp))
                ver_ok = (pl_ver is None) or (int(pl_ver) == chk["version_number"])
                if vec_ok and fp_ok and ver_ok and pl_cid == cid and c_vid == cid and pl_doc == did and pl_ws == wid:
                    _add_entry(
                        doc_id=did, ws_id=wid, chunk_id=cid, old_vid=cid, target_vid=cid,
                        action=ACTION_CANONICAL_VALID, content_hash=chk["content_hash"],
                        emb_fp=pt_fp, confidence=1.0, evidence="point_id==payload.chunk_id==db_chunk.id==db_vector_id",
                        risk="NONE", required_approval=False, validation_status="VALID",
                    )
                else:
                    _add_entry(
                        doc_id=did, ws_id=wid, chunk_id=cid, old_vid=cid, target_vid=cid,
                        action=ACTION_MANUAL_REVIEW, content_hash=chk["content_hash"],
                        emb_fp=pt_fp, confidence=0.5,
                        evidence=f"canonical_id_present_but_metadata_or_vec_drift:vec={vec_reason},fp_ok={fp_ok},pl_cid_match={pl_cid==cid},vid_match={c_vid==cid},ws_match={pl_ws==wid},ver_ok={ver_ok}",
                        risk="HIGH", required_approval=True, validation_status="FAILED_INVARIANT",
                    )
                continue

            # Candidate lookup for split-identity REKEY_CANDIDATE
            candidates = []
            if c_vid and c_vid in pts_by_id:
                candidates = [pts_by_id[c_vid]]
            else:
                candidates = pts_by_doc_txt.get((did, chk["text_prefix_sha"]), [])

            if not candidates:
                _add_entry(
                    doc_id=did, ws_id=wid, chunk_id=cid, old_vid=c_vid or "", target_vid=cid,
                    action=ACTION_REEMBED_REQUIRED, content_hash=chk["content_hash"],
                    emb_fp="", confidence=1.0 if enum_complete else 0.5,
                    evidence="no_matching_qdrant_point_found" + ("" if enum_complete else "_incomplete_enum"),
                    risk="LOW" if enum_complete else "HIGH", required_approval=True,
                    validation_status="MISSING_CONFIRMED" if enum_complete else "UNVERIFIED_ENUM",
                )
                continue

            if (
                len(candidates) > 1
                or len(chunks_by_doc_txt.get((did, chk["text_prefix_sha"]), [])) > 1
                or (c_vid and len(chunks_by_vid.get(c_vid, [])) > 1)
                or not enum_complete
            ):
                for cp in candidates:
                    accounted_point_ids.add(normalize_uuid_str(cp.get("id")))
                _add_entry(
                    doc_id=did, ws_id=wid, chunk_id=cid,
                    old_vid=normalize_uuid_str(candidates[0].get("id")), target_vid="",
                    action=ACTION_MANUAL_REVIEW, content_hash=chk["content_hash"],
                    emb_fp="", confidence=0.3,
                    evidence=f"ambiguous_mapping:cand_pts={len(candidates)},same_txt_chunks={len(chunks_by_doc_txt.get((did, chk['text_prefix_sha']), []))},enum_complete={enum_complete}",
                    risk="HIGH", required_approval=True, validation_status="AMBIGUOUS",
                )
                continue

            cand = candidates[0]
            old_pid = normalize_uuid_str(cand.get("id"))
            accounted_point_ids.add(old_pid)
            pl = cand.get("payload") or {}
            pl_doc = normalize_uuid_str(pl.get("document_id"))
            pl_ws = normalize_uuid_str(pl.get("workspace_id"))
            pl_ver = pl.get("document_version")
            pt_fp = str(pl.get("embedding_fingerprint") or "")
            pl_content_hash = str(pl.get("content_hash") or "").strip()
            pt_text_raw = str(pl.get("text") or "")
            pt_full_sha = _text_full_sha(pt_text_raw) if pt_text_raw else ""
            pt_txt_sha = _text_prefix_sha(pt_text_raw)
            vec_ok, vec_reason = _validate_vector_math(cand.get("vector"), expected_dim=expected_dim)

            prefix_ok = (pt_txt_sha == chk["text_prefix_sha"])
            exact_text_available = bool(
                pl_content_hash
                or (pt_text_raw and (len(pt_text_raw) != 300 or chk.get("text_len", 0) <= 300))
            )
            if pl_content_hash:
                txt_ok = (pl_content_hash == chk["content_hash"]) or (bool(pt_full_sha) and pt_full_sha == chk["text_full_sha"])
            elif exact_text_available:
                txt_ok = (pt_full_sha == chk["text_full_sha"])
            else:
                txt_ok = False
            ws_ok = (pl_ws == wid)
            doc_ok = (pl_doc == did)
            ver_ok = (pl_ver is not None and int(pl_ver) == chk["version_number"])
            fp_ok = (not expected_fingerprint or not pt_fp or pt_fp == expected_fingerprint) and (not require_explicit_fingerprint or bool(pt_fp))
            target_free = (cid not in pts_by_id)

            if txt_ok and ws_ok and doc_ok and ver_ok and vec_ok and fp_ok and target_free:
                _add_entry(
                    doc_id=did, ws_id=wid, chunk_id=cid, old_vid=old_pid, target_vid=cid,
                    action=ACTION_REKEY_CANDIDATE, content_hash=chk["content_hash"],
                    emb_fp=pt_fp, confidence=0.99 if pt_fp else 0.90,
                    evidence=f"1to1_split_id_verified:vector_id_match={c_vid==old_pid},full_content_sha_match=True,prefix_match={prefix_ok},fp={pt_fp or 'LEGACY_MISSING_FP'}",
                    risk="LOW" if pt_fp else "MEDIUM", required_approval=True,
                    validation_status="READY_FOR_REKEY",
                )
            elif not exact_text_available and prefix_ok and ws_ok and doc_ok and ver_ok and vec_ok and fp_ok and target_free:
                _add_entry(
                    doc_id=did, ws_id=wid, chunk_id=cid, old_vid=old_pid, target_vid=cid,
                    action=ACTION_MANUAL_REVIEW, content_hash=chk["content_hash"],
                    emb_fp=pt_fp, confidence=0.75,
                    evidence=f"payload_text_truncated_300_prefix_only:db_len={chk.get('text_len', 0)},prefix_match=True,no_payload_content_hash",
                    risk="MEDIUM", required_approval=True,
                    validation_status="EXACT_TEXT_UNVERIFIABLE_MANUAL_REVIEW",
                )
            elif expected_fingerprint and pt_fp and pt_fp != expected_fingerprint:
                _add_entry(
                    doc_id=did, ws_id=wid, chunk_id=cid, old_vid=old_pid, target_vid=cid,
                    action=ACTION_REEMBED_REQUIRED, content_hash=chk["content_hash"],
                    emb_fp=pt_fp, confidence=0.95,
                    evidence=f"incompatible_fingerprint:{pt_fp}!={expected_fingerprint}",
                    risk="MEDIUM", required_approval=True, validation_status="FINGERPRINT_MISMATCH",
                )
            else:
                _add_entry(
                    doc_id=did, ws_id=wid, chunk_id=cid, old_vid=old_pid, target_vid="",
                    action=ACTION_MANUAL_REVIEW, content_hash=chk["content_hash"],
                    emb_fp=pt_fp, confidence=0.4,
                    evidence=f"failed_rekey_precondition:txt={txt_ok},prefix={prefix_ok},exact_avail={exact_text_available},ws={ws_ok},doc={doc_ok},ver={ver_ok},vec={vec_reason},fp={fp_ok},target_free={target_free}",
                    risk="HIGH", required_approval=True, validation_status="MANUAL_REVIEW_REQUIRED",
                )

        # 2. Classify remaining unaccounted Qdrant points
        for pt in points:
            pid = normalize_uuid_str(pt.get("id"))
            if pid in accounted_point_ids:
                continue
            pl = pt.get("payload") or {}
            pl_doc = normalize_uuid_str(pl.get("document_id"))
            pl_ws = normalize_uuid_str(pl.get("workspace_id"))
            pt_fp = str(pl.get("embedding_fingerprint") or "")
            pt_sha = _text_prefix_sha(str(pl.get("text") or ""))

            if not enum_complete:
                _add_entry(
                    doc_id=pl_doc, ws_id=pl_ws, chunk_id=normalize_uuid_str(pl.get("chunk_id")),
                    old_vid=pid, target_vid="", action=ACTION_MANUAL_REVIEW,
                    content_hash=pt_sha, emb_fp=pt_fp, confidence=0.2,
                    evidence="enumeration_incomplete_cannot_confirm_orphan",
                    risk="HIGH", required_approval=True, validation_status="ENUMERATION_INCOMPLETE",
                )
            elif pl_doc not in docs:
                _add_entry(
                    doc_id=pl_doc or "<MISSING>", ws_id=pl_ws or "<MISSING>",
                    chunk_id=normalize_uuid_str(pl.get("chunk_id")),
                    old_vid=pid, target_vid="", action=ACTION_ORPHAN_CANDIDATE,
                    content_hash=pt_sha, emb_fp=pt_fp, confidence=0.98,
                    evidence="full_enum_verified_doc_absent_from_canonical_db",
                    risk="MEDIUM", required_approval=True, validation_status="ORPHAN_VERIFIED",
                )
            else:
                _add_entry(
                    doc_id=pl_doc, ws_id=pl_ws, chunk_id=normalize_uuid_str(pl.get("chunk_id")),
                    old_vid=pid, target_vid="", action=ACTION_ORPHAN_CANDIDATE,
                    content_hash=pt_sha, emb_fp=pt_fp, confidence=0.90,
                    evidence="stale_point_under_existing_doc_not_linked_to_any_db_chunk",
                    risk="MEDIUM", required_approval=True, validation_status="STALE_CHUNK_POINT",
                )

        return {
            "manifest_id": manifest_id,
            "audit_timestamp": audit_ts,
            "source_snapshot_identifier": src_snap,
            "db_hash": db_hash,
            "qdrant_snapshot_identifier": q_hash,
            "collection_name": collection_name,
            "workspace_scope": norm_ws or "ALL",
            "enumeration_complete": enum_complete,
            "enumeration_error": enum_res.get("error"),
            "db_chunks_evaluated": len(chunks),
            "qdrant_points_evaluated": len(points),
            "action_summary": dict(action_counts),
            "provenance_summary": dict(provenance_counts),
            "execution_supported": False,
            "entries": entries,
        }
