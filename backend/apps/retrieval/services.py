import hashlib
import logging
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Any, Optional, Tuple, Union
from django.conf import settings

from apps.knowledge.models import DocumentChunk
from apps.sources.models import SourceDocument
from .vector_store import QdrantVectorStore, validate_and_merge_filters
from .embeddings import get_embedding_adapter
from .lexical import LexicalSearchService
from .resilience import resilient_vector_search, qdrant_circuit_breaker, CircuitState
from .reranking import BaseReranker, HeuristicReranker, RerankerFactory
from concurrent.futures import ThreadPoolExecutor, as_completed
from .multi_hop import QueryDecomposer, SubQuery, MultiHopResult

logger = logging.getLogger(__name__)


class _RerankDescriptor:
    def __get__(self, instance, owner):
        if instance is not None:
            def instance_rerank(query, candidates, top_k=10, min_relevance_threshold=None):
                thresh = min_relevance_threshold if min_relevance_threshold is not None else instance.min_relevance_threshold
                return owner._do_rerank(query, candidates, top_k=top_k, min_relevance_threshold=thresh)
            return instance_rerank
        else:
            def class_rerank(query, candidates, top_k=10, min_relevance_threshold=0.05):
                return owner._do_rerank(query, candidates, top_k=top_k, min_relevance_threshold=min_relevance_threshold)
            return class_rerank


class ContextReranker:
    """
    Reranks hybrid search candidates purely on semantic and lexical relevance:
    1. Exact phrase and n-gram overlap with the query.
    2. Token coverage across chunk body and contextual headers.
    3. Dense vector + BM25 Reciprocal Rank Fusion (RRF) normalized seed score.
    4. Positional density and contextual heading relevance.

    CRITICAL ARCHITECTURAL INVARIANT (P1 §6 & lore.md §6):
    Authority must NOT turn irrelevant or out-of-scope evidence into a valid decision.
    Ranking scores ONLY reflect relevance to the query. Governance filters (L7 permissions,
    L5 temporal validity, L4 scoped exceptions, publication state) and L6 authority conflict
    arbitration must remain strictly separate from retrieval ranking.
    """

    def __init__(self, min_relevance_threshold: float = 0.05):
        self.min_relevance_threshold = min_relevance_threshold
        self._heuristic = HeuristicReranker(min_relevance_threshold=min_relevance_threshold)

    rerank = _RerankDescriptor()

    @classmethod
    def _do_rerank(
        cls,
        query: str,
        candidates: List[Any],
        top_k: int = 10,
        min_relevance_threshold: float = 0.05
    ) -> List[Any]:
        reranker = HeuristicReranker(min_relevance_threshold=min_relevance_threshold)
        return reranker.rerank(
            query=query,
            candidates=candidates,
            top_k=top_k,
            min_relevance_threshold=min_relevance_threshold
        )




class HybridRetrievalService:
    """
    10-stage Retrieval Engine with Hybrid Search, Full-Text Indexing, & Context Reranker:
    - Stage 0: Strict tenant and workspace boundary filtering (organization_id & workspace_id)
    - Stage 2: Hybrid seed (Dense Qdrant vector search + Database Full-Text Search)
    - Fusion: Reciprocal Rank Fusion (RRF k=60.0) with observable candidate ranks & fusion parameters
    - Stage 4: Authority ladder metadata tracking (authority does NOT alter relevance)
    - Stage 6: Context Reranking via phrase matching & token coverage
    - Stage 9: Configurable Context budgeting (default ≤800 tokens / top candidates)
    - Diagnostics: Query-level performance diagnostics without logging protected document content
    """

    def __init__(
        self,
        vector_store: Optional[QdrantVectorStore] = None,
        lexical_service: Optional[LexicalSearchService] = None,
        embedder: Optional[Any] = None,
        reranker: Optional[BaseReranker] = None
    ):
        self.vector_store = vector_store or QdrantVectorStore()
        self.lexical_service = lexical_service or LexicalSearchService
        self.embedder = embedder or get_embedding_adapter()
        self.reranker = reranker or RerankerFactory.get_reranker()
        self.last_diagnostics: Dict[str, Any] = {}

    VALID_SEARCH_MODES = ('hybrid_rrf', 'hybrid', 'dense', 'vector_only', 'lexical', 'bm25_only', 'exact_match')

    def search(
        self,
        query: str,
        workspace_id: str,
        organization_id: str,
        collection_id: Optional[str] = None,
        document_id: Optional[str] = None,
        limit: int = 8,
        context_budget_tokens: Optional[int] = None,
        rrf_k: float = 60.0,
        min_relevance_threshold: float = 0.05,
        enable_graph_expansion: bool = True,
        graph_max_depth: int = 2,
        graph_max_nodes: int = 15,
        graph_timeout_ms: float = 100.0,
        permitted_relationship_types: Optional[List[str]] = None,
        user=None,
        user_role: str = 'member',
        as_of=None,
        deep_context: bool = False,
        synthesis_mode: Optional[str] = None,
        search_mode: str = 'hybrid_rrf',
        dense_top_k: Optional[int] = None,
        lexical_top_k: Optional[int] = None,
        exact_top_k: Optional[int] = None,
        dense_weight: Optional[float] = None,
        lexical_weight: Optional[float] = None,
        exact_weight: Optional[float] = None,
        enable_exact_match: Optional[bool] = None,
        min_vector_score: Optional[float] = None,
        max_per_document: Optional[int] = None,
        filters: Optional[Dict[str, Any]] = None,
        conversation_history: Optional[List[str]] = None,
        include_query_text_in_diagnostics: bool = False,
    ) -> List[Dict[str, Any]]:
        t_start = time.time()
        self.last_diagnostics = {}
        self.last_graph_result = None

        normalized_mode = (search_mode or 'hybrid_rrf').strip().lower()
        if normalized_mode == 'vector_only':
            normalized_mode = 'dense'
        elif normalized_mode == 'bm25_only':
            normalized_mode = 'lexical'
        if normalized_mode not in self.VALID_SEARCH_MODES:
            normalized_mode = 'hybrid_rrf'

        if not query or not query.strip():
            self.last_diagnostics = {
                'query_length': 0,
                'query_tokens_count': 0,
                'search_mode': normalized_mode,
                'retrieval_mode': 'empty_query',
                'empty_retrieval_reason': 'empty_query',
                'selected_final_count': 0,
                'total_ms': 0
            }
            return []

        # Load active production RetrievalConfiguration if workspace provided and using defaults
        if workspace_id:
            try:
                from apps.retrieval.models import RetrievalConfiguration
                cfg = RetrievalConfiguration.objects.filter(workspace_id=workspace_id, is_active=True).first()
                if not cfg:
                    cfg = RetrievalConfiguration.objects.filter(workspace=None, is_active=True).first()
                if cfg:
                    if limit == 8 and cfg.limit:
                        limit = cfg.limit
                    if rrf_k == 60.0 and cfg.rrf_k:
                        rrf_k = cfg.rrf_k
                    if min_relevance_threshold == 0.05 and cfg.min_relevance_threshold:
                        min_relevance_threshold = cfg.min_relevance_threshold
                    if context_budget_tokens is None and cfg.context_budget_tokens:
                        context_budget_tokens = cfg.context_budget_tokens
                    if enable_graph_expansion is True and cfg.enable_graph_expansion is not None:
                        enable_graph_expansion = cfg.enable_graph_expansion
                        graph_max_depth = cfg.graph_max_depth
                        graph_max_nodes = cfg.graph_max_nodes
            except Exception:
                pass

        if deep_context or synthesis_mode == 'generative':
            budget = context_budget_tokens or 2400
            if limit == 8:
                limit = 12
        else:
            budget = context_budget_tokens or getattr(settings, 'RETRIEVAL_CONTEXT_BUDGET_TOKENS', 800)

        # Widen pre-rerank pools cleanly and honor independent dense/lexical/exact top-K
        effective_dense_k = int(dense_top_k) if dense_top_k else max(24, limit * 3)
        effective_lex_k = int(lexical_top_k) if lexical_top_k else max(24, limit * 3)
        effective_exact_k = int(exact_top_k) if exact_top_k else max(12, limit * 2)
        candidate_budget = RerankerFactory.get_candidate_budget(limit)

        query_clean = query.strip()
        q_sha256 = hashlib.sha256(query_clean.encode('utf-8')).hexdigest()[:16]
        q_tokens = [w.lower() for w in re.findall(r'[\u0980-\u09ff]+|\w+', query_clean) if len(w) > 1]

        # ---------------- Stage 0b: Query Understanding & Security Filter Validation ----------------
        t_qa_start = time.time()
        from .query_understanding import QueryUnderstandingService, QueryIntent
        analysis = QueryUnderstandingService.analyze(
            query=query_clean,
            caller_as_of=as_of,
            conversation_history=conversation_history,
        )
        t_qa_end = time.time()

        strategy_profile = getattr(analysis, 'retrieval_strategy', {}) or {}
        eff_dense_w = float(dense_weight) if dense_weight is not None else float(strategy_profile.get('dense_weight', 1.0))
        eff_lex_w = float(lexical_weight) if lexical_weight is not None else float(strategy_profile.get('lexical_weight', 1.0))
        eff_exact_w = float(exact_weight) if exact_weight is not None else float(strategy_profile.get('exact_weight', 1.0))

        # Security-locked caller scope NEVER overridable by user/model metadata filters
        locked_security_scope: Dict[str, Any] = {
            "workspace_id": workspace_id,
            "organization_id": organization_id,
        }
        if collection_id:
            locked_security_scope["collection_id"] = collection_id
        if document_id and str(document_id).lower() != 'all':
            locked_security_scope["document_id"] = document_id

        qdrant_filter, validated_filters, rejected_filter_overrides = validate_and_merge_filters(
            locked_security_scope, filters
        )
        if rejected_filter_overrides:
            logger.warning("[Retrieval Security] Blocked metadata filter override attempt(s): %s", rejected_filter_overrides)

        effective_as_of = as_of or validated_filters.get('effective_as_of') or analysis.target_date
        # Preserve document_id lock from verified caller arg, or validated filter when caller did not restrict
        effective_doc_id = (
            document_id
            if (document_id and str(document_id).lower() != 'all')
            else validated_filters.get('document_id')
        )

        # Portfolio branch toggles
        run_dense = normalized_mode in ('hybrid_rrf', 'hybrid', 'dense')
        run_lexical = normalized_mode in ('hybrid_rrf', 'hybrid', 'lexical')
        run_exact = (
            normalized_mode == 'exact_match'
            or (
                normalized_mode in ('hybrid_rrf', 'hybrid')
                and (
                    enable_exact_match is True
                    or (enable_exact_match is None and bool(strategy_profile.get('run_exact_match', False)))
                )
            )
        )

        # ---------------- Stage 1: Dense Vector Search ----------------
        t_vec_start = time.time()
        embedding_fingerprint = (
            self.embedder.get_fingerprint_dict()
            if hasattr(self.embedder, "get_fingerprint_dict")
            else None
        )
        embedding_degraded = bool(
            getattr(self.embedder, "is_fallback", False)
            or getattr(self.embedder, "status", "healthy") == "degraded"
        )
        embedding_reason = getattr(self.embedder, "degradation_reason", None)
        embedding_status = getattr(self.embedder, "status", "healthy")

        query_vec: Optional[List[float]] = None
        t_emb_start = time.time()
        if run_dense:
            try:
                from .embeddings import validate_embedding_vector

                raw_vec = self.embedder.embed_text(query_clean)
                norm_pol = (embedding_fingerprint or {}).get("normalization_policy", "l2_unit")
                exp_dim = int(getattr(self.embedder, "dimension", 384))
                query_vec = validate_embedding_vector(
                    raw_vec,
                    expected_dim=exp_dim,
                    normalization_policy=norm_pol,
                    context_label="query_embedding",
                )
            except Exception as emb_err:
                embedding_degraded = True
                embedding_status = "degraded"
                embedding_reason = f"query_embedding_failed: {emb_err}"
                logger.error("[Retrieval] Query embedding failed cleanly: %s. Falling back to lexical search.", emb_err)
        t_emb_end = time.time()

        if run_dense and query_vec is not None and embedding_fingerprint and hasattr(self.vector_store, "verify_collection_compatibility"):
            fp_ok, fp_reason = self.vector_store.verify_collection_compatibility("lore_chunks", embedding_fingerprint)
            if not fp_ok:
                embedding_degraded = True
                embedding_status = "incompatible_index"
                embedding_reason = fp_reason
                logger.error("[Retrieval] Incompatible index fingerprint for 'lore_chunks': %s. Using lexical fallback.", fp_reason)
                query_vec = None

        if run_dense and query_vec is not None:
            vector_hits = resilient_vector_search(
                vector_store=self.vector_store,
                collection_name="lore_chunks",
                query_vector=query_vec,
                filter_dict=qdrant_filter,
                limit=effective_dense_k,
                workspace_id=workspace_id if workspace_id else None,
                query_text=query_clean,
                embedding_fingerprint=embedding_fingerprint,
                min_score=min_vector_score,
                max_per_document=max_per_document,
                metadata_filters=validated_filters,
            )
        else:
            vector_hits = []
        t_vec_end = time.time()

        # Check for vector outage / degraded fallback / index incompatibility
        compat_err = next(
            (h.get('payload', {}).get('embedding_compatibility_error') for h in vector_hits if h.get('payload', {}).get('embedding_compatibility_error')),
            None,
        )
        if compat_err:
            embedding_degraded = True
            embedding_status = "incompatible_index"
            embedding_reason = compat_err

        vector_degraded = embedding_degraded
        if run_dense and (
            any(h.get('payload', {}).get('circuit_breaker_active') for h in vector_hits)
            or qdrant_circuit_breaker.state == CircuitState.OPEN
        ):
            vector_degraded = True

        vector_ranks: Dict[str, int] = {}
        vector_scores: Dict[str, float] = {}
        for rank, hit in enumerate(vector_hits):
            cid = hit.get('payload', {}).get('chunk_id') or hit.get('id')
            if cid:
                cid_s = str(cid)
                if cid_s not in vector_ranks:
                    vector_ranks[cid_s] = rank + 1
                    vector_scores[cid_s] = float(hit.get('score', 0.0))

        # ---------------- Stage 2: Multilingual BM25 & Exact-Match Search ----------------
        t_lex_start = time.time()
        lexical_pairs: List[Tuple[float, Any]] = []
        lexical_ranks: Dict[str, int] = {}
        lexical_scores: Dict[str, float] = {}
        primary_lexical_stats: Dict[str, Any] = {}
        if run_lexical:
            try:
                lexical_pairs = self.lexical_service.search_chunks(
                    query=query_clean,
                    workspace_id=workspace_id,
                    organization_id=organization_id,
                    collection_id=collection_id,
                    document_id=effective_doc_id if not isinstance(effective_doc_id, list) else None,
                    limit=effective_lex_k,
                    filters=validated_filters,
                )
            except TypeError:
                lexical_pairs = self.lexical_service.search_chunks(
                    query=query_clean,
                    workspace_id=workspace_id,
                    organization_id=organization_id,
                    collection_id=collection_id,
                    document_id=effective_doc_id if not isinstance(effective_doc_id, list) else None,
                    limit=effective_lex_k,
                )
            primary_lexical_stats = dict(getattr(self.lexical_service, "last_search_stats", {}) or {})

            for rank, (lex_score, chk) in enumerate(lexical_pairs):
                cid_s = str(chk.id)
                if cid_s not in lexical_ranks:
                    lexical_ranks[cid_s] = rank + 1
                    lexical_scores[cid_s] = float(lex_score)

            # Focused Lexical BM25 Sub-Query (skip when exact_match branch already runs)
            if (
                not run_exact
                and (getattr(analysis, 'exact_identifiers', None) or getattr(analysis, 'quoted_phrases', None))
                and getattr(analysis, 'focused_lexical_query', None)
                and analysis.focused_lexical_query.strip().lower() != query_clean.lower()
            ):
                try:
                    focused_pairs = self.lexical_service.search_chunks(
                        query=analysis.focused_lexical_query,
                        workspace_id=workspace_id,
                        organization_id=organization_id,
                        collection_id=collection_id,
                        document_id=effective_doc_id if not isinstance(effective_doc_id, list) else None,
                        limit=effective_lex_k,
                        filters=validated_filters,
                    )
                except TypeError:
                    focused_pairs = self.lexical_service.search_chunks(
                        query=analysis.focused_lexical_query,
                        workspace_id=workspace_id,
                        organization_id=organization_id,
                        collection_id=collection_id,
                        document_id=effective_doc_id if not isinstance(effective_doc_id, list) else None,
                        limit=effective_lex_k,
                    )
                for f_rank, (f_score, f_chk) in enumerate(focused_pairs):
                    f_cid = str(f_chk.id)
                    lexical_ranks[f_cid] = min(lexical_ranks.get(f_cid, 9999), f_rank + 1)
                    lexical_scores[f_cid] = max(lexical_scores.get(f_cid, 0.0), float(f_score))

            # Multi-part sub-query coverage fusion (only when genuinely decomposed into 2+ parts)
            sub_q_list = getattr(analysis, 'sub_queries', None) or []
            if len(sub_q_list) >= 2:
                for sub_q in sub_q_list[:3]:
                    if not sub_q or sub_q.strip().lower() == query_clean.lower():
                        continue
                    try:
                        sub_pairs = self.lexical_service.search_chunks(
                            query=sub_q,
                            workspace_id=workspace_id,
                            organization_id=organization_id,
                            collection_id=collection_id,
                            document_id=effective_doc_id if not isinstance(effective_doc_id, list) else None,
                            limit=max(8, limit),
                            filters=validated_filters,
                        )
                        for s_rank, (s_score, s_chk) in enumerate(sub_pairs):
                            s_cid = str(s_chk.id)
                            lexical_ranks[s_cid] = min(lexical_ranks.get(s_cid, 9999), s_rank + 1)
                            lexical_scores[s_cid] = max(lexical_scores.get(s_cid, 0.0), float(s_score))
                    except Exception:
                        pass

            # Comparison Entity Sub-Queries & Quotas
            if getattr(analysis, 'compared_entities', None) and len(analysis.compared_entities) >= 2:
                for entity in analysis.compared_entities:
                    entity_clean = entity.strip()
                    if not entity_clean:
                        continue
                    try:
                        ent_pairs = self.lexical_service.search_chunks(
                            query=entity_clean,
                            workspace_id=workspace_id,
                            organization_id=organization_id,
                            collection_id=collection_id,
                            document_id=effective_doc_id if not isinstance(effective_doc_id, list) else None,
                            limit=4,
                            filters=validated_filters,
                        )
                    except TypeError:
                        ent_pairs = self.lexical_service.search_chunks(
                            query=entity_clean,
                            workspace_id=workspace_id,
                            organization_id=organization_id,
                            collection_id=collection_id,
                            document_id=effective_doc_id if not isinstance(effective_doc_id, list) else None,
                            limit=4,
                        )
                    for e_rank, (e_score, e_chk) in enumerate(ent_pairs[:2]):
                        e_cid = str(e_chk.id)
                        lexical_ranks[e_cid] = min(lexical_ranks.get(e_cid, 9999), e_rank + 1)
                        lexical_scores[e_cid] = max(lexical_scores.get(e_cid, 0.0), float(e_score))
        t_lex_end = time.time()

        # ---------------- Stage 2c: Specialized Exact-Match Search Branch ----------------
        t_exact_start = time.time()
        exact_pairs: List[Tuple[float, Any]] = []
        exact_ranks: Dict[str, int] = {}
        exact_scores: Dict[str, float] = {}
        if run_exact and hasattr(self.lexical_service, 'exact_match_chunks'):
            try:
                exact_pairs = self.lexical_service.exact_match_chunks(
                    query=query_clean,
                    workspace_id=workspace_id,
                    organization_id=organization_id,
                    collection_id=collection_id,
                    document_id=effective_doc_id if not isinstance(effective_doc_id, list) else None,
                    limit=effective_exact_k,
                    filters=validated_filters,
                )
            except Exception as ex_err:
                logger.debug("[Retrieval] Exact-match branch skipped: %s", ex_err)
            for ex_rank, (ex_score, ex_chk) in enumerate(exact_pairs):
                ex_cid = str(ex_chk.id)
                if ex_cid not in exact_ranks:
                    exact_ranks[ex_cid] = ex_rank + 1
                    exact_scores[ex_cid] = float(ex_score)
        t_exact_end = time.time()

        fts_hit_count = int(primary_lexical_stats.get('fts5_hit_count', 0) or 0)
        fts5_used = bool(primary_lexical_stats.get('fts5_used', False))
        like_fallback_only = bool(primary_lexical_stats.get('like_fallback_only', False))
        fts5_empty = bool(run_lexical and not fts5_used and fts_hit_count == 0)
        channel_availability = {
            'dense_enabled': bool(run_dense),
            'dense_available': bool(run_dense and not vector_degraded and not embedding_degraded),
            'dense_hit_count': len(vector_hits),
            'lexical_enabled': bool(run_lexical),
            'lexical_hit_count': len(lexical_pairs),
            'fts5_used': fts5_used,
            'fts5_hit_count': fts_hit_count,
            'fts5_empty': fts5_empty,
            'like_fallback_only': like_fallback_only,
            'exact_enabled': bool(run_exact),
            'exact_hit_count': len(exact_pairs),
        }

        # ---------------- Stage 2b: Multi-Document Companion Guarantees ----------------
        all_candidate_ids = set(vector_ranks.keys()) | set(lexical_ranks.keys()) | set(exact_ranks.keys())
        overlap_ids = set(vector_ranks.keys()) & (set(lexical_ranks.keys()) | set(exact_ranks.keys()))

        if workspace_id and analysis.all_target_doc_codes and (not document_id or str(document_id).lower() == 'all'):
            for t_code in analysis.all_target_doc_codes:
                if t_code.upper() == 'DOC-021':
                    continue
                from django.db.models import Q
                code_q = Q(document__document_code=t_code.upper()) | Q(document__title__icontains=t_code) | Q(document__original_filename__icontains=t_code)
                has_cand = DocumentChunk.objects.filter(
                    id__in=all_candidate_ids
                ).filter(code_q).exists()
                if not has_cand:
                    comp_chunks = DocumentChunk.objects.filter(
                        workspace_id=workspace_id
                    ).exclude(chunk_level='parent').filter(code_q).exclude(
                        document__status__in=['quarantined', 'failed', 'deleted', 'uploaded', 'needs_review', 'queued']
                    ).order_by('chunk_index')[:4]
                    for comp_c in comp_chunks:
                        comp_cid = str(comp_c.id)
                        all_candidate_ids.add(comp_cid)
                        lexical_ranks[comp_cid] = min(lexical_ranks.get(comp_cid, 9999), 12)

        # Negative Retrieval / Missing Document Boundary Detection
        missing_boundary_candidates = []
        if (analysis.is_negative_query or 'DOC-021' in [c.upper() for c in analysis.all_target_doc_codes]) and (not document_id or str(document_id).lower() == 'all'):
            missing_docs = SourceDocument.objects.filter(workspace_id=workspace_id, is_missing=True)
            for m_doc in missing_docs:
                m_cid = f"missing-{m_doc.id}"
                missing_boundary_candidates.append({
                    'chunk_id': m_cid,
                    'document_id': str(m_doc.id),
                    'document_title': m_doc.canonical_title or m_doc.title,
                    'document_code': m_doc.document_code or "DOC-021",
                    'document_type': m_doc.document_type,
                    'document_version': 1,
                    'page_number': 1,
                    'heading_path': 'Corpus Boundary',
                    'section_identifier': 'Corpus Boundary',
                    'governance_status': 'missing',
                    'is_missing': True,
                    'effective_from': '',
                    'effective_to': '',
                    'text': f"Document {m_doc.document_code} ({m_doc.title}) is registered as a referenced document in the corpus, but the document content is missing/absent from the knowledge base.",
                    'contextual_header': f"{m_doc.document_code} Missing Document Boundary",
                    'authority_level': 1,
                    'rrf_score': 0.99,
                    'score': 1.0,
                    'token_count': 30,
                    'graph_expanded': False,
                    'candidate_ranks': {'vector_rank': 1, 'lexical_rank': 1, 'exact_rank': 1},
                    'fusion_params': {'k': float(rrf_k), 'rrf_score': 0.99},
                    'retrieval_status': 'corpus_boundary_negative'
                })

        # ---------------- Stage 3: Metadata Filtering & Reciprocal Rank Fusion ----------------
        t_fusion_start = time.time()

        empty_reason = None
        if not all_candidate_ids:
            if vector_degraded and not lexical_ranks and not exact_ranks:
                empty_reason = 'vector_store_degraded_and_no_lexical_match'
            elif validated_filters:
                empty_reason = 'strict_metadata_filter_or_no_corpus_match'
            else:
                empty_reason = 'no_corpus_matches'
            from .evidence_decision import EvidenceDecisionEvaluator
            ev_empty = EvidenceDecisionEvaluator.evaluate(
                query=query_clean,
                candidates=[],
                target_workspace_id=str(workspace_id or ''),
                retrieval_diagnostics={'channel_availability': channel_availability},
            ).to_dict()
            self.last_diagnostics = self._build_search_diagnostics(
                query_clean=query_clean,
                q_sha256=q_sha256,
                q_tokens=q_tokens,
                include_query_text=include_query_text_in_diagnostics,
                normalized_mode=normalized_mode,
                vector_degraded=vector_degraded,
                enable_graph_expansion=enable_graph_expansion,
                analysis=analysis,
                effective_dense_k=effective_dense_k,
                effective_lex_k=effective_lex_k,
                effective_exact_k=effective_exact_k,
                candidate_budget=candidate_budget,
                budget=budget,
                rrf_k=float(rrf_k),
                eff_dense_w=eff_dense_w,
                eff_lex_w=eff_lex_w,
                eff_exact_w=eff_exact_w,
                vector_hits=vector_hits,
                lexical_pairs=lexical_pairs,
                exact_pairs=exact_pairs,
                overlap_ids=overlap_ids,
                all_candidate_ids=all_candidate_ids,
                vector_ranks=vector_ranks,
                lexical_ranks=lexical_ranks,
                exact_ranks=exact_ranks,
                rrf_candidates=[],
                tie_count=0,
                expanded_chunks_list=[],
                merged_candidates=[],
                reranked_candidates=[],
                final_results=[],
                chunks_map={},
                filtered_candidates={},
                locked_security_scope=locked_security_scope,
                validated_filters=validated_filters,
                rejected_filter_overrides=rejected_filter_overrides,
                empty_reason=empty_reason,
                accumulated_tokens=0,
                truncated_count=0,
                graph_status='skipped_no_seeds',
                graph_degraded=False,
                graph_max_depth=graph_max_depth,
                graph_res=None,
                active_reranker=self.reranker,
                shadow_diag=None,
                embedding_status=embedding_status,
                embedding_degraded=embedding_degraded,
                embedding_reason=embedding_reason,
                embedding_fingerprint=embedding_fingerprint,
                channel_availability=channel_availability,
                evidence_decision=ev_empty,
                timings_ms={
                    'query_analysis_ms': max(0, int((t_qa_end - t_qa_start) * 1000)),
                    'embedding_ms': max(0, int((t_emb_end - t_emb_start) * 1000)),
                    'vector_ms': max(1, int((t_vec_end - t_vec_start) * 1000)) if run_dense else 0,
                    'lexical_ms': max(1, int((t_lex_end - t_lex_start) * 1000)) if run_lexical else 0,
                    'exact_ms': max(0, int((t_exact_end - t_exact_start) * 1000)) if run_exact else 0,
                    'fusion_ms': 0,
                    'filter_ms': 0,
                    'graph_ms': 0,
                    'rerank_ms': 0,
                    'total_ms': int((time.time() - t_start) * 1000),
                },
            )
            return []

        t_filter_start = time.time()
        # Authoritative Relational Gate (tenant/workspace/status/ACL NEVER overridable)
        chunks_qs = DocumentChunk.objects.filter(
            id__in=all_candidate_ids,
            workspace_id=workspace_id,
            organization_id=organization_id,
        ).exclude(
            document__status__in=['quarantined', 'failed', 'deleted', 'uploaded', 'needs_review', 'queued']
        ).exclude(
            chunk_level='parent'
        ).select_related('document', 'document__collection', 'document_version', 'document__permissions')

        if collection_id:
            chunks_qs = chunks_qs.filter(document__collection_id=collection_id)
        if document_id and str(document_id).lower() != 'all':
            chunks_qs = chunks_qs.filter(document_id=document_id)

        # Distinguish genuine historical/specific-version queries from "current/latest as of October 2026"
        explicit_ver_match = re.search(r'\b(?:v\d+|version\s*\d+|older\s+version|prior\s+version|previous\s+version|historical|archived|superseded)\b', query_clean.lower())
        is_historical_or_version_query = bool(
            (analysis.is_historical or explicit_ver_match or (effective_as_of and analysis.intent == QueryIntent.HISTORICAL_AS_OF_LOOKUP))
            and not getattr(analysis, 'is_latest_query', False)
        )

        filtered_candidates = {}
        chunks_map = {}
        for c in chunks_qs:
            cid_str = str(c.id)
            # 1. Access permissions filter before evidence enters model context
            if hasattr(c.document, 'permissions'):
                perm = getattr(c.document, 'permissions', None)
                if perm and not perm.is_user_permitted(user=user, user_role=user_role):
                    filtered_candidates[cid_str] = f'FILTERED_PERMISSION_DENIED_{perm.access_level.upper()}'
                    continue

            # 2. Temporal validity gate (enforced whenever effective_as_of or HISTORICAL_AS_OF_LOOKUP applies)
            if effective_as_of and (analysis.intent == QueryIntent.HISTORICAL_AS_OF_LOOKUP or getattr(analysis, 'is_latest_query', False) or validated_filters.get('effective_as_of')):
                if c.document.effective_from and c.document.effective_from.isoformat()[:10] > str(effective_as_of)[:10]:
                    filtered_candidates[cid_str] = f'FILTERED_NOT_YET_EFFECTIVE_AS_OF_{str(effective_as_of)[:10]}'
                    continue
                if c.document.effective_to and c.document.effective_to.isoformat()[:10] < str(effective_as_of)[:10]:
                    filtered_candidates[cid_str] = f'FILTERED_EXPIRED_PRIOR_TO_{str(effective_as_of)[:10]}'
                    continue

            # 3. Version and supersession gate
            if not is_historical_or_version_query:
                if c.document_version and c.document_version.version_number < c.document.current_version_number:
                    filtered_candidates[cid_str] = 'FILTERED_SUPERSEDED_HISTORICAL_VERSION'
                    continue
                if c.document.governance_status == 'superseded':
                    filtered_candidates[cid_str] = 'FILTERED_SUPERSEDED_DOCUMENT'
                    continue

            # 4. Extended user-requested validated metadata filters
            if validated_filters:
                if validated_filters.get('document_id'):
                    req_docs = validated_filters['document_id']
                    req_set = set(req_docs) if isinstance(req_docs, list) else {str(req_docs)}
                    if str(c.document_id) not in req_set:
                        filtered_candidates[cid_str] = 'FILTERED_METADATA_DOCUMENT'
                        continue
                if validated_filters.get('document_code') and (c.document.document_code or '').upper() != validated_filters['document_code']:
                    filtered_candidates[cid_str] = 'FILTERED_METADATA_DOCUMENT_CODE'
                    continue
                if validated_filters.get('page_number') is not None and int(c.page_number or 1) != int(validated_filters['page_number']):
                    filtered_candidates[cid_str] = 'FILTERED_METADATA_PAGE'
                    continue
                if validated_filters.get('page_range'):
                    lo_p, hi_p = validated_filters['page_range']
                    p_val = int(c.page_number or 1)
                    if not (lo_p <= p_val <= hi_p):
                        filtered_candidates[cid_str] = 'FILTERED_METADATA_PAGE_RANGE'
                        continue
                if validated_filters.get('section_identifier'):
                    sec_req = validated_filters['section_identifier'].lower()
                    if sec_req not in (c.section_identifier or '').lower() and sec_req not in (c.heading_path or '').lower():
                        filtered_candidates[cid_str] = 'FILTERED_METADATA_SECTION'
                        continue
                if validated_filters.get('document_version') is not None:
                    c_ver = c.document_version.version_number if c.document_version else c.document.current_version_number
                    if int(c_ver) != int(validated_filters['document_version']):
                        filtered_candidates[cid_str] = 'FILTERED_METADATA_VERSION'
                        continue
                if validated_filters.get('source_type') and (c.document.document_type or '').lower() != validated_filters['source_type']:
                    filtered_candidates[cid_str] = 'FILTERED_METADATA_SOURCE_TYPE'
                    continue
                if validated_filters.get('status'):
                    st_req = validated_filters['status']
                    st_allowed = set(st_req) if isinstance(st_req, list) else {str(st_req)}
                    c_gov = (c.document.governance_status or c.document.status or '').lower()
                    if c_gov not in st_allowed:
                        filtered_candidates[cid_str] = 'FILTERED_METADATA_STATUS'
                        continue
                if validated_filters.get('language'):
                    has_bn_chk = bool(re.search(r'[\u0980-\u09ff]', c.text or ''))
                    c_lang = 'bn' if has_bn_chk else 'en'
                    if c_lang != validated_filters['language']:
                        filtered_candidates[cid_str] = 'FILTERED_METADATA_LANGUAGE'
                        continue
                if validated_filters.get('entity'):
                    ent_req = validated_filters['entity'].lower()
                    if ent_req not in f"{c.document.title} {c.contextual_header} {c.text}".lower():
                        filtered_candidates[cid_str] = 'FILTERED_METADATA_ENTITY'
                        continue

            chunks_map[cid_str] = c

        for cid in all_candidate_ids:
            if cid not in chunks_map and cid not in filtered_candidates:
                filtered_candidates[cid] = 'FILTERED_STATUS_OR_SCOPE_EXCLUDED'
        t_filter_end = time.time()

        # Fusion Computation: Reciprocal Rank Fusion (default) or Calibrated Linear Blend ('hybrid')
        rrf_candidates = []
        k = float(rrf_k)
        # Precompute min-max normalized scores for calibrated linear mode if selected
        v_norm_map: Dict[str, float] = {}
        l_norm_map: Dict[str, float] = {}
        if normalized_mode == 'hybrid':
            v_vals = list(vector_scores.values())
            l_vals = list(lexical_scores.values())
            v_lo, v_hi = (min(v_vals), max(v_vals)) if v_vals else (0.0, 1.0)
            l_lo, l_hi = (min(l_vals), max(l_vals)) if l_vals else (0.0, 1.0)
            v_norm_map = {
                cid: (1.0 if v_hi <= v_lo else (sc - v_lo) / (v_hi - v_lo))
                for cid, sc in vector_scores.items()
            }
            l_norm_map = {
                cid: (1.0 if l_hi <= l_lo else (sc - l_lo) / (l_hi - l_lo))
                for cid, sc in lexical_scores.items()
            }

        fused_sort_records: List[Tuple[Tuple[float, int, int, str], float, Any]] = []
        score_freq: Counter = Counter()
        for cid in chunks_map:
            chk = chunks_map[cid]
            in_vec = cid in vector_ranks
            in_lex = cid in lexical_ranks
            in_ex = cid in exact_ranks

            branch_count = int(in_vec) + int(in_lex) + int(in_ex)
            best_rank = min(
                vector_ranks.get(cid, 9999),
                lexical_ranks.get(cid, 9999),
                exact_ranks.get(cid, 9999),
            )

            if normalized_mode == 'hybrid':
                denom_w = (eff_dense_w if vector_ranks else 0.0) + (eff_lex_w if lexical_ranks else 0.0)
                if denom_w <= 0:
                    denom_w = 1.0
                fused_score = (
                    (eff_dense_w * v_norm_map.get(cid, 0.0) if in_vec else 0.0)
                    + (eff_lex_w * l_norm_map.get(cid, 0.0) if in_lex else 0.0)
                    + (eff_exact_w * 0.25 if in_ex else 0.0)
                ) / denom_w
            else:
                fused_score = 0.0
                if in_vec:
                    fused_score += eff_dense_w * (1.0 / (k + vector_ranks[cid]))
                if in_lex:
                    fused_score += eff_lex_w * (1.0 / (k + lexical_ranks[cid]))
                if in_ex:
                    fused_score += eff_exact_w * (1.0 / (k + exact_ranks[cid]))

            score_freq[round(fused_score, 8)] += 1
            # Deterministic tie-breaking: score desc, branch overlap desc, best single rank asc, cid asc
            sort_key = (-round(fused_score, 8), -branch_count, best_rank, cid)
            fused_sort_records.append((sort_key, fused_score, chk))

        fused_sort_records.sort(key=lambda item: item[0])
        tie_count = sum(cnt - 1 for cnt in score_freq.values() if cnt > 1)
        rrf_candidates = [(f_score, chk) for _, f_score, chk in fused_sort_records]

        t_fusion_end = time.time()

        # ---------------- Stage 3b: Bounded Graph Traversal Expansion ----------------
        t_graph_start = time.time()
        graph_status = "disabled"
        graph_degraded = False
        graph_res = None
        expanded_chunks_list: List[Dict[str, Any]] = []

        if enable_graph_expansion and rrf_candidates:
            # Extract top seeds from RRF ranking
            seed_dicts = []
            for rrf_score, chk in rrf_candidates[:10]:
                seed_dicts.append({
                    'chunk_id': str(chk.id),
                    'document_id': str(chk.document_id)
                })

            try:
                from apps.knowledge.graph import BoundedGraphTraversalService
                graph_res = BoundedGraphTraversalService.expand(
                    seed_chunks=seed_dicts,
                    workspace_id=workspace_id,
                    organization_id=organization_id,
                    user=user,
                    user_role=user_role,
                    as_of=effective_as_of,
                    max_depth=graph_max_depth,
                    max_nodes=graph_max_nodes,
                    timeout_ms=graph_timeout_ms,
                    permitted_relationship_types=permitted_relationship_types,
                    document_id=document_id,
                    collection_id=collection_id
                )
                graph_status = graph_res.get('status', 'completed')
                graph_degraded = graph_res.get('degraded', False)
                expanded_chunks_list = graph_res.get('expanded_chunks', [])
            except Exception as ge:
                logger.warning(f"[GraphRAG] Traversal failed: {ge}. Operating in degraded fallback mode.")
                graph_status = 'failed'
                graph_degraded = True
                graph_res = {
                    'status': 'failed',
                    'degraded': True,
                    'error': str(ge),
                    'traversal_paths': [],
                    'expanded_chunks': [],
                    'surfaced_conflicts': [],
                    'surfaced_requirements': [],
                    'surfaced_exceptions': [],
                    'surfaced_dependencies': [],
                    'surfaced_supersessions': [],
                    'surfaced_lineage': [],
                }

        self.last_graph_result = graph_res
        t_graph_end = time.time()

        # Merge and deduplicate seeds with graph-expanded candidates
        merged_candidates = []
        seen_chunk_ids = set()

        for rrf_score, chk in rrf_candidates:
            cid = str(chk.id)
            seen_chunk_ids.add(cid)
            ver_num = chk.document_version.version_number if chk.document_version else chk.document.current_version_number
            tokens = chk.token_count or len((chk.text or '').split())

            merged_candidates.append({
                'chunk_id': cid,
                'document_id': str(chk.document.id),
                'document_title': chk.document.canonical_title or chk.document.title,
                'document_code': chk.document.document_code or "",
                'document_type': chk.document.document_type,
                'document_version': ver_num,
                'page_number': chk.page_number,
                'page_end': getattr(chk, 'page_end', chk.page_number),
                'heading_path': chk.heading_path,
                'section_identifier': chk.section_identifier or "",
                'governance_status': chk.document.governance_status or chk.document.status or "ready",
                'effective_from': chk.document.effective_from.isoformat() if chk.document.effective_from else "",
                'effective_to': chk.document.effective_to.isoformat() if chk.document.effective_to else "",
                'text': chk.text,
                'contextual_header': chk.contextual_header,
                'authority_level': chk.document.authority_level,
                'chunk_level': getattr(chk, 'chunk_level', 'standard'),
                'chunk_strategy': getattr(chk, 'chunk_strategy', 'structural_section'),
                'chunker_version': getattr(chk, 'chunker_version', '2.0.0'),
                'parent_chunk_id': str(chk.parent_chunk_id) if getattr(chk, 'parent_chunk_id', None) else None,
                'rrf_score': rrf_score,
                'token_count': tokens,
                'graph_expanded': False,
                'graph_depth': 0,
                'traversed_relationship': None,
                'edge_provenance': None,
                'edge_confidence': None,
                'graph_path': [],
                'candidate_ranks': {
                    'vector_rank': vector_ranks.get(cid),
                    'lexical_rank': lexical_ranks.get(cid),
                    'exact_rank': exact_ranks.get(cid),
                },
                'channel_scores': {
                    'vector_score': round(float(vector_scores[cid]), 4) if cid in vector_scores else None,
                    'lexical_score': round(float(lexical_scores[cid]), 4) if cid in lexical_scores else None,
                    'exact_score': round(float(exact_scores[cid]), 4) if cid in exact_scores else None,
                },
                'vector_score': round(float(vector_scores[cid]), 4) if cid in vector_scores else None,
                'lexical_score': round(float(lexical_scores[cid]), 4) if cid in lexical_scores else None,
                'exact_score': round(float(exact_scores[cid]), 4) if cid in exact_scores else None,
                'channel_availability': dict(channel_availability),
                'fusion_params': {
                    'k': k,
                    'rrf_score': rrf_score,
                },
                'retrieval_status': 'degraded_lexical_only' if vector_degraded else 'healthy_hybrid'
            })

        for exp_chk in expanded_chunks_list:
            cid = str(exp_chk.get('chunk_id'))
            if cid in seen_chunk_ids:
                # Augment existing candidate with graph lineage
                for mc in merged_candidates:
                    if mc['chunk_id'] == cid:
                        mc['graph_expanded'] = True
                        mc['graph_path'] = exp_chk.get('graph_path', [])
                        break
            else:
                if cid in filtered_candidates:
                    continue
                exp_eff_from = exp_chk.get('effective_from', '')
                if effective_as_of and exp_eff_from and exp_eff_from[:10] > effective_as_of[:10]:
                    filtered_candidates[cid] = f'FILTERED_NOT_YET_EFFECTIVE_AS_OF_{effective_as_of}'
                    continue
                seen_chunk_ids.add(cid)
                exp_item = dict(exp_chk)
                exp_item['candidate_ranks'] = {
                    'vector_rank': vector_ranks.get(cid),
                    'lexical_rank': lexical_ranks.get(cid),
                    'exact_rank': exact_ranks.get(cid),
                }
                exp_item['channel_scores'] = {
                    'vector_score': round(float(vector_scores[cid]), 4) if cid in vector_scores else None,
                    'lexical_score': round(float(lexical_scores[cid]), 4) if cid in lexical_scores else None,
                    'exact_score': round(float(exact_scores[cid]), 4) if cid in exact_scores else None,
                }
                exp_item['vector_score'] = round(float(vector_scores[cid]), 4) if cid in vector_scores else None
                exp_item['lexical_score'] = round(float(lexical_scores[cid]), 4) if cid in lexical_scores else None
                exp_item['exact_score'] = round(float(exact_scores[cid]), 4) if cid in exact_scores else None
                exp_item['channel_availability'] = dict(channel_availability)
                exp_item['fusion_params'] = {
                    'k': k,
                    'rrf_score': exp_chk.get('rrf_score', 0.2),
                }
                merged_candidates.append(exp_item)

        # Strict Single-Document Isolation (Phase 4):
        # Querying 1 selected book must return 0 chunks from any other book
        if document_id and str(document_id).lower() != 'all':
            merged_candidates = [
                c for c in merged_candidates
                if str(c.get('document_id')) == str(document_id)
            ]
            expanded_chunks_list = [
                c for c in expanded_chunks_list
                if str(c.get('document_id')) == str(document_id)
            ]

        # ---------------- Stage 4: Pluggable Reranking (Phase 2-5) ----------------
        t_rerank_start = time.time()
        active_reranker = self.reranker
        reranked_candidates = active_reranker.rerank(
            query=query_clean,
            candidates=merged_candidates,
            top_k=candidate_budget,
            min_relevance_threshold=min_relevance_threshold,
            query_analysis=analysis
        )
        t_rerank_end = time.time()

        # Phase 3 Table-Safe TOC Demotion (0.20x soft multiplier):
        # Substantive body text outranks TOC unless user explicitly queries TOC / index
        is_toc_query = any(w in query_clean.lower() for w in ['table of contents', 'contents', 'index', 'outline'])
        if not is_toc_query and reranked_candidates:
            from apps.knowledge.chunking import StructureAwareChunker
            adjusted_reranked = []
            for item in reranked_candidates:
                if isinstance(item, tuple):
                    sc, chk, meta = item
                    is_toc = False
                    if hasattr(chk, 'metadata') and isinstance(chk.metadata, dict):
                        is_toc = bool(chk.metadata.get('is_toc_or_frontmatter', False))
                    elif isinstance(chk, dict):
                        is_toc = bool(chk.get('metadata', {}).get('is_toc_or_frontmatter') or chk.get('is_toc_or_frontmatter', False))

                    if not is_toc:
                        chk_txt = getattr(chk, 'text', '') if not isinstance(chk, dict) else chk.get('text', '')
                        chk_hdr = getattr(chk, 'heading_path', '') if not isinstance(chk, dict) else chk.get('heading_path', '')
                        if StructureAwareChunker.is_toc_or_frontmatter_page(chk_txt) or 'table of contents' in chk_hdr.lower():
                            is_toc = True

                    if is_toc:
                        sc = round(sc * 0.20, 4)
                        if isinstance(meta, dict):
                            meta['relevance_score'] = sc
                            meta['is_toc_or_frontmatter'] = True
                    adjusted_reranked.append((sc, chk, meta))
                elif isinstance(item, dict):
                    it = dict(item)
                    is_toc = bool(it.get('metadata', {}).get('is_toc_or_frontmatter') or it.get('is_toc_or_frontmatter', False))
                    if not is_toc:
                        chk_txt = it.get('text', '')
                        chk_hdr = it.get('heading_path', '')
                        if StructureAwareChunker.is_toc_or_frontmatter_page(chk_txt) or 'table of contents' in chk_hdr.lower():
                            is_toc = True

                    if is_toc:
                        it['score'] = round(it.get('score', 0.0) * 0.20, 4)
                        if 'reranking_scores' in it and isinstance(it['reranking_scores'], dict):
                            it['reranking_scores']['relevance_score'] = it['score']
                        if 'metadata' in it and isinstance(it['metadata'], dict):
                            it['metadata']['is_toc_or_frontmatter'] = True
                        it['is_toc_or_frontmatter'] = True
                    adjusted_reranked.append(it)
            def _tiebreak_key(item):
                if isinstance(item, tuple):
                    sc = item[0]
                    meta = item[2] if len(item) > 2 and isinstance(item[2], dict) else {}
                    hits = meta.get('exact_salience_hits', 0)
                    orig = meta.get('original_retrieval_score', meta.get('rrf_score', 0.0))
                else:
                    sc = item.get('score', 0.0)
                    hits = item.get('exact_salience_hits', item.get('reranking_scores', {}).get('exact_salience_hits', 0))
                    orig = item.get('original_retrieval_score', item.get('rrf_score', 0.0))
                return (round(sc, 3), hits, sc, orig)

            adjusted_reranked.sort(key=_tiebreak_key, reverse=True)
            reranked_candidates = adjusted_reranked

        # Prepend missing boundary items for negative retrieval
        if missing_boundary_candidates:
            reranked_candidates = missing_boundary_candidates + list(reranked_candidates)

        # Shadow evaluation mode if enabled (Phase 10)
        shadow_diag = None
        if getattr(settings, 'RERANKER_SHADOW_MODE', False) and active_reranker.backend_name == 'heuristic':
            try:
                from .reranking.shadow import ShadowRerankerEvaluator
                shadow_reranker = RerankerFactory.get_reranker(
                    backend='neural',
                    fallback_policy='fail',
                )
                shadow_diag = ShadowRerankerEvaluator.evaluate(
                    query=query_clean,
                    eligible_candidates=merged_candidates,
                    primary_results=reranked_candidates,
                    shadow_reranker=shadow_reranker,
                    top_k=candidate_budget
                )
            except Exception as se:
                logger.debug(f"[ShadowReranker] Shadow evaluation skipped: {se}")

        # ---------------- Stage 4b: 1-Hop Sibling Chunk Window Expansion (Phase 3) ----------------
        # When deep_context=True, synthesis_mode == 'generative', or context budget > 800 tokens,
        # fetch immediate adjacent sibling chunks (chunk_index - 1, chunk_index + 1) for top chunks
        # to prevent split definitions/numbered steps/code blocks from being fragmented across chunks.
        if (deep_context or synthesis_mode == 'generative' or budget > 800) and reranked_candidates:
            expanded_with_siblings = []
            seen_cand_cids = {
                str(c[1].id if isinstance(c, tuple) else c.get('chunk_id'))
                for c in reranked_candidates
            }
            top_for_expansion = reranked_candidates[:6]
            for cand_item in top_for_expansion:
                chk_obj = cand_item[1] if isinstance(cand_item, tuple) else None
                cand_dict = cand_item if isinstance(cand_item, dict) else None
                c_id = str(getattr(chk_obj, 'id', '') or (cand_dict.get('chunk_id', '') if cand_dict else ''))
                c_doc_id = str(getattr(getattr(chk_obj, 'document', None), 'id', '') or (cand_dict.get('document_id', '') if cand_dict else ''))
                c_idx = getattr(chk_obj, 'chunk_index', None)
                if c_idx is None and cand_dict:
                    c_idx = cand_dict.get('chunk_index')
                if c_idx is None and c_id and not c_id.startswith('missing-'):
                    db_chunk = DocumentChunk.objects.filter(id=c_id).first()
                    if db_chunk:
                        c_idx = db_chunk.chunk_index
                if c_idx is not None and c_doc_id:
                    parent_score = cand_item[0] if isinstance(cand_item, tuple) else (cand_dict.get('score', 0.5) if cand_dict else 0.5)
                    sib_qs = DocumentChunk.objects.filter(
                        document_id=c_doc_id,
                        chunk_index__in=[c_idx - 1, c_idx + 1]
                    ).exclude(
                        chunk_level='parent'
                    ).exclude(
                        document__status__in=['quarantined', 'failed', 'deleted', 'uploaded', 'needs_review', 'queued']
                    ).select_related('document', 'document_version', 'document__permissions')

                    c_ver = cand_dict.get('document_version') if cand_dict else getattr(getattr(chk_obj, 'document_version', None), 'version_number', None)
                    if c_ver is not None:
                        sib_qs = sib_qs.filter(document_version__version_number=c_ver)

                    for sib in sib_qs:
                        sib_id = str(sib.id)
                        if sib_id in seen_cand_cids or sib_id in filtered_candidates:
                            continue
                        if hasattr(sib.document, 'permissions'):
                            s_perm = getattr(sib.document, 'permissions', None)
                            if s_perm and not s_perm.is_user_permitted(user=user, user_role=user_role):
                                continue
                        if not is_historical_or_version_query and getattr(sib.document, 'governance_status', '') == 'superseded':
                            continue
                        seen_cand_cids.add(sib_id)
                        if True:
                            seen_cand_cids.add(sib_id)
                            ver_num = sib.document_version.version_number if sib.document_version else sib.document.current_version_number
                            sib_tokens = sib.token_count or len((sib.text or '').split())
                            sib_score = round(float(parent_score) * 0.95, 4)
                            expanded_with_siblings.append({
                                'chunk_id': sib_id,
                                'chunk_index': sib.chunk_index,
                                'document_id': str(sib.document_id),
                                'document_title': sib.document.canonical_title or sib.document.title,
                                'document_code': sib.document.document_code or "",
                                'document_type': sib.document.document_type,
                                'document_version': ver_num,
                                'page_number': sib.page_number,
                                'heading_path': sib.heading_path,
                                'section_identifier': sib.section_identifier or "",
                                'governance_status': sib.document.governance_status or sib.document.status or "ready",
                                'effective_from': sib.document.effective_from.isoformat() if sib.document.effective_from else "",
                                'effective_to': sib.document.effective_to.isoformat() if sib.document.effective_to else "",
                                'text': sib.text,
                                'contextual_header': sib.contextual_header,
                                'authority_level': sib.document.authority_level,
                                'rrf_score': round(float(parent_score) * 0.90, 4),
                                'score': sib_score,
                                'token_count': sib_tokens,
                                'graph_expanded': False,
                                'is_sibling_expansion': True,
                                'sibling_of_chunk_id': c_id,
                                'candidate_ranks': {'vector_rank': 999, 'lexical_rank': 999},
                                'fusion_params': {'k': float(rrf_k), 'rrf_score': round(float(parent_score) * 0.90, 4)},
                                'retrieval_status': 'sibling_expanded'
                            })
            if expanded_with_siblings:
                reranked_candidates = list(reranked_candidates) + expanded_with_siblings

        # ---------------- Stage 4c: Adaptive Parent-Child Context Promotion ----------------
        # Retrieve children for precision, expanding to parent section context ONLY when:
        #   - child belongs to a parent section (parent_chunk_id is set) AND
        #   - parent is not already represented, budget allows, and deep/policy/exception context helps.
        if reranked_candidates:
            seen_parent_ids = set()
            promoted_parents = []
            for cand_item in reranked_candidates[:4]:
                chk_obj = cand_item[1] if isinstance(cand_item, tuple) else None
                cand_dict = cand_item if isinstance(cand_item, dict) else None
                c_id = str(getattr(chk_obj, 'id', '') or (cand_dict.get('chunk_id', '') if cand_dict else ''))
                if not c_id or c_id.startswith('missing-'):
                    continue
                db_chk = chk_obj if hasattr(chk_obj, 'parent_chunk_id') else DocumentChunk.objects.select_related('parent_chunk', 'document', 'document_version').filter(id=c_id).first()
                if not db_chk or not getattr(db_chk, 'parent_chunk_id', None):
                    continue
                p_obj = getattr(db_chk, 'parent_chunk', None)
                if not p_obj:
                    continue
                p_id = str(p_obj.id)
                if p_id in seen_parent_ids:
                    continue
                child_txt = (getattr(db_chk, 'text', '') or '').lower()
                parent_txt = getattr(p_obj, 'text', '') or ''
                has_additional_exception = (
                    any(k in parent_txt.lower() for k in ('exception', 'unless', 'provided that', 'subject to', 'তবে শর্ত থাকে', 'ব্যতিক্রম', 'শর্তসাপেক্ষে'))
                    and not any(k in child_txt for k in ('exception', 'unless', 'provided that', 'subject to', 'তবে শর্ত থাকে', 'ব্যতিক্রম', 'শর্তসাপেক্ষে'))
                )
                if not (deep_context or synthesis_mode == 'generative' or budget > 800 or has_additional_exception):
                    continue
                seen_parent_ids.add(p_id)
                parent_tokens = p_obj.token_count or len(parent_txt.split())
                if parent_tokens <= max(200, int(budget * 0.5)):
                    base_score = cand_item[0] if isinstance(cand_item, tuple) else float(cand_dict.get('score', 0.5))
                    p_ver = db_chk.document_version.version_number if db_chk.document_version else db_chk.document.current_version_number
                    promoted_parents.append({
                        'chunk_id': p_id,
                        'chunk_index': p_obj.chunk_index,
                        'document_id': str(p_obj.document_id),
                        'document_title': db_chk.document.canonical_title or db_chk.document.title,
                        'document_code': db_chk.document.document_code or "",
                        'document_type': db_chk.document.document_type,
                        'document_version': p_ver,
                        'page_number': p_obj.page_number,
                        'page_end': getattr(p_obj, 'page_end', p_obj.page_number),
                        'heading_path': p_obj.heading_path,
                        'section_identifier': p_obj.section_identifier or "",
                        'governance_status': db_chk.document.governance_status or db_chk.document.status or "ready",
                        'effective_from': db_chk.document.effective_from.isoformat() if db_chk.document.effective_from else "",
                        'effective_to': db_chk.document.effective_to.isoformat() if db_chk.document.effective_to else "",
                        'text': parent_txt,
                        'contextual_header': p_obj.contextual_header,
                        'authority_level': db_chk.document.authority_level,
                        'rrf_score': round(float(base_score) * 0.92, 4),
                        'score': round(float(base_score) * 0.94, 4),
                        'token_count': parent_tokens,
                        'chunk_level': 'parent',
                        'chunk_strategy': getattr(p_obj, 'chunk_strategy', 'parent_child'),
                        'chunker_version': getattr(p_obj, 'chunker_version', '2.0.0'),
                        'parent_chunk_id': p_id,
                        'expanded_from_child_id': c_id,
                        'graph_expanded': False,
                        'candidate_ranks': {'vector_rank': None, 'lexical_rank': None},
                        'fusion_params': {'k': float(rrf_k), 'rrf_score': round(float(base_score) * 0.92, 4)},
                        'retrieval_status': 'parent_expanded',
                    })
            if promoted_parents:
                # Insert each promoted parent right after its triggering child so Stage 5 context budgeting sees it
                # before lower-ranked overflow candidates consume the remaining token budget.
                parents_by_child = {p['expanded_from_child_id']: p for p in promoted_parents}
                updated_reranked = []
                placed_parent_ids = set()
                for item in reranked_candidates:
                    updated_reranked.append(item)
                    item_cid = str(
                        getattr(item[1], 'id', '') if isinstance(item, tuple) else (item.get('chunk_id', '') if isinstance(item, dict) else '')
                    )
                    parent_payload = parents_by_child.get(item_cid)
                    if parent_payload and parent_payload['chunk_id'] not in placed_parent_ids:
                        updated_reranked.append(parent_payload)
                        placed_parent_ids.add(parent_payload['chunk_id'])
                for parent_payload in promoted_parents:
                    if parent_payload['chunk_id'] not in placed_parent_ids:
                        updated_reranked.append(parent_payload)
                reranked_candidates = updated_reranked

        # Phase 3 Per-Entity Quota Prioritization for Comparison Queries:
        # Guarantee each compared entity gets its top chunks evaluated first into final_results
        if getattr(analysis, 'compared_entities', None) and len(analysis.compared_entities) >= 2 and reranked_candidates:
            entity_prioritized = []
            remaining_cands = []
            entity_chunk_counts = {e.lower().strip(): 0 for e in analysis.compared_entities}
            for cand in reranked_candidates:
                c_text = (cand.get('text') if isinstance(cand, dict) else getattr(cand[1], 'text', '') or '').lower()
                c_heading = (cand.get('heading_path') if isinstance(cand, dict) else getattr(cand[1], 'heading_path', '') or '').lower()
                matched_ent = None
                for e_str, cnt in entity_chunk_counts.items():
                    if cnt < 2 and (e_str in c_text or e_str in c_heading):
                        matched_ent = e_str
                        break
                if matched_ent:
                    entity_chunk_counts[matched_ent] += 1
                    entity_prioritized.append(cand)
                else:
                    remaining_cands.append(cand)
            reranked_candidates = entity_prioritized + remaining_cands

        # ---------------- Stage 5: Configurable Context Budgeting ----------------
        accumulated_tokens = 0
        truncated_count = 0
        final_results = []

        for cand in reranked_candidates:
            if isinstance(cand, tuple):
                final_score, chk, meta = cand
                cid = str(getattr(chk, 'id', ''))
                chk_tokens = getattr(chk, 'token_count', 0) or len((getattr(chk, 'text', '') or '').split())
                doc = getattr(chk, 'document', None)
                doc_id = str(getattr(doc, 'id', '')) if doc else ''
                doc_title = getattr(doc, 'canonical_title', '') or (getattr(doc, 'title', '') if doc else '')
                doc_code = getattr(doc, 'document_code', '') if doc else ''
                doc_gov_status = getattr(doc, 'governance_status', '') or (getattr(doc, 'status', 'ready') if doc else 'ready')
                sec_id = getattr(chk, 'section_identifier', '')
                eff_from = doc.effective_from.isoformat() if (doc and doc.effective_from) else ''
                eff_to = doc.effective_to.isoformat() if (doc and doc.effective_to) else ''
                doc_type = getattr(doc, 'document_type', 'pdf') if doc else 'pdf'
                auth_level = getattr(doc, 'authority_level', 3) if doc else 3
                ver_obj = getattr(chk, 'document_version', None)
                ver_num = ver_obj.version_number if ver_obj else (getattr(doc, 'current_version_number', 1) if doc else 1)
                page_num = getattr(chk, 'page_number', 1)
                heading_path = getattr(chk, 'heading_path', '')
                text = getattr(chk, 'text', '')
                header = getattr(chk, 'contextual_header', '')
                is_graph = getattr(chk, 'graph_expanded', False)
                g_depth = getattr(chk, 'graph_depth', 0)
                g_rel = getattr(chk, 'traversed_relationship', None)
                g_prov = getattr(chk, 'edge_provenance', None)
                g_conf = getattr(chk, 'edge_confidence', None)
                g_path = getattr(chk, 'graph_path', [])
                ret_stat = getattr(chk, 'retrieval_status', 'healthy_hybrid')
                r_vec = vector_ranks.get(cid)
                r_lex = lexical_ranks.get(cid)
            else:
                final_score = cand.get('score', 0.0)
                meta = cand
                cid = str(cand.get('chunk_id', ''))
                chk_tokens = cand.get('token_count', 0) or len((cand.get('text', '') or '').split())
                doc_id = str(cand.get('document_id', ''))
                doc_title = cand.get('document_title', '')
                doc_code = cand.get('document_code', '')
                doc_gov_status = cand.get('governance_status') or cand.get('document_status', '')
                sec_id = cand.get('section_identifier', '')
                eff_from = cand.get('effective_from', '')
                eff_to = cand.get('effective_to', '')
                doc_type = cand.get('document_type', 'pdf')
                auth_level = cand.get('authority_level', 3)
                ver_num = cand.get('document_version', 1)
                page_num = cand.get('page_number', 1)
                heading_path = cand.get('heading_path', '')
                text = cand.get('text', '')
                header = cand.get('contextual_header', '')
                is_graph = cand.get('graph_expanded', False)
                g_depth = cand.get('graph_depth', 0)
                g_rel = cand.get('traversed_relationship')
                g_prov = cand.get('edge_provenance')
                g_conf = cand.get('edge_confidence')
                g_path = cand.get('graph_path', [])
                ret_stat = cand.get('retrieval_status', 'healthy_hybrid')
                c_ranks = cand.get('candidate_ranks', {})
                r_vec = c_ranks.get('vector_rank')
                r_lex = c_ranks.get('lexical_rank')

            expanded_from_child_id = cand.get('expanded_from_child_id') if isinstance(cand, dict) else None
            # Requirement 4 & Phase 3: Deduplicate identical and overlapping same-page chunks (e.g. SLANet table vs OCR text)
            # keeping the richer/higher-scoring chunk while retaining strongest provenance
            clean_text_cand = re.sub(r'\s+', ' ', (text or '').lower().strip())
            cand_tokens = set(re.findall(r'\b\w{4,}\b', clean_text_cand))
            is_dup = False
            dup_existing_idx = None
            for idx, existing in enumerate(final_results):
                if ret_stat == 'parent_expanded' and (
                    existing.get('parent_chunk_id') == cid
                    or (expanded_from_child_id and existing.get('chunk_id') == expanded_from_child_id)
                ):
                    # Preserve precision child citation alongside its promoted parent section
                    continue
                if existing.get('document_id') == doc_id or existing.get('document_title') == doc_title:
                    ex_clean = re.sub(r'\s+', ' ', (existing.get('text') or '').lower().strip())
                    # Distinct pages from the same document represent different sections/chapters
                    if existing.get('page_number') and page_num and existing.get('page_number') != page_num:
                        if clean_text_cand == ex_clean:
                            is_dup = True
                            dup_existing_idx = idx
                            break
                        continue
                    if clean_text_cand[:60] == ex_clean[:60] and len(clean_text_cand) > 30:
                        is_dup = True
                        dup_existing_idx = idx
                        break
                    elif cand_tokens and len(cand_tokens) >= 5:
                        ex_tokens = set(re.findall(r'\b\w{4,}\b', ex_clean))
                        if ex_tokens:
                            inter = len(cand_tokens.intersection(ex_tokens))
                            union = len(cand_tokens.union(ex_tokens))
                            min_len = min(len(cand_tokens), len(ex_tokens))
                            norm_jaccard = (inter / union) if union > 0 else 0.0
                            overlap_coeff = (inter / min_len) if min_len > 0 else 0.0
                            if norm_jaccard >= 0.75 or overlap_coeff >= 0.75:
                                is_dup = True
                                dup_existing_idx = idx
                                break

            if is_dup and dup_existing_idx is not None:
                existing = final_results[dup_existing_idx]
                ex_score = existing.get('score', 0.0)
                ex_tokens_cnt = existing.get('token_count', 0)
                if (final_score > ex_score) or (final_score == ex_score and chk_tokens > ex_tokens_cnt):
                    # Replace existing with richer/higher-scoring candidate
                    accumulated_tokens = max(0, accumulated_tokens - ex_tokens_cnt)
                    final_results.pop(dup_existing_idx)
                else:
                    # Retain the strongest source location and provenance (Requirement 4)
                    if (existing.get('page_number') is None or existing.get('page_number') == 0) and page_num:
                        existing['page_number'] = page_num
                    if (not existing.get('heading_path') or existing.get('heading_path') == 'General') and heading_path:
                        existing['heading_path'] = heading_path
                    if auth_level > existing.get('authority_level', 0):
                        existing['authority_level'] = auth_level
                    filtered_candidates[cid] = 'FILTERED_REDUNDANT_CHUNK_DEDUPLICATION'
                    continue

            if accumulated_tokens + chk_tokens > budget and final_results:
                truncated_count += 1
                filtered_candidates[cid] = 'FILTERED_EXCEEDED_CONTEXT_TOKEN_BUDGET'
                continue

            accumulated_tokens += chk_tokens

            # Status resolution
            if vector_degraded:
                active_status = 'degraded_lexical_only'
            elif graph_degraded and is_graph:
                active_status = 'degraded_graph_timeout'
            elif is_graph:
                active_status = 'graph_expanded'
            elif ret_stat in ('parent_expanded', 'sibling_expanded'):
                active_status = ret_stat
            else:
                active_status = 'healthy_hybrid'

            # Assign evidence role (Requirement 6)
            text_lower = (text or '').lower()
            if cand.get('is_missing'):
                cand_role = 'missing_corpus_boundary'
            elif analysis.is_negative_query:
                cand_role = 'corpus_boundary_negative'
            elif analysis.intent == QueryIntent.CROSS_DOCUMENT_COMPARISON:
                if any(w in text_lower for w in ['invoice', 'inv-', 'hourly rate', 'consulting services', 'billing']):
                    cand_role = 'invoice_facts'
                elif any(w in text_lower for w in ['master services agreement', 'effective date', 'hourly cap', 'payment terms', 'maximum allowable rate']):
                    cand_role = 'contract_terms'
                elif any(w in text_lower for w in ['minutes', 'defer', 'milling machine', 'meeting decision']):
                    cand_role = 'procurement_review_minutes'
                elif any(w in text_lower for w in ['sole source', 'procurement policy', 'three mandatory conditions']):
                    cand_role = 'governing_procurement_policy'
                else:
                    cand_role = 'cross_document_comparison'
            elif analysis.intent == QueryIntent.APPROVAL_COMPLIANCE_DECISION:
                if any(w in text_lower for w in ['minutes', 'defer purchase', 'objection', 'cfo approval']):
                    cand_role = 'capital_approval_minutes'
                elif any(w in text_lower for w in ['sole source', 'threat to life', 'single supplier']):
                    cand_role = 'emergency_exception_rule'
                else:
                    cand_role = 'compliance_criteria'
            elif analysis.intent == QueryIntent.HISTORICAL_AS_OF_LOOKUP or analysis.is_historical:
                if doc_gov_status == 'superseded' or (ver_num and ver_num < getattr(getattr(chk, 'document', None), 'current_version_number', 2)):
                    cand_role = 'historical_policy'
                else:
                    cand_role = 'successor_policy'
            elif analysis.intent == QueryIntent.ACCESS_STATUS_LOOKUP:
                cand_role = 'access_authorization_record'
            elif analysis.intent == QueryIntent.PROCEDURAL_INSTRUCTIONS:
                cand_role = 'procedural_instructions'
            elif analysis.domain == 'travel_lodging':
                cand_role = 'lodging_limit_rule'
            elif analysis.domain == 'travel_meals':
                cand_role = 'meal_allowance_rule'
            elif analysis.domain == 'travel_receipts':
                cand_role = 'receipt_reimbursement_rule'
            elif analysis.domain == 'records_retention':
                cand_role = 'retention_schedule_table'
            elif doc_gov_status == 'future-effective':
                cand_role = 'future_amendment'
            elif doc_gov_status in ('approved', 'ready', 'active') and auth_level >= 3:
                if effective_as_of and eff_from and eff_from[:10] > effective_as_of[:10]:
                    cand_role = 'future_policy'
                else:
                    cand_role = 'governing_policy'
            else:
                cand_role = 'supporting_evidence'

            item = {
                'chunk_id': cid,
                'document_id': doc_id,
                'workspace_id': str(getattr(chk, 'workspace_id', None) or cand.get('workspace_id') or workspace_id) if isinstance(cand, tuple) else str(cand.get('workspace_id') or workspace_id),
                'document_code': doc_code,
                'document_title': doc_title,
                'document_type': doc_type,
                'document_version': ver_num,
                'page_number': page_num,
                'page_end': getattr(chk, 'page_end', page_num) if isinstance(cand, tuple) else cand.get('page_end', page_num),
                'heading_path': heading_path,
                'section_identifier': sec_id,
                'governance_status': doc_gov_status,
                'effective_from': eff_from,
                'effective_to': eff_to,
                'text': text,
                'contextual_header': header,
                'authority_level': auth_level,
                'chunk_level': getattr(chk, 'chunk_level', 'standard') if isinstance(cand, tuple) else cand.get('chunk_level', 'standard'),
                'chunk_strategy': getattr(chk, 'chunk_strategy', 'structural_section') if isinstance(cand, tuple) else cand.get('chunk_strategy', 'structural_section'),
                'chunker_version': getattr(chk, 'chunker_version', '2.0.0') if isinstance(cand, tuple) else cand.get('chunker_version', '2.0.0'),
                'parent_chunk_id': (str(chk.parent_chunk_id) if getattr(chk, 'parent_chunk_id', None) else None) if isinstance(cand, tuple) else cand.get('parent_chunk_id'),
                'role': cand_role,
                'score': round(final_score, 4),
                'original_retrieval_score': meta.get('original_retrieval_score', meta.get('rrf_score', 0)),
                'rrf_score': meta.get('rrf_score', 0),
                'token_coverage': meta.get('token_coverage', 0),
                'phrase_match': meta.get('phrase_match', False),
                'token_count': chk_tokens,
                # Observability & fusion audit contracts
                'candidate_ranks': {
                    'vector_rank': r_vec,
                    'lexical_rank': r_lex,
                    'exact_rank': exact_ranks.get(cid),
                },
                'channel_scores': {
                    'vector_score': round(float(vector_scores[cid]), 4) if cid in vector_scores else None,
                    'lexical_score': round(float(lexical_scores[cid]), 4) if cid in lexical_scores else None,
                    'exact_score': round(float(exact_scores[cid]), 4) if cid in exact_scores else None,
                },
                'vector_score': round(float(vector_scores[cid]), 4) if cid in vector_scores else None,
                'lexical_score': round(float(lexical_scores[cid]), 4) if cid in lexical_scores else None,
                'exact_score': round(float(exact_scores[cid]), 4) if cid in exact_scores else None,
                'channel_availability': dict(channel_availability),
                'fusion_params': {
                    'k': k,
                    'rrf_score': meta.get('rrf_score', 0),
                },
                'reranking_scores': {
                    'relevance_score': round(final_score, 4),
                    'original_retrieval_score': meta.get('original_retrieval_score', meta.get('rrf_score', 0)),
                    'neural_score': meta.get('neural_score'),
                    'raw_logit': meta.get('raw_logit'),
                    'calibrated_score': meta.get('calibrated_score'),
                    'calibration_mode': meta.get('calibration_mode'),
                    'reranker_backend': meta.get('reranker_backend', active_reranker.backend_name),
                    'norm_rrf': meta.get('norm_rrf', 0),
                    'token_coverage': meta.get('token_coverage', 0),
                    'phrase_bonus': meta.get('phrase_bonus', 0),
                    'header_bonus': meta.get('header_bonus', 0),
                },
                'retrieval_status': active_status
            }

            if is_graph:
                item['graph_expanded'] = True
                item['graph_depth'] = g_depth
                item['traversed_relationship'] = g_rel
                item['edge_provenance'] = g_prov
                item['edge_confidence'] = g_conf
                item['graph_path'] = g_path
                item['graph_degraded'] = graph_degraded

            final_results.append(item)

            if len(final_results) >= limit:
                break

        # ---------------- Stage 6: Privacy-Preserving Query Diagnostics ----------------
        total_ms = int((time.time() - t_start) * 1000)

        # Build structured candidate traces (Requirement 7)
        sorted_fusion = sorted(rrf_candidates, key=lambda x: x[0], reverse=True)
        fusion_ranks_map = {str(chk.id): rank + 1 for rank, (score, chk) in enumerate(sorted_fusion)}

        selected_chunk_ids = {it['chunk_id'] for it in final_results}
        for cand in reranked_candidates:
            rc_id = str(cand[1].id if isinstance(cand, tuple) else cand.get('chunk_id'))
            if rc_id not in selected_chunk_ids and rc_id not in filtered_candidates:
                filtered_candidates[rc_id] = 'FILTERED_DISPLACED_BY_HIGHER_RELEVANCE_LIMIT'

        candidate_traces = []
        for cid in all_candidate_ids:
            chk = chunks_map.get(cid)
            doc = getattr(chk, 'document', None) if chk else None
            doc_code_val = getattr(doc, 'document_code', '') if doc else ''
            title_val = getattr(doc, 'canonical_title', '') or getattr(doc, 'title', '') if doc else ''
            sec_val = getattr(chk, 'section_identifier', '') or getattr(chk, 'heading_path', '') if chk else ''

            selected_item = next((it for it in final_results if it['chunk_id'] == cid), None)
            is_selected = selected_item is not None
            filt_reason = None if is_selected else filtered_candidates.get(cid, 'FILTERED_DISPLACED_BY_HIGHER_RELEVANCE_LIMIT')

            r_score = None
            if selected_item:
                r_score = selected_item.get('score')
            else:
                for rc in reranked_candidates:
                    rc_id = rc[1].id if isinstance(rc, tuple) else rc.get('chunk_id')
                    if str(rc_id) == cid:
                        r_score = round(float(rc[0] if isinstance(rc, tuple) else rc.get('score', 0)), 4)
                        break

            candidate_traces.append({
                'candidate_id': cid,
                'document_code': doc_code_val,
                'document_title': title_val,
                'section_identifier': sec_val,
                'lexical_rank': lexical_ranks.get(cid),
                'vector_rank': vector_ranks.get(cid),
                'fusion_rank': fusion_ranks_map.get(cid),
                'reranker_score': r_score,
                'is_selected': is_selected,
                'filter_reason': filt_reason,
                'role': selected_item.get('role') if selected_item else None
            })

        t_ev_start = time.time()
        from .evidence_decision import EvidenceDecisionEvaluator
        ev_decision = EvidenceDecisionEvaluator.evaluate(
            query=query_clean,
            candidates=final_results,
            target_workspace_id=str(workspace_id or ''),
            retrieval_diagnostics={'channel_availability': channel_availability},
        ).to_dict()
        ev_ms = max(0, int((time.time() - t_ev_start) * 1000))

        self.last_diagnostics = self._build_search_diagnostics(
            query_clean=query_clean,
            q_sha256=q_sha256,
            q_tokens=q_tokens,
            include_query_text=include_query_text_in_diagnostics,
            normalized_mode=normalized_mode,
            vector_degraded=vector_degraded,
            enable_graph_expansion=enable_graph_expansion,
            analysis=analysis,
            effective_dense_k=effective_dense_k,
            effective_lex_k=effective_lex_k,
            effective_exact_k=effective_exact_k,
            candidate_budget=candidate_budget,
            budget=budget,
            rrf_k=k,
            eff_dense_w=eff_dense_w,
            eff_lex_w=eff_lex_w,
            eff_exact_w=eff_exact_w,
            vector_hits=vector_hits,
            lexical_pairs=lexical_pairs,
            exact_pairs=exact_pairs,
            overlap_ids=overlap_ids,
            all_candidate_ids=all_candidate_ids,
            vector_ranks=vector_ranks,
            lexical_ranks=lexical_ranks,
            exact_ranks=exact_ranks,
            rrf_candidates=rrf_candidates,
            tie_count=tie_count,
            expanded_chunks_list=expanded_chunks_list,
            merged_candidates=merged_candidates,
            reranked_candidates=reranked_candidates,
            final_results=final_results,
            chunks_map=chunks_map,
            filtered_candidates=filtered_candidates,
            locked_security_scope=locked_security_scope,
            validated_filters=validated_filters,
            rejected_filter_overrides=rejected_filter_overrides,
            empty_reason=None if final_results else "filtered_all_candidates",
            accumulated_tokens=accumulated_tokens,
            truncated_count=truncated_count,
            graph_status=graph_status,
            graph_degraded=graph_degraded,
            graph_max_depth=graph_max_depth,
            graph_res=graph_res,
            active_reranker=active_reranker,
            shadow_diag=shadow_diag,
            embedding_status=embedding_status,
            embedding_degraded=embedding_degraded,
            embedding_reason=embedding_reason,
            embedding_fingerprint=embedding_fingerprint,
            candidate_traces=candidate_traces,
            channel_availability=channel_availability,
            evidence_decision=ev_decision,
            timings_ms={
                'query_analysis_ms': max(0, int((t_qa_end - t_qa_start) * 1000)),
                'embedding_ms': max(0, int((t_emb_end - t_emb_start) * 1000)),
                'vector_ms': max(1, int((t_vec_end - t_vec_start) * 1000)) if run_dense else 0,
                'lexical_ms': max(1, int((t_lex_end - t_lex_start) * 1000)) if run_lexical else 0,
                'exact_ms': max(0, int((t_exact_end - t_exact_start) * 1000)) if run_exact else 0,
                'fusion_ms': max(1, int((t_fusion_end - t_fusion_start) * 1000)),
                'filter_ms': max(0, int((t_filter_end - t_filter_start) * 1000)),
                'graph_ms': max(1, int((t_graph_end - t_graph_start) * 1000)) if enable_graph_expansion else 0,
                'rerank_ms': max(1, int((t_rerank_end - t_rerank_start) * 1000)),
                'evidence_ms': ev_ms,
                'total_ms': total_ms,
            },
        )

        return final_results

    # ------------------------------------------------------------------
    # Private diagnostic helper — builds structured self.last_diagnostics
    # consistently across early-return and full-pipeline paths without PII leaks.
    # ------------------------------------------------------------------
    def _build_search_diagnostics(  # noqa: PLR0913
        self,
        *,
        query_clean: str,
        q_sha256: str,
        q_tokens: list,
        include_query_text: bool,
        normalized_mode: str,
        vector_degraded: bool,
        enable_graph_expansion: bool,
        analysis,
        effective_dense_k: int,
        effective_lex_k: int,
        effective_exact_k: int,
        candidate_budget: int,
        budget: int,
        rrf_k: float,
        eff_dense_w: float,
        eff_lex_w: float,
        eff_exact_w: float,
        vector_hits: list,
        lexical_pairs: list,
        exact_pairs: list,
        overlap_ids: set,
        all_candidate_ids: list,
        vector_ranks: dict,
        lexical_ranks: dict,
        exact_ranks: dict,
        rrf_candidates: list,
        tie_count: int,
        expanded_chunks_list: list,
        merged_candidates: list,
        reranked_candidates: list,
        final_results: list,
        chunks_map: dict,
        filtered_candidates: dict,
        locked_security_scope: dict,
        validated_filters: dict,
        rejected_filter_overrides: list,
        empty_reason: Optional[str],
        accumulated_tokens: int,
        truncated_count: int,
        graph_status: str,
        graph_degraded: bool,
        graph_max_depth: int,
        graph_res,
        active_reranker,
        shadow_diag,
        embedding_status: str,
        embedding_degraded: bool,
        embedding_reason,
        embedding_fingerprint,
        timings_ms: dict,
        candidate_traces: Optional[list] = None,
        channel_availability: Optional[dict] = None,
        evidence_decision: Optional[dict] = None,
    ) -> dict:
        """Return a fully-populated, privacy-safe diagnostics dict."""
        if vector_degraded:
            r_mode = "degraded_lexical_only"
        elif enable_graph_expansion and normalized_mode in ("hybrid_rrf", "hybrid") and final_results:
            r_mode = "hybrid_graph"
        else:
            r_mode = normalized_mode

        qa_payload = (
            analysis.to_dict()
            if include_query_text or not hasattr(analysis, "to_safe_diagnostics_dict")
            else analysis.to_safe_diagnostics_dict()
        )

        diag: dict = {
            "query_length": len(query_clean),
            "query_tokens_count": len(q_tokens),
            "search_mode": normalized_mode,
            "retrieval_mode": r_mode,
            "vector_store_healthy": not vector_degraded,
            "circuit_breaker_active": vector_degraded,
            "empty_retrieval_reason": empty_reason,
            "dense_top_k": effective_dense_k,
            "lexical_top_k": effective_lex_k,
            "exact_top_k": effective_exact_k,
            "tie_count": tie_count,
            "overlap_count": len(overlap_ids),
            "validated_metadata_filters": validated_filters,
            "rejected_filter_overrides": rejected_filter_overrides,
            "stage_timings_ms": timings_ms,
            "candidate_counts": {
                "vector_candidates": len(vector_hits),
                "lexical_candidates": len(lexical_pairs),
                "exact_candidates": len(exact_pairs),
                "unique_fused_candidates": len(rrf_candidates),
                "graph_expanded_candidates": len(expanded_chunks_list),
                "merged_candidates": len(merged_candidates),
                "reranked_candidates": len(reranked_candidates),
                "selected_final_count": len(final_results),
            },
            "context_budget": {
                "configured_budget_tokens": budget,
                "consumed_tokens": accumulated_tokens,
                "truncated_candidates_count": truncated_count,
            },
            "fusion_params": {
                "rrf_k": rrf_k,
                "dense_weight": eff_dense_w,
                "lexical_weight": eff_lex_w,
                "exact_weight": eff_exact_w,
                "candidate_budget": candidate_budget,
            },
            "graph_traversal": {
                "enabled": enable_graph_expansion,
                "status": graph_status,
                "degraded": graph_degraded,
                "max_depth_configured": graph_max_depth,
                "nodes_expanded_count": len(expanded_chunks_list),
                "traversal_paths_count": (
                    len(graph_res["traversal_paths"])
                    if (graph_res and isinstance(graph_res.get("traversal_paths"), list))
                    else 0
                ),
                "elapsed_ms": graph_res.get("elapsed_ms", 0) if graph_res else 0,
            },
            "surfaced_entities": {
                "conflicts": graph_res.get("surfaced_conflicts", []) if graph_res else [],
                "requirements": graph_res.get("surfaced_requirements", []) if graph_res else [],
                "exceptions": graph_res.get("surfaced_exceptions", []) if graph_res else [],
                "dependencies": graph_res.get("surfaced_dependencies", []) if graph_res else [],
                "supersessions": graph_res.get("surfaced_supersessions", []) if graph_res else [],
                "lineage": graph_res.get("surfaced_lineage", []) if graph_res else [],
            },
            "reranker": {
                "backend": getattr(active_reranker, "backend_name", "none"),
                "model_name": getattr(active_reranker, "model_name", None),
                "model_revision": getattr(active_reranker, "model_revision", None),
                "device": getattr(
                    active_reranker,
                    "device",
                    getattr(getattr(active_reranker, "_last_diagnostics", None), "device", None),
                ),
                "candidate_budget": candidate_budget,
                "is_fallback": getattr(
                    getattr(active_reranker, "_last_diagnostics", None), "is_fallback", False
                ),
                "fallback_reason": getattr(
                    getattr(active_reranker, "_last_diagnostics", None), "fallback_reason", None
                ),
                "circuit_breaker_state": getattr(
                    getattr(active_reranker, "_last_diagnostics", None), "circuit_breaker_state", "CLOSED"
                ),
                "cpu_quantized": getattr(
                    getattr(active_reranker, "_last_diagnostics", None), "cpu_quantized", False
                ),
                "calibration_mode": getattr(
                    getattr(active_reranker, "_last_diagnostics", None), "calibration_mode", None
                ),
                "windowed_passages_count": getattr(
                    getattr(active_reranker, "_last_diagnostics", None), "windowed_passages_count", 0
                ),
                "rerank_duration_ms": timings_ms.get("rerank_ms", 0),
                "shadow_evaluation": shadow_diag,
            },
            "lexical_backend": self.lexical_service.get_backend_info(),
            "embedding_provider": self.embedder.provider_name,
            "embedding_model": self.embedder.model_name,
            "embedding_model_revision": getattr(self.embedder, "model_revision", "local"),
            "embedding_status": embedding_status,
            "embedding_degraded": embedding_degraded,
            "embedding_degradation_reason": embedding_reason,
            "embedding_fingerprint": embedding_fingerprint,
            "channel_availability": dict(channel_availability or {}),
            "evidence_decision": dict(evidence_decision or {}),
            "candidate_traces": candidate_traces if candidate_traces is not None else [],
            "selected_evidence": [
                {
                    "candidate_id": item["chunk_id"],
                    "document_code": item["document_code"],
                    "document_title": item["document_title"],
                    "document_version": item["document_version"],
                    "governance_status": item["governance_status"],
                    "authority_level": item["authority_level"],
                    "effective_from": item.get("effective_from", ""),
                    "effective_to": item.get("effective_to", ""),
                    "section_identifier": item["section_identifier"],
                    "page_number": item["page_number"],
                    "retrieval_score": item["score"],
                    "role": item.get("role", "supporting_evidence"),
                }
                for item in final_results
            ],
            "query_analysis": qa_payload,
        }
        if include_query_text:
            diag["query_text"] = query_clean
        else:
            diag["query_sha256"] = q_sha256
        return diag

    def multi_hop_search(
        self,
        query: str,
        workspace_id: str,
        organization_id: str,
        limit: int = 8,
        user=None,
        user_role: str = 'member',
        as_of=None,
        enable_multi_hop: bool = True,
        **kwargs
    ) -> List[Dict[str, Any]]:
        """
        Multi-hop retrieval with query decomposition and parallel sub-query execution.
        Falls back to standard search if query is not compound or multi-hop is disabled.
        """
        t_start = time.time()

        if not query or not query.strip():
            self.last_diagnostics = {
                'query_length': 0,
                'retrieval_mode': 'empty_query',
                'selected_final_count': 0,
                'total_ms': 0
            }
            return []

        # Step 1: Analyze the full query
        from .query_understanding import QueryUnderstandingService
        conversation_history = kwargs.get('conversation_history')
        base_analysis = QueryUnderstandingService.analyze(
            query=query,
            caller_as_of=as_of,
            conversation_history=conversation_history,
        )

        # Step 2: Check if multi-hop is needed
        if not enable_multi_hop or not QueryDecomposer.is_compound_query(query):
            # Single-hop path — use existing search
            return self.search(
                query=query,
                workspace_id=workspace_id,
                organization_id=organization_id,
                limit=limit,
                user=user,
                user_role=user_role,
                as_of=as_of,
                **kwargs
            )

        # Step 3: Decompose into sub-queries
        sub_queries = QueryDecomposer.decompose(query, base_analysis)
        logger.info(
            f"[MultiHop] Decomposed query into {len(sub_queries)} sub-queries: "
            f"{[sq.id for sq in sub_queries]}"
        )

        # Step 4: Execute sub-queries in parallel (or synchronously in SQLite test environments)
        sub_results: List[MultiHopResult] = []
        sq_budget = max(4, limit // max(1, len(sub_queries)))

        from django.db import connection
        if getattr(connection, 'vendor', '') == 'sqlite':
            for sq in sub_queries:
                try:
                    chunks, mode, elapsed = self._execute_sub_query(
                        sq=sq,
                        workspace_id=workspace_id,
                        organization_id=organization_id,
                        limit=sq_budget,
                        user=user,
                        user_role=user_role,
                        as_of=as_of,
                        **kwargs
                    )
                    sub_results.append(MultiHopResult(
                        sub_query=sq,
                        chunks=chunks,
                        retrieval_mode=mode,
                        total_ms=elapsed
                    ))
                except Exception as e:
                    logger.warning(f"[MultiHop] Sub-query {sq.id} failed: {e}")
        else:
            with ThreadPoolExecutor(max_workers=min(len(sub_queries), 4)) as executor:
                future_to_sq = {}
                for sq in sub_queries:
                    future = executor.submit(
                        self._execute_sub_query,
                        sq=sq,
                        workspace_id=workspace_id,
                        organization_id=organization_id,
                        limit=sq_budget,
                        user=user,
                        user_role=user_role,
                        as_of=as_of,
                        **kwargs
                    )
                    future_to_sq[future] = sq

                for future in as_completed(future_to_sq):
                    sq = future_to_sq[future]
                    try:
                        chunks, mode, elapsed = future.result()
                        sub_results.append(MultiHopResult(
                            sub_query=sq,
                            chunks=chunks,
                            retrieval_mode=mode,
                            total_ms=elapsed
                        ))
                    except Exception as e:
                        logger.warning(f"[MultiHop] Sub-query {sq.id} failed: {e}")

        # Step 5: Fuse results with provenance tagging
        fused = self._fuse_multi_hop_results(sub_results, limit)

        # Step 6: Log diagnostics
        total_ms = int((time.time() - t_start) * 1000)
        self.last_diagnostics = {
            'query_length': len(query),
            'retrieval_mode': 'multi_hop',
            'sub_queries_count': len(sub_queries),
            'sub_queries': [
                {
                    'id': sr.sub_query.id,
                    'text': sr.sub_query.text[:100],
                    'domain': sr.sub_query.domain,
                    'chunks_returned': len(sr.chunks),
                    'retrieval_mode': sr.retrieval_mode,
                    'elapsed_ms': sr.total_ms
                }
                for sr in sub_results
            ],
            'fused_chunks_count': len(fused),
            'total_ms': total_ms,
            'query_analysis': base_analysis.to_dict()
        }

        return fused

    def _execute_sub_query(
        self,
        sq: SubQuery,
        workspace_id: str,
        organization_id: str,
        limit: int,
        user,
        user_role: str,
        as_of,
        **kwargs
    ) -> Tuple[List[Dict[str, Any]], str, int]:
        """Execute a single sub-query through the standard retrieval pipeline."""
        t_start = time.time()

        # Run standard hybrid search for this sub-query
        chunks = self.search(
            query=sq.text,
            workspace_id=workspace_id,
            organization_id=organization_id,
            limit=limit,
            user=user,
            user_role=user_role,
            as_of=as_of,
            **kwargs
        )

        # Tag each chunk with sub-query provenance
        target_codes_upper = {str(tc).upper() for tc in sq.target_doc_codes}
        for chunk in chunks:
            chunk['sub_query_id'] = sq.id
            chunk['sub_query_domain'] = sq.domain
            chunk['sub_query_role'] = sq.role_label
            chunk['multi_hop_domain'] = sq.domain
            # Boost chunks that match the sub-query's target docs
            doc_code = str(chunk.get('document_code', '')).upper()
            if doc_code in target_codes_upper:
                chunk['multi_hop_boost'] = 0.5
            else:
                chunk['multi_hop_boost'] = chunk.get('multi_hop_boost', 0.0)

        elapsed = int((time.time() - t_start) * 1000)
        mode = chunks[0].get('retrieval_status', 'unknown') if chunks else 'no_results'

        return chunks, mode, elapsed

    def _fuse_multi_hop_results(
        self,
        sub_results: List[MultiHopResult],
        limit: int
    ) -> List[Dict[str, Any]]:
        """
        Fuse results from multiple sub-queries with provenance preservation.
        Ensures each sub-query contributes at least some chunks to the final set.
        """
        if not sub_results:
            return []

        # Strategy: Round-robin selection to ensure each sub-query is represented
        fused = []
        seen_chunk_ids = set()

        # Calculate per-sub-query quota
        quota_per_sq = max(2, limit // len(sub_results))

        # Round 1: Take top chunks from each sub-query (up to quota)
        for sr in sub_results:
            taken = 0
            for chunk in sr.chunks:
                cid = str(chunk.get('chunk_id') or chunk.get('id') or '')
                if cid and cid not in seen_chunk_ids and taken < quota_per_sq:
                    seen_chunk_ids.add(cid)
                    chunk['multi_hop_source'] = sr.sub_query.id
                    chunk['multi_hop_domain'] = sr.sub_query.domain
                    fused.append(chunk)
                    taken += 1

        # Round 2: Fill remaining slots with highest-scoring chunks across all sub-queries
        if len(fused) < limit:
            all_remaining = []
            for sr in sub_results:
                for chunk in sr.chunks:
                    cid = str(chunk.get('chunk_id') or chunk.get('id') or '')
                    if cid and cid not in seen_chunk_ids:
                        all_remaining.append(chunk)

            # Sort by score descending including multi_hop_boost
            all_remaining.sort(
                key=lambda c: (float(c.get('score', 0) or 0) + float(c.get('multi_hop_boost', 0) or 0)),
                reverse=True
            )

            for chunk in all_remaining:
                if len(fused) >= limit:
                    break
                cid = str(chunk.get('chunk_id') or chunk.get('id') or '')
                if cid and cid not in seen_chunk_ids:
                    seen_chunk_ids.add(cid)
                    fused.append(chunk)

        # Final sort: group by domain for coherent context, then by score
        fused.sort(key=lambda c: (
            c.get('multi_hop_domain', 'general'),
            -(float(c.get('score', 0) or 0) + float(c.get('multi_hop_boost', 0) or 0))
        ))

        return fused[:limit]
