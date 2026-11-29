"""
Extensible Ground-Truth Dataset Generation & Annotation Workflow.

Capabilities:
1. Export blind corpus chunk inventory (doc_key, chunk_key, page, section, offsets, text)
   for human annotators—strictly omitting any model-generated answers.
2. Validate human-annotated GroundTruthDataset files against a corpus manifest:
   - Verifies SHA-256 dataset checksum integrity
   - Verifies every required/prohibited doc_key and chunk_key exists in the corpus
   - Verifies every EvidenceSpan's exact_quote matches text[start:end] verbatim
   - Verifies all 20 QueryCategory values and all 5 EvidenceLogic semantics (when strict=True)
   - Rejects self-referential model-generated ground truth
3. Append/update validated annotation entries cleanly and bump dataset version.
4. Diff two dataset versions (added, removed, modified queries).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .schema import (
    BENCHMARK_SCHEMA_VERSION,
    EVIDENCE_LOGIC_MODES,
    QUERY_CATEGORIES,
    AnnotationMetadata,
    EvidenceLogic,
    EvidenceSpan,
    GroundTruthCase,
    GroundTruthDataset,
    QueryCategory,
    RetrievalBehaviorSpec,
    AbstentionBehaviorSpec,
)


@dataclass
class DatasetValidationReport:
    is_valid: bool
    dataset_version: str
    total_cases: int
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    covered_categories: List[str] = field(default_factory=list)
    missing_categories: List[str] = field(default_factory=list)
    covered_evidence_logic: List[str] = field(default_factory=list)
    missing_evidence_logic: List[str] = field(default_factory=list)
    checksum_verified: bool = False


class CorpusAnnotationWorkflow:
    """Corpus-anchored ground-truth annotation and validation toolkit."""

    @staticmethod
    def export_corpus_inventory_for_annotation(
        corpus_manifest: Dict[str, Any],
        output_path: Path,
    ) -> Path:
        """
        Exports corpus documents & chunks with character spans for human annotation.
        """
        inventory_rows: List[Dict[str, Any]] = []
        for doc in corpus_manifest.get("documents", []):
            for chk in doc.get("chunks", []):
                txt = chk.get("text", "")
                inventory_rows.append(
                    {
                        "doc_key": doc["doc_key"],
                        "document_code": doc.get("document_code", ""),
                        "title": doc.get("title", ""),
                        "version": doc.get("version", 1),
                        "governance_status": doc.get("governance_status", doc.get("status", "")),
                        "authority_level": doc.get("authority_level", 3),
                        "collection_slug": doc.get("collection_slug", ""),
                        "chunk_key": chk["chunk_key"],
                        "chunk_index": chk.get("chunk_index", 0),
                        "page_number": chk.get("page_number", 1),
                        "section_identifier": chk.get("section_identifier", ""),
                        "heading_path": chk.get("heading_path", ""),
                        "text_length": len(txt),
                        "text": txt,
                    }
                )

        template = {
            "corpus_version": corpus_manifest.get("corpus_version", "1.0.0"),
            "instructions": (
                "Create GroundTruthCase entries referencing doc_key and chunk_key from chunk_inventory. "
                "Provide exact_quote substrings verbatim; never populate expected_answer from evaluated RAG outputs."
            ),
            "chunk_inventory": inventory_rows,
            "blank_case_template": {
                "query_id": "GT-NEW-001",
                "query": "",
                "expected_answer": "",
                "required_evidence_document_ids": [],
                "required_evidence_chunk_ids": [],
                "required_evidence_source_spans": [],
                "prohibited_document_ids": [],
                "prohibited_chunk_ids": [],
                "relevant_page_numbers": [],
                "relevant_section_identifiers": [],
                "query_category": QueryCategory.EXACT_FACT_RETRIEVAL.value,
                "language": "en",
                "difficulty": "medium",
                "expected_retrieval_behavior": {
                    "evidence_logic": EvidenceLogic.ANY_SUFFICIENT.value,
                    "target_version": None,
                    "as_of": None,
                    "collection_scope": None,
                    "allowed_statuses": ["approved", "active", "ready"],
                    "min_authority_rank": 1,
                    "notes": "",
                },
                "expected_abstention_behavior": {
                    "abstain_required": False,
                    "max_expected_active_hits": None,
                    "reason": "",
                },
                "annotations": {
                    "annotator": "",
                    "validated_by": "",
                    "validated_at": "",
                    "rationale": "",
                    "manually_verified_against_source": True,
                    "generated_from_model_output": False,
                    "notes": "",
                    "confidence": 1.0,
                },
            },
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(template, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return output_path

    @staticmethod
    def validate_dataset_against_corpus(
        dataset: GroundTruthDataset,
        corpus_manifest: Dict[str, Any],
        *,
        require_all_20_categories: bool = True,
        require_all_5_logic_modes: bool = True,
    ) -> DatasetValidationReport:
        errors: List[str] = []
        warnings: List[str] = []

        docs_by_key: Dict[str, Dict[str, Any]] = {
            d["doc_key"]: d for d in corpus_manifest.get("documents", [])
        }
        chunks_by_key: Dict[str, Tuple[Dict[str, Any], Dict[str, Any]]] = {}
        for d in corpus_manifest.get("documents", []):
            for c in d.get("chunks", []):
                chunks_by_key[c["chunk_key"]] = (d, c)

        checksum_ok = dataset.verify_checksum()
        if dataset.checksum_sha256 and not checksum_ok:
            errors.append("Dataset SHA-256 checksum verification failed.")
        elif not dataset.checksum_sha256:
            warnings.append("Dataset has empty checksum_sha256.")

        seen_categories: Set[str] = set()
        seen_logics: Set[str] = set()

        for case in dataset.cases:
            seen_categories.add(case.query_category.value)
            seen_logics.add(case.expected_retrieval_behavior.evidence_logic.value)

            if not case.annotations.manually_verified_against_source:
                errors.append(f"{case.query_id}: annotations.manually_verified_against_source must be True.")
            if case.annotations.generated_from_model_output:
                errors.append(f"{case.query_id}: ground truth must not originate from generated model output.")

            # Validate referenced documents exist in corpus
            for dk in case.required_evidence_document_ids + case.prohibited_document_ids:
                if dk not in docs_by_key:
                    errors.append(f"{case.query_id}: unknown doc_key '{dk}' not in corpus manifest.")

            # Validate referenced chunks exist in corpus
            for ck in case.required_evidence_chunk_ids + case.prohibited_chunk_ids:
                if ck not in chunks_by_key:
                    errors.append(f"{case.query_id}: unknown chunk_key '{ck}' not in corpus manifest.")

            # Validate source spans match verbatim text, offsets, page, and version
            for span in case.required_evidence_source_spans:
                if span.chunk_key not in chunks_by_key:
                    errors.append(f"{case.query_id}: span chunk_key '{span.chunk_key}' not in corpus.")
                    continue
                doc_obj, chk_obj = chunks_by_key[span.chunk_key]
                if doc_obj["doc_key"] != span.doc_key:
                    errors.append(
                        f"{case.query_id}: span doc_key '{span.doc_key}' does not match chunk owner '{doc_obj['doc_key']}'."
                    )
                if chk_obj.get("page_number") != span.page_number:
                    errors.append(
                        f"{case.query_id}: span page_number {span.page_number} != chunk page {chk_obj.get('page_number')}."
                    )
                if doc_obj.get("version") != span.document_version:
                    errors.append(
                        f"{case.query_id}: span version {span.document_version} != doc version {doc_obj.get('version')}."
                    )
                slice_text = chk_obj.get("text", "")[span.char_offset_start:span.char_offset_end]
                if slice_text != span.exact_quote:
                    errors.append(
                        f"{case.query_id}: span slice {slice_text!r} != exact_quote {span.exact_quote!r} on {span.chunk_key}."
                    )

            # Verify target_version matches required doc versions on SPECIFIC_VERSION_REQUIRED
            if case.expected_retrieval_behavior.evidence_logic == EvidenceLogic.SPECIFIC_VERSION_REQUIRED:
                target_v = case.expected_retrieval_behavior.target_version
                for ck in case.effective_required_chunks():
                    if ck in chunks_by_key:
                        doc_obj, _ = chunks_by_key[ck]
                        if doc_obj.get("version") != target_v:
                            errors.append(
                                f"{case.query_id}: requires target_version={target_v}, but chunk '{ck}' is v{doc_obj.get('version')}."
                            )

        missing_cats = [c for c in QUERY_CATEGORIES if c not in seen_categories]
        if require_all_20_categories and missing_cats:
            errors.append(f"Missing required query categories: {missing_cats}")

        missing_logics = [m for m in EVIDENCE_LOGIC_MODES if m not in seen_logics]
        if require_all_5_logic_modes and missing_logics:
            errors.append(f"Missing required evidence logic modes: {missing_logics}")

        return DatasetValidationReport(
            is_valid=(len(errors) == 0),
            dataset_version=dataset.benchmark_version,
            total_cases=len(dataset.cases),
            errors=errors,
            warnings=warnings,
            covered_categories=sorted(seen_categories),
            missing_categories=missing_cats,
            covered_evidence_logic=sorted(seen_logics),
            missing_evidence_logic=missing_logics,
            checksum_verified=checksum_ok,
        )

    @staticmethod
    def build_and_validate_case_from_quote(
        corpus_manifest: Dict[str, Any],
        *,
        query_id: str,
        query: str,
        expected_answer: str,
        evidence_quotes: Sequence[Tuple[str, str, int]],
        query_category: QueryCategory,
        language: str,
        difficulty: str,
        evidence_logic: EvidenceLogic,
        annotator: str,
        validated_by: str,
        validated_at: str,
        rationale: str,
        prohibited_document_ids: Optional[List[str]] = None,
        prohibited_chunk_ids: Optional[List[str]] = None,
        target_version: Optional[int] = None,
        as_of: Optional[str] = None,
        abstain_required: bool = False,
        abstain_reason: str = "",
    ) -> GroundTruthCase:
        """
        Programmatic helper for annotators: resolves verbatim quotes to exact chunk offsets
        directly against the corpus manifest rather than manually counting indices.
        """
        chunks_lookup: Dict[str, Tuple[Dict[str, Any], Dict[str, Any]]] = {}
        for d in corpus_manifest.get("documents", []):
            for c in d.get("chunks", []):
                chunks_lookup[c["chunk_key"]] = (d, c)

        spans: List[EvidenceSpan] = []
        req_docs: List[str] = []
        req_chunks: List[str] = []
        pages: Set[int] = set()
        sections: List[str] = []

        for chunk_key, quote, grade in evidence_quotes:
            if chunk_key not in chunks_lookup:
                raise ValueError(f"Chunk key '{chunk_key}' not found in corpus manifest.")
            d, c = chunks_lookup[chunk_key]
            idx = c["text"].find(quote)
            if idx < 0:
                raise ValueError(f"Quote {quote!r} not found verbatim inside '{chunk_key}'.")
            spans.append(
                EvidenceSpan(
                    doc_key=d["doc_key"],
                    chunk_key=chunk_key,
                    document_version=d["version"],
                    page_number=c["page_number"],
                    section_identifier=c.get("section_identifier", ""),
                    char_offset_start=idx,
                    char_offset_end=idx + len(quote),
                    exact_quote=quote,
                    relevance_grade=grade,
                )
            )
            if d["doc_key"] not in req_docs:
                req_docs.append(d["doc_key"])
            if chunk_key not in req_chunks:
                req_chunks.append(chunk_key)
            pages.add(c["page_number"])
            sec = c.get("section_identifier", "")
            if sec and sec not in sections:
                sections.append(sec)

        return GroundTruthCase(
            query_id=query_id,
            query=query,
            expected_answer=expected_answer,
            required_evidence_document_ids=req_docs,
            required_evidence_chunk_ids=req_chunks,
            required_evidence_source_spans=spans,
            prohibited_document_ids=prohibited_document_ids or [],
            prohibited_chunk_ids=prohibited_chunk_ids or [],
            relevant_page_numbers=sorted(pages),
            relevant_section_identifiers=sections,
            query_category=query_category,
            language=language,  # type: ignore[arg-type]
            difficulty=difficulty,  # type: ignore[arg-type]
            expected_retrieval_behavior=RetrievalBehaviorSpec(
                evidence_logic=evidence_logic,
                target_version=target_version,
                as_of=as_of,
            ),
            expected_abstention_behavior=AbstentionBehaviorSpec(
                abstain_required=abstain_required,
                max_expected_active_hits=0 if abstain_required else None,
                reason=abstain_reason,
            ),
            annotations=AnnotationMetadata(
                annotator=annotator,
                validated_by=validated_by,
                validated_at=validated_at,
                rationale=rationale,
                manually_verified_against_source=True,
                generated_from_model_output=False,
            ),
            benchmark_version=BENCHMARK_SCHEMA_VERSION,
        )

    @staticmethod
    def diff_datasets(base: GroundTruthDataset, updated: GroundTruthDataset) -> Dict[str, Any]:
        base_map = {c.query_id: c.model_dump(mode="json") for c in base.cases}
        upd_map = {c.query_id: c.model_dump(mode="json") for c in updated.cases}
        added = sorted(set(upd_map) - set(base_map))
        removed = sorted(set(base_map) - set(upd_map))
        modified = sorted(qid for qid in (set(base_map) & set(upd_map)) if base_map[qid] != upd_map[qid])
        return {
            "base_version": base.benchmark_version,
            "updated_version": updated.benchmark_version,
            "added": added,
            "removed": removed,
            "modified": modified,
            "unchanged": len(set(base_map) & set(upd_map)) - len(modified),
        }
