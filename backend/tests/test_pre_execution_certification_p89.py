"""
Prompt 8.9 Pre-Execution Certification Tests:
- Phase 2: Fail-closed Enterprise Readiness & Telemetry Consumers
- Phase 3: Authoritative 10-State Searchable-Eligibility Policy & Reconciliation
- Phase 5: RecoveryTransactionStateMachine & Sequential Approval Checkpoints A..E
- Phase 6: Bounded nDCG [0, 1] & Evidence-Sufficiency Abstention Methodology
"""

import uuid
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIRequestFactory

from apps.governance.telemetry import TelemetryService
from apps.identity.models import Organization, OrganizationMembership
from apps.knowledge.models import DocumentChunk
from apps.retrieval.benchmark_metrics import (
    assess_abstention_sufficiency,
    compute_dcg_at_k,
    compute_ndcg_at_k,
    evaluate_document_or_chunk_ndcg,
)
from apps.retrieval.index_health import IndexHealthGate
from apps.retrieval.vector_store import get_vector_store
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
from apps.sources.models import DocumentVersion, SourceDocument
from apps.sources.reconciliation import (
    INDEX_STATUS_CORRUPTED,
    INDEX_STATUS_DEGRADED,
    INDEX_STATUS_HEALTHY,
    INDEX_STATUS_INCOMPLETE,
    INDEX_STATUS_UNKNOWN,
    StoreReconciliationService,
)
from apps.sources.recovery_planner import (
    APPROVAL_A,
    APPROVAL_B,
    APPROVAL_C,
    APPROVAL_D,
    APPROVAL_E,
    OP_STATE_OLD_POINT_REMOVAL_APPROVED,
    OP_STATE_OLD_POINT_REMOVED,
    OP_STATE_PENDING,
    OP_STATE_READBACK_VERIFIED,
    OP_STATE_RECONCILED,
    OP_STATE_UPSERTED,
    OP_STATE_VALIDATED,
    ApprovalCheckpointRegistry,
    ApprovalRequiredError,
    RecoveryOperationRecord,
    RecoveryTransitionError,
    make_stable_operation_id,
)
from apps.workspaces.models import Workspace, WorkspaceMembership
from lore_enterprise.urls import readiness_check


def _unit_vec(seed: int = 1, dim: int = 384):
    import math
    v = [0.0] * dim
    v[seed % dim] = 1.0
    v[(seed + 5) % dim] = 0.2
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


def _make_ws(name="cert"):
    org = Organization.objects.create(name=f"Org {name}", slug=f"org-{name}-{uuid.uuid4().hex[:6]}")
    ws = Workspace.objects.create(organization=org, name=f"WS {name}", slug=f"ws-{name}-{uuid.uuid4().hex[:6]}")
    user = User.objects.create_user(username=f"u_{name}_{uuid.uuid4().hex[:6]}", password="pw")
    OrganizationMembership.objects.create(organization=org, user=user, role="owner")
    WorkspaceMembership.objects.create(workspace=ws, user=user, role="workspace_admin")
    return org, ws, user


def _make_doc_chunk(org, ws, user, *, status="ready", gov_status="", level="standard", text="Valid policy text."):
    doc = SourceDocument.objects.create(
        organization=org,
        workspace=ws,
        owner=user,
        title=f"Doc {status}/{gov_status}",
        original_filename=f"{uuid.uuid4().hex[:6]}.txt",
        mime_type="text/plain",
        file_size=max(1, len(text)),
        file_hash=uuid.uuid4().hex * 2,
        file_obj=SimpleUploadedFile("d.txt", (text or "x").encode("utf-8")),
        document_type="policy",
        status=status,
        governance_status=gov_status,
        current_version_number=1,
    )
    dv = DocumentVersion.objects.create(document=doc, version_number=1, file_hash=doc.file_hash)
    chk = DocumentChunk.objects.create(
        organization=org,
        workspace=ws,
        document=doc,
        document_version=dv,
        chunk_index=0,
        text=text,
        page_number=1,
        chunk_level=level,
        vector_id="",
    )
    return doc, dv, chk


class TestEligibilityPolicy:
    """Phase 3: Single authoritative 10-state searchable-eligibility policy."""

    def test_all_10_eligibility_states_distinguished(self):
        did = str(uuid.uuid4())
        wid = str(uuid.uuid4())
        cid = str(uuid.uuid4())

        assert classify_document_eligibility(doc_id=did, workspace_id=wid, status="ready", governance_status="").category == ELIGIBILITY_SEARCHABLE_INDEXABLE
        assert classify_document_eligibility(doc_id=did, workspace_id=wid, status="approved", governance_status="approved").category == ELIGIBILITY_SEARCHABLE_INDEXABLE
        assert classify_document_eligibility(doc_id=did, workspace_id=wid, status="draft", governance_status="draft").category == ELIGIBILITY_DRAFT
        assert classify_document_eligibility(doc_id=did, workspace_id=wid, status="ready", governance_status="needs_review").category == ELIGIBILITY_NEEDS_REVIEW
        assert classify_document_eligibility(doc_id=did, workspace_id=wid, status="pending_review", governance_status="pending_review").category == ELIGIBILITY_PENDING_REVIEW
        assert classify_document_eligibility(doc_id=did, workspace_id=wid, status="archived", governance_status="archived").category == ELIGIBILITY_ARCHIVED
        assert classify_document_eligibility(doc_id=did, workspace_id=wid, status="superseded", governance_status="superseded").category == ELIGIBILITY_SUPERSEDED
        assert classify_document_eligibility(doc_id=did, workspace_id=wid, status="future-effective", governance_status="future-effective").category == ELIGIBILITY_FUTURE_EFFECTIVE
        assert classify_document_eligibility(doc_id=did, workspace_id=wid, status="quarantined", governance_status="").category == ELIGIBILITY_EXPLICITLY_EXCLUDED
        assert classify_document_eligibility(doc_id="bad-uuid", workspace_id=wid, status="ready").category == ELIGIBILITY_INVALID_METADATA
        # Unknown status MUST fail closed to MANUAL_REVIEW
        unk = classify_document_eligibility(doc_id=did, workspace_id=wid, status="unrecognized_state")
        assert unk.category == ELIGIBILITY_MANUAL_REVIEW
        assert unk.fail_closed_block is True
        assert unk.requires_vector_index is False

        # Empty text chunk on searchable doc -> INVALID_METADATA fail closed
        empty_chk = classify_chunk_eligibility(
            chunk_id=cid, doc_id=did, workspace_id=wid, chunk_level="standard", text="   ", status="ready"
        )
        assert empty_chk.category == ELIGIBILITY_INVALID_METADATA
        assert empty_chk.fail_closed_block is True


@pytest.mark.django_db
class TestReconciliationAndHealthGateFailClosed:
    """Phases 2 & 3: Reconciliation separation + fail-closed readiness & telemetry."""

    def test_reconciliation_holds_draft_and_needs_review_separately_and_fails_unknown(self):
        org, ws, user = _make_ws("elig")
        doc_ready, _, chk_ready = _make_doc_chunk(org, ws, user, status="ready", gov_status="approved")
        _make_doc_chunk(org, ws, user, status="draft", gov_status="draft")
        _make_doc_chunk(org, ws, user, status="ready", gov_status="needs_review")
        _make_doc_chunk(org, ws, user, status="pending_review", gov_status="pending_review")

        vstore = get_vector_store()
        vstore.upsert_canonical_chunks(
            "lore_chunks",
            [chk_ready],
            [_unit_vec(1)],
            [{
                "chunk_id": str(chk_ready.id),
                "document_id": str(doc_ready.id),
                "workspace_id": str(ws.id),
                "organization_id": str(org.id),
                "document_version": 1,
                "text": chk_ready.text,
            }],
        )
        chk_ready.vector_id = str(chk_ready.id)
        chk_ready.save(update_fields=["vector_id"])

        audit = StoreReconciliationService.audit_readonly(workspace_id=str(ws.id))
        assert audit["status"] == INDEX_STATUS_HEALTHY
        assert audit["identity_metrics"]["missing_vectors_count"] == 0
        assert audit["held_breakdown"]["DRAFT"] == 1
        assert audit["held_breakdown"]["NEEDS_REVIEW"] == 1
        assert audit["excluded_breakdown"]["PENDING_REVIEW"] == 1

        # Unknown governance state MUST fail closed as CORRUPTED
        _make_doc_chunk(org, ws, user, status="shadow_mystery_status", gov_status="shadow_mystery_status")
        audit_unk = StoreReconciliationService.audit_readonly(workspace_id=str(ws.id))
        assert audit_unk["status"] == INDEX_STATUS_CORRUPTED
        assert audit_unk["identity_metrics"]["unknown_governance_count"] >= 1

    def test_enterprise_readiness_policy_matrix_and_consumers(self):
        assert IndexHealthGate.is_enterprise_ready({"status": INDEX_STATUS_HEALTHY, "ready_for_serving": True})[0] is True
        assert IndexHealthGate.is_enterprise_ready({"status": INDEX_STATUS_DEGRADED, "ready_for_serving": False})[0] is False
        assert IndexHealthGate.is_enterprise_ready({"status": INDEX_STATUS_DEGRADED, "ready_for_serving": False}, allow_degraded_exception=True)[0] is True
        assert IndexHealthGate.is_enterprise_ready({"status": INDEX_STATUS_CORRUPTED, "ready_for_serving": False})[0] is False
        assert IndexHealthGate.is_enterprise_ready({"status": INDEX_STATUS_INCOMPLETE, "ready_for_serving": False})[0] is False
        assert IndexHealthGate.is_enterprise_ready({"status": INDEX_STATUS_UNKNOWN, "ready_for_serving": False})[0] is False
        assert IndexHealthGate.is_enterprise_ready(None)[0] is False

        factory = APIRequestFactory()
        for bad_status in (INDEX_STATUS_INCOMPLETE, INDEX_STATUS_CORRUPTED, INDEX_STATUS_UNKNOWN, INDEX_STATUS_DEGRADED):
            fake_report = {"status": bad_status, "ready_for_serving": False, "blocks": [{"code": bad_status, "severity": "P0", "message": "blocked"}]}
            with patch.object(IndexHealthGate, "evaluate", return_value=fake_report):
                resp = readiness_check(factory.get("/api/v1/health/ready/"))
                assert resp.status_code == 503
                assert resp.data["enterprise_ready"] is False

                snap = TelemetryService.get_telemetry_snapshot()
                assert snap["enterprise_ready"] is False
                assert snap["slo_compliance"]["status"] != "HEALTHY"

        # Health evaluation exception MUST fail closed (503, UNKNOWN)
        with patch.object(IndexHealthGate, "evaluate", side_effect=RuntimeError("boom")):
            resp = readiness_check(factory.get("/api/v1/health/ready/"))
            assert resp.status_code == 503
            assert resp.data["enterprise_ready"] is False
            assert resp.data["index_health"]["status"] == INDEX_STATUS_UNKNOWN


class TestRecoveryStateMachineAndApprovalCheckpoints:
    """Phase 5 & 8: Crash-safe transition order and sequential Approval A..E stops."""

    def test_state_machine_enforces_readback_before_delete_and_rejects_illegal_hops(self):
        op_id = make_stable_operation_id(
            snapshot_id="snap-1",
            op_type="REKEY_EXACT",
            source_point_id="old-1",
            target_canonical_id="new-1",
            content_hash="abc",
        )
        op = RecoveryOperationRecord(
            operation_id=op_id,
            op_type="REKEY_EXACT",
            source_point_id="old-1",
            target_canonical_id="new-1",
            workspace_id="ws-1",
            document_id="doc-1",
            chunk_id="new-1",
            content_hash="abc",
            vector_fingerprint="fp-326e0d894de5e89d",
        )
        assert op.status == OP_STATE_PENDING

        # Refuses direct jump to OLD_POINT_REMOVED before READBACK_VERIFIED + approval
        with pytest.raises(RecoveryTransitionError):
            op.transition(OP_STATE_OLD_POINT_REMOVED)

        op.transition(OP_STATE_VALIDATED)
        with pytest.raises(RecoveryTransitionError):
            op.transition(OP_STATE_OLD_POINT_REMOVAL_APPROVED)

        op.transition(OP_STATE_UPSERTED)
        op.transition(OP_STATE_READBACK_VERIFIED)
        op.transition(OP_STATE_OLD_POINT_REMOVAL_APPROVED)
        op.transition(OP_STATE_OLD_POINT_REMOVED)
        op.transition(OP_STATE_RECONCILED)
        assert len(op.history) == 6

    def test_approval_registry_blocks_out_of_order_and_hash_mismatch(self):
        reg = ApprovalCheckpointRegistry(expected_manifest_sha256="sha-expected")
        with pytest.raises(ApprovalRequiredError):
            reg.require(APPROVAL_A)

        with pytest.raises(ApprovalRequiredError):
            reg.grant(APPROVAL_B, approver="ops", manifest_sha256="sha-expected")

        with pytest.raises(ApprovalRequiredError):
            reg.grant(APPROVAL_A, approver="ops", manifest_sha256="wrong-sha")

        reg.grant(APPROVAL_A, approver="ops-1", manifest_sha256="sha-expected")
        reg.grant(APPROVAL_B, approver="ops-1", manifest_sha256="sha-expected")
        reg.grant(APPROVAL_C, approver="ops-1", manifest_sha256="sha-expected")
        reg.grant(APPROVAL_D, approver="ops-1", manifest_sha256="sha-expected")
        reg.grant(APPROVAL_E, approver="ops-1", manifest_sha256="sha-expected")
        assert all(v["approved"] is True for v in reg.summary().values())


class TestBenchmarkMetricsMethodology:
    """Phase 6: nDCG bounds [0, 1], edge cases, and abstention sufficiency."""

    def test_ndcg_edge_cases_empty_ties_duplicates_and_boundaries(self):
        # Empty relevance -> 0.0
        assert compute_ndcg_at_k([], {"a": 1.0}, k=10) == 0.0
        assert compute_ndcg_at_k(["x"], {}, k=10) == 0.0
        assert compute_dcg_at_k([1.0], k=0) == 0.0

        # Duplicate chunk/doc IDs MUST NOT push nDCG above 1.0
        dup_items = [
            {"chunk_id": "c1", "document_id": "d1"},
            {"chunk_id": "c1", "document_id": "d1"},
            {"chunk_id": "c2", "document_id": "d1"},
            {"chunk_id": "c3", "document_id": "d1"},
        ]
        ndcg = evaluate_document_or_chunk_ndcg(
            dup_items,
            expected_chunk_ids=["c1"],
            expected_doc_ids=["d1"],
            k=10,
        )
        assert 0.0 <= ndcg < 1.0
        ndcg_clean = evaluate_document_or_chunk_ndcg(
            [{"chunk_id": "c1", "document_id": "d1"}, {"chunk_id": "c2", "document_id": "d1"}],
            expected_chunk_ids=["c1"],
            expected_doc_ids=["d1"],
            k=10,
        )
        assert ndcg_clean == 1.0

        # Ties / graded relevances bounded at <= 1.0 across k=1,5,10
        for k in (1, 5, 10):
            val = compute_ndcg_at_k(["a", "b", "c"], {"a": 2.0, "b": 2.0, "c": 1.0}, k=k)
            assert 0.0 <= val <= 1.0

    def test_abstention_separates_lexical_overlap_from_evidence_sufficiency(self):
        # Lexical match on generic word ("schedule") with weak semantic/rerank score MUST abstain
        res = assess_abstention_sufficiency(
            [{"chunk_id": "c1", "workspace_id": "ws-1", "score": 0.12, "dense_score": 0.11}],
            query="Quantum Fusion Propulsion Reactor Schedule",
            target_workspace_id="ws-1",
            min_relevance_threshold=0.25,
            min_semantic_evidence_score=0.35,
        )
        assert res["abstained"] is True
        assert res["wrong_workspace_leaks"] == 0
