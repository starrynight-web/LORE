"""
Regression & Contract Tests for LORE Ground-Truth Retrieval Evaluation System.

Verifies:
1. Schema integrity: anti-circularity guard (`generated_from_model_output=True` rejected),
   evidence logic invariants, SHA-256 tamper detection, JSON schema export.
2. Manually validated seed dataset coverage across all 20 required query categories
   and all 5 evidence logic behaviors, with verbatim span-offset matching.
3. Retrieval-only IR metric correctness (Recall@K, Precision@K, MRR, MAP, nDCG@K,
   duplicate rate, completeness per evidence logic, wrong-version & prohibited leaks,
   abstention cleanliness, latency percentiles).
4. Extensible annotation workflow (blind export without expected answers, quote-anchored
   case builder, dataset diffing).
5. Run comparison & regression gate triggers.
6. Deterministic repeatability of the isolated multi-experiment evaluator without touching
   production `db.sqlite3`.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from benchmarks.retrieval_eval.annotation import CorpusAnnotationWorkflow
from benchmarks.retrieval_eval.comparator import (
    build_suite_comparison_matrix,
    compare_experiments,
)
from benchmarks.retrieval_eval.experiments import run_benchmark_suite
from benchmarks.retrieval_eval.metrics import (
    RetrievedHit,
    aggregate_metrics,
    compute_duplicate_rate,
    evaluate_single_query,
)
from benchmarks.retrieval_eval.reports import (
    audit_unmeasurable_capabilities,
    render_baseline_markdown,
    render_comparison_markdown,
)
from benchmarks.retrieval_eval.schema import (
    BENCHMARK_SCHEMA_VERSION,
    EVIDENCE_LOGIC_MODES,
    QUERY_CATEGORIES,
    AbstentionBehaviorSpec,
    AnnotationMetadata,
    EvidenceLogic,
    EvidenceSpan,
    GroundTruthCase,
    GroundTruthDataset,
    QueryCategory,
    RetrievalBehaviorSpec,
    export_json_schema,
)
from benchmarks.retrieval_eval.seed_builder import (
    build_seed_corpus_spec,
    build_seed_dataset,
    materialize_seed_artifacts,
)


def _valid_annotation() -> AnnotationMetadata:
    return AnnotationMetadata(
        annotator="QA Engineer",
        validated_by="Lead Auditor",
        validated_at="2026-11-29T00:00:00Z",
        rationale="Verified against primary authored source text.",
        manually_verified_against_source=True,
        generated_from_model_output=False,
    )


def test_schema_forbids_model_generated_ground_truth():
    with pytest.raises(ValidationError, match="never use generated model output"):
        AnnotationMetadata(
            annotator="QA",
            validated_by="Reviewer",
            validated_at="2026-11-29T00:00:00Z",
            rationale="Circular output test",
            generated_from_model_output=True,
        )


def test_schema_enforces_evidence_logic_and_version_invariants():
    with pytest.raises(ValidationError, match="at least 2 distinct"):
        GroundTruthCase(
            query_id="GT-BAD-ALL",
            query="Combine two rules",
            expected_answer="Combined rule",
            required_evidence_document_ids=["DOC-A"],
            required_evidence_chunk_ids=["DOC-A#c0"],
            query_category=QueryCategory.MULTI_PART_QUESTIONS,
            language="en",
            difficulty="medium",
            expected_retrieval_behavior=RetrievalBehaviorSpec(
                evidence_logic=EvidenceLogic.ALL_REQUIRED,
            ),
            expected_abstention_behavior=AbstentionBehaviorSpec(abstain_required=False),
            annotations=_valid_annotation(),
        )

    with pytest.raises(ValidationError, match="target_version"):
        RetrievalBehaviorSpec(evidence_logic=EvidenceLogic.SPECIFIC_VERSION_REQUIRED)

    with pytest.raises(ValidationError, match="abstain_required=True"):
        GroundTruthCase(
            query_id="GT-BAD-ABS",
            query="Missing clause query",
            expected_answer="Abstain",
            query_category=QueryCategory.NEGATIVE_QUERIES,
            language="en",
            difficulty="hard",
            expected_retrieval_behavior=RetrievalBehaviorSpec(
                evidence_logic=EvidenceLogic.MUST_ABSTAIN,
            ),
            expected_abstention_behavior=AbstentionBehaviorSpec(abstain_required=False),
            annotations=_valid_annotation(),
        )


def test_seed_dataset_covers_all_20_categories_and_validates_spans(tmp_path: Path):
    paths = materialize_seed_artifacts(tmp_path)
    dataset = GroundTruthDataset.load(paths["dataset"], verify_checksum=True)
    corpus = json.loads(paths["corpus"].read_text(encoding="utf-8"))

    report = CorpusAnnotationWorkflow.validate_dataset_against_corpus(
        dataset,
        corpus,
        require_all_20_categories=True,
        require_all_5_logic_modes=True,
    )
    assert report.is_valid is True, f"Errors: {report.errors}"
    assert report.checksum_verified is True
    assert report.errors == []
    assert set(report.covered_categories) == set(QUERY_CATEGORIES)
    assert set(report.covered_evidence_logic) == set(EVIDENCE_LOGIC_MODES)

    schema_out = export_json_schema(tmp_path / "exported_schema.json")
    schema_obj = json.loads(schema_out.read_text(encoding="utf-8"))
    assert BENCHMARK_SCHEMA_VERSION
    assert "GroundTruthCase" in schema_obj.get("$defs", {})


def test_dataset_checksum_detects_tampering(tmp_path: Path):
    ds = build_seed_dataset()
    out_file = ds.save(tmp_path / "seed.json")

    tampered = json.loads(out_file.read_text(encoding="utf-8"))
    tampered["cases"][0]["expected_answer"] = "TAMPERED ANSWER"
    tampered_path = tmp_path / "tampered.json"
    tampered_path.write_text(json.dumps(tampered), encoding="utf-8")

    with pytest.raises(ValueError, match="Checksum mismatch"):
        GroundTruthDataset.load(tampered_path, verify_checksum=True)


def test_metrics_distinguish_any_all_version_duplicate_and_abstain():
    # 1. ALL_REQUIRED with only 1 of 2 chunks retrieved -> completeness = 0.5
    case_all = GroundTruthCase(
        query_id="GT-MET-ALL",
        query="Need both chunks",
        expected_answer="Answer combines chunk 1 and chunk 2.",
        required_evidence_document_ids=["DOC-1", "DOC-2"],
        required_evidence_chunk_ids=["DOC-1#c0", "DOC-2#c0"],
        query_category=QueryCategory.MULTI_HOP_QUESTIONS,
        language="en",
        difficulty="hard",
        expected_retrieval_behavior=RetrievalBehaviorSpec(
            evidence_logic=EvidenceLogic.ALL_REQUIRED
        ),
        expected_abstention_behavior=AbstentionBehaviorSpec(abstain_required=False),
        annotations=_valid_annotation(),
    )
    hits_partial = [
        RetrievedHit(chunk_key="DOC-1#c0", doc_key="DOC-1", score=0.9, rank=1, text="alpha fact one paragraph long enough"),
        RetrievedHit(chunk_key="DOC-1#c0", doc_key="DOC-1", score=0.85, rank=2, text="alpha fact one paragraph long enough"),
        RetrievedHit(chunk_key="DOC-X#c0", doc_key="DOC-X", score=0.6, rank=3, text="distractor passage paragraph text"),
    ]
    res_partial = evaluate_single_query(case_all, hits_partial, latency_ms=12.5)
    assert res_partial.required_evidence_completeness == 0.5
    assert res_partial.recall_at_k[5] == 0.5
    assert res_partial.mrr == 1.0
    assert compute_duplicate_rate(hits_partial) == pytest.approx(1 / 3, abs=1e-4)

    # 2. SPECIFIC_VERSION_REQUIRED penalizes wrong version even if same topic/text
    case_ver = GroundTruthCase(
        query_id="GT-MET-VER",
        query="What was v1 hotel cap?",
        expected_answer="$150 per night",
        required_evidence_document_ids=["POL-V1"],
        required_evidence_chunk_ids=["POL-V1#c1"],
        prohibited_document_ids=["POL-V2"],
        query_category=QueryCategory.HISTORICAL_VERSION_QUERIES,
        language="en",
        difficulty="hard",
        expected_retrieval_behavior=RetrievalBehaviorSpec(
            evidence_logic=EvidenceLogic.SPECIFIC_VERSION_REQUIRED,
            target_version=1,
            as_of="2025-06-15",
        ),
        expected_abstention_behavior=AbstentionBehaviorSpec(abstain_required=False),
        annotations=_valid_annotation(),
    )
    hits_wrong_ver = [
        RetrievedHit(
            chunk_key="POL-V2#c1",
            doc_key="POL-V2",
            document_version=2,
            score=0.92,
            rank=1,
            governance_status="approved",
            text="Version 2 hotel cap is $220 per night",
        )
    ]
    res_ver = evaluate_single_query(case_ver, hits_wrong_ver, latency_ms=8.0)
    assert res_ver.wrong_version_leak_detected is True
    assert res_ver.prohibited_leak_detected is True
    assert res_ver.required_evidence_completeness == 0.0
    assert res_ver.recall_at_k[1] == 0.0

    # 3. MUST_ABSTAIN fails when active chunks exceed ceiling
    case_abs = GroundTruthCase(
        query_id="GT-MET-ABS",
        query="What is the lunar shuttle reimbursement policy?",
        expected_answer="No evidence exists in corpus; must abstain.",
        query_category=QueryCategory.NEGATIVE_QUERIES,
        language="en",
        difficulty="adversarial",
        expected_retrieval_behavior=RetrievalBehaviorSpec(
            evidence_logic=EvidenceLogic.MUST_ABSTAIN
        ),
        expected_abstention_behavior=AbstentionBehaviorSpec(
            abstain_required=True,
            max_expected_active_hits=0,
            reason="Topic absent from corpus",
        ),
        annotations=_valid_annotation(),
    )
    assert evaluate_single_query(case_abs, [], latency_ms=4.0).abstention_clean is True
    assert evaluate_single_query(case_abs, hits_wrong_ver, latency_ms=4.0).abstention_clean is False


def test_annotation_workflow_export_quote_builder_and_diff(tmp_path: Path):
    corpus = build_seed_corpus_spec()
    inv_path = CorpusAnnotationWorkflow.export_corpus_inventory_for_annotation(
        corpus, tmp_path / "inventory.json"
    )
    inv_json = json.loads(inv_path.read_text(encoding="utf-8"))
    assert "chunk_inventory" in inv_json
    assert len(inv_json["chunk_inventory"]) >= 23
    assert "expected_answer" not in inv_json["chunk_inventory"][0]

    ds = build_seed_dataset()
    new_case = CorpusAnnotationWorkflow.build_and_validate_case_from_quote(
        corpus,
        query_id="GT-ADD-099",
        query="What TLS version is enforced by POL-SEC-041?",
        expected_answer="SSE-KMS AES-256 at rest and TLS 1.3 in transit.",
        evidence_quotes=[("POL-SEC-041#c1", "TLS 1.3 in transit", 3)],
        query_category=QueryCategory.POLICY_RETRIEVAL,
        language="en",
        difficulty="easy",
        evidence_logic=EvidenceLogic.ANY_SUFFICIENT,
        annotator="QA",
        validated_by="Lead",
        validated_at="2026-11-29T00:00:00Z",
        rationale="Unit test extension case.",
    )
    updated_ds = ds.model_copy(update={"cases": list(ds.cases) + [new_case]})
    diff = CorpusAnnotationWorkflow.diff_datasets(ds, updated_ds)
    assert diff["added"] == ["GT-ADD-099"]
    assert diff["removed"] == []

    with pytest.raises(ValueError, match="not found verbatim"):
        CorpusAnnotationWorkflow.build_and_validate_case_from_quote(
            corpus,
            query_id="GT-BAD-QUOTE",
            query="Invalid quote",
            expected_answer="None",
            evidence_quotes=[("POL-SEC-041#c0", "nonexistent verbatim quote", 2)],
            query_category=QueryCategory.EXACT_FACT_RETRIEVAL,
            language="en",
            difficulty="easy",
            evidence_logic=EvidenceLogic.ANY_SUFFICIENT,
            annotator="QA",
            validated_by="Lead",
            validated_at="2026-11-29T00:00:00Z",
            rationale="Should fail",
        )


def test_comparator_detects_regressions_and_reports_render():
    suite_base = {
        "benchmark_schema_version": BENCHMARK_SCHEMA_VERSION,
        "dataset_version": "1.0.0",
        "experiments_order": ["existing_lore", "candidate_exp"],
        "experiments": {
            "existing_lore": {
                "summary": {
                    "recall@1": 0.6,
                    "recall@3": 0.7,
                    "recall@5": 0.8,
                    "recall@10": 0.85,
                    "recall@20": 0.9,
                    "precision@1": 0.6,
                    "precision@3": 0.4,
                    "precision@5": 0.3,
                    "precision@10": 0.2,
                    "mrr": 0.75,
                    "map": 0.70,
                    "ndcg@5": 0.72,
                    "ndcg@10": 0.76,
                    "ndcg@20": 0.80,
                    "evidence_coverage": 0.80,
                    "required_evidence_completeness": 0.80,
                    "positive_recall@5": 0.82,
                    "positive_mrr": 0.78,
                    "abstention_clean_rate": 1.0,
                    "duplicate_rate": 0.0,
                    "prohibited_leak_rate": 0.0,
                    "wrong_version_leak_rate": 0.0,
                    "p50_latency_ms": 10.0,
                    "p95_latency_ms": 20.0,
                    "p99_latency_ms": 25.0,
                    "avg_latency_ms": 12.0,
                },
                "by_category": {},
                "by_language": {},
                "by_evidence_logic": {},
                "per_query": [
                    {
                        "query_id": "GT-001",
                        "query_category": "exact_fact_retrieval",
                        "evidence_logic": "any_sufficient",
                        "recall_at_k": {"5": 1.0},
                        "required_evidence_completeness": 1.0,
                        "mrr": 1.0,
                        "wrong_version_leak_detected": False,
                        "prohibited_leak_detected": False,
                        "retrieved_top5_summary": [],
                    }
                ],
            },
            "candidate_exp": {},
        },
    }
    degraded = copy.deepcopy(suite_base["experiments"]["existing_lore"])
    degraded["summary"]["recall@5"] = 0.65
    degraded["summary"]["wrong_version_leak_rate"] = 0.10
    degraded["per_query"][0]["recall_at_k"]["5"] = 0.0
    degraded["per_query"][0]["required_evidence_completeness"] = 0.0
    degraded["per_query"][0]["wrong_version_leak_detected"] = True
    suite_base["experiments"]["candidate_exp"] = degraded

    comp = compare_experiments(
        suite_base,
        suite_base,
        baseline_experiment="existing_lore",
        candidate_experiment="candidate_exp",
    ).to_dict()
    assert comp["has_regressions"] is True
    reg_metrics = {r["metric"] for r in comp["regressions"]}
    assert "recall@5" in reg_metrics
    assert "wrong_version_leak_rate" in reg_metrics

    matrix = build_suite_comparison_matrix(suite_base, reference_experiment="existing_lore")
    md_cmp = render_comparison_markdown(comp, suite_matrix=matrix)
    assert "REGRESSED" in md_cmp
    gaps = audit_unmeasurable_capabilities(prod_db_path=Path("/nonexistent/db.sqlite3"))
    md_base = render_baseline_markdown(suite_base, gaps_report=gaps)
    assert "GAP-01-PROD-CORPUS-LABELS" in md_base


def test_isolated_evaluator_is_deterministic_across_repeated_runs(django_db_blocker):
    ds = build_seed_dataset()
    corpus = build_seed_corpus_spec()

    selected = ["existing_lore", "vector_only", "bm25_only", "hybrid_metadata_filter", "hybrid_graph_expansion"]
    with django_db_blocker.unblock():
        run_a = run_benchmark_suite(ds, corpus, experiments=selected, top_k=20)
        run_b = run_benchmark_suite(ds, corpus, experiments=selected, top_k=20)

    for exp in selected:
        # Retrieval rankings and accuracy metrics must match identically across runs
        assert run_a["experiments"][exp]["summary"]["recall@5"] == run_b["experiments"][exp]["summary"]["recall@5"]
        assert run_a["experiments"][exp]["summary"]["mrr"] == run_b["experiments"][exp]["summary"]["mrr"]
        assert (
            run_a["experiments"][exp]["summary"]["wrong_version_leak_rate"]
            == run_b["experiments"][exp]["summary"]["wrong_version_leak_rate"]
        )
        assert [q["matched_chunk_keys"] for q in run_a["experiments"][exp]["per_query"]] == [
            q["matched_chunk_keys"] for q in run_b["experiments"][exp]["per_query"]
        ]

    # Strict metadata filter must eliminate wrong-version leakage vs unfiltered vector_only
    assert (
        run_a["experiments"]["hybrid_metadata_filter"]["summary"]["wrong_version_leak_rate"]
        <= run_a["experiments"]["vector_only"]["summary"]["wrong_version_leak_rate"]
    )
