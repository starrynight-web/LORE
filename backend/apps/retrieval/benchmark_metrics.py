"""
LORE Enterprise — Mathematically Bounded Retrieval Evaluation Metrics.

Corrects nDCG, IDCG, duplicate-hit inflation, K-boundary handling, and
evidence-sufficiency vs lexical-overlap abstention scoring.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple


def compute_dcg_at_k(relevances: Sequence[float], k: int) -> float:
    if k <= 0 or not relevances:
        return 0.0
    dcg = 0.0
    for rank, rel in enumerate(relevances[:k], start=1):
        r = max(0.0, float(rel))
        if r > 0.0:
            dcg += ((2.0 ** r) - 1.0) / math.log2(rank + 1)
    return dcg


def compute_ndcg_at_k(
    retrieved_ids: Sequence[str],
    relevance_by_id: Dict[str, float],
    k: int = 10,
    *,
    ideal_pool_grades: Optional[Sequence[float]] = None,
) -> float:
    """
    Computes bounded nDCG@K strictly in [0.0, 1.0].

    - Deduplicates repeated `retrieved_ids` so duplicate chunks never inflate DCG above IDCG.
    - Uses graded relevances when provided (or binary 1.0/0.0).
    - Ideal DCG is computed from unique ground-truth grades (or union of ideal pool and observed unique hits).
    """
    if k <= 0 or not retrieved_ids:
        return 0.0

    seen: Set[str] = set()
    obs_rels: List[float] = []
    for rid in retrieved_ids:
        key = str(rid)
        if key in seen:
            obs_rels.append(0.0)
            continue
        seen.add(key)
        obs_rels.append(max(0.0, float(relevance_by_id.get(key, 0.0))))

    if ideal_pool_grades is not None:
        ideal_source = sorted((max(0.0, float(g)) for g in ideal_pool_grades), reverse=True)
    else:
        ideal_source = sorted((max(0.0, float(g)) for g in relevance_by_id.values()), reverse=True)

    idcg = compute_dcg_at_k(ideal_source, k)
    if idcg <= 0.0:
        return 0.0

    dcg = compute_dcg_at_k(obs_rels, k)
    return min(1.0, max(0.0, dcg / idcg))


def evaluate_document_or_chunk_ndcg(
    retrieved_items: Sequence[Dict[str, Any]],
    *,
    expected_chunk_ids: Iterable[str] = (),
    expected_doc_ids: Iterable[str] = (),
    graded_chunk_weights: Optional[Dict[str, float]] = None,
    k: int = 10,
) -> float:
    """
    Safely evaluates nDCG@K at chunk or document identity level:
    - Each expected chunk/doc contributes credit AT MOST ONCE (duplicates receive 0).
    - Ideal ranking contains all expected positive grades capped cleanly at K, guaranteeing nDCG in [0, 1].
    """
    if k <= 0 or not retrieved_items:
        return 0.0

    exp_c = {str(x).lower() for x in expected_chunk_ids if x}
    exp_d = {str(x).lower() for x in expected_doc_ids if x}
    weights = {str(k_).lower(): max(0.0, float(v)) for k_, v in (graded_chunk_weights or {}).items()}

    if not exp_c and not exp_d and not weights:
        return 0.0

    seen_chunks: Set[str] = set()
    seen_docs_without_chunk_match: Set[str] = set()
    obs_rels: List[float] = []
    matched_keys: Set[str] = set()

    for item in retrieved_items[:k]:
        cid = str(item.get("chunk_id") or item.get("id") or "").lower()
        did = str(item.get("document_id") or "").lower()
        if cid in weights:
            if cid in seen_chunks:
                obs_rels.append(0.0)
            else:
                seen_chunks.add(cid)
                obs_rels.append(weights[cid])
                matched_keys.add(cid)
        elif cid and cid in exp_c:
            if cid in seen_chunks:
                obs_rels.append(0.0)
            else:
                seen_chunks.add(cid)
                obs_rels.append(1.0)
                matched_keys.add(cid)
        elif did and did in exp_d and (not exp_c or did not in seen_docs_without_chunk_match):
            # Document-level credit granted at most once per unique doc if chunk wasn't listed explicitly
            if cid in seen_chunks or did in seen_docs_without_chunk_match:
                obs_rels.append(0.0)
            else:
                if cid:
                    seen_chunks.add(cid)
                seen_docs_without_chunk_match.add(did)
                obs_rels.append(1.0 if not exp_c else 0.5)
                matched_keys.add(f"doc:{did}")
        else:
            obs_rels.append(0.0)

    if weights:
        ideal_grades = sorted(weights.values(), reverse=True)
    elif exp_c:
        # Ideal ranking puts exact expected chunks (1.0 each) first
        ideal_grades = [1.0] * len(exp_c)
        # Include partial doc credit only if extra non-chunk expected docs existed
        for d in exp_d:
            if f"doc:{d}" in matched_keys and len(ideal_grades) < len(matched_keys):
                ideal_grades.append(0.5)
        ideal_grades.sort(reverse=True)
    else:
        ideal_grades = [1.0] * len(exp_d)

    idcg = compute_dcg_at_k(ideal_grades, k)
    if idcg <= 0.0:
        return 0.0
    dcg = compute_dcg_at_k(obs_rels, k)
    return round(min(1.0, max(0.0, dcg / idcg)), 4)


def assess_abstention_sufficiency(
    retrieved_items: Sequence[Dict[str, Any]],
    *,
    query: str,
    target_workspace_id: str,
    forbidden_workspace_id: Optional[str] = None,
    min_relevance_threshold: float = 0.25,
    min_semantic_evidence_score: float = 0.35,
    retrieval_diagnostics: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Separates ranking scores from evidence sufficiency using EvidenceDecisionEvaluator
    plus workspace-leakage checks.
    """
    from .evidence_decision import EvidenceDecisionEvaluator

    ws_leaks = 0
    top_score = 0.0
    normalized_items: List[Dict[str, Any]] = []
    for idx, item in enumerate(retrieved_items):
        it = dict(item)
        item_ws = str(it.get("workspace_id") or "").lower()
        if item_ws and item_ws != str(target_workspace_id).lower():
            ws_leaks += 1
        if forbidden_workspace_id and item_ws == str(forbidden_workspace_id).lower():
            ws_leaks += 1
        if it.get("vector_score") is None and it.get("dense_score") is not None:
            it["vector_score"] = it.get("dense_score")
        if "chunk_id" not in it:
            it["chunk_id"] = str(it.get("id") or f"item-{idx}")
        score = float(it.get("score") or it.get("rerank_score") or it.get("rrf_score") or 0.0)
        top_score = max(top_score, score)
        normalized_items.append(it)

    ev_res = EvidenceDecisionEvaluator.evaluate(
        query=query,
        candidates=normalized_items,
        target_workspace_id=str(target_workspace_id or ""),
        retrieval_diagnostics=retrieval_diagnostics,
        min_semantic_supporting=min_semantic_evidence_score,
        min_reranker_strong=min_relevance_threshold,
    )
    sufficient_hits = int(ev_res.dimensions.get("valid_candidate_count", 0)) if ev_res.answerable else 0
    return {
        "abstained": bool(ev_res.must_abstain),
        "decision": ev_res.decision,
        "answerable": bool(ev_res.answerable),
        "reasons": list(ev_res.reasons),
        "sufficient_hits": sufficient_hits,
        "wrong_workspace_leaks": ws_leaks,
        "top_score": round(top_score, 4),
    }
