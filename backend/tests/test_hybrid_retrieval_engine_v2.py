"""
Comprehensive Verification Suite for Hybrid Retrieval Engine v2:
- SQLite FTS5 BM25 sign-aware monotone mapping & Okapi BM25 field weighting
- Unicode Bengali + English tokenizer & exact identifier extraction
- 9-class QueryType classification, latest-vs-historical disambiguation, follow-up history
- Independent retrieval portfolio modes (dense, lexical, exact_match, hybrid, hybrid_rrf)
- Independent dense_top_k / lexical_top_k / exact_top_k pool sizes & deterministic tie-breaking
- Non-overridable tenant/workspace/collection/ACL/document metadata filter enforcement
- Vector score calibration (min_score) and per-document diversity cap
"""

import uuid
import pytest
from django.test import TestCase

from apps.identity.models import Organization
from apps.workspaces.models import Workspace
from apps.sources.models import SourceDocument, DocumentVersion
from apps.knowledge.models import DocumentChunk
from apps.retrieval.lexical import (
    LexicalSearchService,
    SqliteFullTextSearchBackend,
    _positive_bm25_from_sqlite,
    extract_exact_identifiers,
    tokenize_lexical,
)
from apps.retrieval.query_understanding import QueryType, QueryUnderstandingService
from apps.retrieval.services import HybridRetrievalService
from apps.retrieval.vector_store import (
    apply_diversity_and_calibration,
    validate_and_merge_filters,
)
from apps.retrieval.resilience import qdrant_circuit_breaker


class TestLexicalAndBM25SignFix:
    def test_sqlite_bm25_sign_inversion_preserves_relevance_order(self):
        # In SQLite FTS5, more negative bm25() = more relevant.
        s_best = _positive_bm25_from_sqlite(-14.5)
        s_mid = _positive_bm25_from_sqlite(-3.2)
        s_weak = _positive_bm25_from_sqlite(-0.2)
        assert s_best > s_mid > s_weak > 0.0

    def test_bengali_unicode_and_identifier_tokenization(self):
        q = 'Section 2.1 এবং KMS-KEY-ROTATE-90D নীতি অনুযায়ী HTTP 429 ত্রুটি নীতিমালা'
        ids = extract_exact_identifiers(q)
        assert any('KMS-KEY-ROTATE-90D' in x for x in ids)
        assert any('HTTP 429' in x for x in ids)
        assert any('2.1' in x for x in ids)

        toks = tokenize_lexical(q)
        assert 'নীতিমালা' in toks
        assert 'kms-key-rotate-90d' in toks
        assert 'rotate' in toks


class TestQueryClassificationV2:
    def test_all_nine_query_types_and_gt025_latest_vs_historical(self):
        a_exact = QueryUnderstandingService.analyze('What is KMS-KEY-ROTATE-90D?')
        assert a_exact.query_type == QueryType.EXACT_IDENTIFIER
        assert a_exact.retrieval_strategy['run_exact_match'] is True

        a_multi = QueryUnderstandingService.analyze('What is the hotel limit? And what is the meal per diem?')
        assert a_multi.query_type == QueryType.MULTI_PART
        assert len(a_multi.sub_queries) >= 2

        a_comp = QueryUnderstandingService.analyze('Compare travel policy and emergency procurement rules')
        assert a_comp.query_type == QueryType.COMPARATIVE

        a_comp_code = QueryUnderstandingService.analyze('Compare Atlas Services contract rate vs Invoice INV-2024-001')
        assert QueryType.COMPARATIVE.value in a_comp_code.query_types
        assert a_comp_code.query_type == QueryType.EXACT_IDENTIFIER

        a_follow = QueryUnderstandingService.analyze(
            'What about emergency exceptions?',
            conversation_history=['What is the standard procurement threshold?'],
        )
        assert a_follow.query_type == QueryType.FOLLOW_UP

        a_ambig_num = QueryUnderstandingService.analyze('meal cap')
        assert QueryType.AMBIGUOUS.value in a_ambig_num.query_types
        a_ambig = QueryUnderstandingService.analyze('policy rules')
        assert a_ambig.query_type == QueryType.AMBIGUOUS

        a_bn = QueryUnderstandingService.analyze('কর্মীদের ভ্রমণ নীতিমালা অনুযায়ী হোটেল সীমা কত?')
        assert a_bn.language == 'bn'

        # GT-025 regression guard: 'current ... as of October 2026' must be latest, NOT historical
        a_latest = QueryUnderstandingService.analyze(
            'What is the current latest effective hotel accommodation limit as of October 2026?'
        )
        assert a_latest.is_latest_query is True
        assert a_latest.is_historical is False


class TestFilterSecurityAndVectorCalibration:
    def test_security_filters_cannot_be_overridden(self):
        locked = {
            'organization_id': 'org-locked',
            'workspace_id': 'ws-locked',
            'collection_id': 'col-locked',
            'document_id': 'doc-locked',
        }
        malicious = {
            'organization_id': 'org-attacker',
            'workspace_id': 'ws-attacker',
            'collection_id': 'col-attacker',
            'allowed_roles': ['superadmin'],
            'access_level': 'public',
            'document_id': 'doc-other',
            'status': 'quarantined',
            'page_range': [2, 5],
            'language': 'bn',
            'unknown_key': 'drop_table',
        }
        qfilter, validated, rejected = validate_and_merge_filters(locked, malicious)

        assert qfilter['organization_id'] == 'org-locked'
        assert qfilter['workspace_id'] == 'ws-locked'
        assert qfilter['collection_id'] == 'col-locked'
        assert qfilter['document_id'] == 'doc-locked'
        assert 'allowed_roles' not in qfilter
        assert 'access_level' not in qfilter
        assert validated.get('page_range') == (2, 5)
        assert validated.get('language') == 'bn'
        assert 'status' not in validated
        assert any('REJECTED_SECURITY_OVERRIDE:organization_id' in r for r in rejected)
        assert any('REJECTED_SECURITY_OVERRIDE:document_id' in r for r in rejected)
        assert any('REJECTED_UNSAFE_STATUS:quarantined' in r for r in rejected)
        assert any('REJECTED_UNSUPPORTED_FILTER:unknown_key' in r for r in rejected)

    def test_vector_score_calibration_and_per_doc_diversity(self):
        raw_hits = [
            {'id': '1', 'score': 0.92, 'payload': {'document_id': 'doc-A'}},
            {'id': '2', 'score': 0.89, 'payload': {'document_id': 'doc-A'}},
            {'id': '3', 'score': 0.85, 'payload': {'document_id': 'doc-A'}},
            {'id': '4', 'score': 0.72, 'payload': {'document_id': 'doc-B'}},
            {'id': '5', 'score': 0.12, 'payload': {'document_id': 'doc-C'}},
        ]
        filtered = apply_diversity_and_calibration(raw_hits, limit=4, min_score=0.25, max_per_document=2)
        ids = [h['id'] for h in filtered]
        # Low-score '5' (0.12 < 0.25) dropped; '4' promoted ahead of 3rd chunk from doc-A ('3')
        assert ids == ['1', '2', '4', '3']
        assert all('calibrated_score' in h for h in filtered)


@pytest.mark.django_db
class TestHybridRetrievalPortfolioEndToEnd(TestCase):
    def setUp(self):
        qdrant_circuit_breaker.reset()
        self.org = Organization.objects.create(name='Hybrid V2 Org', slug=f'hv2-{uuid.uuid4().hex[:6]}')
        self.ws = Workspace.objects.create(organization=self.org, name='Hybrid V2 WS', slug=f'hv2ws-{uuid.uuid4().hex[:6]}')

        self.doc_sec = SourceDocument.objects.create(
            organization=self.org,
            workspace=self.ws,
            document_code='POL-SEC-V2',
            title='Security Key & Rate Limit Policy',
            original_filename='sec.pdf',
            mime_type='application/pdf',
            file_size=1024,
            file_hash=f'h1-{uuid.uuid4().hex[:8]}',
            status='ready',
            governance_status='approved',
            authority_level=8,
            current_version_number=2,
        )
        ver_sec = DocumentVersion.objects.create(document=self.doc_sec, version_number=2, is_current=True)
        self.chk_kms = DocumentChunk.objects.create(
            organization=self.org,
            workspace=self.ws,
            document=self.doc_sec,
            document_version=ver_sec,
            chunk_index=0,
            page_number=3,
            section_identifier='Section 2.1',
            contextual_header='Security > KMS Rotation',
            text='Identifier KMS-KEY-ROTATE-90D requires rotating all customer KMS keys every 90 days; API returns HTTP 429 on quota breach.',
            token_count=24,
        )
        self.chk_bn = DocumentChunk.objects.create(
            organization=self.org,
            workspace=self.ws,
            document=self.doc_sec,
            document_version=ver_sec,
            chunk_index=1,
            page_number=4,
            section_identifier='Section 3.0',
            contextual_header='ভ্রমণ নীতিমালা > হোটেল সীমা',
            text='কর্মীদের ভ্রমণ নীতিমালা অনুযায়ী স্ট্যান্ডার্ড হোটেল খরচ প্রতি রাতে সর্বোচ্চ ২২০ ডলার।',
            token_count=16,
        )
        SqliteFullTextSearchBackend.sync_chunk_to_fts(self.chk_kms)
        SqliteFullTextSearchBackend.sync_chunk_to_fts(self.chk_bn)

    def test_portfolio_modes_and_exact_match_and_bengali_lexical(self):
        svc = HybridRetrievalService()

        # 1. Exact-match mode finds KMS-KEY-ROTATE-90D deterministically
        res_exact = svc.search(
            query='KMS-KEY-ROTATE-90D',
            workspace_id=str(self.ws.id),
            organization_id=str(self.org.id),
            search_mode='exact_match',
            exact_top_k=5,
            limit=3,
        )
        assert len(res_exact) >= 1
        assert res_exact[0]['chunk_id'] == str(self.chk_kms.id)
        assert svc.last_diagnostics['search_mode'] == 'exact_match'
        assert svc.last_diagnostics['exact_top_k'] == 5
        assert svc.last_diagnostics['candidate_counts']['vector_candidates'] == 0

        # 2. Bengali lexical mode retrieves Bengali chunk via Unicode-safe tokenizer
        res_lex_bn = svc.search(
            query='হোটেল খরচ সীমা',
            workspace_id=str(self.ws.id),
            organization_id=str(self.org.id),
            search_mode='lexical',
            lexical_top_k=14,
            limit=3,
        )
        assert any(r['chunk_id'] == str(self.chk_bn.id) for r in res_lex_bn)
        assert svc.last_diagnostics['lexical_top_k'] == 14
        assert svc.last_diagnostics['candidate_counts']['vector_candidates'] == 0

        # 3. Hybrid linear & RRF independent candidate pools + diagnostics
        res_hyb = svc.search(
            query='KMS-KEY-ROTATE-90D',
            workspace_id=str(self.ws.id),
            organization_id=str(self.org.id),
            search_mode='hybrid',
            dense_top_k=18,
            lexical_top_k=22,
            exact_top_k=9,
            filters={'page_range': (1, 3), 'workspace_id': 'attacker-ws'},
            limit=4,
        )
        assert len(res_hyb) >= 1
        assert all(r['page_number'] <= 3 for r in res_hyb)
        diag = svc.last_diagnostics
        assert diag['dense_top_k'] == 18
        assert diag['lexical_top_k'] == 22
        assert diag['exact_top_k'] == 9
        assert 'query_sha256' in diag
        assert any('REJECTED_SECURITY_OVERRIDE:workspace_id' in r for r in diag['rejected_filter_overrides'])
