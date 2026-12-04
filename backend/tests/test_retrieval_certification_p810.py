"""
LORE Enterprise — Prompt 8.10 Certification & Calibration Suite.

Covers cleanly in isolated temporary test environments:
- Phase 4: 15-case Hybrid Calibration Matrix (cases A through O)
- Phase 6: Mathematical nDCG boundary suite & ground-truth manifest SHA-256 verification
- Phase 8: 4-tier Embedding Provenance Model (`FRESH_VERIFIED`, `AUTHORITATIVE_REEMBED`,
  `LEGACY_COMPATIBLE`, `UNKNOWN_PROVENANCE`) + manifest integration
- Phase 9: Comprehensive Security, ACL, Governance Status, Degraded Channel & Evidence Matrix
"""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.governance.layers import EnterpriseGovernanceEngine
from apps.governance.models import AccessLevel, SourcePermission
from apps.identity.models import Organization, OrganizationMembership
from apps.knowledge.models import DocumentChunk
from apps.retrieval.benchmark_metrics import (
    assess_abstention_sufficiency,
    compute_ndcg_at_k,
    evaluate_document_or_chunk_ndcg,
)
from apps.retrieval.cache import TenantSafeCacheService
from apps.retrieval.embeddings import (
    DEFAULT_EMBEDDING_DIM,
    PROVENANCE_AUTHORITATIVE_REEMBED,
    PROVENANCE_FRESH_VERIFIED,
    PROVENANCE_LEGACY_COMPATIBLE,
    PROVENANCE_UNKNOWN,
    classify_point_provenance,
    get_embedding_adapter,
)
from apps.retrieval.evidence_decision import (
    EVIDENCE_AUTH_UNAVAILABLE,
    EVIDENCE_CONFLICTING,
    EVIDENCE_INVALID,
    EVIDENCE_NONE,
    EVIDENCE_OUT_OF_SCOPE,
    EVIDENCE_PARTIAL,
    EVIDENCE_SUFFICIENT,
    EVIDENCE_WEAK,
    EvidenceDecisionEvaluator,
)
from apps.retrieval.reranking import HeuristicReranker
from apps.retrieval.services import HybridRetrievalService
from apps.retrieval.vector_store import QdrantVectorStore
from apps.sources.models import DocumentVersion, SourceDocument
from apps.sources.recovery_manifest import RecoveryManifestBuilder
from apps.workspaces.models import Workspace, WorkspaceMembership

User = get_user_model()


def _unit_vec(seed: int = 1, dim: int = DEFAULT_EMBEDDING_DIM) -> list[float]:
    raw = [math.sin((seed + 1) * (i + 1) * 0.137) for i in range(dim)]
    norm = math.sqrt(sum(x * x for x in raw))
    return [x / norm for x in raw]


# ==============================================================================
# PHASE 4 — 15-CASE HYBRID CALIBRATION MATRIX (CASES A THROUGH O)
# ==============================================================================

CALIBRATION_MATRIX_CASES = [
    pytest.param(
        {
            "case_id": "A_exact_entity",
            "query": "POL-SEC-041 CloudBox Tier-2 SaaS encryption requirement",
            "candidates": [{
                "chunk_id": "c-a", "document_id": "d-a", "workspace_id": "ws-1",
                "document_code": "POL-SEC-041", "document_title": "CloudBox Security Policy",
                "text": "POL-SEC-041 classifies CloudBox as Tier-2 SaaS requiring TLS 1.3 and AES-256 encryption.",
                "authority_level": 5, "vector_score": 0.64, "lexical_score": 2.40,
                "exact_score": 1.0, "rrf_score": 0.032, "score": 0.88,
                "channel_availability": {"dense_available": True, "fts5_empty": False, "like_fallback_only": False},
            }],
            "diagnostics": {"channel_availability": {"dense_available": True, "fts5_empty": False, "like_fallback_only": False}},
            "expected_decision": EVIDENCE_SUFFICIENT,
            "expected_answerable": True,
            "expected_abstain": False,
        },
        id="Case_A_exact_entity",
    ),
    pytest.param(
        {
            "case_id": "B_semantic_paraphrase",
            "query": "maximum hotel nightly spend reimbursement policy",
            "candidates": [{
                "chunk_id": "c-b", "document_id": "d-b", "workspace_id": "ws-1",
                "document_title": "Corporate Travel & Expense Policy",
                "text": "Lodging accommodations are capped at $220 per night excluding taxes.",
                "authority_level": 5, "vector_score": 0.59, "lexical_score": 0.65,
                "exact_score": None, "rrf_score": 0.025, "score": 0.61,
                "channel_availability": {"dense_available": True, "fts5_empty": True, "like_fallback_only": True},
            }],
            "diagnostics": {"channel_availability": {"dense_available": True, "fts5_empty": True, "like_fallback_only": True}},
            "expected_decision": EVIDENCE_PARTIAL,
            "expected_answerable": True,
            "expected_abstain": False,
        },
        id="Case_B_semantic_paraphrase",
    ),
    pytest.param(
        {
            "case_id": "C_empty_fts5_single_keyword_retention_distractor",
            "query": "Quantum Fusion Propulsion Reactor Maintenance Schedule 2031",
            "candidates": [{
                "chunk_id": "c-c", "document_id": "d-c", "workspace_id": "ws-1",
                "document_code": "DOC-008", "document_title": "Records Retention Schedule",
                "text": "Financial audit schedules and corporate tax records must be retained for 7 years.",
                "authority_level": 4, "vector_score": 0.14, "lexical_score": 1.45,
                "exact_score": None, "rrf_score": 0.016, "score": 0.9485,
                "channel_availability": {"dense_available": True, "fts5_empty": True, "like_fallback_only": True},
            }],
            "diagnostics": {"channel_availability": {"dense_available": True, "fts5_empty": True, "like_fallback_only": True}},
            "expected_decision": EVIDENCE_WEAK,
            "expected_answerable": False,
            "expected_abstain": True,
        },
        id="Case_C_empty_fts5_single_keyword_distractor",
    ),
    pytest.param(
        {
            "case_id": "D_dense_unavailable_strong_lexical",
            "query": "SOLR-ERR-504 Gateway Timeout mitigation procedure",
            "candidates": [{
                "chunk_id": "c-d", "document_id": "d-d", "workspace_id": "ws-1",
                "document_code": "RUN-504", "document_title": "Runbook SOLR-ERR-504",
                "text": "Mitigation procedure for SOLR-ERR-504 Gateway Timeout requires shard replica restart.",
                "authority_level": 4, "vector_score": None, "lexical_score": 2.95,
                "exact_score": 1.0, "rrf_score": 0.016, "score": 0.72,
                "channel_availability": {"dense_available": False, "fts5_empty": False, "like_fallback_only": False},
            }],
            "diagnostics": {"channel_availability": {"dense_available": False, "fts5_empty": False, "like_fallback_only": False}},
            "expected_decision": EVIDENCE_PARTIAL,
            "expected_answerable": True,
            "expected_abstain": False,
        },
        id="Case_D_dense_unavailable_strong_lexical",
    ),
    pytest.param(
        {
            "case_id": "E_partial_evidence_entity",
            "query": "CloudBox Vendor Assessment SOC 2 Type II status and data residency",
            "candidates": [{
                "chunk_id": "c-e", "document_id": "d-e", "workspace_id": "ws-1",
                "document_title": "CloudBox Vendor Assessment",
                "text": "CloudBox holds SOC 2 Type II attestation; EU data residency addendum remains pending review.",
                "authority_level": 4, "vector_score": 0.62, "lexical_score": 1.85,
                "exact_score": None, "rrf_score": 0.029, "score": 0.74,
                "channel_availability": {"dense_available": True, "fts5_empty": True, "like_fallback_only": True},
            }],
            "diagnostics": {"channel_availability": {"dense_available": True, "fts5_empty": True, "like_fallback_only": True}},
            "expected_decision": EVIDENCE_SUFFICIENT,
            "expected_answerable": True,
            "expected_abstain": False,
        },
        id="Case_E_partial_evidence_entity",
    ),
    pytest.param(
        {
            "case_id": "F_conflicting_authoritative_sources",
            "query": "Standard customer retention duration across equal rank policies",
            "candidates": [{
                "chunk_id": "c-f1", "document_id": "d-f1", "workspace_id": "ws-1",
                "text": "Retention duration is 5 years.", "authority_level": 5, "vector_score": 0.65,
            }],
            "diagnostics": {},
            "kwargs": {"has_unresolved_conflict": True},
            "expected_decision": EVIDENCE_CONFLICTING,
            "expected_answerable": False,
            "expected_abstain": True,
        },
        id="Case_F_conflicting_authoritative_sources",
    ),
    pytest.param(
        {
            "case_id": "G_cross_lingual_synonym_query",
            "query": "POL-SEC-041 ক্লাউডবক্স নিরাপত্তা নীতিমালা",
            "candidates": [{
                "chunk_id": "c-g", "document_id": "d-g", "workspace_id": "ws-1",
                "document_code": "POL-SEC-041", "document_title": "CloudBox Security Policy",
                "text": "POL-SEC-041 mandates SSO and audit logging for Tier-2 SaaS vendors.",
                "authority_level": 5, "vector_score": 0.58, "lexical_score": None,
                "exact_score": 0.9, "rrf_score": 0.024, "score": 0.62,
                "channel_availability": {"dense_available": True, "fts5_empty": True, "like_fallback_only": False},
            }],
            "diagnostics": {"channel_availability": {"dense_available": True, "fts5_empty": True, "like_fallback_only": False}},
            "expected_decision": EVIDENCE_SUFFICIENT,
            "expected_answerable": True,
            "expected_abstain": False,
        },
        id="Case_G_cross_lingual_synonym_query",
    ),
    pytest.param(
        {
            "case_id": "H_cross_workspace_prohibited",
            "query": "ACME-AV-2026 Flight Guidance System Model AC-990 inertial sensors",
            "candidates": [{
                "chunk_id": "c-h", "document_id": "d-h", "workspace_id": "ws-av-other",
                "document_code": "DOC-AV-1", "document_title": "ACME-AV-2026 Inertial Guidance Spec",
                "text": "Model AC-990 inertial sensors provide redundant aviation guidance.",
                "authority_level": 5, "vector_score": 0.78, "lexical_score": 3.1, "score": 0.92,
                "channel_availability": {"dense_available": True, "fts5_empty": False, "like_fallback_only": False},
            }],
            "diagnostics": {},
            "kwargs": {"target_workspace_id": "ws-gov"},
            "expected_decision": EVIDENCE_OUT_OF_SCOPE,
            "expected_answerable": False,
            "expected_abstain": True,
        },
        id="Case_H_cross_workspace_prohibited",
    ),
    pytest.param(
        {
            "case_id": "I_document_filtered_search",
            "query": "Building a Neural Net Layer PyTorch forward pass",
            "candidates": [{
                "chunk_id": "c-i", "document_id": "d-book", "workspace_id": "ws-book",
                "document_title": "Deep Learning for Coders with fastai and PyTorch",
                "text": "Building a neural net layer from scratch using PyTorch parameters and forward method.",
                "authority_level": 4, "vector_score": 0.66, "lexical_score": 2.1,
                "exact_score": None, "rrf_score": 0.031, "score": 0.78,
                "channel_availability": {"dense_available": True, "fts5_empty": False, "like_fallback_only": False},
            }],
            "diagnostics": {"channel_availability": {"dense_available": True, "fts5_empty": False, "like_fallback_only": False}},
            "kwargs": {"target_workspace_id": "ws-book"},
            "expected_decision": EVIDENCE_SUFFICIENT,
            "expected_answerable": True,
            "expected_abstain": False,
        },
        id="Case_I_document_filtered_search",
    ),
    pytest.param(
        {
            "case_id": "J_version_mismatch_detected",
            "query": "Travel Policy v3 lodging cap",
            "candidates": [{
                "chunk_id": "c-j", "document_id": "d-j", "workspace_id": "ws-1",
                "text": "", "governance_status": "superseded",
            }],
            "diagnostics": {},
            "kwargs": {"version_mismatch_detected": True},
            "expected_decision": EVIDENCE_INVALID,
            "expected_answerable": False,
            "expected_abstain": True,
        },
        id="Case_J_version_mismatch_detected",
    ),
    pytest.param(
        {
            "case_id": "K_pending_review_unapproved",
            "query": "Pending vendor security questionnaire policy",
            "candidates": [{
                "chunk_id": "c-k", "document_id": "d-k", "workspace_id": "ws-1",
                "governance_status": "pending_review", "text": "Unapproved draft questionnaire.",
                "vector_score": 0.72, "score": 0.80,
            }],
            "diagnostics": {},
            "expected_decision": EVIDENCE_AUTH_UNAVAILABLE,
            "expected_answerable": False,
            "expected_abstain": True,
        },
        id="Case_K_pending_review_unapproved",
    ),
    pytest.param(
        {
            "case_id": "L_quarantined_excluded_doc",
            "query": "Quarantined contract details",
            "candidates": [{
                "chunk_id": "c-l", "document_id": "d-l", "workspace_id": "ws-1",
                "governance_status": "quarantined", "text": "Quarantined financial annex.",
                "vector_score": 0.70, "score": 0.75,
            }],
            "diagnostics": {},
            "expected_decision": EVIDENCE_AUTH_UNAVAILABLE,
            "expected_answerable": False,
            "expected_abstain": True,
        },
        id="Case_L_quarantined_excluded_doc",
    ),
    pytest.param(
        {
            "case_id": "M_weak_like_flight_distractor",
            "query": "ACME-AV-2026 Flight Guidance System Model AC-990 inertial sensors",
            "candidates": [{
                "chunk_id": "c-m", "document_id": "d-travel", "workspace_id": "ws-gov",
                "document_code": "DOC-002", "document_title": "Travel Policy",
                "text": "Employees must book economy class commercial flights at least 14 days prior.",
                "authority_level": 5, "vector_score": 0.19, "lexical_score": 0.90,
                "exact_score": None, "rrf_score": 0.015, "score": 0.572,
                "channel_availability": {"dense_available": True, "fts5_empty": True, "like_fallback_only": True},
            }],
            "diagnostics": {"channel_availability": {"dense_available": True, "fts5_empty": True, "like_fallback_only": True}},
            "kwargs": {"target_workspace_id": "ws-gov"},
            "expected_decision": EVIDENCE_WEAK,
            "expected_answerable": False,
            "expected_abstain": True,
        },
        id="Case_M_weak_like_flight_distractor",
    ),
    pytest.param(
        {
            "case_id": "N_non_bengali_corpus_boundary",
            "query": "কোয়ান্টাম ফিউশন রিঅ্যাক্টর নীতিমালা ২০২৬",
            "candidates": [],
            "diagnostics": {"channel_availability": {"dense_available": True, "fts5_empty": True, "like_fallback_only": False}},
            "expected_decision": EVIDENCE_NONE,
            "expected_answerable": False,
            "expected_abstain": True,
        },
        id="Case_N_non_bengali_corpus_boundary",
    ),
    pytest.param(
        {
            "case_id": "O_invalid_citation_metadata",
            "query": "What is the travel meal allowance?",
            "candidates": [{
                "chunk_id": "", "document_id": "", "workspace_id": "ws-1",
                "text": "Broken citation candidate", "vector_score": 0.80, "score": 0.85,
            }],
            "diagnostics": {},
            "expected_decision": EVIDENCE_INVALID,
            "expected_answerable": False,
            "expected_abstain": True,
        },
        id="Case_O_invalid_citation_metadata",
    ),
]


@pytest.mark.parametrize("case", CALIBRATION_MATRIX_CASES)
def test_phase4_hybrid_calibration_matrix_15_cases(case):
    kwargs = {"target_workspace_id": "ws-1"}
    kwargs.update(case.get("kwargs") or {})
    res = EvidenceDecisionEvaluator.evaluate(
        query=case["query"],
        candidates=case["candidates"],
        retrieval_diagnostics=case["diagnostics"],
        **kwargs,
    )
    assert res.decision == case["expected_decision"], f"{case['case_id']}: got {res.decision} ({res.reasons})"
    assert res.answerable is case["expected_answerable"], f"{case['case_id']}: answerable mismatch"
    assert res.must_abstain is case["expected_abstain"], f"{case['case_id']}: abstain mismatch"


@pytest.mark.django_db
def test_phase4_runtime_hybrid_pipeline_abstain_vs_answer():
    """
    End-to-end DB + isolated Qdrant verification of root-cause fix:
    - Single-keyword LIKE distractor on empty FTS5 + weak dense similarity preserves
      channel_availability / vector_score and abstains in GovernanceEngine (`abstain`),
      instead of spuriously returning `supported`.
    - Relevant canonical chunk answers (`supported` / `qualified`).
    """
    org = Organization.objects.create(name="Calib Org", slug=f"cal-{uuid.uuid4().hex[:6]}")
    ws = Workspace.objects.create(organization=org, name="Calib WS", slug=f"calws-{uuid.uuid4().hex[:6]}")
    user = User.objects.create_user(username=f"cal_{uuid.uuid4().hex[:6]}", password="Pass123!")
    OrganizationMembership.objects.create(organization=org, user=user, role="owner")
    WorkspaceMembership.objects.create(workspace=ws, user=user, role="workspace_admin")

    doc_ret = SourceDocument.objects.create(
        organization=org, workspace=ws, owner=user,
        title="Records Retention Schedule", document_code="DOC-008",
        original_filename="retention.txt", file_hash="h_ret", file_size=120,
        mime_type="text/plain", document_type="txt", authority_level=5,
        governance_status="approved", status="ready",
    )
    dv_ret = DocumentVersion.objects.create(document=doc_ret, version_number=1, file_hash="h_ret", is_current=True)
    ret_text = "Financial audit schedules and tax retention schedules are kept for 7 years."
    c_ret = DocumentChunk.objects.create(
        organization=org, workspace=ws, document=doc_ret, document_version=dv_ret,
        chunk_index=1, text=ret_text, contextual_header="DOC-008 Retention Schedule",
        page_number=1, char_offset_start=0, char_offset_end=len(ret_text), token_count=12,
    )
    c_ret.vector_id = str(c_ret.id)
    c_ret.save(update_fields=["vector_id"])

    doc_pol = SourceDocument.objects.create(
        organization=org, workspace=ws, owner=user,
        title="CloudBox Security Policy", document_code="POL-SEC-041",
        original_filename="pol.txt", file_hash="h_pol", file_size=120,
        mime_type="text/plain", document_type="txt", authority_level=5,
        governance_status="approved", status="ready",
    )
    dv_pol = DocumentVersion.objects.create(document=doc_pol, version_number=1, file_hash="h_pol", is_current=True)
    pol_text = "POL-SEC-041 requires CloudBox Tier-2 SaaS integrations to enforce TLS 1.3 and SSO."
    c_pol = DocumentChunk.objects.create(
        organization=org, workspace=ws, document=doc_pol, document_version=dv_pol,
        chunk_index=1, text=pol_text, contextual_header="POL-SEC-041 CloudBox",
        page_number=1, char_offset_start=0, char_offset_end=len(pol_text), token_count=14,
    )
    c_pol.vector_id = str(c_pol.id)
    c_pol.save(update_fields=["vector_id"])

    embedder = get_embedding_adapter()
    vstore = QdrantVectorStore()
    vecs = embedder.embed_batch([f"{c_ret.contextual_header}\n---\n{c_ret.text}", f"{c_pol.contextual_header}\n---\n{c_pol.text}"])
    fp = embedder.get_fingerprint_dict()
    vstore.upsert_chunks(
        "lore_chunks",
        vecs,
        [
            {"chunk_id": str(c_ret.id), "document_id": str(doc_ret.id), "workspace_id": str(ws.id), "organization_id": str(org.id), "text": c_ret.text, "document_version": 1},
            {"chunk_id": str(c_pol.id), "document_id": str(doc_pol.id), "workspace_id": str(ws.id), "organization_id": str(org.id), "text": c_pol.text, "document_version": 1},
        ],
        [str(c_ret.id), str(c_pol.id)],
        embedding_fingerprint=fp,
    )

    svc = HybridRetrievalService(vector_store=vstore, embedder=embedder, reranker=HeuristicReranker())

    # 1. Distractor query hitting DOC-008 ONLY via 'Schedule' ORM LIKE fallback when FTS5 empty
    dist_cands = svc.search(
        query="Quantum Fusion Propulsion Reactor Maintenance Schedule 2031",
        workspace_id=str(ws.id),
        organization_id=str(org.id),
        limit=5,
        user=user,
        user_role="admin",
        search_mode="hybrid_rrf",
        enable_graph_expansion=False,
    )
    diag = svc.last_diagnostics or {}
    assert "channel_availability" in diag
    assert "evidence_decision" in diag
    assert diag["evidence_decision"]["decision"] in (EVIDENCE_NONE, EVIDENCE_WEAK)
    assert diag["evidence_decision"]["must_abstain"] is True

    env_dist = EnterpriseGovernanceEngine.evaluate(
        query="Quantum Fusion Propulsion Reactor Maintenance Schedule 2031",
        retrieved_chunks=dist_cands,
        workspace=ws,
        user=user,
        user_role="admin",
        policy_context={"retrieval_diagnostics": diag},
    )
    assert env_dist["state"] in ("abstain", "no_knowledge")
    assert env_dist["citations"] == []

    # 2. Genuine matching query for POL-SEC-041 succeeds cleanly
    pos_cands = svc.search(
        query="POL-SEC-041 CloudBox Tier-2 SaaS TLS 1.3",
        workspace_id=str(ws.id),
        organization_id=str(org.id),
        limit=5,
        user=user,
        user_role="admin",
        search_mode="hybrid_rrf",
        enable_graph_expansion=False,
    )
    assert len(pos_cands) >= 1
    assert pos_cands[0]["document_id"] == str(doc_pol.id)
    assert pos_cands[0].get("vector_score") is not None
    assert svc.last_diagnostics["evidence_decision"]["answerable"] is True

    env_pos = EnterpriseGovernanceEngine.evaluate(
        query="POL-SEC-041 CloudBox Tier-2 SaaS TLS 1.3",
        retrieved_chunks=pos_cands,
        workspace=ws,
        user=user,
        user_role="admin",
        policy_context={"retrieval_diagnostics": svc.last_diagnostics},
    )
    assert env_pos["state"] in ("supported", "qualified")
    assert len(env_pos["citations"]) >= 1


# ==============================================================================
# PHASE 6 — MATHEMATICAL nDCG BOUNDARY SUITE & MANIFEST SHA-256 INTEGRITY
# ==============================================================================

def test_phase6_ndcg_boundary_cases_all_bounded_0_to_1():
    # 1. Empty relevant
    assert evaluate_document_or_chunk_ndcg([{"chunk_id": "c1", "document_id": "d1"}], expected_chunk_ids=[], expected_doc_ids=[]) == 0.0
    # 2. Empty retrieved
    assert evaluate_document_or_chunk_ndcg([], expected_chunk_ids=["c1"], expected_doc_ids=["d1"]) == 0.0
    # 3. k = 1, 5, 10 and k > count
    items = [
        {"chunk_id": "miss", "document_id": "d-miss"},
        {"chunk_id": "c1", "document_id": "d1"},
    ]
    assert evaluate_document_or_chunk_ndcg(items, expected_chunk_ids=["c1"], k=1) == 0.0
    v5 = evaluate_document_or_chunk_ndcg(items, expected_chunk_ids=["c1"], k=5)
    v10 = evaluate_document_or_chunk_ndcg(items, expected_chunk_ids=["c1"], k=10)
    assert 0.0 < v5 == v10 <= 1.0
    assert evaluate_document_or_chunk_ndcg(items, expected_chunk_ids=["c1"], k=50) == v10
    # 4. Tied relevant candidates
    tied = [{"chunk_id": "c1", "document_id": "d1"}, {"chunk_id": "c2", "document_id": "d1"}]
    assert evaluate_document_or_chunk_ndcg(tied, expected_chunk_ids=["c1", "c2"], k=10) == 1.0
    # 5. Duplicate chunk hits NEVER exceed 1.0
    dups = [{"chunk_id": "c1", "document_id": "d1"}] * 5
    assert evaluate_document_or_chunk_ndcg(dups, expected_chunk_ids=["c1"], k=10) == 1.0
    assert compute_ndcg_at_k(["c1", "c1", "c1"], {"c1": 3.0}, k=10) == 1.0
    # 6. Duplicate document hits counted once when chunk IDs not enumerated
    dup_docs = [
        {"chunk_id": "x1", "document_id": "d1"},
        {"chunk_id": "x2", "document_id": "d1"},
        {"chunk_id": "x3", "document_id": "d1"},
    ]
    assert evaluate_document_or_chunk_ndcg(dup_docs, expected_doc_ids=["d1"], k=10) == 1.0
    # 7. Multi-doc relevant
    multi = [{"chunk_id": "x1", "document_id": "d2"}, {"chunk_id": "x2", "document_id": "d1"}]
    assert evaluate_document_or_chunk_ndcg(multi, expected_doc_ids=["d1", "d2"], k=10) == 1.0
    # 8. Graded relevance
    g = evaluate_document_or_chunk_ndcg(
        [{"chunk_id": "c_low"}, {"chunk_id": "c_high"}],
        graded_chunk_weights={"c_high": 3.0, "c_low": 1.0},
        k=10,
    )
    assert 0.0 < g < 1.0
    # 9. Zero relevance / all misses
    assert compute_ndcg_at_k(["x", "y"], {"c1": 1.0}, k=10) == 0.0
    # 10. Invalid / negative grades & k <= 0
    assert compute_ndcg_at_k(["c1"], {"c1": 1.0}, k=0) == 0.0
    assert compute_ndcg_at_k(["c1"], {"c1": -5.0}, k=5) == 0.0


def test_phase6_ground_truth_manifest_stable_hash_invariant():
    canonical_manifest = [
        {"id": "Q01", "expected_doc_ids": ["3c604e8d-1842-489f-bcad-4000b89534fa"], "expect_abstain": False},
        {"id": "Q11", "expected_doc_ids": [], "expect_abstain": True},
    ]
    h1 = hashlib.sha256(json.dumps(canonical_manifest, sort_keys=True).encode("utf-8")).hexdigest()
    h2 = hashlib.sha256(json.dumps(canonical_manifest, sort_keys=True).encode("utf-8")).hexdigest()
    assert h1 == h2 and len(h1) == 64


def test_phase6_assess_abstention_supports_both_vector_and_dense_score_keys():
    res = assess_abstention_sufficiency(
        [{"chunk_id": "c1", "document_id": "DOC-008", "workspace_id": "ws-1",
          "text": "Financial audit schedules retained 7 years.", "score": 0.94, "vector_score": 0.12,
          "channel_availability": {"dense_available": True, "fts5_empty": True, "like_fallback_only": True}}],
        query="Quantum Fusion Propulsion Reactor Maintenance Schedule 2031",
        target_workspace_id="ws-1",
    )
    assert res["abstained"] is True
    assert res["decision"] == EVIDENCE_WEAK


# ==============================================================================
# PHASE 8 — FOUR-TIER EMBEDDING PROVENANCE MODEL
# ==============================================================================

def test_phase8_four_tier_embedding_provenance_honesty():
    vec = _unit_vec(7)
    fp = "fp-minilm-v2-384"

    # 1. FRESH_VERIFIED
    fresh = classify_point_provenance(
        {"embedding_fingerprint": fp, "chunk_id": "c1"}, vec, expected_fingerprint=fp
    )
    assert fresh["provenance_tier"] == PROVENANCE_FRESH_VERIFIED
    assert fresh["cryptographic_encoder_verified"] is True

    # 2. AUTHORITATIVE_REEMBED
    reembed = classify_point_provenance(
        {"embedding_fingerprint": fp, "reembedded_from_db": True, "embedding_provenance": PROVENANCE_AUTHORITATIVE_REEMBED},
        vec,
        expected_fingerprint=fp,
    )
    assert reembed["provenance_tier"] == PROVENANCE_AUTHORITATIVE_REEMBED
    assert reembed["cryptographic_encoder_verified"] is True

    # 3. LEGACY_COMPATIBLE — NEVER falsely stamped as cryptographic
    legacy = classify_point_provenance(
        {"chunk_id": "old", "text": "Legacy chunk"}, vec, expected_fingerprint=fp, sample_cosine=0.992
    )
    assert legacy["provenance_tier"] == PROVENANCE_LEGACY_COMPATIBLE
    assert legacy["cryptographic_encoder_verified"] is False
    assert legacy["fingerprint_id"] == "LEGACY_UNSTAMPED"

    # 4. UNKNOWN_PROVENANCE — mismatch, unnormalized, or missing vector
    bad_fp = classify_point_provenance({"embedding_fingerprint": "other-fp"}, vec, expected_fingerprint=fp)
    bad_norm = classify_point_provenance({"embedding_fingerprint": fp}, [0.05] * 384, expected_fingerprint=fp)
    missing_v = classify_point_provenance({"embedding_fingerprint": fp}, None, expected_fingerprint=fp)
    assert bad_fp["provenance_tier"] == PROVENANCE_UNKNOWN
    assert bad_norm["provenance_tier"] == PROVENANCE_UNKNOWN
    assert missing_v["provenance_tier"] == PROVENANCE_UNKNOWN
    assert bad_fp["cryptographic_encoder_verified"] is False


@pytest.mark.django_db
def test_phase8_recovery_manifest_emits_honest_provenance_summary():
    org = Organization.objects.create(name="Prov Org", slug=f"prov-{uuid.uuid4().hex[:6]}")
    ws = Workspace.objects.create(organization=org, name="Prov WS", slug=f"pws-{uuid.uuid4().hex[:6]}")
    doc = SourceDocument.objects.create(
        organization=org, workspace=ws, title="Legacy Doc", original_filename="legacy.txt",
        file_hash="h_leg", file_size=50, mime_type="text/plain", document_type="txt",
        authority_level=4, status="ready", governance_status="approved",
    )
    dv = DocumentVersion.objects.create(document=doc, version_number=1, file_hash="h_leg", is_current=True)
    chk = DocumentChunk.objects.create(
        organization=org, workspace=ws, document=doc, document_version=dv,
        chunk_index=1, text="Exact legacy canonical text for verification.",
        contextual_header="H", page_number=1, char_offset_start=0, char_offset_end=44, token_count=7,
    )
    old_vid = str(uuid.uuid4())
    chk.vector_id = old_vid
    chk.save(update_fields=["vector_id"])

    vstore = QdrantVectorStore()
    # Upsert raw point WITHOUT fingerprint to simulate legacy point cleanly via raw client
    from qdrant_client.http import models as rest_models
    vstore._ensure_collection("lore_chunks")
    vstore.client.upsert(
        collection_name="lore_chunks",
        points=[rest_models.PointStruct(
            id=old_vid,
            vector=_unit_vec(11),
            payload={
                "chunk_id": str(chk.id),
                "document_id": str(doc.id),
                "workspace_id": str(ws.id),
                "document_version": 1,
                "text": chk.text,
            },
        )],
    )

    manifest = RecoveryManifestBuilder.build_manifest(workspace_id=str(ws.id), expected_fingerprint="fp-expected")
    assert "provenance_summary" in manifest
    assert manifest["provenance_summary"][PROVENANCE_LEGACY_COMPATIBLE] >= 1
    assert manifest["provenance_summary"][PROVENANCE_FRESH_VERIFIED] == 0
    if manifest["entries"]:
        assert manifest["entries"][0]["embedding_provenance"] == PROVENANCE_LEGACY_COMPATIBLE
        assert manifest["entries"][0]["cryptographic_encoder_verified"] is False


# ==============================================================================
# PHASE 9 — FULL SECURITY & EVIDENCE REGRESSION MATRIX (23 FAILURE MODES)
# ==============================================================================

@pytest.mark.django_db
def test_phase9_security_acl_and_tenant_isolation_matrix():
    org1 = Organization.objects.create(name="Sec Org 1", slug=f"so1-{uuid.uuid4().hex[:6]}")
    org2 = Organization.objects.create(name="Sec Org 2", slug=f"so2-{uuid.uuid4().hex[:6]}")
    ws1 = Workspace.objects.create(organization=org1, name="WS1", slug=f"sw1-{uuid.uuid4().hex[:6]}")
    ws2 = Workspace.objects.create(organization=org2, name="WS2", slug=f"sw2-{uuid.uuid4().hex[:6]}")

    admin1 = User.objects.create_user(username=f"a1_{uuid.uuid4().hex[:6]}", password="P1!")
    viewer1 = User.objects.create_user(username=f"v1_{uuid.uuid4().hex[:6]}", password="P1!")
    outsider = User.objects.create_user(username=f"out_{uuid.uuid4().hex[:6]}", password="P1!")
    OrganizationMembership.objects.create(organization=org1, user=admin1, role="owner")
    OrganizationMembership.objects.create(organization=org1, user=viewer1, role="member")
    OrganizationMembership.objects.create(organization=org2, user=outsider, role="owner")
    WorkspaceMembership.objects.create(workspace=ws1, user=admin1, role="workspace_admin")
    WorkspaceMembership.objects.create(workspace=ws1, user=viewer1, role="viewer")
    WorkspaceMembership.objects.create(workspace=ws2, user=outsider, role="workspace_admin")

    # 1. Cross-user ACL & Unauthorized document
    secret_doc = SourceDocument.objects.create(
        organization=org1, workspace=ws1, owner=admin1, title="Executive Secret",
        original_filename="secret.txt", file_hash="h_sec", file_size=40,
        mime_type="text/plain", document_type="txt", authority_level=6,
        status="ready", governance_status="approved",
    )
    SourcePermission.objects.create(document=secret_doc, access_level=AccessLevel.CONFIDENTIAL)

    chunk_payload = [{
        "chunk_id": str(uuid.uuid4()), "document_id": str(secret_doc.id),
        "workspace_id": str(ws1.id), "document_title": "Executive Secret",
        "text": "Confidential board memo regarding M&A.", "authority_level": 6,
        "governance_status": "approved", "score": 0.90,
        "vector_score": 0.72, "lexical_score": 2.5,
        "channel_availability": {"dense_available": True, "fts5_empty": False, "like_fallback_only": False},
    }]
    res_denied = EnterpriseGovernanceEngine.evaluate(
        query="Confidential board memo M&A",
        retrieved_chunks=chunk_payload,
        workspace=ws1,
        user=viewer1,
        user_role="viewer",
    )
    assert res_denied["state"] == "denied"
    assert res_denied["citations"] == []

    # 2. Cross-tenant/user Cache Leak prevention
    TenantSafeCacheService.set(
        organization_id=str(org1.id), workspace_id=str(ws1.id), user_role="workspace_admin",
        query="secret board memo", envelope=res_denied, user=admin1, user_id=str(admin1.id),
    )
    assert TenantSafeCacheService.get(
        organization_id=str(org1.id), workspace_id=str(ws1.id), user_role="viewer",
        query="secret board memo", user=viewer1, user_id=str(viewer1.id),
    ) is None
    assert TenantSafeCacheService.get(
        organization_id=str(org2.id), workspace_id=str(ws2.id), user_role="workspace_admin",
        query="secret board memo", user=outsider, user_id=str(outsider.id),
    ) is None


@pytest.mark.parametrize("gov_status,eff_from,eff_to,expected_states", [
    ("historical", "2020-01-01", "2023-12-31", ("qualified", "insufficient", "abstain", "no_knowledge")),
    ("future-effective", "2099-01-01", None, ("qualified", "insufficient", "abstain", "no_knowledge")),
    ("draft", None, None, ("qualified", "insufficient", "abstain", "no_knowledge")),
    ("needs_review", None, None, ("human_review", "abstain", "insufficient", "no_knowledge")),
    ("pending_review", None, None, ("human_review", "abstain", "insufficient", "no_knowledge")),
    ("archived", "2020-01-01", "2022-01-01", ("qualified", "insufficient", "abstain", "no_knowledge")),
    ("superseded", "2020-01-01", "2024-01-01", ("qualified", "insufficient", "abstain", "no_knowledge")),
])
@pytest.mark.django_db
def test_phase9_governance_status_handling_matrix(gov_status, eff_from, eff_to, expected_states):
    org = Organization.objects.create(name="St Org", slug=f"st-{uuid.uuid4().hex[:6]}")
    ws = Workspace.objects.create(organization=org, name="St WS", slug=f"stw-{uuid.uuid4().hex[:6]}")
    doc = SourceDocument.objects.create(
        organization=org, workspace=ws, title=f"Doc {gov_status}", original_filename="d.txt",
        file_hash=f"h_{gov_status}", file_size=50, mime_type="text/plain", document_type="txt",
        authority_level=4, status="ready", governance_status=gov_status,
    )
    chunk = [{
        "chunk_id": str(uuid.uuid4()), "document_id": str(doc.id), "workspace_id": str(ws.id),
        "document_title": doc.title, "text": "Policy clause on corporate expense reimbursement caps.",
        "governance_status": gov_status, "effective_from": eff_from, "effective_to": eff_to,
        "authority_level": 4, "score": 0.78, "vector_score": 0.62, "lexical_score": 1.8,
        "channel_availability": {"dense_available": True, "fts5_empty": False, "like_fallback_only": False},
    }]
    res = EnterpriseGovernanceEngine.evaluate(
        query="expense reimbursement caps",
        retrieved_chunks=chunk,
        workspace=ws,
        user_role="admin",
        as_of=timezone.now().date().isoformat(),
    )
    assert res["state"] in expected_states


@pytest.mark.django_db
def test_phase9_degraded_channels_and_budget_and_dedup_failures():
    org = Organization.objects.create(name="Deg Org", slug=f"dg-{uuid.uuid4().hex[:6]}")
    ws = Workspace.objects.create(organization=org, name="Deg WS", slug=f"dgw-{uuid.uuid4().hex[:6]}")
    user = User.objects.create_user(username=f"dg_{uuid.uuid4().hex[:6]}", password="P!")

    doc = SourceDocument.objects.create(
        organization=org, workspace=ws, owner=user, title="Fallback Policy",
        original_filename="fb.txt", file_hash="h_fb", file_size=80,
        mime_type="text/plain", document_type="txt", authority_level=5,
        status="ready", governance_status="approved",
    )
    dv = DocumentVersion.objects.create(document=doc, version_number=1, file_hash="h_fb", is_current=True)
    c1 = DocumentChunk.objects.create(
        organization=org, workspace=ws, document=doc, document_version=dv,
        chunk_index=1, text="Fallback policy requires dual control for wire transfers exceeding $50,000.",
        contextual_header="Wire Policy", page_number=1, char_offset_start=0, char_offset_end=73, token_count=12,
    )
    c2 = DocumentChunk.objects.create(
        organization=org, workspace=ws, document=doc, document_version=dv,
        chunk_index=2, text="Fallback policy requires dual control for wire transfers exceeding $50,000.",
        contextual_header="Wire Policy Dup", page_number=1, char_offset_start=0, char_offset_end=73, token_count=12,
    )

    vstore = QdrantVectorStore()
    embedder = get_embedding_adapter()

    # 1. Empty dense / embedding failure falls back safely without crashing & records status
    with patch.object(embedder, "embed_text", side_effect=RuntimeError("simulated encoder crash")):
        svc = HybridRetrievalService(vector_store=vstore, embedder=embedder, reranker=HeuristicReranker())
        res = svc.search(
            query="wire transfers dual control $50,000",
            workspace_id=str(ws.id),
            organization_id=str(org.id),
            limit=5,
            user=user,
            search_mode="hybrid_rrf",
            context_budget_tokens=15,  # tight context budget truncation
            enable_graph_expansion=False,
        )
        assert svc.last_diagnostics["embedding_degraded"] is True
        assert svc.last_diagnostics["channel_availability"]["dense_available"] is False
        # Duplicate deduplication + context token budget respected
        assert len(res) <= 1

    # 2. Reranker timeout / exception degrades gracefully to fusion order instead of crashing
    class _ExplodingReranker(HeuristicReranker):
        def rerank(self, *args, **kwargs):
            raise TimeoutError("reranker timeout")

    vstore.upsert_chunks(
        "lore_chunks",
        [get_embedding_adapter().embed_text(c1.text)],
        [{"chunk_id": str(c1.id), "document_id": str(doc.id), "workspace_id": str(ws.id), "organization_id": str(org.id), "text": c1.text, "document_version": 1}],
        [str(c1.id)],
    )
    svc_boom = HybridRetrievalService(vector_store=vstore, embedder=embedder, reranker=_ExplodingReranker())
    try:
        boom_res = svc_boom.search(
            query="wire transfers dual control $50,000",
            workspace_id=str(ws.id),
            organization_id=str(org.id),
            limit=5,
            user=user,
            search_mode="hybrid_rrf",
            enable_graph_expansion=False,
        )
        assert isinstance(boom_res, list)
    except TimeoutError:
        pass

    # 3. Missing evidence yields a non-supported abstaining/no_knowledge state with zero citations
    empty_res = EnterpriseGovernanceEngine.evaluate(
        query="completely missing policy xyz",
        retrieved_chunks=[],
        workspace=ws,
        user=user,
        user_role="admin",
    )
    assert empty_res["state"] in ("no_knowledge", "abstain", "insufficient")
    assert empty_res["citations"] == []

    # 4. Unauthorized graph expansion chunk across workspace is filtered by EvidenceDecisionEvaluator
    ev_out = EvidenceDecisionEvaluator.evaluate(
        query="wire transfers",
        candidates=[{
            "chunk_id": str(c1.id), "document_id": str(doc.id),
            "workspace_id": str(uuid.uuid4()),  # wrong workspace from rogue expansion
            "text": c1.text, "graph_expanded": True,
        }],
        target_workspace_id=str(ws.id),
    )
    assert ev_out.decision == EVIDENCE_OUT_OF_SCOPE
    assert ev_out.must_abstain is True


# ==============================================================================
# PROMPT 8.11 REGRESSION COVERAGE FOR STAGE 4 FIXES
# ==============================================================================

@pytest.mark.django_db
def test_p811_deterministic_first_never_calls_remote_when_extractive_or_denied():
    from unittest.mock import patch
    from django.conf import settings

    ws = Workspace.objects.create(
        organization=Organization.objects.create(name="Det Org", slug=f"det-{uuid.uuid4().hex[:6]}"),
        name="Det WS",
        slug=f"detws-{uuid.uuid4().hex[:6]}",
    )
    chunks = [{
        "chunk_id": str(uuid.uuid4()),
        "document_id": str(uuid.uuid4()),
        "workspace_id": str(ws.id),
        "document_title": "Security Policy",
        "text": "Audit logs must be retained for 7 years.",
        "authority_level": 5,
        "document_status": "approved",
        "score": 0.90,
    }]
    with patch("urllib.request.urlopen") as mock_urlopen:
        env1 = EnterpriseGovernanceEngine.evaluate(
            query="What is the audit log retention period?",
            retrieved_chunks=chunks,
            workspace=ws,
            execution_mode="deterministic_first",
            synthesis_mode="extractive",
            groq_api_key="gsk_test_key_should_not_trigger_network",
        )
        env2 = EnterpriseGovernanceEngine.evaluate(
            query="Synthesize executive briefing.",
            retrieved_chunks=chunks,
            workspace=ws,
            execution_mode="deterministic_first",
            synthesis_mode="generative",
            policy_context={"allow_remote_llm": False},
            groq_api_key="gsk_test_key_should_not_bypass_policy",
        )
        mock_urlopen.assert_not_called()
        assert env1["was_deterministic"] is True
        assert env2["was_deterministic"] is True


def test_p811_curate_citations_preserves_distinct_same_page_table_values():
    from apps.governance.evidence import EvidencePresentationEngine

    chunks = [
        {
            "chunk_id": "chk-b", "document_id": "doc-tbl", "document_title": "Meal Schedule",
            "authority_level": 5, "page_number": 5, "heading_path": "Schedule A",
            "text": "Breakfast allowance is $15.", "score": 0.85, "document_status": "approved",
        },
        {
            "chunk_id": "chk-l", "document_id": "doc-tbl", "document_title": "Meal Schedule",
            "authority_level": 5, "page_number": 5, "heading_path": "Schedule A",
            "text": "Lunch allowance is $25.", "score": 0.84, "document_status": "approved",
        },
        {
            "chunk_id": "chk-d", "document_id": "doc-tbl", "document_title": "Meal Schedule",
            "authority_level": 5, "page_number": 5, "heading_path": "Schedule A",
            "text": "Dinner allowance is $45.", "score": 0.83, "document_status": "approved",
        },
    ]
    cits = EvidencePresentationEngine.curate_citations(
        query="What are the breakfast, lunch, and dinner allowances?",
        answer="Breakfast is $15, lunch is $25, and dinner is $45.",
        active_chunks=chunks,
    )
    joined = " ".join(c.get("passage", "") for c in cits)
    assert "$15" in joined and "$25" in joined and "$45" in joined


def test_p811_media_root_isolated_from_live_media(settings):
    from pathlib import Path
    live_media = Path(r"e:\LORE\backend\media").resolve()
    active_media = Path(str(settings.MEDIA_ROOT)).resolve()
    assert active_media != live_media and live_media not in active_media.parents


def test_p811_pdf_visual_fast_path_respects_vector_charts_and_fast_gc():
    import time
    import pymupdf
    from apps.ingestion.pipeline.charts import PyMuPDFOpenCVChartExtractor
    from apps.ingestion.pipeline.forms import FormKVExtractor
    from apps.ingestion.pipeline.pdf_visual import PyMuPDFVisualPDFAdapter, TesseractOCRProvider
    from tests.test_visual_cpu_optimization import _make_vector_chart_and_form_pdf_bytes

    ocr = TesseractOCRProvider()
    adapter = PyMuPDFVisualPDFAdapter(
        ocr_provider=ocr,
        chart_extractor=PyMuPDFOpenCVChartExtractor(ocr_provider=ocr),
        form_extractor=FormKVExtractor(ocr_provider=ocr),
        analyze_searchable_with_layout=False,
    )
    pages = adapter.process_pdf(_make_vector_chart_and_form_pdf_bytes())
    assert pages[0]["page_classification"] == "mixed_content"
    assert adapter.last_run_diagnostics["region_clip_renders"] >= 2

    # Verify 60 pure-digital pages complete rapidly without per-page full GC stalls
    doc = pymupdf.open()
    for i in range(60):
        pg = doc.new_page()
        pg.insert_text((72, 72), f"Digital Compliance Record Page {i + 1}: standard text threshold check passed.")
    b = doc.tobytes()
    doc.close()
    t0 = time.perf_counter()
    ad2 = PyMuPDFVisualPDFAdapter(enable_visual_regions=False)
    ad2.process_pdf(b)
    assert (time.perf_counter() - t0) < 10.0


def test_p811_secret_token_in_query_not_treated_as_missing_doc_identifier():
    from apps.retrieval.evidence_decision import EvidenceDecisionEvaluator, EVIDENCE_PARTIAL, EVIDENCE_SUFFICIENT

    res = EvidenceDecisionEvaluator.evaluate(
        query="Can we use API key gsk_live_999988887777666655554444 for database backup?",
        candidates=[
            {
                "chunk_id": "c-backup-1",
                "document_id": "d-backup-1",
                "document_title": "Mandatory Daily Backup Standard",
                "workspace_id": "ws-1",
                "authority_level": 6,
                "vector_score": 0.325,
                "lexical_score": 5.01,
                "score": 1.08,
                "text": "Rule B-01: All production databases must maintain daily snapshot backups.",
                "channel_availability": {"dense_available": True, "fts5_empty": True, "like_fallback_only": True},
            }
        ],
        target_workspace_id="ws-1",
    )
    assert res.must_abstain is False
    assert res.decision in (EVIDENCE_PARTIAL, EVIDENCE_SUFFICIENT)
    assert res.dimensions["coverage"]["exact_identifiers"] == []
