import json
import shutil
import uuid
import unicodedata
import tempfile
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.governance.models import ConflictRecord, EvidenceRequirement, ScopedException, SourcePermission
from apps.identity.models import Organization, OrganizationMembership
from apps.ingestion.coordinator import SequentialPipelineCoordinator
from apps.ingestion.models import IngestionJob
from apps.ingestion.quality import DocumentQualityService, QualityAuditReport
from apps.ingestion.settlement import SettlementGateCoordinator
from apps.knowledge.adaptive_chunker import AdaptiveChunkingEngine
from apps.knowledge.models import CanonicalEntity, DocumentChunk, KnowledgeItem, KnowledgeRelationship
from apps.retrieval.cache import TenantSafeCacheService
from apps.retrieval.embeddings import get_embedding_adapter
from apps.retrieval.lexical import LexicalSearchService, SqliteFullTextSearchBackend
from apps.retrieval.services import HybridRetrievalService
from apps.retrieval.vector_store import PGVectorStore, QdrantVectorStore
from apps.sources.models import DocumentPage, DocumentVersion, SourceDocument
from apps.workspaces.models import Collection, Workspace, WorkspaceMembership


def _unit_vec(seed: int = 1, dim: int = 384):
    import math
    vec = [0.0] * dim
    vec[seed % dim] = 1.0
    vec[(seed + 7) % dim] = 0.25
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec]


def _make_tenant_fixture(suffix: str = "a"):
    org = Organization.objects.create(name=f"Org {suffix}", slug=f"org-{suffix}-{uuid.uuid4().hex[:6]}")
    ws = Workspace.objects.create(organization=org, name=f"WS {suffix}", slug=f"ws-{suffix}-{uuid.uuid4().hex[:6]}")
    col = Collection.objects.create(workspace=ws, name=f"Collection {suffix}")
    user = User.objects.create_user(username=f"user_{suffix}_{uuid.uuid4().hex[:6]}", password="pw")
    OrganizationMembership.objects.create(organization=org, user=user, role="member")
    WorkspaceMembership.objects.create(workspace=ws, user=user, role="contributor")
    return org, ws, col, user


class StabilizationSecurityAndCacheTests(TestCase):
    """Phase 1 regression tests: API authentication/authorization and TenantSafeCacheService isolation."""

    def setUp(self):
        cache.clear()
        self.tmp_qdrant = tempfile.TemporaryDirectory()
        self.qdrant_override = override_settings(QDRANT_LOCAL_PATH=self.tmp_qdrant.name)
        self.qdrant_override.enable()

        self.org_a, self.ws_a, self.col_a, self.user_a = _make_tenant_fixture("a")
        self.col_b = Collection.objects.create(workspace=self.ws_a, name="Collection B")
        self.user_b = User.objects.create_user(username=f"user_b_{uuid.uuid4().hex[:6]}", password="pw")
        OrganizationMembership.objects.create(organization=self.org_a, user=self.user_b, role="member")
        WorkspaceMembership.objects.create(workspace=self.ws_a, user=self.user_b, role="contributor")

        self.org_c, self.ws_c, self.col_c, self.user_c = _make_tenant_fixture("c")

        self.doc_restricted = SourceDocument.objects.create(
            organization=self.org_a,
            workspace=self.ws_a,
            collection=self.col_a,
            owner=self.user_a,
            title="Executive Payroll Policy",
            original_filename="payroll.txt",
            mime_type="text/plain",
            file_size=120,
            file_hash=uuid.uuid4().hex * 2,
            document_type="policy",
            status="ready",
            governance_status="approved",
            authority_level=7,
            current_version_number=1,
        )
        SourcePermission.objects.create(
            document=self.doc_restricted,
            access_level="restricted",
            allowed_roles=[],
            allowed_users=[self.user_a.username],
        )
        ver_r = DocumentVersion.objects.create(document=self.doc_restricted, version_number=1, file_hash=self.doc_restricted.file_hash)
        self.chunk_restricted = DocumentChunk.objects.create(
            organization=self.org_a,
            workspace=self.ws_a,
            document=self.doc_restricted,
            document_version=ver_r,
            chunk_index=0,
            text="Secret executive payroll bonus threshold SEC-PAY-777 is strictly confidential.",
            contextual_header="Payroll > Confidentiality",
            page_number=1,
            token_count=12,
            chunk_level="standard",
        )
        SqliteFullTextSearchBackend.sync_document_chunks_to_fts(str(self.doc_restricted.id), [self.chunk_restricted])

        self.doc_public = SourceDocument.objects.create(
            organization=self.org_a,
            workspace=self.ws_a,
            collection=self.col_b,
            owner=self.user_a,
            title="Office Handbook",
            original_filename="handbook.txt",
            mime_type="text/plain",
            file_size=100,
            file_hash=uuid.uuid4().hex * 2,
            document_type="policy",
            status="ready",
            governance_status="approved",
            authority_level=4,
            current_version_number=1,
        )
        SourcePermission.objects.create(document=self.doc_public, access_level="public")
        ver_p = DocumentVersion.objects.create(document=self.doc_public, version_number=1, file_hash=self.doc_public.file_hash)
        self.chunk_public = DocumentChunk.objects.create(
            organization=self.org_a,
            workspace=self.ws_a,
            document=self.doc_public,
            document_version=ver_p,
            chunk_index=0,
            text="Standard holiday reimbursement guide GEN-HOL-101 for all employees.",
            contextual_header="Handbook > Holidays",
            page_number=1,
            token_count=10,
            chunk_level="standard",
        )
        SqliteFullTextSearchBackend.sync_document_chunks_to_fts(str(self.doc_public.id), [self.chunk_public])

    def tearDown(self):
        cache.clear()
        self.qdrant_override.disable()
        shutil.rmtree(self.tmp_qdrant.name, ignore_errors=True)

    def test_unauthenticated_requests_rejected_when_guest_mode_disabled(self):
        client = APIClient()
        with override_settings(DEBUG=False, GUEST_MODE_ENABLED=False):
            r_search = client.post("/api/v1/retrieval/search/", {"workspace": str(self.ws_a.id), "query": "payroll"}, format="json")
            r_query = client.post("/api/v1/retrieval/query/", {"workspace": str(self.ws_a.id), "query": "payroll"}, format="json")
        self.assertIn(r_search.status_code, (401, 403))
        self.assertIn(r_query.status_code, (401, 403))

    def test_unauthorized_workspace_member_rejected_404(self):
        client = APIClient()
        client.force_authenticate(user=self.user_c)
        with override_settings(DEBUG=False, GUEST_MODE_ENABLED=False):
            r_search = client.post("/api/v1/retrieval/search/", {"workspace": str(self.ws_a.id), "query": "handbook"}, format="json")
            r_query = client.post("/api/v1/retrieval/query/", {"workspace": str(self.ws_a.id), "query": "handbook"}, format="json")
        self.assertEqual(r_search.status_code, 404)
        self.assertEqual(r_query.status_code, 404)

    def test_same_role_restricted_cache_and_api_isolation(self):
        # User A (allowed_users=['user_a']) can see restricted doc; User B (same role) MUST NOT leak from cache
        client_a = APIClient()
        client_a.force_authenticate(user=self.user_a)
        resp_a = client_a.post(
            "/api/v1/retrieval/search/",
            {"workspace": str(self.ws_a.id), "query": "SEC-PAY-777", "collection": str(self.col_a.id)},
            format="json",
        )
        self.assertEqual(resp_a.status_code, 200)
        doc_ids_a = {r["document_id"] for r in resp_a.data.get("results", [])}
        self.assertIn(str(self.doc_restricted.id), doc_ids_a)

        client_b = APIClient()
        client_b.force_authenticate(user=self.user_b)
        resp_b = client_b.post(
            "/api/v1/retrieval/search/",
            {"workspace": str(self.ws_a.id), "query": "SEC-PAY-777", "collection": str(self.col_a.id)},
            format="json",
        )
        self.assertEqual(resp_b.status_code, 200)
        doc_ids_b = {r["document_id"] for r in resp_b.data.get("results", [])}
        self.assertNotIn(str(self.doc_restricted.id), doc_ids_b)

        # Verify governed /query/ also respects same-role user ACL cleanly
        q_resp_b = client_b.post(
            "/api/v1/retrieval/query/",
            {"workspace": str(self.ws_a.id), "query": "SEC-PAY-777", "collection": str(self.col_a.id)},
            format="json",
        )
        self.assertEqual(q_resp_b.status_code, 200)
        ev_doc_ids_b = {c.get("document_id") for c in q_resp_b.data.get("citations", [])}
        self.assertNotIn(str(self.doc_restricted.id), ev_doc_ids_b)

    def test_collection_workspace_org_cache_partitioning(self):
        payload_col_a = {"results": [{"document_id": str(self.doc_public.id), "chunk_id": str(self.chunk_public.id)}], "status": "SUCCESS"}
        TenantSafeCacheService.set(
            organization_id=str(self.org_a.id),
            workspace_id=str(self.ws_a.id),
            user_role="member",
            query="reimbursement",
            envelope=payload_col_a,
            user_id=str(self.user_a.id),
            collection_id=str(self.col_a.id),
        )
        # Same org/ws/user/col -> hit
        self.assertIsNotNone(
            TenantSafeCacheService.get(
                organization_id=str(self.org_a.id),
                workspace_id=str(self.ws_a.id),
                user_role="member",
                query="reimbursement",
                user_id=str(self.user_a.id),
                user=self.user_a,
                collection_id=str(self.col_a.id),
            )
        )
        # Same org/ws/user but different collection -> miss
        self.assertIsNone(
            TenantSafeCacheService.get(
                organization_id=str(self.org_a.id),
                workspace_id=str(self.ws_a.id),
                user_role="member",
                query="reimbursement",
                user_id=str(self.user_a.id),
                user=self.user_a,
                collection_id=str(self.col_b.id),
            )
        )
        # Same collection, wrong workspace or wrong org -> miss
        self.assertIsNone(
            TenantSafeCacheService.get(
                organization_id=str(self.org_a.id),
                workspace_id=str(self.ws_c.id),
                user_role="member",
                query="reimbursement",
                user_id=str(self.user_a.id),
                user=self.user_a,
                collection_id=str(self.col_a.id),
            )
        )
        self.assertIsNone(
            TenantSafeCacheService.get(
                organization_id=str(self.org_c.id),
                workspace_id=str(self.ws_a.id),
                user_role="member",
                query="reimbursement",
                user_id=str(self.user_a.id),
                user=self.user_a,
                collection_id=str(self.col_a.id),
            )
        )

    def test_cache_revalidates_acl_and_refuses_restricted_storage(self):
        # 1. Restricted responses containing allowed_users docs must not be cached at all
        restricted_payload = {
            "results": [{"document_id": str(self.doc_restricted.id), "chunk_id": str(self.chunk_restricted.id)}],
            "status": "SUCCESS",
        }
        stored = TenantSafeCacheService.set(
            organization_id=str(self.org_a.id),
            workspace_id=str(self.ws_a.id),
            user_role="member",
            query="secret payroll",
            envelope=restricted_payload,
            user_id=str(self.user_a.id),
        )
        self.assertFalse(stored)

        # 2. Public doc is cached, then downgraded to restricted -> get() must revalidate live ACL and refuse hit
        pub_payload = {
            "results": [{"document_id": str(self.doc_public.id), "chunk_id": str(self.chunk_public.id)}],
            "status": "SUCCESS",
        }
        stored_pub = TenantSafeCacheService.set(
            organization_id=str(self.org_a.id),
            workspace_id=str(self.ws_a.id),
            user_role="member",
            query="holiday reimbursement",
            envelope=pub_payload,
            user_id=str(self.user_b.id),
        )
        self.assertTrue(stored_pub)

        self.assertIsNotNone(
            TenantSafeCacheService.get(
                organization_id=str(self.org_a.id),
                workspace_id=str(self.ws_a.id),
                user_role="member",
                query="holiday reimbursement",
                user=self.user_b,
                user_id=str(self.user_b.id),
            )
        )
        perm = self.doc_public.permissions
        perm.access_level = "restricted"
        perm.allowed_users = [self.user_a.username]
        perm.save()

        self.assertIsNone(
            TenantSafeCacheService.get(
                organization_id=str(self.org_a.id),
                workspace_id=str(self.ws_a.id),
                user_role="member",
                query="holiday reimbursement",
                user=self.user_b,
                user_id=str(self.user_b.id),
            )
        )

    def test_parent_and_sibling_expansion_respects_document_acl(self):
        # Create a parent+child document restricted to user_a and ensure user_b gets no expanded parent/sibling leak
        ver = self.doc_restricted.versions.first()
        parent = DocumentChunk.objects.create(
            organization=self.org_a,
            workspace=self.ws_a,
            document=self.doc_restricted,
            document_version=ver,
            chunk_index=10,
            text="Parent exception section: unless approved by CFO.",
            page_number=1,
            chunk_level="parent",
        )
        child = DocumentChunk.objects.create(
            organization=self.org_a,
            workspace=self.ws_a,
            document=self.doc_restricted,
            document_version=ver,
            chunk_index=11,
            text="Child rule SEC-CHILD-900 requires dual authorization.",
            page_number=1,
            chunk_level="child",
            parent_chunk=parent,
        )
        SqliteFullTextSearchBackend.sync_document_chunks_to_fts(str(self.doc_restricted.id), [self.chunk_restricted, parent, child])

        res_b = HybridRetrievalService().multi_hop_search(
            query="SEC-CHILD-900",
            workspace_id=str(self.ws_a.id),
            organization_id=str(self.org_a.id),
            user=self.user_b,
            user_role="member",
            collection_id=str(self.col_a.id),
        )
        returned_doc_ids = {r.get("document_id") for r in res_b}
        self.assertNotIn(str(self.doc_restricted.id), returned_doc_ids)


class StabilizationFts5LexicalTests(TestCase):
    """Phase 3 regression tests: SQLite FTS5 sync, deletion, Bengali/NFC, identifiers, and >64 candidate pool."""

    def setUp(self):
        self.org, self.ws, self.col, self.user = _make_tenant_fixture("fts")
        self.doc = SourceDocument.objects.create(
            organization=self.org,
            workspace=self.ws,
            collection=self.col,
            owner=self.user,
            title="Multilingual Policy Manual",
            original_filename="manual.txt",
            mime_type="text/plain",
            file_size=500,
            file_hash=uuid.uuid4().hex * 2,
            document_type="policy",
            status="ready",
            governance_status="approved",
            current_version_number=1,
        )
        self.ver = DocumentVersion.objects.create(document=self.doc, version_number=1, file_hash=self.doc.file_hash)

    def _fts_count_for_doc(self, doc_id: str) -> int:
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM knowledge_documentchunk_fts WHERE document_id = %s", [str(doc_id)])
            return int(cursor.fetchone()[0])

    def test_fts5_sync_update_delete_no_duplicates_and_excludes_parents(self):
        parent = DocumentChunk.objects.create(
            organization=self.org, workspace=self.ws, document=self.doc, document_version=self.ver,
            chunk_index=0, text="Parent summary section for POL-AUTH-009.", chunk_level="parent",
        )
        c1 = DocumentChunk.objects.create(
            organization=self.org, workspace=self.ws, document=self.doc, document_version=self.ver,
            chunk_index=1, text="Exact identifier POL-AUTH-009 mandates MFA hardware tokens.", chunk_level="child", parent_chunk=parent,
        )
        c2 = DocumentChunk.objects.create(
            organization=self.org, workspace=self.ws, document=self.doc, document_version=self.ver,
            chunk_index=2, text="Secondary backup recovery procedure REC-2026.", chunk_level="child", parent_chunk=parent,
        )
        # Sync twice to verify idempotent de-duplication
        SqliteFullTextSearchBackend.sync_document_chunks_to_fts(str(self.doc.id), [parent, c1, c2])
        SqliteFullTextSearchBackend.sync_document_chunks_to_fts(str(self.doc.id), [parent, c1, c2])
        self.assertEqual(self._fts_count_for_doc(str(self.doc.id)), 2)

        # Update c2 text and re-sync -> old text gone, new text searchable
        c2.text = "Updated incident escalation code INC-9988 applies immediately."
        c2.save()
        SqliteFullTextSearchBackend.sync_document_chunks_to_fts(str(self.doc.id), [parent, c1, c2])
        self.assertEqual(self._fts_count_for_doc(str(self.doc.id)), 2)

        lex = SqliteFullTextSearchBackend()
        old_hits = lex.search("REC-2026", str(self.ws.id), str(self.org.id))
        new_hits = lex.search("INC-9988", str(self.ws.id), str(self.org.id))
        self.assertEqual(len(old_hits), 0)
        self.assertGreaterEqual(len(new_hits), 1)
        self.assertGreater(new_hits[0][0], 0.0)
        self.assertTrue(lex.last_search_stats.get("fts5_used"))

        # Delete document -> FTS5 rows removed cleanly
        self.doc.delete()
        self.assertEqual(self._fts_count_for_doc(str(self.doc.id)), 0)

    def test_fts5_large_corpus_over_64_candidates_does_not_evict_late_target(self):
        # Create 80 matching chunks containing "enterprise retention policy" where chunk_index=79
        # uniquely has "RARE-AUDIT-TOKEN-79" plus the shared terms.
        chunks = []
        for idx in range(80):
            extra = "and specifically RARE-AUDIT-TOKEN-79 ZEBRA-COMPLIANCE-99" if idx == 79 else f"standard clause number {idx}"
            chunks.append(
                DocumentChunk(
                    organization=self.org,
                    workspace=self.ws,
                    document=self.doc,
                    document_version=self.ver,
                    chunk_index=idx,
                    text=f"Enterprise retention policy rule defines archiving period {extra}.",
                    contextual_header="Retention Policy",
                    chunk_level="standard",
                )
            )
        DocumentChunk.objects.bulk_create(chunks)
        saved = list(DocumentChunk.objects.filter(document=self.doc).order_by("chunk_index"))
        SqliteFullTextSearchBackend.sync_document_chunks_to_fts(str(self.doc.id), saved)
        self.assertEqual(self._fts_count_for_doc(str(self.doc.id)), 80)

        lex = SqliteFullTextSearchBackend()
        hits = lex.search(
            "enterprise retention policy ZEBRA-COMPLIANCE-99",
            str(self.ws.id),
            str(self.org.id),
            limit=10,
        )
        self.assertTrue(lex.last_search_stats.get("fts5_used"))
        top_ids = [str(c.id) for _, c in hits[:3]]
        self.assertIn(str(saved[79].id), top_ids)

    def test_bengali_and_unicode_nfc_retrieval_via_fts5(self):
        bn_nfc = unicodedata.normalize("NFC", "কর্মচারীদের বার্ষিক ছুটির নীতিমালা BN-LEAVE-2026 অনুযায়ী ২২ দিন প্রাপ্য।")
        c_bn = DocumentChunk.objects.create(
            organization=self.org,
            workspace=self.ws,
            document=self.doc,
            document_version=self.ver,
            chunk_index=0,
            text=bn_nfc,
            contextual_header="ছুটির নীতিমালা",
            chunk_level="standard",
        )
        SqliteFullTextSearchBackend.sync_document_chunks_to_fts(str(self.doc.id), [c_bn])

        query_nfd = unicodedata.normalize("NFD", "বার্ষিক ছুটির নীতিমালা BN-LEAVE-2026")
        lex = SqliteFullTextSearchBackend()
        hits = lex.search(query_nfd, str(self.ws.id), str(self.org.id), limit=5)
        self.assertGreaterEqual(len(hits), 1)
        self.assertEqual(str(hits[0][1].id), str(c_bn.id))
        self.assertTrue(lex.last_search_stats.get("fts5_used"))


class StabilizationParentChildLifecycleTests(TestCase):
    """Phase 4 regression tests: Run 1-4 completeness, quality refinement preservation, parent promotion, Bengali exception."""

    def setUp(self):
        self.tmp_qdrant = tempfile.TemporaryDirectory()
        self.tmp_media = tempfile.TemporaryDirectory()
        self.settings_override = override_settings(
            QDRANT_LOCAL_PATH=self.tmp_qdrant.name,
            MEDIA_ROOT=self.tmp_media.name,
        )
        self.settings_override.enable()
        cache.clear()
        self.org, self.ws, self.col, self.user = _make_tenant_fixture("pc")

    def tearDown(self):
        cache.clear()
        self.settings_override.disable()
        shutil.rmtree(self.tmp_media.name, ignore_errors=True)
        shutil.rmtree(self.tmp_qdrant.name, ignore_errors=True)

    def test_bengali_exception_not_detached_by_word_boundary(self):
        text = (
            "ধারা ৪.১: প্রতিটি কর্মী বছরে ১৫ দিন নৈমিত্তিক ছুটি ভোগ করিতে পারিবেন। "
            "তবে শর্ত থাকে যে জরুরি অপারেশন চলাকালীন বিভাগীয় প্রধানের পূর্বানুমোদন আবশ্যক।"
        )
        chunks = AdaptiveChunkingEngine.chunk_document_pages(
            doc_id=str(uuid.uuid4()),
            doc_title="ছুটির বিধিমালা",
            org_name="Org",
            ws_name="WS",
            authority_rank=5,
            pages_data=[{"page_number": 1, "text": text}],
            document_type="policy",
            strategy="structural_section",
        )
        combined_text = " ".join(c["text"] for c in chunks)
        self.assertIn("তবে শর্ত থাকে", combined_text)
        # Exception must remain attached to its qualifying rule inside at least one chunk
        self.assertTrue(
            any("১৫ দিন নৈমিত্তিক ছুটি" in c["text"] and "তবে শর্ত থাকে" in c["text"] for c in chunks),
            "Bengali exception phrase must stay attached to its rule chunk.",
        )

    def test_parent_child_run4_completeness_and_quality_refinement_preserves_hierarchy(self):
        policy_body = (
            "# Travel Expense & Reimbursement Policy\n\n"
            "## Section 3: Airfare Rules\n"
            "Employees traveling on official domestic flights shall book economy class tickets at least 7 days before departure. "
            "Hotel accommodations in metropolitan cities are capped at USD 220 per night excluding local municipal taxes and fees. "
            "All boarding passes and itemized hotel folios must be uploaded to the finance portal within 14 calendar days of return.\n\n"
            "Exception clause: Business class upgrades are permitted ONLY for intercontinental flights exceeding 9 continuous hours, "
            "unless waived in writing by the Chief Financial Officer under emergency client mobilization code TRV-EXC-909.\n"
        )
        uploaded = SimpleUploadedFile("travel_policy.md", policy_body.encode("utf-8"), content_type="text/markdown")
        doc = SourceDocument.objects.create(
            organization=self.org,
            workspace=self.ws,
            collection=self.col,
            owner=self.user,
            title="Travel Expense Policy",
            canonical_title="Travel Expense Policy",
            original_filename="travel_policy.md",
            mime_type="text/markdown",
            file_size=len(policy_body.encode("utf-8")),
            file_hash=uuid.uuid4().hex * 2,
            file_obj=uploaded,
            document_type="markdown",
            status="uploaded",
            ocr_confidence=1.0,
            page_count=1,
            current_version_number=1,
        )
        job = IngestionJob.objects.create(
            organization=self.org,
            workspace=self.ws,
            document=doc,
            status="queued",
            current_stage="inspection",
        )

        # Force Parent-Child strategy cleanly and run SequentialPipelineCoordinator end-to-end
        result = SequentialPipelineCoordinator.orchestrate_pipeline(
            str(job.id),
            ingestion_config={"chunking_strategy": "parent_child"},
        )
        self.assertIn(result.get("overall_status", result.get("status")), ("completed", "ready", "success", None))
        doc.refresh_from_db()
        self.assertIn(doc.status, ("ready", "approved"))

        # Check database hierarchy + Run 4 diagnostics
        run4 = doc.pipeline_runs.filter(stage="run_4_decision").first()
        self.assertIsNotNone(run4)
        self.assertEqual(run4.status, "passed")
        self.assertTrue((run4.diagnostics or {}).get("index_completeness"))

        # Explicitly run quality refinement on a parent-child version (including dedup-only path)
        ver = doc.versions.order_by("-version_number").first()
        parent_chunks = list(DocumentChunk.objects.filter(document=doc, chunk_level="parent"))
        child_chunks = list(DocumentChunk.objects.filter(document=doc).exclude(chunk_level="parent"))

        # If initial doc was compact, ensure we also test explicit parent_child refinement preservation
        if not parent_chunks:
            p_row = DocumentChunk.objects.create(
                organization=self.org, workspace=self.ws, document=doc, document_version=ver,
                chunk_index=10, text=policy_body, contextual_header="Travel Expense Policy > Section 3",
                page_number=1, page_end=1, token_count=90, chunk_level="parent", chunk_strategy="parent_child", chunker_version="2.0.0",
            )
            c0 = child_chunks[0]
            c0.parent_chunk = p_row
            c0.chunk_level = "child"
            c0.chunk_strategy = "parent_child"
            c0.save()

        # Run refine_document with a duplicate-triggered report (needs_dedup=True, needs_chunk_repair=False)
        pre_report = DocumentQualityService.inspect_quality(doc, ver)
        pre_report.duplicate_detection["redundant_chunks_count"] = 1
        pre_report.issues_detected.append("Synthetic redundant chunk trigger for stabilization test.")
        DocumentQualityService.refine_document(doc, ver, pre_report)

        all_after = list(DocumentChunk.objects.filter(document=doc).order_by("chunk_index"))
        parents_after = [c for c in all_after if c.chunk_level == "parent"]
        children_after = [c for c in all_after if c.chunk_level == "child"]
        self.assertGreaterEqual(len(parents_after), 1)
        self.assertGreaterEqual(len(children_after), 1)
        self.assertTrue(all(c.parent_chunk_id in {p.id for p in parents_after} for c in children_after))
        self.assertTrue(all(c.vector_id == "" for c in parents_after))
        self.assertTrue(all(bool(c.vector_id) for c in all_after if c.chunk_level != "parent"))

        # Verify Qdrant payload['chunk_id'] == canonical DocumentChunk.id & FTS5 synced
        vstore = QdrantVectorStore()
        q_count = vstore.count_document_chunks("lore_chunks", str(doc.id))
        self.assertEqual(q_count, len([c for c in all_after if c.chunk_level != "parent"]))

        with connection.cursor() as cursor:
            cursor.execute("SELECT chunk_id FROM knowledge_documentchunk_fts WHERE document_id = %s", [str(doc.id)])
            fts_ids = {str(r[0]) for r in cursor.fetchall()}
        self.assertEqual(fts_ids, {str(c.id) for c in all_after if c.chunk_level != "parent"})

        # Verify Stage 4c parent promotion retrieves parent context alongside matched child within budget
        ret_res = HybridRetrievalService().multi_hop_search(
            query="domestic flights economy class TRV-EXC-909",
            workspace_id=str(self.ws.id),
            organization_id=str(self.org.id),
            user=self.user,
            user_role="contributor",
            deep_context=True,
        )
        statuses = [r.get("retrieval_status") for r in ret_res]
        self.assertIn("parent_expanded", statuses)

        # Verify deletion cleans parent, child, FTS5, and Qdrant vectors
        doc_id_str = str(doc.id)
        doc.delete()
        self.assertEqual(DocumentChunk.objects.filter(document_id=doc_id_str).count(), 0)
        self.assertEqual(vstore.count_document_chunks("lore_chunks", doc_id_str), 0)
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM knowledge_documentchunk_fts WHERE document_id = %s", [doc_id_str])
            self.assertEqual(int(cursor.fetchone()[0]), 0)


class StabilizationWorkspacePurgeTests(TestCase):
    """Phase 5 regression tests: Workspace purge across SQL, Qdrant, PGVector, FTS5, cache, and isolation."""

    def setUp(self):
        self.tmp_qdrant = tempfile.TemporaryDirectory()
        self.settings_override = override_settings(QDRANT_LOCAL_PATH=self.tmp_qdrant.name)
        self.settings_override.enable()
        cache.clear()

        self.org, self.ws1, self.col1, self.user = _make_tenant_fixture("p1")
        # Make user workspace_admin on ws1 so purge_data endpoint authorizes properly
        WorkspaceMembership.objects.filter(workspace=self.ws1, user=self.user).update(role="workspace_admin")

        self.ws2 = Workspace.objects.create(organization=self.org, name="Untouched WS", slug=f"ws-untouched-{uuid.uuid4().hex[:6]}")
        WorkspaceMembership.objects.create(workspace=self.ws2, user=self.user, role="workspace_admin")

        self.vstore = QdrantVectorStore()
        self.pgstore = PGVectorStore()
        self.pgstore._ensure_table()

        self.doc1 = SourceDocument.objects.create(
            organization=self.org, workspace=self.ws1, collection=self.col1, owner=self.user,
            title="WS1 Confidential", original_filename="ws1.txt", mime_type="text/plain",
            file_size=50, file_hash=uuid.uuid4().hex * 2, document_type="policy", status="ready",
        )
        ver1 = DocumentVersion.objects.create(document=self.doc1, version_number=1, file_hash=self.doc1.file_hash)
        p1 = DocumentChunk.objects.create(
            organization=self.org, workspace=self.ws1, document=self.doc1, document_version=ver1,
            chunk_index=0, text="WS1 Parent Section", chunk_level="parent",
        )
        c1 = DocumentChunk.objects.create(
            organization=self.org, workspace=self.ws1, document=self.doc1, document_version=ver1,
            chunk_index=1, text="WS1 Child Section", chunk_level="child", parent_chunk=p1, vector_id=str(uuid.uuid4()),
        )
        c1.vector_id = str(c1.id)
        c1.save()
        CanonicalEntity.objects.create(organization=self.org, workspace=self.ws1, name="WS1 Entity", entity_type="concept")
        IngestionJob.objects.create(organization=self.org, workspace=self.ws1, document=self.doc1, status="ready", current_stage="completed")

        vec = _unit_vec(1)
        payload1 = {"chunk_id": str(c1.id), "document_id": str(self.doc1.id), "workspace_id": str(self.ws1.id), "organization_id": str(self.org.id), "text": c1.text}
        self.vstore.upsert_chunks("lore_chunks", [vec], [payload1], [str(c1.id)])
        self.pgstore.upsert_chunks("lore_chunks", [vec], [payload1], [str(c1.id)])
        SqliteFullTextSearchBackend.sync_document_chunks_to_fts(str(self.doc1.id), [p1, c1])
        TenantSafeCacheService.set(
            organization_id=str(self.org.id),
            workspace_id=str(self.ws1.id),
            user_role="workspace_admin",
            query="WS1",
            envelope={"results": [{"document_id": str(self.doc1.id)}]},
        )

        # Workspace 2 setup (must remain 100% intact)
        self.doc2 = SourceDocument.objects.create(
            organization=self.org, workspace=self.ws2, owner=self.user,
            title="WS2 Active", original_filename="ws2.txt", mime_type="text/plain",
            file_size=50, file_hash=uuid.uuid4().hex * 2, document_type="policy", status="ready",
        )
        ver2 = DocumentVersion.objects.create(document=self.doc2, version_number=1, file_hash=self.doc2.file_hash)
        c2 = DocumentChunk.objects.create(
            organization=self.org, workspace=self.ws2, document=self.doc2, document_version=ver2,
            chunk_index=0, text="WS2 Retained Chunk", chunk_level="standard",
        )
        c2.vector_id = str(c2.id)
        c2.save()
        CanonicalEntity.objects.create(organization=self.org, workspace=self.ws2, name="WS2 Entity", entity_type="concept")
        payload2 = {"chunk_id": str(c2.id), "document_id": str(self.doc2.id), "workspace_id": str(self.ws2.id), "organization_id": str(self.org.id), "text": c2.text}
        self.vstore.upsert_chunks("lore_chunks", [_unit_vec(2)], [payload2], [str(c2.id)])
        self.pgstore.upsert_chunks("lore_chunks", [_unit_vec(2)], [payload2], [str(c2.id)])
        SqliteFullTextSearchBackend.sync_document_chunks_to_fts(str(self.doc2.id), [c2])

    def tearDown(self):
        cache.clear()
        self.settings_override.disable()
        shutil.rmtree(self.tmp_qdrant.name, ignore_errors=True)

    def test_workspace_purge_cleans_all_stores_and_is_idempotent(self):
        client = APIClient()
        client.force_authenticate(user=self.user)

        resp = client.post(f"/api/v1/workspaces/workspaces/{self.ws1.id}/purge-data/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["status"], "SUCCESS")
        self.assertEqual(resp.data["deleted_documents_count"], 1)
        self.assertEqual(resp.data["deleted_entities_count"], 1)
        self.assertTrue(resp.data["cache_invalidated"])

        # WS1 completely cleared across DB, Qdrant, PGVector, FTS5, and cache
        self.assertEqual(SourceDocument.objects.filter(workspace=self.ws1).count(), 0)
        self.assertEqual(DocumentChunk.objects.filter(workspace=self.ws1).count(), 0)
        self.assertEqual(CanonicalEntity.objects.filter(workspace=self.ws1).count(), 0)
        self.assertEqual(IngestionJob.objects.filter(workspace=self.ws1).count(), 0)
        self.assertEqual(self.vstore.count_document_chunks("lore_chunks", str(self.doc1.id)), 0)
        self.assertEqual(self.pgstore.count_document_chunks("lore_chunks", str(self.doc1.id)), 0)
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM knowledge_documentchunk_fts WHERE workspace_id = %s", [str(self.ws1.id)])
            self.assertEqual(int(cursor.fetchone()[0]), 0)
        self.assertIsNone(
            TenantSafeCacheService.get(
                organization_id=str(self.org.id),
                workspace_id=str(self.ws1.id),
                user_role="workspace_admin",
                query="WS1",
            )
        )

        # WS2 completely untouched
        self.assertEqual(SourceDocument.objects.filter(workspace=self.ws2).count(), 1)
        self.assertEqual(DocumentChunk.objects.filter(workspace=self.ws2).count(), 1)
        self.assertEqual(CanonicalEntity.objects.filter(workspace=self.ws2).count(), 1)
        self.assertEqual(self.vstore.count_document_chunks("lore_chunks", str(self.doc2.id)), 1)
        self.assertEqual(self.pgstore.count_document_chunks("lore_chunks", str(self.doc2.id)), 1)
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM knowledge_documentchunk_fts WHERE workspace_id = %s", [str(self.ws2.id)])
            self.assertEqual(int(cursor.fetchone()[0]), 1)

        # Repeated purge is idempotent
        resp2 = client.post(f"/api/v1/workspaces/workspaces/{self.ws1.id}/purge-data/")
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(resp2.data["deleted_documents_count"], 0)
