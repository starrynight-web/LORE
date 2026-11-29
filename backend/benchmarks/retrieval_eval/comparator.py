"""
Run Comparator & Regression Detector for LORE Ground-Truth Retrieval Evaluation.

Supports:
1. Pairwise comparison between two saved benchmark run files or two experiments
   within a suite (overall metrics, per-category, per-language, per-evidence-logic,
   latency quantiles, and per-query regressions/improvements).
2. Directional regression checks with configurable thresholds (separating
   higher-is-better quality metrics from lower-is-better leak/duplicate/latency metrics).
3. Multi-experiment ablation delta tables relative to a reference experiment
   (e.g., `existing_lore` or adjacent ablation steps).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple


HIGHER_IS_BETTER_METRICS: Tuple[str, ...] = (
    "recall@1",
    "recall@3",
    "recall@5",
    "recall@10",
    "recall@20",
    "precision@1",
    "precision@3",
    "precision@5",
    "precision@10",
    "mrr",
    "map",
    "ndcg@5",
    "ndcg@10",
    "ndcg@20",
    "evidence_coverage",
    "required_evidence_completeness",
    "positive_recall@5",
    "positive_mrr",
    "abstention_clean_rate",
)

LOWER_IS_BETTER_METRICS: Tuple[str, ...] = (
    "duplicate_rate",
    "prohibited_leak_rate",
    "wrong_version_leak_rate",
)

DEFAULT_REGRESSION_THRESHOLDS: Dict[str, float] = {
    # Minimum allowable drop (positive number = magnitude of tolerated drop)
    "recall@5": 0.02,
    "recall@10": 0.02,
    "mrr": 0.02,
    "ndcg@10": 0.02,
    "required_evidence_completeness": 0.02,
    "positive_recall@5": 0.02,
    "abstention_clean_rate": 0.02,
    # Maximum allowable increase for leak/duplicate metrics
    "duplicate_rate": 0.02,
    "prohibited_leak_rate": 0.01,
    "wrong_version_leak_rate": 0.01,
    # Maximum allowable relative latency multiplier for p95 (handled separately if set)
}


@dataclass
class MetricDelta:
    metric: str
    direction: str  # "higher_is_better" | "lower_is_better"
    baseline: float
    candidate: float
    delta: float
    relative_pct: Optional[float]
    regressed: bool
    improved: bool


@dataclass
class ComparisonReport:
    baseline_label: str
    candidate_label: str
    baseline_dataset_version: str
    candidate_dataset_version: str
    total_common_queries: int
    has_regressions: bool
    metric_deltas: Dict[str, Dict[str, Any]]
    regressions: List[Dict[str, Any]]
    improvements: List[Dict[str, Any]]
    category_deltas: Dict[str, Dict[str, Any]]
    language_deltas: Dict[str, Dict[str, Any]]
    evidence_logic_deltas: Dict[str, Dict[str, Any]]
    query_changes: List[Dict[str, Any]]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _extract_experiment_payload(
    suite_or_exp: Dict[str, Any],
    experiment_name: Optional[str] = None,
) -> Tuple[str, str, Dict[str, Any]]:
    """Normalizes either a full suite dict or single-experiment payload."""
    ds_ver = str(suite_or_exp.get("dataset_version", "unknown"))
    if "experiments" in suite_or_exp:
        exps = suite_or_exp["experiments"]
        target = experiment_name
        if not target:
            order = suite_or_exp.get("experiments_order") or list(exps.keys())
            target = order[0] if order else ""
        if target not in exps:
            raise KeyError(f"Experiment '{target}' not found in suite (available: {list(exps.keys())})")
        return target, ds_ver, exps[target]
    label = experiment_name or suite_or_exp.get("config", {}).get("name", "experiment")
    return label, ds_ver, suite_or_exp


def compare_experiments(
    baseline_payload: Dict[str, Any],
    candidate_payload: Dict[str, Any],
    *,
    baseline_experiment: Optional[str] = None,
    candidate_experiment: Optional[str] = None,
    thresholds: Optional[Dict[str, float]] = None,
    p95_latency_max_ratio: float = 2.0,
) -> ComparisonReport:
    """Compares candidate experiment against baseline and flags regressions."""
    b_label, b_ds_ver, b_exp = _extract_experiment_payload(baseline_payload, baseline_experiment)
    c_label, c_ds_ver, c_exp = _extract_experiment_payload(candidate_payload, candidate_experiment)

    thresh = dict(DEFAULT_REGRESSION_THRESHOLDS)
    if thresholds:
        thresh.update(thresholds)

    b_sum = b_exp.get("summary", {})
    c_sum = c_exp.get("summary", {})

    metric_deltas: Dict[str, Dict[str, Any]] = {}
    regressions: List[Dict[str, Any]] = []
    improvements: List[Dict[str, Any]] = []

    for m in HIGHER_IS_BETTER_METRICS:
        bv = float(b_sum.get(m, 0.0))
        cv = float(c_sum.get(m, 0.0))
        diff = round(cv - bv, 4)
        rel = round((diff / bv) * 100.0, 2) if bv > 0 else None
        tol = thresh.get(m)
        reg = bool(tol is not None and (bv - cv) > tol)
        imp = diff > 0.005
        entry = MetricDelta(
            metric=m,
            direction="higher_is_better",
            baseline=round(bv, 4),
            candidate=round(cv, 4),
            delta=diff,
            relative_pct=rel,
            regressed=reg,
            improved=imp,
        )
        metric_deltas[m] = asdict(entry)
        if reg:
            regressions.append({"metric": m, "baseline": bv, "candidate": cv, "delta": diff, "tolerance": tol})
        elif imp:
            improvements.append({"metric": m, "baseline": bv, "candidate": cv, "delta": diff})

    for m in LOWER_IS_BETTER_METRICS:
        bv = float(b_sum.get(m, 0.0))
        cv = float(c_sum.get(m, 0.0))
        diff = round(cv - bv, 4)
        rel = round((diff / bv) * 100.0, 2) if bv > 0 else None
        tol = thresh.get(m)
        reg = bool(tol is not None and (cv - bv) > tol)
        imp = diff < -0.005
        entry = MetricDelta(
            metric=m,
            direction="lower_is_better",
            baseline=round(bv, 4),
            candidate=round(cv, 4),
            delta=diff,
            relative_pct=rel,
            regressed=reg,
            improved=imp,
        )
        metric_deltas[m] = asdict(entry)
        if reg:
            regressions.append({"metric": m, "baseline": bv, "candidate": cv, "delta": diff, "tolerance": tol})
        elif imp:
            improvements.append({"metric": m, "baseline": bv, "candidate": cv, "delta": diff})

    for m in ("p50_latency_ms", "p95_latency_ms", "p99_latency_ms", "avg_latency_ms"):
        bv = float(b_sum.get(m, 0.0))
        cv = float(c_sum.get(m, 0.0))
        diff = round(cv - bv, 3)
        rel = round((diff / bv) * 100.0, 2) if bv > 0 else None
        reg = bool(m == "p95_latency_ms" and bv > 1.0 and (cv / bv) > p95_latency_max_ratio and (cv - bv) > 15.0)
        entry = MetricDelta(
            metric=m,
            direction="lower_is_better",
            baseline=round(bv, 3),
            candidate=round(cv, 3),
            delta=diff,
            relative_pct=rel,
            regressed=reg,
            improved=(diff < -5.0),
        )
        metric_deltas[m] = asdict(entry)
        if reg:
            regressions.append({"metric": m, "baseline": bv, "candidate": cv, "delta": diff, "max_ratio": p95_latency_max_ratio})

    def _group_delta(group_key: str) -> Dict[str, Dict[str, Any]]:
        bg = b_exp.get(group_key, {})
        cg = c_exp.get(group_key, {})
        out: Dict[str, Dict[str, Any]] = {}
        for k in sorted(set(bg.keys()) | set(cg.keys())):
            bs = bg.get(k, {})
            cs = cg.get(k, {})
            out[k] = {
                "count": cs.get("count", bs.get("count", 0)),
                "baseline_recall@5": round(float(bs.get("recall@5", 0.0)), 4),
                "candidate_recall@5": round(float(cs.get("recall@5", 0.0)), 4),
                "delta_recall@5": round(float(cs.get("recall@5", 0.0)) - float(bs.get("recall@5", 0.0)), 4),
                "baseline_mrr": round(float(bs.get("mrr", 0.0)), 4),
                "candidate_mrr": round(float(cs.get("mrr", 0.0)), 4),
                "delta_mrr": round(float(cs.get("mrr", 0.0)) - float(bs.get("mrr", 0.0)), 4),
                "baseline_completeness": round(float(bs.get("required_evidence_completeness", 0.0)), 4),
                "candidate_completeness": round(float(cs.get("required_evidence_completeness", 0.0)), 4),
                "delta_completeness": round(
                    float(cs.get("required_evidence_completeness", 0.0))
                    - float(bs.get("required_evidence_completeness", 0.0)),
                    4,
                ),
            }
        return out

    b_queries = {q["query_id"]: q for q in b_exp.get("per_query", [])}
    c_queries = {q["query_id"]: q for q in c_exp.get("per_query", [])}
    common_qids = sorted(set(b_queries.keys()) & set(c_queries.keys()))
    query_changes: List[Dict[str, Any]] = []
    for qid in common_qids:
        bq = b_queries[qid]
        cq = c_queries[qid]
        br5 = float(bq.get("recall_at_k", {}).get("5", bq.get("recall_at_k", {}).get(5, 0.0)))
        cr5 = float(cq.get("recall_at_k", {}).get("5", cq.get("recall_at_k", {}).get(5, 0.0)))
        bcomp = float(bq.get("required_evidence_completeness", 0.0))
        ccomp = float(cq.get("required_evidence_completeness", 0.0))
        bmrr = float(bq.get("mrr", 0.0))
        cmrr = float(cq.get("mrr", 0.0))
        bwv = 1 if bq.get("wrong_version_leak_detected", False) else 0
        cwv = 1 if cq.get("wrong_version_leak_detected", False) else 0
        if abs(cr5 - br5) > 1e-6 or abs(ccomp - bcomp) > 1e-6 or bwv != cwv or abs(cmrr - bmrr) > 0.05:
            query_changes.append(
                {
                    "query_id": qid,
                    "category": cq.get("query_category", ""),
                    "evidence_logic": cq.get("evidence_logic", ""),
                    "baseline_recall@5": round(br5, 4),
                    "candidate_recall@5": round(cr5, 4),
                    "baseline_completeness": round(bcomp, 4),
                    "candidate_completeness": round(ccomp, 4),
                    "baseline_mrr": round(bmrr, 4),
                    "candidate_mrr": round(cmrr, 4),
                    "baseline_wrong_version_leaks": bwv,
                    "candidate_wrong_version_leaks": cwv,
                    "direction": (
                        "improved"
                        if (cr5 > br5 or ccomp > bcomp or cwv < bwv or (cr5 == br5 and cmrr > bmrr + 0.05))
                        else "regressed"
                    ),
                }
            )

    return ComparisonReport(
        baseline_label=b_label,
        candidate_label=c_label,
        baseline_dataset_version=b_ds_ver,
        candidate_dataset_version=c_ds_ver,
        total_common_queries=len(common_qids),
        has_regressions=len(regressions) > 0,
        metric_deltas=metric_deltas,
        regressions=regressions,
        improvements=improvements,
        category_deltas=_group_delta("by_category"),
        language_deltas=_group_delta("by_language"),
        evidence_logic_deltas=_group_delta("by_evidence_logic"),
        query_changes=query_changes,
    )


def build_suite_comparison_matrix(
    suite_result: Dict[str, Any],
    reference_experiment: str = "existing_lore",
) -> Dict[str, Any]:
    """Compares every experiment in `suite_result` against `reference_experiment` and consecutive steps."""
    order = suite_result.get("experiments_order") or list(suite_result.get("experiments", {}).keys())
    if reference_experiment not in suite_result.get("experiments", {}):
        reference_experiment = order[0]

    vs_reference: Dict[str, Any] = {}
    for exp_name in order:
        if exp_name == reference_experiment:
            continue
        rep = compare_experiments(
            suite_result,
            suite_result,
            baseline_experiment=reference_experiment,
            candidate_experiment=exp_name,
        )
        vs_reference[exp_name] = rep.to_dict()

    step_by_step: List[Dict[str, Any]] = []
    ablation_chain = [n for n in order if n != "existing_lore"]
    for idx in range(1, len(ablation_chain)):
        prev_name = ablation_chain[idx - 1]
        curr_name = ablation_chain[idx]
        rep = compare_experiments(
            suite_result,
            suite_result,
            baseline_experiment=prev_name,
            candidate_experiment=curr_name,
        )
        step_by_step.append(rep.to_dict())

    return {
        "reference_experiment": reference_experiment,
        "vs_reference": vs_reference,
        "step_by_step_ablations": step_by_step,
    }
