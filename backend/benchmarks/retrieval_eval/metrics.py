"""
Pure Retrieval-Only Evaluation Metrics Module.

Computes deterministic IR metrics completely decoupled from LLM answer generation:
- Recall@{1,3,5,10,20}
- Precision@{1,3,5,10,20}
- MRR (Mean Reciprocal Rank)
- MAP (Mean Average Precision)
- nDCG@{5,10,20}
- Evidence coverage (document-level coverage)
- Required evidence completeness (satisfies all case logic invariants)
- Duplicate rate (repeated/near-duplicate chunks within returned rankings)
- Prohibited/wrong-version leakage rate
- Abstention clean rate (for missing/negative cases)
- Retrieval latency + p50/p95/p99 percentiles
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
import math
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from .schema import EvidenceLogic, GroundTruthCase


K_CUTOFFS: Tuple[int, ...] = (1, 3, 5, 10, 20)


@dataclass
class RetrievedHit:
    """Normalized retrieval candidate returned by an experiment backend."""

    chunk_key: str
    doc_key: str
    document_version: int = 1
    page_number: int = 1
    section_identifier: str = ""
    authority_level: int = 3
    governance_status: str = ""
    text: str = ""
    score: float = 0.0
    rank: int = 1
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class QueryEvaluationResult:
    """Per-query deterministic retrieval scorecard."""

    query_id: str
    query_category: str
    language: str
    difficulty: str
    evidence_logic: str
    latency_ms: float
    retrieved_count: int
    recall_at_k: Dict[int, float]
    precision_at_k: Dict[int, float]
    ndcg_at_k: Dict[int, float]
    mrr: float
    average_precision: float
    evidence_coverage: float
    required_evidence_completeness: float
    duplicate_rate: float
    prohibited_leak_detected: bool
    wrong_version_leak_detected: bool
    abstention_clean: Optional[bool]
    matched_chunk_keys: List[str]
    missing_chunk_keys: List[str]
    retrieved_top5_summary: List[Dict[str, Any]]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _normalize_text_fingerprint(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def compute_duplicate_rate(hits: Sequence[RetrievedHit]) -> float:
    """
    Fraction of hits in the returned ranking that duplicate an earlier chunk_key
    or identical normalized passage text (with length >= 25 chars).
    """
    if not hits:
        return 0.0
    seen_chunks: Set[str] = set()
    seen_texts: Set[str] = set()
    dups = 0
    for h in hits:
        fp = _normalize_text_fingerprint(h.text)
        if h.chunk_key in seen_chunks or (len(fp) >= 25 and fp in seen_texts):
            dups += 1
        seen_chunks.add(h.chunk_key)
        if len(fp) >= 25:
            seen_texts.add(fp)
    return round(dups / len(hits), 4)


def _deduplicated_hits(hits: Sequence[RetrievedHit]) -> List[RetrievedHit]:
    """Preserves first occurrence of each chunk_key for fair precision/recall/AP scoring."""
    seen: Set[str] = set()
    unique: List[RetrievedHit] = []
    for h in hits:
        if h.chunk_key not in seen:
            seen.add(h.chunk_key)
            unique.append(h)
    return unique


def _is_hit_relevant_to_case(hit: RetrievedHit, case: GroundTruthCase, required_set: Set[str]) -> bool:
    if hit.chunk_key not in required_set:
        return False
    if case.expected_retrieval_behavior.evidence_logic == EvidenceLogic.SPECIFIC_VERSION_REQUIRED:
        target_v = case.expected_retrieval_behavior.target_version
        if target_v is not None and hit.document_version != target_v:
            return False
    return True


def evaluate_single_query(
    case: GroundTruthCase,
    hits: Sequence[RetrievedHit],
    latency_ms: float,
    max_k: int = 20,
) -> QueryEvaluationResult:
    """Computes pure IR metrics for one query against ground-truth evidence."""
    bounded_hits = list(hits[:max_k])
    unique_hits = _deduplicated_hits(bounded_hits)
    required_chunks = case.effective_required_chunks()
    required_set = set(required_chunks)
    required_docs = set(case.required_evidence_document_ids)
    prohibited_chunks = set(case.prohibited_chunk_ids)
    prohibited_docs = set(case.prohibited_document_ids)
    grades = case.relevance_grade_map()
    logic = case.expected_retrieval_behavior.evidence_logic

    duplicate_rate = compute_duplicate_rate(bounded_hits)

    # Check prohibited and wrong-version leakage across returned hits
    prohibited_leak = any(
        (h.chunk_key in prohibited_chunks or h.doc_key in prohibited_docs)
        for h in unique_hits
    )
    wrong_version_leak = False
    if logic == EvidenceLogic.SPECIFIC_VERSION_REQUIRED:
        target_v = case.expected_retrieval_behavior.target_version
        for h in unique_hits:
            if h.doc_key in required_docs and target_v is not None and h.document_version != target_v:
                wrong_version_leak = True
                break
        if any(h.doc_key in prohibited_docs or h.chunk_key in prohibited_chunks for h in unique_hits):
            wrong_version_leak = True

    # Special handling for MUST_ABSTAIN (missing / negative queries)
    if logic == EvidenceLogic.MUST_ABSTAIN:
        # Clean abstention: 0 results OR all results below confident floor & zero prohibited hits.
        # Strict retrieval evaluation measures whether ungrounded chunks leaked into top ranks.
        max_allowed = case.expected_abstention_behavior.max_expected_active_hits
        active_returned = len(unique_hits) if max_allowed is not None else 0
        abstention_clean = (not prohibited_leak) and (len(unique_hits) == 0 if max_allowed is None else active_returned <= max_allowed)
        # Do NOT award artificial 1.0 Recall/Precision on negative queries when active chunks leaked;
        # score strictly 1.0 only if clean abstention holds (0 spurious hits), else 0.0.
        abstain_score = 1.0 if abstention_clean else 0.0
        recall_at_k = {k: abstain_score for k in K_CUTOFFS}
        precision_at_k = {k: (1.0 if not unique_hits[:k] else 0.0) for k in K_CUTOFFS}
        ndcg_at_k = {k: abstain_score for k in K_CUTOFFS}
        return QueryEvaluationResult(
            query_id=case.query_id,
            query_category=case.query_category.value,
            language=case.language,
            difficulty=case.difficulty,
            evidence_logic=logic.value,
            latency_ms=round(latency_ms, 3),
            retrieved_count=len(bounded_hits),
            recall_at_k=recall_at_k,
            precision_at_k=precision_at_k,
            ndcg_at_k=ndcg_at_k,
            mrr=abstain_score,
            average_precision=abstain_score,
            evidence_coverage=abstain_score,
            required_evidence_completeness=abstain_score,
            duplicate_rate=duplicate_rate,
            prohibited_leak_detected=prohibited_leak,
            wrong_version_leak_detected=wrong_version_leak,
            abstention_clean=abstention_clean,
            matched_chunk_keys=[],
            missing_chunk_keys=[],
            retrieved_top5_summary=[
                {
                    "rank": idx + 1,
                    "chunk_key": h.chunk_key,
                    "doc_key": h.doc_key,
                    "version": h.document_version,
                    "score": round(h.score, 4),
                    "status": h.governance_status,
                }
                for idx, h in enumerate(bounded_hits[:5])
            ],
        )

    # Non-abstain queries with verified ground-truth evidence
    recall_at_k: Dict[int, float] = {}
    precision_at_k: Dict[int, float] = {}
    ndcg_at_k: Dict[int, float] = {}

    for k in K_CUTOFFS:
        raw_slice = bounded_hits[:k]
        uniq_slice = _deduplicated_hits(raw_slice)
        rel_hits = [h for h in uniq_slice if _is_hit_relevant_to_case(h, case, required_set)]
        matched_keys = {h.chunk_key for h in rel_hits}

        # Precision@K divides unique relevant hits by returned K-slice length (penalizes duplicates)
        denom_p = max(len(raw_slice), 1) if raw_slice else k
        precision_at_k[k] = round(len(matched_keys) / max(denom_p, 1), 4) if raw_slice else 0.0

        # Recall@K respects evidence logic
        if logic == EvidenceLogic.ANY_SUFFICIENT:
            recall_at_k[k] = 1.0 if len(matched_keys) >= 1 else 0.0
        else:
            recall_at_k[k] = round(len(matched_keys) / max(len(required_set), 1), 4)

        # nDCG@K using raw positional hits (penalizes duplicates at higher ranks by zero gain on repeats)
        dcg = 0.0
        seen_for_dcg: Set[str] = set()
        for rank_idx, h in enumerate(raw_slice, start=1):
            if _is_hit_relevant_to_case(h, case, required_set) and h.chunk_key not in seen_for_dcg:
                gain = float(grades.get(h.chunk_key, 2))
                dcg += (2.0 ** gain - 1.0) / math.log2(rank_idx + 1.0)
                seen_for_dcg.add(h.chunk_key)

        ideal_gains = sorted((float(grades.get(ck, 2)) for ck in required_set), reverse=True)[:k]
        if logic == EvidenceLogic.ANY_SUFFICIENT and ideal_gains:
            ideal_gains = ideal_gains[:1]
        idcg = sum((2.0 ** g - 1.0) / math.log2(r + 1.0) for r, g in enumerate(ideal_gains, start=1))
        ndcg_at_k[k] = round(min(1.0, dcg / idcg), 4) if idcg > 0 else 0.0

    # MRR & MAP across up to max_k unique hits
    mrr = 0.0
    rel_seen: Set[str] = set()
    ap_precisions: List[float] = []
    for rank_idx, h in enumerate(bounded_hits, start=1):
        if _is_hit_relevant_to_case(h, case, required_set) and h.chunk_key not in rel_seen:
            rel_seen.add(h.chunk_key)
            if mrr == 0.0:
                mrr = 1.0 / rank_idx
            ap_precisions.append(len(rel_seen) / rank_idx)

    total_expected_rel = 1 if logic == EvidenceLogic.ANY_SUFFICIENT else max(len(required_set), 1)
    average_precision = round(sum(ap_precisions) / total_expected_rel, 4) if ap_precisions else 0.0

    # Evidence coverage (fraction of required documents present anywhere in top max_k)
    retrieved_docs = {
        h.doc_key
        for h in unique_hits
        if (
            logic != EvidenceLogic.SPECIFIC_VERSION_REQUIRED
            or case.expected_retrieval_behavior.target_version is None
            or h.document_version == case.expected_retrieval_behavior.target_version
        )
    }
    matched_docs = required_docs & retrieved_docs
    evidence_coverage = round(len(matched_docs) / max(len(required_docs), 1), 4)

    # Required evidence completeness (1.0 iff all logic requirements hold)
    matched_chunk_keys = sorted(
        {h.chunk_key for h in unique_hits if _is_hit_relevant_to_case(h, case, required_set)}
    )
    missing_chunk_keys = sorted(required_set - set(matched_chunk_keys))

    if logic == EvidenceLogic.ANY_SUFFICIENT:
        completeness = 1.0 if len(matched_chunk_keys) >= 1 else 0.0
    elif logic == EvidenceLogic.SPECIFIC_VERSION_REQUIRED:
        completeness = 1.0 if (not missing_chunk_keys and not wrong_version_leak) else 0.0
    else:
        completeness = round(len(matched_chunk_keys) / max(len(required_set), 1), 4)

    return QueryEvaluationResult(
        query_id=case.query_id,
        query_category=case.query_category.value,
        language=case.language,
        difficulty=case.difficulty,
        evidence_logic=logic.value,
        latency_ms=round(latency_ms, 3),
        retrieved_count=len(bounded_hits),
        recall_at_k=recall_at_k,
        precision_at_k=precision_at_k,
        ndcg_at_k=ndcg_at_k,
        mrr=round(mrr, 4),
        average_precision=average_precision,
        evidence_coverage=evidence_coverage,
        required_evidence_completeness=completeness,
        duplicate_rate=duplicate_rate,
        prohibited_leak_detected=prohibited_leak,
        wrong_version_leak_detected=wrong_version_leak,
        abstention_clean=None,
        matched_chunk_keys=matched_chunk_keys,
        missing_chunk_keys=missing_chunk_keys,
        retrieved_top5_summary=[
            {
                "rank": idx + 1,
                "chunk_key": h.chunk_key,
                "doc_key": h.doc_key,
                "version": h.document_version,
                "score": round(h.score, 4),
                "status": h.governance_status,
            }
            for idx, h in enumerate(bounded_hits[:5])
        ],
    )


def aggregate_metrics(results: Sequence[QueryEvaluationResult]) -> Dict[str, Any]:
    """Aggregates per-query results into global, category, language, and logic breakdowns."""
    if not results:
        return {"total_queries": 0, "summary": {}, "by_category": {}, "by_language": {}, "by_evidence_logic": {}}

    def _summarize(items: Sequence[QueryEvaluationResult]) -> Dict[str, Any]:
        n = len(items)
        latencies = np.array([r.latency_ms for r in items], dtype=float)
        non_abstain = [r for r in items if r.evidence_logic != EvidenceLogic.MUST_ABSTAIN.value]
        abstain_items = [r for r in items if r.evidence_logic == EvidenceLogic.MUST_ABSTAIN.value]

        recall_summary = {
            f"recall@{k}": round(sum(r.recall_at_k[k] for r in items) / n, 4) for k in K_CUTOFFS
        }
        precision_summary = {
            f"precision@{k}": round(sum(r.precision_at_k[k] for r in items) / n, 4) for k in K_CUTOFFS
        }
        ndcg_summary = {
            f"ndcg@{k}": round(sum(r.ndcg_at_k[k] for r in items) / n, 4) for k in (5, 10, 20)
        }
        # Also compute positive-only (excluding must_abstain) averages so negative abstention doesn't mask positive recall
        pos_n = len(non_abstain)
        return {
            "count": n,
            "positive_queries": pos_n,
            "abstain_queries": len(abstain_items),
            **recall_summary,
            **precision_summary,
            **ndcg_summary,
            "positive_recall@5": round(sum(r.recall_at_k[5] for r in non_abstain) / pos_n, 4) if pos_n else 0.0,
            "positive_mrr": round(sum(r.mrr for r in non_abstain) / pos_n, 4) if pos_n else 0.0,
            "mrr": round(sum(r.mrr for r in items) / n, 4),
            "map": round(sum(r.average_precision for r in items) / n, 4),
            "evidence_coverage": round(sum(r.evidence_coverage for r in items) / n, 4),
            "required_evidence_completeness": round(
                sum(r.required_evidence_completeness for r in items) / n, 4
            ),
            "strict_pass_rate": round(
                sum(1 for r in items if r.required_evidence_completeness >= 1.0 and not r.prohibited_leak_detected) / n,
                4,
            ),
            "duplicate_rate": round(sum(r.duplicate_rate for r in items) / n, 4),
            "prohibited_leak_rate": round(sum(1 for r in items if r.prohibited_leak_detected) / n, 4),
            "wrong_version_leak_rate": round(sum(1 for r in items if r.wrong_version_leak_detected) / n, 4),
            "abstention_clean_rate": (
                round(sum(1 for r in abstain_items if r.abstention_clean) / len(abstain_items), 4)
                if abstain_items
                else None
            ),
            "avg_latency_ms": round(float(np.mean(latencies)), 2),
            "p50_latency_ms": round(float(np.percentile(latencies, 50)), 2),
            "p95_latency_ms": round(float(np.percentile(latencies, 95)), 2),
            "p99_latency_ms": round(float(np.percentile(latencies, 99)), 2),
        }

    by_category: Dict[str, List[QueryEvaluationResult]] = {}
    by_language: Dict[str, List[QueryEvaluationResult]] = {}
    by_logic: Dict[str, List[QueryEvaluationResult]] = {}
    for r in results:
        by_category.setdefault(r.query_category, []).append(r)
        by_language.setdefault(r.language, []).append(r)
        by_logic.setdefault(r.evidence_logic, []).append(r)

    return {
        "total_queries": len(results),
        "summary": _summarize(results),
        "by_category": {k: _summarize(v) for k, v in sorted(by_category.items())},
        "by_language": {k: _summarize(v) for k, v in sorted(by_language.items())},
        "by_evidence_logic": {k: _summarize(v) for k, v in sorted(by_logic.items())},
    }
