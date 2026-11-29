"""
Report Renderers & Missing Ground Truth Inventory for LORE Retrieval Evaluation.

Generates:
1. Machine-readable JSON + Human-readable Markdown Baseline Reports
2. Machine-readable JSON + Human-readable Markdown Comparison Reports
3. Explicit Unmeasurable Gaps / Missing Ground Truth Report (inspecting live
   `backend/db.sqlite3` strictly read-only when present, without ever mutating it)
"""

from __future__ import annotations

from datetime import datetime, timezone as dt_timezone
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional


BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_PROD_DB = BACKEND_DIR / "db.sqlite3"


def audit_unmeasurable_capabilities(
    prod_db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Inspects live LORE storage (read-only) and benchmark boundaries to document
    what is currently IMPOSSIBLE to measure due to missing ground truth.
    """
    db_file = prod_db_path or DEFAULT_PROD_DB
    live_inventory: Dict[str, Any] = {
        "prod_db_path": str(db_file),
        "prod_db_accessible": False,
        "workspaces_count": 0,
        "documents_count": 0,
        "chunks_count": 0,
        "draft_or_unready_documents": 0,
        "chunks_missing_char_offsets": 0,
        "document_types": {},
        "ocr_low_confidence_docs": 0,
        "knowledge_relationships_count": 0,
        "labeled_prod_queries_count": 0,
    }

    if db_file.exists():
        try:
            conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
            cur = conn.cursor()
            live_inventory["prod_db_accessible"] = True

            def _scalar(sql: str) -> int:
                try:
                    row = cur.execute(sql).fetchone()
                    return int(row[0]) if row and row[0] is not None else 0
                except Exception:
                    return 0

            live_inventory["workspaces_count"] = _scalar("SELECT COUNT(*) FROM workspaces_workspace")
            live_inventory["documents_count"] = _scalar("SELECT COUNT(*) FROM sources_sourcedocument")
            live_inventory["chunks_count"] = _scalar("SELECT COUNT(*) FROM knowledge_documentchunk")
            live_inventory["draft_or_unready_documents"] = _scalar(
                "SELECT COUNT(*) FROM sources_sourcedocument WHERE status != 'ready'"
            )
            live_inventory["chunks_missing_char_offsets"] = _scalar(
                "SELECT COUNT(*) FROM knowledge_documentchunk "
                "WHERE COALESCE(char_offset_end, 0) <= COALESCE(char_offset_start, 0)"
            )
            live_inventory["ocr_low_confidence_docs"] = _scalar(
                "SELECT COUNT(*) FROM sources_sourcedocument "
                "WHERE ocr_confidence > 0 AND ocr_confidence < 0.75"
            )
            live_inventory["knowledge_relationships_count"] = _scalar(
                "SELECT COUNT(*) FROM knowledge_knowledgerelationship"
            )
            try:
                rows = cur.execute(
                    "SELECT document_type, COUNT(*) FROM sources_sourcedocument GROUP BY document_type"
                ).fetchall()
                live_inventory["document_types"] = {str(r[0]): int(r[1]) for r in rows}
            except Exception:
                live_inventory["document_types"] = {}
            conn.close()
        except Exception as exc:
            live_inventory["prod_db_error"] = str(exc)

    unmeasurable_gaps: List[Dict[str, Any]] = [
        {
            "gap_id": "GAP-01-PROD-CORPUS-LABELS",
            "area": "Production Corpus Relevance Judgments",
            "why_unmeasurable": (
                f"Live `db.sqlite3` contains {live_inventory['documents_count']} documents across "
                f"{live_inventory['workspaces_count']} workspaces ({live_inventory['chunks_count']} chunks), "
                "including large unannotated documents (such as uploaded books and connector mail), "
                "with 0 graded query-to-chunk relevance judgments attached to production UUIDs."
            ),
            "impact": (
                "True production Recall@K and MRR against real customer workspaces cannot be claimed; "
                "seed benchmark metrics only hold over the 17-document authored seed corpus until "
                "human annotations are created via `export-inventory`."
            ),
            "remediation": (
                "Export blind production chunk inventories via `annotation.py` / CLI `export-inventory` "
                "and collect dual-reviewed query-to-span annotations per workspace."
            ),
        },
        {
            "gap_id": "GAP-02-REAL-QUERY-LOGS",
            "area": "Real User Query Distribution & Click/Feedback Logs",
            "why_unmeasurable": (
                "LORE stores zero curated production user-query benchmarks paired with domain-expert "
                "expected answers or positive/negative chunk labels (`labeled_prod_queries_count=0`)."
            ),
            "impact": (
                "Traffic-weighted category priors (e.g., true share of Bengali queries vs table lookups vs "
                "short ambiguous queries in live usage) cannot be empirically estimated."
            ),
            "remediation": (
                "Log anonymized query traces + human SME relevance audits over stratified production samples."
            ),
        },
        {
            "gap_id": "GAP-03-OCR-PAGE-GROUND-TRUTH",
            "area": "Scanned PDF & Visual Extraction Character Error Rate",
            "why_unmeasurable": (
                "While `benchmark_visual_extraction.py` checks synthetic fixtures, there are no human-transcribed "
                "verbatim text + bounding-box + cell-grid ground truths for scanned PDFs/images in live LORE storage."
            ),
            "impact": (
                "OCR drop-off, Bengali glyph corruption (e.g., Bijoy/ANSI legacy PDF encodings), and complex "
                "multi-page table split losses during ingestion cannot be isolated from downstream retrieval failure."
            ),
            "remediation": (
                "Pair scanned PDFs/images with verbatim human page transcriptions & table cell JSON ground truth."
            ),
        },
        {
            "gap_id": "GAP-04-CHAR-SPAN-LOCATIONS",
            "area": "Character-Offset Provenance in Existing Persisted Chunks",
            "why_unmeasurable": (
                f"In live `db.sqlite3`, {live_inventory['chunks_missing_char_offsets']} of "
                f"{live_inventory['chunks_count']} persisted chunks have invalid or empty character offsets "
                "(`char_offset_end <= char_offset_start`)."
            ),
            "impact": (
                "Sub-chunk span precision/recall cannot be evaluated on historical live chunks until re-chunked "
                "with deterministic span preservation."
            ),
            "remediation": (
                "Preserve source page character offsets during chunking and re-index target workspaces."
            ),
        },
        {
            "gap_id": "GAP-05-LARGE-SCALE-ANN-NOISE",
            "area": "Large-Scale Distractor Interference & Latency Under Load",
            "why_unmeasurable": (
                "The validated seed benchmark contains 17 curated documents (~27 chunks), whereas large corpora "
                "(10k–1M chunks) exhibit hubness, false-positive near-duplicates, and Qdrant HNSW approximate recall loss."
            ),
            "impact": (
                "Observed Precision@K, p95 latency, and candidate_pool cutoff behavior on the seed corpus represent "
                "a clean functional floor rather than high-distractor stress conditions."
            ),
            "remediation": (
                "Combine human-annotated hard distractors from large corpora (e.g., 1,000+ distractor chunks) "
                "with negative relevance labels into benchmark dataset v2.0."
            ),
        },
        {
            "gap_id": "GAP-06-MULTI-ROLE-RBAC-TRUTH",
            "area": "Granular Role/Department Permission Leakage Matrices",
            "why_unmeasurable": (
                "There is no ground-truth ACL test matrix mapping real `User` roles, groups, and document-level "
                "`DocumentPermission` entries to allowed/forbidden query answers across tenants."
            ),
            "impact": (
                "Cross-role confidential document leakage in mixed-privilege workspaces requires dedicated "
                "role-annotated security ground truth beyond draft/status suppression."
            ),
            "remediation": (
                "Add role-parameterized `GroundTruthCase` cohorts (`viewer`, `member`, `admin`) with explicit "
                "prohibited document lists per role."
            ),
        },
        {
            "gap_id": "GAP-07-FAITHFULNESS-SEPARATION",
            "area": "End-to-End Answer Faithfulness vs Retrieval Quality",
            "why_unmeasurable": (
                "This benchmark intentionally isolates retrieval from LLM answer generation to avoid circularity. "
                "Measuring answer hallucination or citation misalignment requires a separate human-labeled claim dataset."
            ),
            "impact": (
                "High Recall@5 / Completeness proves the right evidence reached the prompt builder, NOT that "
                "downstream synthesis honored abstention or cited accurately."
            ),
            "remediation": (
                "Pair this retrieval evaluator with an independent human-labeled claim-attribution & abstention audit."
            ),
        },
    ]

    return {
        "generated_at_utc": datetime.now(dt_timezone.utc).isoformat(),
        "live_db_inventory": live_inventory,
        "unmeasurable_gaps": unmeasurable_gaps,
    }


def _fmt_float(val: Any, digits: int = 4) -> str:
    try:
        return f"{float(val):.{digits}f}"
    except Exception:
        return "0.0000"


def render_baseline_markdown(
    suite_result: Dict[str, Any],
    gaps_report: Optional[Dict[str, Any]] = None,
) -> str:
    """Renders a comprehensive human-readable Markdown baseline evaluation report."""
    lines: List[str] = [
        "# LORE Enterprise — Ground-Truth Retrieval Baseline Report",
        "",
        f"- **Benchmark Schema Version**: `{suite_result.get('benchmark_schema_version')}`",
        f"- **Dataset Version**: `{suite_result.get('dataset_version')}`",
        f"- **Dataset SHA-256**: `{suite_result.get('dataset_checksum_sha256')}`",
        f"- **Corpus Version**: `{suite_result.get('corpus_version')}`",
        f"- **Total Validated Queries**: `{suite_result.get('total_cases')}` (all 20 required query categories)",
        f"- **Run Timestamp (UTC)**: `{suite_result.get('run_timestamp_utc')}`",
        "",
        "## 1. Overall Experiment Leaderboard",
        "",
        "| Experiment | R@1 | R@3 | R@5 | R@10 | R@20 | P@5 | MRR | MAP | nDCG@10 | Completeness | Wrong-Ver Leak | Prohibited Leak | Abstain Clean | Dup Rate | p50 (ms) | p95 (ms) | p99 (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    order = suite_result.get("experiments_order") or list(suite_result.get("experiments", {}).keys())
    exps = suite_result.get("experiments", {})
    for name in order:
        s = exps[name]["summary"]
        lines.append(
            "| "
            + " | ".join(
                [
                    f"`{name}`",
                    _fmt_float(s.get("recall@1")),
                    _fmt_float(s.get("recall@3")),
                    _fmt_float(s.get("recall@5")),
                    _fmt_float(s.get("recall@10")),
                    _fmt_float(s.get("recall@20")),
                    _fmt_float(s.get("precision@5")),
                    _fmt_float(s.get("mrr")),
                    _fmt_float(s.get("map")),
                    _fmt_float(s.get("ndcg@10")),
                    _fmt_float(s.get("required_evidence_completeness")),
                    _fmt_float(s.get("wrong_version_leak_rate")),
                    _fmt_float(s.get("prohibited_leak_rate")),
                    _fmt_float(s.get("abstention_clean_rate")),
                    _fmt_float(s.get("duplicate_rate")),
                    f"{float(s.get('p50_latency_ms', 0.0)):.2f}",
                    f"{float(s.get('p95_latency_ms', 0.0)):.2f}",
                    f"{float(s.get('p99_latency_ms', 0.0)):.2f}",
                ]
            )
            + " |"
        )

    lines.extend(["", "## 2. Evidence Logic & Language Breakdown", ""])
    focus_exps = [
        n
        for n in (
            "existing_lore",
            "vector_only",
            "bm25_only",
            "hybrid_rrf",
            "hybrid_metadata_filter",
            "hybrid_graph_expansion",
        )
        if n in exps
    ]
    if focus_exps:
        lines.append("| Dimension | Slice | N | " + " | ".join(f"`{e}` (R@5 / Cmpl)" for e in focus_exps) + " |")
        lines.append("|---|---|---:|" + "|".join(["---:" for _ in focus_exps]) + "|")
        for group_label, group_key in (("Evidence Logic", "by_evidence_logic"), ("Language", "by_language")):
            all_slices = sorted(
                {k for e in focus_exps for k in exps[e].get(group_key, {}).keys()}
            )
            for sl in all_slices:
                cnt = exps[focus_exps[0]].get(group_key, {}).get(sl, {}).get("count", 0)
                vals = []
                for e in focus_exps:
                    st = exps[e].get(group_key, {}).get(sl, {})
                    vals.append(
                        f"{_fmt_float(st.get('recall@5'), 2)} / {_fmt_float(st.get('required_evidence_completeness'), 2)}"
                    )
                lines.append(f"| {group_label} | `{sl}` | {cnt} | " + " | ".join(vals) + " |")

    lines.extend(["", "## 3. All 20 Query Categories (Recall@5 / Completeness)", ""])
    if focus_exps:
        lines.append("| Category | N | " + " | ".join(f"`{e}`" for e in focus_exps) + " |")
        lines.append("|---|---:|" + "|".join(["---:" for _ in focus_exps]) + "|")
        all_cats = sorted(
            {k for e in focus_exps for k in exps[e].get("by_category", {}).keys()}
        )
        for cat in all_cats:
            cnt = exps[focus_exps[0]].get("by_category", {}).get(cat, {}).get("count", 0)
            vals = []
            for e in focus_exps:
                st = exps[e].get("by_category", {}).get(cat, {})
                vals.append(
                    f"{_fmt_float(st.get('recall@5'), 2)} / {_fmt_float(st.get('required_evidence_completeness'), 2)}"
                )
            lines.append(f"| `{cat}` | {cnt} | " + " | ".join(vals) + " |")

    # Highlight diagnostic failures on existing_lore so teams can inspect real gaps immediately
    if "existing_lore" in exps:
        lines.extend(["", "## 4. Observed Failures & Leaks in `existing_lore` Baseline", ""])
        failures = [
            q
            for q in exps["existing_lore"]["per_query"]
            if (float(q.get("required_evidence_completeness", 0.0)) < 1.0)
            or bool(q.get("wrong_version_leak_detected", False))
            or bool(q.get("prohibited_leak_detected", False))
            or (q.get("abstention_clean") is False)
        ]
        if not failures:
            lines.append("No completeness failures, wrong-version leaks, or prohibited leaks detected.")
        else:
            lines.append("| Query ID | Category | Logic | Complete | R@5 | MRR | Wrong-Ver Leak | Prohibited Leak | Top Returned Docs |")
            lines.append("|---|---|---|:---:|---:|---:|:---:|:---:|---|")
            for q in failures:
                r5 = q.get("recall_at_k", {}).get("5", q.get("recall_at_k", {}).get(5, 0.0))
                top_docs = ", ".join(h.get("doc_key", "") for h in q.get("retrieved_top5_summary", [])[:4])
                comp = float(q.get("required_evidence_completeness", 0.0))
                lines.append(
                    f"| `{q['query_id']}` | `{q['query_category']}` | `{q['evidence_logic']}` | "
                    f"{comp:.2f} | "
                    f"{_fmt_float(r5, 2)} | {_fmt_float(q['mrr'], 2)} | "
                    f"{'Yes' if q.get('wrong_version_leak_detected') else 'No'} | "
                    f"{'Yes' if q.get('prohibited_leak_detected') else 'No'} | `{top_docs}` |"
                )

    if gaps_report:
        inv = gaps_report.get("live_db_inventory", {})
        lines.extend(
            [
                "",
                "## 5. What Is Currently Impossible to Measure (Missing Ground Truth)",
                "",
                f"Live database snapshot (`{inv.get('prod_db_path')}`, accessible={inv.get('prod_db_accessible')}): "
                f"{inv.get('workspaces_count', 0)} workspaces, {inv.get('documents_count', 0)} documents, "
                f"{inv.get('chunks_count', 0)} chunks, {inv.get('chunks_missing_char_offsets', 0)} chunks without char offsets, "
                f"{inv.get('labeled_prod_queries_count', 0)} labeled production queries.",
                "",
            ]
        )
        for gap in gaps_report.get("unmeasurable_gaps", []):
            lines.append(f"### `{gap['gap_id']}` — {gap['area']}")
            lines.append(f"- **Why unmeasurable**: {gap['why_unmeasurable']}")
            lines.append(f"- **Impact**: {gap['impact']}")
            lines.append(f"- **Remediation**: {gap['remediation']}")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_comparison_markdown(
    comparison: Dict[str, Any],
    suite_matrix: Optional[Dict[str, Any]] = None,
) -> str:
    """Renders a Markdown diff and regression report between baseline and candidate."""
    status_badge = "FAILED (REGRESSIONS DETECTED)" if comparison.get("has_regressions") else "PASSED (NO REGRESSIONS)"
    lines: List[str] = [
        "# LORE Retrieval Benchmark — Comparison & Regression Report",
        "",
        f"- **Baseline**: `{comparison['baseline_label']}` (dataset v`{comparison['baseline_dataset_version']}`)",
        f"- **Candidate**: `{comparison['candidate_label']}` (dataset v`{comparison['candidate_dataset_version']}`)",
        f"- **Common Queries**: `{comparison['total_common_queries']}`",
        f"- **Regression Gate**: **{status_badge}**",
        "",
        "## 1. Metric Deltas",
        "",
        "| Metric | Direction | Baseline | Candidate | Delta | Rel % | Status |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for m, d in comparison.get("metric_deltas", {}).items():
        rel = f"{d['relative_pct']:+.2f}%" if d.get("relative_pct") is not None else "n/a"
        flag = "REGRESSED" if d["regressed"] else ("IMPROVED" if d["improved"] else "UNCHANGED")
        lines.append(
            f"| `{m}` | {d['direction']} | {d['baseline']:.4f} | {d['candidate']:.4f} | "
            f"{d['delta']:+.4f} | {rel} | {flag} |"
        )

    regs = comparison.get("regressions", [])
    lines.extend(["", "## 2. Regression Gate Violations", ""])
    if not regs:
        lines.append("Zero metric regressions exceeded configured tolerances.")
    else:
        for r in regs:
            lines.append(f"- `{r['metric']}`: baseline `{r['baseline']}` -> candidate `{r['candidate']}` (delta `{r['delta']}`)")

    q_changes = comparison.get("query_changes", [])
    lines.extend(["", "## 3. Per-Query Changes", ""])
    if not q_changes:
        lines.append("No per-query rank, completeness, or leak changes observed.")
    else:
        lines.append("| Query ID | Category | Logic | Direction | R@5 (Base -> Cand) | MRR (Base -> Cand) | Cmpl (Base -> Cand) | Wrong-Ver (Base -> Cand) |")
        lines.append("|---|---|---|---|---:|---:|---:|---:|")
        for qc in q_changes:
            lines.append(
                f"| `{qc['query_id']}` | `{qc['category']}` | `{qc['evidence_logic']}` | "
                f"**{qc['direction']}** | "
                f"{qc['baseline_recall@5']:.2f} -> {qc['candidate_recall@5']:.2f} | "
                f"{qc['baseline_mrr']:.2f} -> {qc['candidate_mrr']:.2f} | "
                f"{qc['baseline_completeness']:.2f} -> {qc['candidate_completeness']:.2f} | "
                f"{qc['baseline_wrong_version_leaks']} -> {qc['candidate_wrong_version_leaks']} |"
            )

    if suite_matrix and suite_matrix.get("step_by_step_ablations"):
        lines.extend(["", "## 4. Step-by-Step Ablation Deltas", ""])
        lines.append("| Transition | dR@5 | dMRR | dnDCG@10 | dCompleteness | dWrongVerLeak |")
        lines.append("|---|---:|---:|---:|---:|---:|")
        for step in suite_matrix["step_by_step_ablations"]:
            md = step["metric_deltas"]
            lines.append(
                f"| `{step['baseline_label']}` -> `{step['candidate_label']}` | "
                f"{md['recall@5']['delta']:+.4f} | "
                f"{md['mrr']['delta']:+.4f} | "
                f"{md['ndcg@10']['delta']:+.4f} | "
                f"{md['required_evidence_completeness']['delta']:+.4f} | "
                f"{md['wrong_version_leak_rate']['delta']:+.4f} |"
            )

    return "\n".join(lines).rstrip() + "\n"
