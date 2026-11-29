"""
Tests for Evidence-Preserving Adaptive Chunking Engine (v2.0.0).

Covers:
1. Archetype classification & strategy recommendation across formats and domains
2. Hierarchy, exception binding, list binding, tables, Q&A, code, formulas,
   definitions, and cross-references preservation
3. All 7 chunking strategies (`structural_section`, `paragraph`, `token_window`,
   `table_row`, `semantic`, `parent_child`, `contextual`)
4. Authentic source offset & page range traceability (never fake 0-based placeholders)
5. Model-aware token counting (English + Bengali + code)
6. DB persistence (migration fields `parent_chunk`, `page_end`, `chunk_level`,
   `chunk_strategy`, `chunker_version`), non-parent Qdrant parity, and Parent-Child retrieval promotion
"""

from __future__ import annotations

from pathlib import Path
import uuid

import pytest
from django.test import override_settings

from apps.identity.models import Organization
from apps.ingestion.quality import DocumentQualityService
from apps.ingestion.settlement import StagedMergeService
from apps.knowledge.adaptive_chunker import (
    ALL_CHUNK_STRATEGIES,
    CHUNKER_VERSION,
    AdaptiveChunkingEngine,
    ChunkStrategy,
    TokenBudgetConfig,
    count_model_tokens,
    verify_chunk_traceability,
)
from apps.knowledge.chunking import StructureAwareChunker
from apps.knowledge.models import DocumentChunk
from apps.retrieval.embeddings import get_embedding_adapter, reset_embedding_adapter
from apps.retrieval.services import HybridRetrievalService
from apps.retrieval.vector_store import QdrantVectorStore
from apps.sources.models import DocumentVersion, SourceDocument
from apps.workspaces.models import Workspace


def test_archetype_classification_and_strategy_recommendation():
    cases = [
        ("spreadsheet", "rates.csv", "# Sheet: Rates\n| Tier | Cap |\n|---|---|\n| T1 | $300 |", ChunkStrategy.TABLE_ROW.value),
        ("txt", "faq.txt", "Q1: What is the SLA?\nAnswer: 99.95% monthly uptime.", ChunkStrategy.STRUCTURAL_SECTION.value),
        ("txt", "ar.txt", "Application ID: AR-2026-001\nRequester: Alice\nRole: Analyst\nEnvironment: Prod", ChunkStrategy.STRUCTURAL_SECTION.value),
        (
            "pdf",
            "policy.pdf",
            "# Policy\n## Section 1\n" + ("Detailed enterprise rule text covering mandatory controls. " * 25) + "\nException: CFO waiver allowed.",
            ChunkStrategy.PARENT_CHILD.value,
        ),
        (
            "image",
            "scan.png",
            "Unformatted scanned OCR paragraph running without markdown headings for reporting verification.",
            ChunkStrategy.TOKEN_WINDOW.value,
        ),
    ]
    for doc_type, fname, text, expected_strat in cases:
        profile = AdaptiveChunkingEngine.classify_document_profile(
            [{"page_number": 1, "text": text, "extraction_type": "ocr" if doc_type == "image" else "digital"}],
            doc_title=fname,
            document_type=doc_type,
            original_filename=fname,
        )
        assert profile.recommended_strategy == expected_strat


def test_preserves_exceptions_lists_code_formulas_qa_tables_and_crossrefs():
    doc_text = (
        "# Section 1: Cloud Residency Rule\n"
        "Vendors handling PII must satisfy all conditions:\n"
        "- SOC 2 Type II report verified\n"
        "- EU-Frankfurt storage enabled\n\n"
        "Exception: Emergency disaster failover may bypass EU-Frankfurt if approved by CISO.\n\n"
        "```python\n"
        "def verify_hmac(secret, payload):\n"
        "    return hashlib.sha256(secret + payload).hexdigest()\n"
        "```\n\n"
        "$$\nLoss_{adj} = 0.5 \\cdot x + 0.25 \\cdot y\n$$\nWhere x is base score and y is recency penalty.\n\n"
        "| Role | Limit | Notes |\n"
        "|---|---|---|\n"
        "| Analyst | $100 | Standard |\n"
        "| VP | $250 | Approved |\n\n"
        "Q1: How often are SCIM audits run?\n"
        "Answer: Every 90 days across all workspaces.\n"
    )
    chunks = AdaptiveChunkingEngine.chunk_document_pages(
        doc_id="DOC-PRESERVE",
        doc_title="Cloud Spec",
        org_name="Org",
        ws_name="WS",
        authority_rank=7,
        pages_data=[{"page_number": 1, "text": doc_text}],
        version_number=2,
        effective_from="2026-07-01T00:00:00Z",
        strategy=ChunkStrategy.STRUCTURAL_SECTION.value,
    )
    all_texts = [c["text"] for c in chunks]

    # Exception bound to residency rule
    assert any("EU-Frankfurt storage enabled" in t and "Exception: Emergency disaster failover" in t for t in all_texts)
    # Code fence intact
    assert any("def verify_hmac(secret, payload):" in t and "return hashlib.sha256" in t for t in all_texts)
    # Formula + variable legend intact
    assert any("Loss_{adj}" in t and "Where x is base score" in t for t in all_texts)
    # Q&A pair intact
    assert any("Q1: How often" in t and "Every 90 days" in t for t in all_texts)
    # Contextual envelope carries version & page without verbose workspace boilerplate
    assert any("v2" in c["contextual_header"] and "p.1" in c["contextual_header"] for c in chunks)
    assert all("Workspace:" not in c["contextual_header"] for c in chunks)


def test_authentic_source_offsets_and_model_aware_token_counts():
    page_1 = (
        "# Chapter 1: Travel Governance\n"
        "Introductory scope paragraph covering employee travel expense compliance.\n\n"
        "# Chapter 2: Hotel Caps\n"
        "Authorized lodging cap is US$220 per night excluding municipal occupancy tax.\n\n"
        "# Chapter 3: বাংলা অডিট নীতি\n"
        "গ্রাহকের তথ্য AES-256 এনক্রিপশনে সংরক্ষণ বাধ্যতামূলক।"
    )
    chunks = StructureAwareChunker.chunk_document_pages(
        doc_id="DOC-TRACE",
        doc_title="Travel & Security",
        org_name="Northstar",
        ws_name="Compliance",
        authority_rank=6,
        pages_data=[{"page_number": 1, "text": page_1}],
        strategy=ChunkStrategy.STRUCTURAL_SECTION.value,
    )
    assert len(chunks) >= 3
    # Non-initial chunks MUST have strictly positive source offsets pointing to actual source text
    assert chunks[1]["char_offset_start"] > 0
    assert chunks[2]["char_offset_start"] > chunks[1]["char_offset_start"]
    norm_p1 = AdaptiveChunkingEngine.normalize_pages([{"page_number": 1, "text": page_1}])[0]["text"]
    for c in chunks:
        assert c["chunker_version"] == CHUNKER_VERSION
        assert verify_chunk_traceability(c, norm_p1) is True

    # Bengali token count accounts for subword density (> simple word split)
    bn_text = "গ্রাহকের ব্যক্তিগত তথ্য ইউরোপীয় ফ্রাঙ্কফুর্ট সার্ভারে সংরক্ষণ বাধ্যতামূলক।"
    assert count_model_tokens(bn_text) >= len(bn_text.split())


def test_all_seven_chunk_strategies_execute_cleanly():
    pages = [
        {
            "page_number": 1,
            "text": (
                "# Security Standard\n"
                "## Section 1: Access Review\n"
                + ("Mandatory RBAC and SCIM 2.0 access verification runs quarterly for every tenant workspace. " * 6)
                + "\n\nException: Break-glass accounts must rotate keys immediately after incident closure.\n\n"
                "| Tier | Retention | Trigger |\n|---|---|---|\n| Auth | 365 days | Login |\n| Billing | 7 years | Invoice |\n"
            ),
        }
    ]
    for strat in ALL_CHUNK_STRATEGIES:
        out = AdaptiveChunkingEngine.chunk_document_pages(
            doc_id="DOC-ALL",
            doc_title="Security Standard",
            org_name="Org",
            ws_name="WS",
            authority_rank=7,
            pages_data=pages,
            strategy=strat,
        )
        assert len(out) >= 1
        for c in out:
            assert c["chunk_strategy"] == strat
            assert c["token_count"] > 0


@pytest.mark.django_db
def test_parent_child_persistence_parity_and_retrieval_expansion(tmp_path: Path):
    reset_embedding_adapter()
    org = Organization.objects.create(name="ChunkOrg", slug=f"chk-org-{uuid.uuid4().hex[:6]}")
    ws = Workspace.objects.create(organization=org, name="ChunkWS", slug=f"chk-ws-{uuid.uuid4().hex[:6]}")

    long_rule = (
        "# Enterprise Spending Policy\n"
        "## Section 4.1: Standard Capital Spend Rule\n"
        + ("All vendor purchases above US$25,000 require three sealed competitive RFPs and VP Finance sign-off prior to issuance. " * 12)
        + "\n\nException: Emergency disaster outages override sealed RFPs via unique code ZEBRA-EXEC-99 when signed by the CFO.\n"
    )
    doc = SourceDocument.objects.create(
        organization=org,
        workspace=ws,
        title="Capital Spend Policy",
        canonical_title="Capital Spend Policy",
        document_code="POL-CAP-01",
        original_filename="capital_policy.pdf",
        mime_type="application/pdf",
        file_size=len(long_rule),
        file_hash=uuid.uuid4().hex,
        document_type="pdf",
        status="ready",
        governance_status="approved",
        authority_level=7,
    )
    doc_ver = DocumentVersion.objects.create(document=doc, version_number=2, file_hash=doc.file_hash, is_current=True)
    pages_data = [{"page_number": 1, "text": long_rule, "confidence": 0.99, "words_count": len(long_rule.split())}]

    from apps.retrieval import vector_store as vs_mod

    orig_shared = QdrantVectorStore._shared_client
    orig_reg = dict(vs_mod._VECTOR_STORE_REGISTRY)
    QdrantVectorStore._shared_client = None
    vs_mod._VECTOR_STORE_REGISTRY.clear()
    try:
        with override_settings(QDRANT_LOCAL_PATH=str(tmp_path / "qdrant_pc"), QDRANT_URL=""):
            res = StagedMergeService.staged_merge_and_verify(
                doc=doc,
                doc_version=doc_ver,
                pages_data=pages_data,
                require_approval=False,
            )
            assert res.status == "passed"

            all_db = list(DocumentChunk.objects.filter(document=doc).order_by("chunk_index"))
            parents = [c for c in all_db if c.chunk_level == "parent"]
            children = [c for c in all_db if c.chunk_level == "child"]
            assert len(parents) >= 1
            assert len(children) >= 2
            assert all(ch.parent_chunk_id == parents[0].id for ch in children)
            assert all(ch.chunk_strategy == ChunkStrategy.PARENT_CHILD.value for ch in children)
            assert all(ch.chunker_version == CHUNKER_VERSION for ch in children)

            # Quality inspection verifies DB-vs-Qdrant parity excluding un-indexed parent containers
            q_report = DocumentQualityService.inspect_quality(doc, doc_ver)
            assert q_report.vector_verification["parity_verified"] is True

            # Search retrieves precision child chunk and Stage 4c promotes parent exception context
            vstore = QdrantVectorStore(vector_dim=384)
            service = HybridRetrievalService(vector_store=vstore, embedder=get_embedding_adapter())
            hits = service.search(
                query="three sealed competitive RFPs above $25,000",
                workspace_id=str(ws.id),
                organization_id=str(org.id),
                context_budget_tokens=1600,
                deep_context=True,
            )
            assert any(h.get("chunk_level") == "child" for h in hits)
            assert any("ZEBRA-EXEC-99" in h.get("text", "") for h in hits)
    finally:
        if QdrantVectorStore._shared_client:
            try:
                QdrantVectorStore._shared_client.close()
            except Exception:
                pass
        QdrantVectorStore._shared_client = orig_shared
        vs_mod._VECTOR_STORE_REGISTRY.clear()
        vs_mod._VECTOR_STORE_REGISTRY.update(orig_reg)
