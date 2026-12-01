"""
Prompt 8.7 Vector Store Hardening, Identity-Aware Reconciliation, Recovery Manifest,
and Index Health Gate Regression Suite.

All tests execute strictly in isolated temporary Qdrant paths enforced by conftest.py
and assert_test_vector_store_isolated(). Zero mutations occur against live db.sqlite3
or live qdrant_storage.
"""

import hashlib
import math
import os
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, override_settings

from apps.identity.models import Organization, OrganizationMembership
from apps.ingestion.models import IngestionJob
from apps.ingestion.quality import DocumentQualityService, QualityAuditReport
from apps.knowledge.models import DocumentChunk
from apps.retrieval.cache import TenantSafeCacheService
from apps.retrieval.index_health import IndexHealthGate
from apps.retrieval.vector_store import (
    QdrantVectorStore,
    VectorIdentityError,
    VectorStoreIsolationError,
    _paths_overlap,
    assert_test_vector_store_isolated,
    get_protected_live_qdrant_paths,
    get_vector_store,
    validate_canonical_chunk_records,
)
from apps.sources.models import DocumentVersion, SourceDocument
from apps.sources.reconciliation import (
    INDEX_STATUS_CORRUPTED,
    INDEX_STATUS_DEGRADED,
    INDEX_STATUS_HEALTHY,
    INDEX_STATUS_INCOMPLETE,
    INDEX_STATUS_UNKNOWN,
    StoreReconciliationService,
)
from apps.sources.recovery_manifest import (
    ACTION_CANONICAL_VALID,
    ACTION_EXCLUDED,
    ACTION_MANUAL_REVIEW,
    ACTION_ORPHAN_CANDIDATE,
    ACTION_QUARANTINE_CANDIDATE,
    ACTION_REEMBED_REQUIRED,
    ACTION_REKEY_CANDIDATE,
    RecoveryManifestBuilder,
)
from apps.workspaces.models import Workspace, WorkspaceMembership


def _unit_vec(seed: int = 1, dim: int = 384):
    vec = [0.0] * dim
    vec[seed % dim] = 1.0
    vec[(seed + 13) % dim] = 0.25
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec]


def _sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _make_workspace_graph(suffix: str = "a"):
    org = Organization.objects.create(
        name=f"Org {suffix}",
        slug=f"org-{suffix}-{uuid.uuid4().hex[:6]}",
    )
    ws = Workspace.objects.create(
        organization=org,
        name=f"Workspace {suffix}",
        slug=f"ws-{suffix}-{uuid.uuid4().hex[:6]}",
    )
    user = User.objects.create_user(
        username=f"user_{suffix}_{uuid.uuid4().hex[:6]}",
        password="pw",
    )
    OrganizationMembership.objects.create(organization=org, user=user, role="owner")
    WorkspaceMembership.objects.create(workspace=ws, user=user, role="workspace_admin")
    return org, ws, user


def _create_doc_with_chunk(
    org,
    ws,
    user,
    *,
    title: str = "Policy Doc",
    doc_status: str = "ready",
    chunk_level: str = "standard",
    text: str = "Employee expense approval requires manager sign-off above $500.",
    chunk_id=None,
    vector_id: str | None = None,
    version_number: int = 1,
):
    doc = SourceDocument.objects.create(
        organization=org,
        workspace=ws,
        owner=user,
        title=title,
        original_filename=f"{uuid.uuid4().hex[:8]}.txt",
        mime_type="text/plain",
        file_size=len(text),
        file_hash=uuid.uuid4().hex * 2,
        file_obj=SimpleUploadedFile("doc.txt", text.encode("utf-8")),
        document_type="policy",
        status=doc_status,
        current_version_number=version_number,
    )
    dv = DocumentVersion.objects.create(
        document=doc,
        version_number=version_number,
        file_hash=doc.file_hash,
    )
    cid = chunk_id or uuid.uuid4()
    vid = str(cid) if vector_id is None else vector_id
    chunk = DocumentChunk.objects.create(
        id=cid,
        organization=org,
        workspace=ws,
        document=doc,
        document_version=dv,
        chunk_index=0,
        text=text,
        page_number=1,
        chunk_level=chunk_level,
        vector_id=vid,
        content_hash=_sha256_text(text),
        token_count=max(1, len(text.split())),
    )
    return doc, dv, chunk


def _canonical_payload(doc, chunk, *, fingerprint: str = "", **overrides):
    payload = {
        "chunk_id": str(chunk.id),
        "document_id": str(doc.id),
        "workspace_id": str(doc.workspace_id),
        "organization_id": str(doc.organization_id),
        "document_version": doc.current_version_number,
        "document_status": doc.status,
        "chunk_level": chunk.chunk_level,
        "content_hash": chunk.content_hash,
        "text": chunk.text,
        "embedding_fingerprint": fingerprint,
    }
    payload.update(overrides)
    return payload


@pytest.mark.django_db
class TestVectorStoreIsolationGuards:
    """Tests 1-3: Fail-closed test isolation against live/production Qdrant paths."""

    def test_01_conftest_automatically_isolates_qdrant_local_path(self):
        vstore = get_vector_store()
        assert vstore is not None
        protected = get_protected_live_qdrant_paths()
        active_path = Path(os.path.realpath(vstore._storage_path))
        for p in protected:
            assert not _paths_overlap(active_path, p), (
                f"Test Qdrant path {active_path} overlapped protected live path {p}"
            )
        assert_test_vector_store_isolated(active_path)

    def test_02_guard_blocks_production_path_subdir_and_parent_traversal(self):
        protected = get_protected_live_qdrant_paths()
        assert len(protected) >= 1
        live_qdrant = protected[0]

        with pytest.raises(VectorStoreIsolationError):
            assert_test_vector_store_isolated(live_qdrant)

        with pytest.raises(VectorStoreIsolationError):
            assert_test_vector_store_isolated(live_qdrant / "collection" / "lore_chunks")

        traversal_path = live_qdrant.parent / "_probe_tmp" / ".." / live_qdrant.name
        with pytest.raises(VectorStoreIsolationError):
            assert_test_vector_store_isolated(traversal_path)

        with pytest.raises(VectorStoreIsolationError):
            with override_settings(QDRANT_LOCAL_PATH=str(live_qdrant), QDRANT_URL=""):
                store = QdrantVectorStore()
                store._init_client()

    def test_03_guard_blocks_symlink_alias_and_remote_url_without_opt_in(self, tmp_path):
        protected = get_protected_live_qdrant_paths()
        live_qdrant = protected[0]

        # Remote QDRANT_URL must fail closed under pytest runtime unless explicitly opted in
        with pytest.raises(VectorStoreIsolationError):
            assert_test_vector_store_isolated(tmp_path / "ok", qdrant_url="http://prod-qdrant:6333")

        with pytest.raises(VectorStoreIsolationError):
            assert_test_vector_store_isolated("")

        # Symlink / realpath alias resolution check
        alias_path = tmp_path / "qdrant_alias"
        with patch("apps.retrieval.vector_store.os.path.realpath", return_value=str(live_qdrant)):
            with pytest.raises(VectorStoreIsolationError):
                assert_test_vector_store_isolated(alias_path)


@pytest.mark.django_db
class TestCanonicalIdentityAndLifecycle:
    """Tests 4-7: Canonical chunk-vector identity & refinement/reingestion safety."""

    def test_04_canonical_id_invariant_enforced_on_upsert(self):
        org, ws, user = _make_workspace_graph("id")
        doc, _, chunk = _create_doc_with_chunk(org, ws, user)
        vstore = get_vector_store()

        # Valid canonical upsert passes and roundtrips identically
        payload = _canonical_payload(doc, chunk)
        ok = vstore.upsert_canonical_chunks(
            "lore_chunks",
            [chunk],
            [_unit_vec(1)],
            [payload],
        )
        assert ok is True

        enum_res = vstore.enumerate_collection_points("lore_chunks", document_id=str(doc.id))
        assert enum_res["complete"] is True
        assert len(enum_res["points"]) == 1
        pt = enum_res["points"][0]
        assert pt["id"] == str(chunk.id)
        assert pt["payload"]["chunk_id"] == str(chunk.id)

        # Mismatched payload['chunk_id'] raises VectorIdentityError
        bad_payload = _canonical_payload(doc, chunk, chunk_id=str(uuid.uuid4()))
        with pytest.raises(VectorIdentityError):
            vstore.upsert_chunks(
                "lore_chunks",
                [_unit_vec(2)],
                [bad_payload],
                [str(chunk.id)],
                validate_canonical=True,
                chunks=[chunk],
            )

        # Duplicate point IDs in batch raises VectorIdentityError
        with pytest.raises(VectorIdentityError):
            validate_canonical_chunk_records(
                [str(chunk.id), str(chunk.id)],
                [payload, payload],
                chunks=[chunk, chunk],
            )

    def test_05_parent_chunk_rejected_from_vector_storage(self):
        org, ws, user = _make_workspace_graph("parent")
        doc, _, parent = _create_doc_with_chunk(
            org, ws, user, chunk_level="parent", vector_id=""
        )
        vstore = get_vector_store()
        payload = _canonical_payload(doc, parent)

        with pytest.raises(VectorIdentityError):
            vstore.upsert_canonical_chunks("lore_chunks", [parent], [_unit_vec(3)], [payload])

    def test_06_refinement_preserves_chunk_identity_and_cleans_obsolete_ids(self):
        org, ws, user = _make_workspace_graph("refine")
        doc, dv, chunk = _create_doc_with_chunk(org, ws, user, doc_status="ready")
        vstore = get_vector_store()

        # Pre-seed both the canonical chunk point and an obsolete pre-refinement stale vector ID
        stale_vec_id = str(uuid.uuid4())
        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(4), _unit_vec(5)],
            [
                _canonical_payload(doc, chunk),
                {
                    "chunk_id": stale_vec_id,
                    "document_id": str(doc.id),
                    "workspace_id": str(ws.id),
                    "organization_id": str(org.id),
                    "document_version": 1,
                },
            ],
            [str(chunk.id), stale_vec_id],
        )
        chunk.vector_id = stale_vec_id
        chunk.save(update_fields=["vector_id"])

        # Simulate quality refinement preserving high-signal chunk and purging obsolete vector IDs
        new_chunk = DocumentChunk.objects.create(
            organization=org,
            workspace=ws,
            document=doc,
            document_version=dv,
            chunk_index=1,
            text="Refined high-signal rule block.",
            page_number=1,
            chunk_level="standard",
            vector_id="",
            content_hash=_sha256_text("Refined high-signal rule block."),
        )
        DocumentChunk.objects.filter(id=chunk.id).delete()
        replaced = vstore.replace_document_chunks_safely(
            "lore_chunks",
            str(doc.id),
            [new_chunk],
            [_unit_vec(6)],
            [_canonical_payload(doc, new_chunk)],
        )
        assert replaced["upserted_count"] == 1
        assert replaced["deleted_obsolete_count"] == 2

        new_chunk.vector_id = str(new_chunk.id)
        new_chunk.save(update_fields=["vector_id"])

        enum_res = vstore.enumerate_collection_points("lore_chunks", document_id=str(doc.id))
        assert enum_res["complete"] is True
        point_ids = {p["id"] for p in enum_res["points"]}
        assert point_ids == {str(new_chunk.id)}
        assert stale_vec_id not in point_ids

    def test_07_reingestion_retry_is_idempotent_across_db_and_qdrant(self):
        org, ws, user = _make_workspace_graph("retry")
        doc, _, chunk = _create_doc_with_chunk(org, ws, user, doc_status="ready")
        vstore = get_vector_store()

        for seed in (10, 11):
            res = vstore.replace_document_chunks_safely(
                "lore_chunks",
                str(doc.id),
                [chunk],
                [_unit_vec(seed)],
                [_canonical_payload(doc, chunk)],
            )
            assert res["upserted_count"] == 1

        enum_res = vstore.enumerate_collection_points("lore_chunks", document_id=str(doc.id))
        assert enum_res["complete"] is True
        assert len(enum_res["points"]) == 1
        assert enum_res["points"][0]["id"] == str(chunk.id)
        assert enum_res["points"][0]["payload"]["chunk_id"] == str(chunk.id)


@pytest.mark.django_db
class TestIdentityAwareReconciliation:
    """Tests 8-17: Reconciliation checks without mutating storage."""

    def test_08_reconciliation_detects_split_identity(self):
        org, ws, user = _make_workspace_graph("split")
        legacy_vid = str(uuid.uuid4())
        doc, _, chunk = _create_doc_with_chunk(org, ws, user, vector_id=legacy_vid)
        vstore = get_vector_store()

        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(20)],
            [_canonical_payload(doc, chunk, chunk_id=legacy_vid)],
            [legacy_vid],
        )

        res = StoreReconciliationService.audit_readonly(workspace_id=str(ws.id))
        assert res["status"] == INDEX_STATUS_CORRUPTED
        assert res["identity_metrics"]["split_identity_count"] >= 1

    def test_09_reconciliation_detects_payload_chunk_id_mismatch(self):
        org, ws, user = _make_workspace_graph("plmis")
        doc, _, chunk = _create_doc_with_chunk(org, ws, user)
        vstore = get_vector_store()

        wrong_pl_cid = str(uuid.uuid4())
        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(21)],
            [_canonical_payload(doc, chunk, chunk_id=wrong_pl_cid)],
            [str(chunk.id)],
        )

        res = StoreReconciliationService.audit_readonly(workspace_id=str(ws.id))
        assert res["status"] == INDEX_STATUS_CORRUPTED
        assert res["identity_metrics"]["mismatched_point_payload_ids_count"] == 1

    def test_10_reconciliation_detects_missing_vector(self):
        org, ws, user = _make_workspace_graph("missing")
        doc, _, chunk = _create_doc_with_chunk(org, ws, user)
        res = StoreReconciliationService.audit_readonly(workspace_id=str(ws.id))
        assert res["status"] == INDEX_STATUS_INCOMPLETE
        assert res["identity_metrics"]["missing_vectors_count"] == 1
        assert res["healthy_documents"] == 0

    def test_11_reconciliation_detects_orphan_vector(self):
        org, ws, user = _make_workspace_graph("orphan")
        vstore = get_vector_store()
        orphan_id = str(uuid.uuid4())
        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(22)],
            [{
                "chunk_id": orphan_id,
                "document_id": str(uuid.uuid4()),
                "workspace_id": str(ws.id),
                "organization_id": str(org.id),
            }],
            [orphan_id],
        )

        res = StoreReconciliationService.audit_readonly(workspace_id=str(ws.id))
        assert res["status"] in {INDEX_STATUS_DEGRADED, INDEX_STATUS_CORRUPTED}
        assert res["identity_metrics"]["orphan_vectors_count"] == 1

    def test_12_reconciliation_detects_wrong_workspace(self):
        org_a, ws_a, user_a = _make_workspace_graph("wsa")
        _, ws_b, _ = _make_workspace_graph("wsb")
        doc, _, chunk = _create_doc_with_chunk(org_a, ws_a, user_a)
        vstore = get_vector_store()

        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(23)],
            [_canonical_payload(doc, chunk, workspace_id=str(ws_b.id))],
            [str(chunk.id)],
        )

        res = StoreReconciliationService.audit_readonly(workspace_id=str(ws_a.id))
        assert res["status"] == INDEX_STATUS_CORRUPTED
        assert res["identity_metrics"]["wrong_workspace_count"] >= 1

    def test_13_reconciliation_detects_wrong_document(self):
        org, ws, user = _make_workspace_graph("wdoc")
        doc, _, chunk = _create_doc_with_chunk(org, ws, user)
        vstore = get_vector_store()

        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(24)],
            [_canonical_payload(doc, chunk, document_id=str(uuid.uuid4()))],
            [str(chunk.id)],
        )

        res = StoreReconciliationService.audit_readonly(workspace_id=str(ws.id))
        assert res["status"] == INDEX_STATUS_CORRUPTED
        assert res["identity_metrics"]["wrong_document_count"] >= 1 or res["identity_metrics"]["missing_vectors_count"] >= 1

    def test_14_reconciliation_detects_wrong_version(self):
        org, ws, user = _make_workspace_graph("wver")
        doc, _, chunk = _create_doc_with_chunk(org, ws, user, version_number=2)
        vstore = get_vector_store()

        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(25)],
            [_canonical_payload(doc, chunk, document_version=1)],
            [str(chunk.id)],
        )

        res = StoreReconciliationService.audit_readonly(workspace_id=str(ws.id))
        assert res["status"] == INDEX_STATUS_CORRUPTED
        assert res["identity_metrics"]["wrong_version_count"] == 1

    def test_15_reconciliation_detects_embedding_fingerprint_mismatch(self):
        org, ws, user = _make_workspace_graph("fp")
        doc, _, chunk = _create_doc_with_chunk(org, ws, user)
        vstore = get_vector_store()

        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(26)],
            [_canonical_payload(doc, chunk, fingerprint="stale-embed-model-v0")],
            [str(chunk.id)],
        )

        res = StoreReconciliationService.audit_readonly(
            workspace_id=str(ws.id),
            expected_fingerprint="active-embed-model-v2",
        )
        assert res["status"] == INDEX_STATUS_CORRUPTED
        assert res["identity_metrics"]["wrong_embedding_fingerprint_count"] == 1

    def test_16_reconciliation_detects_parent_chunk_vector_violation(self):
        org, ws, user = _make_workspace_graph("parentviol")
        doc, _, parent = _create_doc_with_chunk(
            org, ws, user, chunk_level="parent", vector_id=str(uuid.uuid4())
        )
        vstore = get_vector_store()
        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(27)],
            [_canonical_payload(doc, parent)],
            [str(parent.id)],
        )

        res = StoreReconciliationService.audit_readonly(workspace_id=str(ws.id))
        assert res["status"] == INDEX_STATUS_CORRUPTED
        assert res["identity_metrics"]["parent_vector_violations_count"] >= 1

    def test_17_reconciliation_fails_closed_on_incomplete_qdrant_pagination(self):
        org, ws, user = _make_workspace_graph("incomp")
        doc, _, chunk = _create_doc_with_chunk(org, ws, user)
        vstore = get_vector_store()
        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(28)],
            [_canonical_payload(doc, chunk)],
            [str(chunk.id)],
        )

        incomplete_payload = {
            "complete": False,
            "points": [],
            "enumerated_count": 0,
            "expected_count": 1,
            "error": "truncated_scroll_page",
        }
        with patch.object(vstore, "enumerate_collection_points", return_value=incomplete_payload):
            res = StoreReconciliationService.audit_readonly(workspace_id=str(ws.id))
            assert res["enumeration_complete"] is False
            assert res["status"] == INDEX_STATUS_UNKNOWN
            assert res["status"] != INDEX_STATUS_HEALTHY

            gate = IndexHealthGate.evaluate(workspace_id=str(ws.id))
            assert gate["ready_for_serving"] is False
            assert gate["status"] == INDEX_STATUS_UNKNOWN
            assert any(b["code"] == "ENUMERATION_INCOMPLETE" for b in gate["blocks"])


@pytest.mark.django_db
class TestRecoveryManifestAndHealthGates:
    """Tests 18-24: Read-only manifest builder, IndexHealthGate, lifecycle purge & tenant checks."""

    def test_18_recovery_manifest_maps_legacy_split_id_chunks_safely(self):
        org, ws, user = _make_workspace_graph("manifest_rekey")
        legacy_vid = str(uuid.uuid4())
        doc, _, chunk = _create_doc_with_chunk(org, ws, user, vector_id=legacy_vid)
        vstore = get_vector_store()
        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(30)],
            [_canonical_payload(doc, chunk, chunk_id=legacy_vid, fingerprint="fp-1")],
            [legacy_vid],
        )

        manifest = RecoveryManifestBuilder.build_manifest(
            workspace_id=str(ws.id),
            expected_fingerprint="fp-1",
            snapshot_id="test-snap-rekey",
        )
        assert manifest["execution_supported"] is False
        assert manifest["source_snapshot_identifier"] == "test-snap-rekey"
        assert manifest["enumeration_complete"] is True
        assert manifest["action_summary"][ACTION_REKEY_CANDIDATE] == 1

        entry = next(e for e in manifest["entries"] if e["proposed_action"] == ACTION_REKEY_CANDIDATE)
        assert entry["canonical_chunk_id"] == str(chunk.id)
        assert entry["old_vector_id"] == legacy_vid
        assert entry["proposed_target_vector_id"] == str(chunk.id)
        assert "raw_text" not in entry

    def test_19_recovery_manifest_flags_ambiguous_collisions_and_excludes_pending_review(self):
        org, ws, user = _make_workspace_graph("manifest_amb")
        shared_vid = str(uuid.uuid4())
        doc, dv, chunk1 = _create_doc_with_chunk(
            org, ws, user, doc_status="ready", vector_id=shared_vid, text="Chunk one text"
        )
        chunk2 = DocumentChunk.objects.create(
            organization=org,
            workspace=ws,
            document=doc,
            document_version=dv,
            chunk_index=1,
            text="Chunk two colliding on legacy vid",
            page_number=1,
            chunk_level="standard",
            vector_id=shared_vid,
            content_hash=_sha256_text("Chunk two colliding on legacy vid"),
        )
        doc_pending, _, pending_chunk = _create_doc_with_chunk(
            org, ws, user, doc_status="pending_review", vector_id=""
        )

        vstore = get_vector_store()
        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(31)],
            [_canonical_payload(doc, chunk1, chunk_id=shared_vid, fingerprint="fp-1")],
            [shared_vid],
        )

        manifest = RecoveryManifestBuilder.build_manifest(
            workspace_id=str(ws.id),
            expected_fingerprint="fp-1",
        )
        assert manifest["action_summary"][ACTION_MANUAL_REVIEW] >= 2
        assert manifest["action_summary"][ACTION_EXCLUDED] == 1
        excluded_entry = next(e for e in manifest["entries"] if e["canonical_chunk_id"] == str(pending_chunk.id))
        assert excluded_entry["proposed_action"] == ACTION_EXCLUDED

    def test_20_recovery_manifest_blocks_blind_orphan_deletion(self):
        org, ws, user = _make_workspace_graph("manifest_orphan")
        vstore = get_vector_store()
        orphan_id = str(uuid.uuid4())
        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(32)],
            [{
                "chunk_id": orphan_id,
                "document_id": str(uuid.uuid4()),
                "workspace_id": str(ws.id),
                "organization_id": str(org.id),
            }],
            [orphan_id],
        )

        manifest_ok = RecoveryManifestBuilder.build_manifest(workspace_id=str(ws.id))
        assert manifest_ok["execution_supported"] is False
        assert manifest_ok["action_summary"][ACTION_ORPHAN_CANDIDATE] == 1

        # When enumeration is incomplete, point is NEVER classified ORPHAN_CANDIDATE for deletion
        with patch.object(
            vstore,
            "enumerate_collection_points",
            return_value={
                "complete": False,
                "points": [{"id": orphan_id, "payload": {"chunk_id": orphan_id, "document_id": str(uuid.uuid4()), "workspace_id": str(ws.id)}, "vector": None}],
                "enumerated_count": 1,
                "expected_count": 5,
                "error": "partial",
            },
        ):
            manifest_partial = RecoveryManifestBuilder.build_manifest(workspace_id=str(ws.id))
            assert manifest_partial["enumeration_complete"] is False
            assert manifest_partial["action_summary"][ACTION_ORPHAN_CANDIDATE] == 0
            assert manifest_partial["action_summary"][ACTION_MANUAL_REVIEW] >= 1

    def test_21_index_health_gate_blocks_corrupted_collection_and_readiness_returns_503(self):
        org, ws, user = _make_workspace_graph("gate_bad")
        legacy_vid = str(uuid.uuid4())
        doc, _, chunk = _create_doc_with_chunk(org, ws, user, vector_id=legacy_vid)
        vstore = get_vector_store()
        vstore.upsert_chunks(
            "lore_chunks",
            [_unit_vec(40)],
            [_canonical_payload(doc, chunk, chunk_id=legacy_vid)],
            [legacy_vid],
        )

        gate = IndexHealthGate.evaluate(workspace_id=str(ws.id))
        assert gate["ready_for_serving"] is False
        assert gate["status"] == INDEX_STATUS_CORRUPTED
        assert any(b["code"] == "SPLIT_CHUNK_VECTOR_IDENTITY" for b in gate["blocks"])

        from rest_framework.test import APIRequestFactory
        from lore_enterprise.urls import readiness_check

        factory = APIRequestFactory()
        resp = readiness_check(factory.get("/api/v1/health/ready/"))
        assert resp.status_code == 503
        data = resp.data
        assert data["status"] == "corrupted"
        assert data["index_health"]["status"] == INDEX_STATUS_CORRUPTED
        assert data["index_health"]["ready_for_serving"] is False

    def test_22_index_health_gate_passes_clean_isolated_collection(self):
        org, ws, user = _make_workspace_graph("gate_ok")
        doc, _, chunk = _create_doc_with_chunk(org, ws, user, doc_status="ready")
        # Pending review doc + parent chunk without vectors must be safely ignored
        _, _, parent = _create_doc_with_chunk(
            org, ws, user, doc_status="ready", chunk_level="parent", vector_id=""
        )
        _create_doc_with_chunk(org, ws, user, doc_status="pending_review", vector_id="")

        vstore = get_vector_store()
        vstore.upsert_canonical_chunks(
            "lore_chunks",
            [chunk],
            [_unit_vec(41)],
            [_canonical_payload(doc, chunk)],
        )

        gate = IndexHealthGate.evaluate(workspace_id=str(ws.id))
        assert gate["ready_for_serving"] is True
        assert gate["status"] == INDEX_STATUS_HEALTHY
        assert gate["blocks"] == []

    def test_23_delete_verified_and_plan_purge_and_execute_purge_dry_run(self):
        org, ws, user = _make_workspace_graph("purge")
        _, ws_other, user_other = _make_workspace_graph("purge_other")
        doc, _, chunk = _create_doc_with_chunk(org, ws, user, doc_status="ready")
        doc_other, _, chunk_other = _create_doc_with_chunk(org, ws_other, user_other, doc_status="ready")
        vstore = get_vector_store()

        vstore.upsert_canonical_chunks(
            "lore_chunks",
            [chunk, chunk_other],
            [_unit_vec(42), _unit_vec(43)],
            [_canonical_payload(doc, chunk), _canonical_payload(doc_other, chunk_other)],
        )

        # Workspace mismatch check blocks accidental deletion
        with pytest.raises(VectorIdentityError):
            vstore.delete_verified(
                "lore_chunks",
                document_id=str(doc.id),
                expected_doc_workspace_id=str(ws_other.id),
            )

        plan = vstore.plan_purge("lore_chunks", workspace_id=str(ws.id))
        assert plan["enumeration_complete"] is True
        assert plan["target_point_count"] == 1
        assert plan["target_point_ids"] == [str(chunk.id)]

        dry_res = vstore.execute_purge("lore_chunks", workspace_id=str(ws.id), dry_run=True)
        assert dry_res["dry_run"] is True
        assert "deletion_result" not in dry_res
        assert vstore.count_document_chunks("lore_chunks", str(doc.id)) == 1

        exec_res = vstore.execute_purge("lore_chunks", workspace_id=str(ws.id), dry_run=False)
        assert exec_res["deletion_result"]["verified"] is True
        assert vstore.count_document_chunks("lore_chunks", str(doc.id)) == 0
        # Other workspace remains completely untouched
        assert vstore.count_document_chunks("lore_chunks", str(doc_other.id)) == 1

    def test_24_prompt8_cache_tenant_isolation_and_auth_preserved(self):
        cache.clear()
        org_a, ws_a, user_a = _make_workspace_graph("sec_a")
        org_b, ws_b, user_b = _make_workspace_graph("sec_b")

        key_a = TenantSafeCacheService.make_cache_key(
            organization_id=str(org_a.id),
            workspace_id=str(ws_a.id),
            user_role="admin",
            query="vacation policy",
            collection_id="col-1",
            user_id=str(user_a.id),
        )
        key_b = TenantSafeCacheService.make_cache_key(
            organization_id=str(org_b.id),
            workspace_id=str(ws_b.id),
            user_role="admin",
            query="vacation policy",
            collection_id="col-1",
            user_id=str(user_b.id),
        )
        assert key_a != key_b

        ok = TenantSafeCacheService.set(
            organization_id=str(org_a.id),
            workspace_id=str(ws_a.id),
            user_role="admin",
            query="vacation policy",
            envelope={"answer": "org_a_secret"},
            collection_id="col-1",
            user_id=str(user_a.id),
        )
        assert ok is True
        assert TenantSafeCacheService.get(
            organization_id=str(org_a.id),
            workspace_id=str(ws_a.id),
            user_role="admin",
            query="vacation policy",
            collection_id="col-1",
            user_id=str(user_a.id),
        ) == {"answer": "org_a_secret"}
        assert TenantSafeCacheService.get(
            organization_id=str(org_b.id),
            workspace_id=str(ws_b.id),
            user_role="admin",
            query="vacation policy",
            collection_id="col-1",
            user_id=str(user_b.id),
        ) is None
