"""
CLI Runner for LORE Ground-Truth Retrieval Evaluation System.

Subcommands:
  materialize        Write seed_corpus_v1.json, seed_dataset_v1.json, schema_v1.json
  validate           Validate a GroundTruthDataset JSON against a corpus manifest
  export-inventory   Export blind corpus chunk inventory CSV/JSON for human annotators
  run                Run deterministic retrieval evaluation suite (all 9 or selected experiments)
  compare            Compare two saved benchmark run JSON files & check regression gates
  audit-unmeasurable Generate missing-ground-truth & unmeasurable-metrics audit report
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

from .annotation import CorpusAnnotationWorkflow
from .comparator import build_suite_comparison_matrix, compare_experiments
from .experiments import EXPERIMENT_ORDER, run_benchmark_suite
from .reports import (
    audit_unmeasurable_capabilities,
    render_baseline_markdown,
    render_comparison_markdown,
)
from .schema import GroundTruthDataset
from .seed_builder import build_seed_corpus_spec, materialize_seed_artifacts


DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_REPORTS_DIR = Path(__file__).resolve().parent / "reports"


def _load_corpus(corpus_path: Optional[Path]) -> Dict[str, Any]:
    if corpus_path and corpus_path.exists():
        return json.loads(corpus_path.read_text(encoding="utf-8"))
    return build_seed_corpus_spec()


def cmd_materialize(args: argparse.Namespace) -> int:
    paths = materialize_seed_artifacts(args.out_dir)
    print(json.dumps({k: str(v) for k, v in paths.items()}, indent=2))
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    dataset = GroundTruthDataset.load(args.dataset, verify_checksum=True)
    corpus = _load_corpus(args.corpus)
    report = CorpusAnnotationWorkflow.validate_dataset_against_corpus(
        dataset,
        corpus,
        require_all_20_categories=not args.non_strict,
        require_all_5_logic_modes=not args.non_strict,
    )
    print(json.dumps(report.__dict__, indent=2))
    return 0 if report.is_valid else 2


def cmd_export_inventory(args: argparse.Namespace) -> int:
    corpus = _load_corpus(args.corpus)
    out_path = CorpusAnnotationWorkflow.export_corpus_inventory_for_annotation(
        corpus, args.output
    )
    print(f"Exported annotation inventory to {out_path}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    dataset_path = args.dataset or (DEFAULT_DATA_DIR / "seed_dataset_v1.json")
    if not dataset_path.exists():
        materialize_seed_artifacts(DEFAULT_DATA_DIR)
    dataset = GroundTruthDataset.load(dataset_path, verify_checksum=True)
    corpus = _load_corpus(args.corpus)

    validation = CorpusAnnotationWorkflow.validate_dataset_against_corpus(
        dataset,
        corpus,
        require_all_20_categories=not args.non_strict,
        require_all_5_logic_modes=not args.non_strict,
    )
    if not validation.is_valid:
        print("Dataset failed pre-run validation:", file=sys.stderr)
        for err in validation.errors:
            print(f"  - {err}", file=sys.stderr)
        return 2

    exps = args.experiments.split(",") if args.experiments else list(EXPERIMENT_ORDER)
    suite = run_benchmark_suite(dataset, corpus, experiments=exps, top_k=args.top_k)
    gaps = audit_unmeasurable_capabilities()

    out_dir = args.out_dir or DEFAULT_REPORTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    json_out = args.json_out or (out_dir / "baseline_report_v1.json")
    md_out = args.md_out or (out_dir / "baseline_report_v1.md")
    gaps_out = out_dir / "unmeasurable_gaps_v1.json"

    json_out.write_text(json.dumps(suite, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    gaps_out.write_text(json.dumps(gaps, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_out.write_text(render_baseline_markdown(suite, gaps_report=gaps), encoding="utf-8")

    # Automatically emit suite matrix comparison vs existing_lore when multiple experiments ran
    if len(exps) > 1:
        ref = "existing_lore" if "existing_lore" in suite["experiments"] else exps[0]
        target = "hybrid_graph_expansion" if "hybrid_graph_expansion" in suite["experiments"] else exps[-1]
        comp = compare_experiments(
            suite,
            suite,
            baseline_experiment=ref,
            candidate_experiment=target,
        ).to_dict()
        matrix = build_suite_comparison_matrix(suite, reference_experiment=ref)
        comp_payload = {"primary_comparison": comp, "suite_matrix": matrix}
        (out_dir / "comparison_report_v1.json").write_text(
            json.dumps(comp_payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        (out_dir / "comparison_report_v1.md").write_text(
            render_comparison_markdown(comp, suite_matrix=matrix),
            encoding="utf-8",
        )

    print(f"Baseline JSON: {json_out}")
    print(f"Baseline MD:   {md_out}")
    print(f"Unmeasurable:  {gaps_out}")
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    base_data = json.loads(args.baseline.read_text(encoding="utf-8"))
    cand_data = json.loads(args.candidate.read_text(encoding="utf-8"))
    report = compare_experiments(
        base_data,
        cand_data,
        baseline_experiment=args.baseline_experiment,
        candidate_experiment=args.candidate_experiment,
    ).to_dict()

    matrix = None
    if args.baseline.resolve() == args.candidate.resolve() and "experiments" in base_data:
        ref = args.baseline_experiment or "existing_lore"
        matrix = build_suite_comparison_matrix(base_data, reference_experiment=ref)

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps({"comparison": report, "suite_matrix": matrix}, indent=2) + "\n",
            encoding="utf-8",
        )
    if args.md_out:
        args.md_out.parent.mkdir(parents=True, exist_ok=True)
        args.md_out.write_text(
            render_comparison_markdown(report, suite_matrix=matrix),
            encoding="utf-8",
        )

    print(json.dumps(report, indent=2))
    if args.fail_on_regression and report["has_regressions"]:
        return 3
    return 0


def cmd_audit_unmeasurable(args: argparse.Namespace) -> int:
    gaps = audit_unmeasurable_capabilities(prod_db_path=args.prod_db)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(gaps, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(gaps, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lore-retrieval-eval",
        description="Deterministic Ground-Truth Retrieval Evaluation System for LORE Enterprise",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_mat = sub.add_parser("materialize", help="Materialize seed corpus, dataset, and JSON schema")
    p_mat.add_argument("--out-dir", type=Path, default=None)
    p_mat.set_defaults(func=cmd_materialize)

    p_val = sub.add_parser("validate", help="Validate GroundTruthDataset against corpus manifest")
    p_val.add_argument("--dataset", type=Path, default=DEFAULT_DATA_DIR / "seed_dataset_v1.json")
    p_val.add_argument("--corpus", type=Path, default=DEFAULT_DATA_DIR / "seed_corpus_v1.json")
    p_val.add_argument("--non-strict", action="store_true")
    p_val.set_defaults(func=cmd_validate)

    p_exp = sub.add_parser("export-inventory", help="Export blind chunk inventory for annotation")
    p_exp.add_argument("--corpus", type=Path, default=DEFAULT_DATA_DIR / "seed_corpus_v1.json")
    p_exp.add_argument("--output", type=Path, default=DEFAULT_DATA_DIR / "annotation_inventory.json")
    p_exp.set_defaults(func=cmd_export_inventory)

    p_run = sub.add_parser("run", help="Execute 9 retrieval experiments and write reports")
    p_run.add_argument("--dataset", type=Path, default=None)
    p_run.add_argument("--corpus", type=Path, default=None)
    p_run.add_argument("--experiments", type=str, default="", help="Comma-separated list of experiment names")
    p_run.add_argument("--top-k", type=int, default=20)
    p_run.add_argument("--non-strict", action="store_true")
    p_run.add_argument("--out-dir", type=Path, default=None)
    p_run.add_argument("--json-out", type=Path, default=None)
    p_run.add_argument("--md-out", type=Path, default=None)
    p_run.set_defaults(func=cmd_run)

    p_cmp = sub.add_parser("compare", help="Compare two saved benchmark run files")
    p_cmp.add_argument("--baseline", type=Path, required=True)
    p_cmp.add_argument("--candidate", type=Path, required=True)
    p_cmp.add_argument("--baseline-experiment", type=str, default=None)
    p_cmp.add_argument("--candidate-experiment", type=str, default=None)
    p_cmp.add_argument("--json-out", type=Path, default=None)
    p_cmp.add_argument("--md-out", type=Path, default=None)
    p_cmp.add_argument("--fail-on-regression", action="store_true")
    p_cmp.set_defaults(func=cmd_compare)

    p_gap = sub.add_parser("audit-unmeasurable", help="Report metrics impossible to measure without new ground truth")
    p_gap.add_argument("--prod-db", type=Path, default=None)
    p_gap.add_argument("--json-out", type=Path, default=None)
    p_gap.set_defaults(func=cmd_audit_unmeasurable)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
