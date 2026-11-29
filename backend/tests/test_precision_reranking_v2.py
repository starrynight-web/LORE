"""
Verification Suite for Precision Reranking with Cross-Encoders (Master Prompt 06):
- Zero authority confusion: irrelevant or tied docs never promoted by authority_level
- Long-passage sliding window chunking + max-pooling recovers tail evidence (>3000 chars)
- Model-family calibration profile prevents naive cross-model threshold drops
- Original retrieval scores, ranks, and metadata strictly preserved
- Candidate ID deduplication prior to neural inference
- Bounded concurrency enforcement & circuit breaker failover transparency
- Shadow evaluator agreement diagnostics + /api/v1/retrieval/reranker/health/ endpoint
"""

import time
import threading
import pytest
from django.test import Client

from apps.retrieval.reranking import (
    BaseReranker,
    FallbackPolicy,
    HeuristicReranker,
    ModelUnavailableError,
    NeuralCrossEncoderReranker,
    RerankerFactory,
    RerankingTimeoutError,
    ResilientFallbackReranker,
    ShadowRerankerEvaluator,
    resolve_model_calibration_profile,
)
from apps.retrieval.resilience import CircuitBreaker, CircuitState, reranker_circuit_breaker


class _DeterministicTailAwareEngine:
    """Deterministic engine that rewards exact keyword 'FRANKFURT-KMS-90D' only if visible in window."""
    device = "cpu"

    def __init__(self, delay_sec: float = 0.0):
        self.delay_sec = delay_sec
        self.seen_pairs = []

    def score_pairs(self, pairs):
        if self.delay_sec > 0:
            time.sleep(self.delay_sec)
        self.seen_pairs.extend(pairs)
        scores = []
        for q, doc in pairs:
            d_low = doc.lower()
            if "frankfurt-kms-90d" in d_low:
                scores.append(4.5)
            elif "cloudbox" in d_low:
                scores.append(2.0)
            else:
                scores.append(-5.0)
        return scores


class TestPrecisionRerankingV2:
    def test_no_authority_confusion_and_score_preservation(self):
        # HeuristicReranker must rank identical relevance independent of authority_level
        heur = HeuristicReranker(min_relevance_threshold=0.05)
        cands = [
            {
                "chunk_id": "low-auth-higher-rrf",
                "document_id": "d1",
                "document_title": "Ops Guide",
                "text": "CloudBox backup retention schedule is 30 days in Frankfurt.",
                "authority_level": 2,
                "rrf_score": 0.032,
                "candidate_ranks": {"vector_rank": 1, "lexical_rank": 1},
            },
            {
                "chunk_id": "high-auth-lower-rrf",
                "document_id": "d2",
                "document_title": "Board Charter",
                "text": "CloudBox backup retention schedule is 30 days in Frankfurt.",
                "authority_level": 10,
                "rrf_score": 0.015,
                "candidate_ranks": {"vector_rank": 5, "lexical_rank": 8},
            },
        ]
        res = heur.rerank("CloudBox backup retention schedule Frankfurt", cands, top_k=2)
        assert res[0]["chunk_id"] == "low-auth-higher-rrf"
        assert res[0]["original_retrieval_score"] == 0.032
        assert res[1]["original_retrieval_score"] == 0.015

        # NeuralCrossEncoderReranker also preserves original score and never mutates _max_length
        eng = _DeterministicTailAwareEngine()
        neural = NeuralCrossEncoderReranker(
            model_name_or_path="BAAI/bge-reranker-v2-m3",
            max_length=512,
            engine_override=eng,
            min_relevance_threshold=0.0,
        )
        res_n = neural.rerank("CloudBox backup retention", cands, top_k=2)
        assert neural._max_length == 512
        assert res_n[0]["chunk_id"] == "low-auth-higher-rrf"
        assert res_n[0]["original_retrieval_score"] == 0.032
        assert "raw_logit" in res_n[0]
        assert "neural_score" in res_n[0]
        assert res_n[0]["candidate_ranks"] == {"vector_rank": 1, "lexical_rank": 1}

    def test_long_candidate_sliding_window_and_deduplication(self):
        eng = _DeterministicTailAwareEngine()
        neural = NeuralCrossEncoderReranker(
            model_name_or_path="BAAI/bge-reranker-v2-m3",
            device="cpu",
            max_length=256,
            max_windows_per_candidate=3,
            engine_override=eng,
            min_relevance_threshold=0.0,
        )
        # Evidence buried after 2000 chars of filler (previous cutoff truncated after ~1024 chars / 3000 chars)
        long_text = ("General enterprise policy background paragraph. " * 45) + " Mandatory token: FRANKFURT-KMS-90D."
        cands = [
            {
                "chunk_id": "dup-id",
                "document_title": "Security Standard",
                "contextual_header": "Encryption",
                "text": long_text,
                "rrf_score": 0.02,
            },
            # Duplicate candidate with lower score should be deduped before scoring
            {
                "chunk_id": "dup-id",
                "document_title": "Security Standard",
                "contextual_header": "Encryption",
                "text": long_text,
                "rrf_score": 0.01,
            },
            {
                "chunk_id": "short-miss",
                "document_title": "Catering",
                "text": "Office coffee machine maintenance schedule.",
                "rrf_score": 0.03,
            },
        ]
        res = neural.rerank("What is the mandatory token?", cands, top_k=5)
        assert len(res) == 2
        assert res[0]["chunk_id"] == "dup-id"
        assert res[0]["raw_logit"] == 4.5
        diag = neural._last_diagnostics
        assert diag is not None
        assert diag.deduplicated_input_count == 2
        assert diag.windowed_passages_count == 1

    def test_model_family_calibration_prevents_arbitrary_drop(self):
        mmarco_prof = resolve_model_calibration_profile("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
        assert mmarco_prof.allow_threshold_drop is False
        assert mmarco_prof.default_calibration_mode == "min_max"

        eng = _DeterministicTailAwareEngine()
        # Even with min_relevance_threshold=0.05 (inherited globally), mmarco retains candidates unless drop_below_threshold=True
        neural_mmarco = NeuralCrossEncoderReranker(
            model_name_or_path="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
            engine_override=eng,
            min_relevance_threshold=0.05,
        )
        cands = [
            {"chunk_id": "c1", "text": "CloudBox", "rrf_score": 0.03},
            {"chunk_id": "c2", "text": "Unrelated low logit passage", "rrf_score": 0.01},
        ]
        kept = neural_mmarco.rerank("CloudBox", cands, top_k=5)
        assert len(kept) == 2
        assert neural_mmarco._last_diagnostics.drop_below_threshold is False

    def test_circuit_breaker_and_transparent_fallback(self):
        cb = CircuitBreaker("test_neural_cb", failure_threshold=2, recovery_timeout=60.0)

        class _AlwaysFailingPrimary(BaseReranker):
            calls = 0

            @property
            def backend_name(self): return "neural"
            @property
            def model_name(self): return "BAAI/bge-reranker-v2-m3"
            @property
            def model_revision(self): return "main"
            def check_health(self): return {"status": "degraded", "ready": False}
            def rerank(self, query, candidates, top_k=10, min_relevance_threshold=None, **options):
                _AlwaysFailingPrimary.calls += 1
                raise RerankingTimeoutError("Timed out on batch")

        primary = _AlwaysFailingPrimary()
        wrapper = ResilientFallbackReranker(
            primary_reranker=primary,
            fallback_policy=FallbackPolicy.HEURISTIC,
            fallback_reranker=HeuristicReranker(),
            circuit_breaker=cb,
        )
        cands = [{"chunk_id": "c1", "text": "CloudBox approved Frankfurt", "rrf_score": 0.03}]

        # Call 1 & 2 hit primary and fall back; failure threshold=2 trips circuit OPEN
        wrapper.rerank("CloudBox Frankfurt", cands, top_k=5)
        wrapper.rerank("CloudBox Frankfurt", cands, top_k=5)
        assert cb.state == CircuitState.OPEN
        assert primary.calls == 2

        # Call 3 short-circuits immediately without invoking primary
        res3 = wrapper.rerank("CloudBox Frankfurt", cands, top_k=5)
        assert primary.calls == 2
        assert len(res3) == 1
        assert wrapper._last_diagnostics.is_fallback is True
        assert wrapper._last_diagnostics.circuit_breaker_state == "OPEN"
        assert "heuristic (fallback from neural)" == wrapper.backend_name
        assert wrapper.model_name == "heuristic_token_rrf_v1"

        health = wrapper.check_health()
        assert health["status"] == "degraded"
        assert health["is_fallback_active"] is True
        assert health["circuit_breaker"]["state"] == "OPEN"

    def test_concurrency_limit_saturation_raises_timeout(self):
        eng = _DeterministicTailAwareEngine(delay_sec=0.35)
        rr = NeuralCrossEncoderReranker(
            model_name_or_path="BAAI/bge-reranker-v2-m3",
            engine_override=eng,
            max_concurrency=1,
            timeout_seconds=0.15,
            min_relevance_threshold=0.0,
        )
        cands = [{"chunk_id": "c1", "text": "CloudBox", "rrf_score": 0.03}]
        errors = []

        def _worker():
            try:
                rr.rerank("CloudBox", cands, top_k=1)
            except RerankingTimeoutError as e:
                errors.append(e)

        t1 = threading.Thread(target=_worker)
        t2 = threading.Thread(target=_worker)
        t1.start()
        time.sleep(0.03)
        t2.start()
        t1.join()
        t2.join()
        assert len(errors) >= 1

    @pytest.mark.django_db
    def test_shadow_agreement_and_health_endpoint(self):
        eng = _DeterministicTailAwareEngine()
        shadow = NeuralCrossEncoderReranker(engine_override=eng, min_relevance_threshold=0.0)
        heur = HeuristicReranker()
        cands = [
            {"chunk_id": "c1", "text": "FRANKFURT-KMS-90D policy", "rrf_score": 0.03},
            {"chunk_id": "c2", "text": "Catering guidelines", "rrf_score": 0.01},
        ]
        prim = heur.rerank("FRANKFURT-KMS-90D", cands, top_k=2)
        s_diag = ShadowRerankerEvaluator.evaluate("FRANKFURT-KMS-90D", cands, prim, shadow, top_k=2)
        assert s_diag["agreement"]["top1_match"] is True
        assert "top3_overlap" in s_diag["agreement"]

        reranker_circuit_breaker.reset()
        client = Client()
        resp = client.get("/api/v1/retrieval/reranker/health/", HTTP_HOST="localhost")
        assert resp.status_code == 200
        payload = resp.json()
        assert "reranker" in payload
        assert "circuit_breaker" in payload
        assert payload["candidate_budget_default_8"] == RerankerFactory.get_candidate_budget(8)
