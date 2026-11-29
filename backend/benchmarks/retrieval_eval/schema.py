"""
Versioned Ground-Truth Retrieval Evaluation Schema (v1.0.0).

Defines the strict data contract for evaluating LORE's retrieval layer
independently of LLM answer generation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


BENCHMARK_SCHEMA_VERSION = "1.0.0"


class QueryCategory(str, Enum):
    EXACT_FACT_RETRIEVAL = "exact_fact_retrieval"
    SEMANTIC_RETRIEVAL = "semantic_retrieval"
    PARAPHRASED_QUESTIONS = "paraphrased_questions"
    SYNONYMS = "synonyms"
    ACRONYMS = "acronyms"
    BENGALI_AND_ENGLISH = "bengali_and_english"
    MIXED_BENGALI_ENGLISH = "mixed_bengali_english"
    LONG_QUESTIONS = "long_questions"
    SHORT_AMBIGUOUS_QUESTIONS = "short_ambiguous_questions"
    MULTI_PART_QUESTIONS = "multi_part_questions"
    MULTI_HOP_QUESTIONS = "multi_hop_questions"
    TABLE_RETRIEVAL = "table_retrieval"
    NUMERICAL_RETRIEVAL = "numerical_retrieval"
    POLICY_RETRIEVAL = "policy_retrieval"
    TECHNICAL_CODE_AND_IDENTIFIERS = "technical_code_and_identifiers"
    HISTORICAL_VERSION_QUERIES = "historical_version_queries"
    LATEST_VERSION_QUERIES = "latest_version_queries"
    CONFLICTING_DOCUMENTS = "conflicting_documents"
    MISSING_EVIDENCE = "missing_evidence"
    NEGATIVE_QUERIES = "negative_queries"


QUERY_CATEGORIES: tuple[str, ...] = tuple(c.value for c in QueryCategory)


class EvidenceLogic(str, Enum):
    """Defines how multiple required chunks determine retrieval success."""

    ANY_SUFFICIENT = "any_sufficient"
    ALL_REQUIRED = "all_required"
    MULTI_CHUNK_COMBINE = "multi_chunk_combine"
    SPECIFIC_VERSION_REQUIRED = "specific_version_required"
    MUST_ABSTAIN = "must_abstain"


EVIDENCE_LOGIC_MODES: tuple[str, ...] = tuple(m.value for m in EvidenceLogic)
LANGUAGES: tuple[str, ...] = ("en", "bn", "bn-en")
DIFFICULTY_LEVELS: tuple[str, ...] = ("easy", "medium", "hard", "adversarial")


class EvidenceSpan(BaseModel):
    """Exact ground-truth source passage and character offsets within a corpus document."""

    doc_key: str = Field(..., min_length=1, description="Stable logical document identifier (e.g. DOC-002 or POL-SEC-041)")
    chunk_key: str = Field(..., min_length=1, description="Stable logical chunk identifier within corpus manifest")
    document_version: int = Field(default=1, ge=1)
    page_number: int = Field(..., ge=1)
    section_identifier: str = Field(default="")
    char_offset_start: int = Field(..., ge=0)
    char_offset_end: int = Field(..., gt=0)
    exact_quote: str = Field(..., min_length=1, description="Verbatim substring verified against source text")
    relevance_grade: int = Field(default=2, ge=1, le=3, description="Graded relevance 1=partial, 2=relevant, 3=decisive")

    @model_validator(mode="after")
    def _validate_offsets(self) -> "EvidenceSpan":
        if self.char_offset_end <= self.char_offset_start:
            raise ValueError("char_offset_end must be strictly greater than char_offset_start")
        return self


class RetrievalBehaviorSpec(BaseModel):
    """Expected retrieval invariants for a query."""

    evidence_logic: EvidenceLogic
    target_version: Optional[int] = Field(default=None, ge=1)
    as_of: Optional[str] = Field(default=None, description="ISO-8601 date/timestamp for historical point-in-time queries")
    collection_scope: Optional[str] = None
    allowed_statuses: List[str] = Field(default_factory=lambda: ["approved", "active", "ready"])
    min_authority_rank: int = Field(default=1, ge=1, le=7)
    notes: str = ""

    @model_validator(mode="after")
    def _validate_version_logic(self) -> "RetrievalBehaviorSpec":
        if self.evidence_logic == EvidenceLogic.SPECIFIC_VERSION_REQUIRED and self.target_version is None:
            raise ValueError("specific_version_required behavior must specify target_version")
        return self


class AbstentionBehaviorSpec(BaseModel):
    """Expected abstention behavior for missing/negative/ambiguous queries."""

    abstain_required: bool = False
    max_expected_active_hits: Optional[int] = Field(
        default=None,
        description="Optional ceiling on active hits allowed when abstention is expected",
    )
    reason: str = ""


class AnnotationMetadata(BaseModel):
    """Human validation provenance preventing generated-answer circularity."""

    annotator: str = Field(..., min_length=1)
    validated_by: str = Field(..., min_length=1)
    validated_at: str = Field(..., min_length=1)
    rationale: str = Field(..., min_length=1)
    manually_verified_against_source: bool = Field(default=True)
    generated_from_model_output: bool = Field(
        default=False,
        description="Must remain False; ground truth must never be copied from evaluated model output",
    )
    notes: str = ""
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _forbid_model_circularity(self) -> "AnnotationMetadata":
        if self.generated_from_model_output:
            raise ValueError("Ground-truth annotations must never use generated model output as truth")
        return self


class GroundTruthCase(BaseModel):
    """Single manually validated retrieval evaluation case."""

    query_id: str = Field(..., pattern=r"^[A-Z0-9][A-Z0-9_-]{2,48}$")
    query: str = Field(..., min_length=2)
    expected_answer: str = Field(..., min_length=1)
    required_evidence_document_ids: List[str] = Field(default_factory=list)
    required_evidence_chunk_ids: List[str] = Field(default_factory=list)
    required_evidence_source_spans: List[EvidenceSpan] = Field(default_factory=list)
    prohibited_document_ids: List[str] = Field(default_factory=list)
    prohibited_chunk_ids: List[str] = Field(default_factory=list)
    relevant_page_numbers: List[int] = Field(default_factory=list)
    relevant_section_identifiers: List[str] = Field(default_factory=list)
    query_category: QueryCategory
    language: Literal["en", "bn", "bn-en"]
    difficulty: Literal["easy", "medium", "hard", "adversarial"]
    expected_retrieval_behavior: RetrievalBehaviorSpec
    expected_abstention_behavior: AbstentionBehaviorSpec
    annotations: AnnotationMetadata
    benchmark_version: str = Field(default=BENCHMARK_SCHEMA_VERSION)

    @model_validator(mode="after")
    def _validate_evidence_consistency(self) -> "GroundTruthCase":
        logic = self.expected_retrieval_behavior.evidence_logic
        if logic == EvidenceLogic.MUST_ABSTAIN:
            if not self.expected_abstention_behavior.abstain_required:
                raise ValueError("must_abstain cases must set expected_abstention_behavior.abstain_required=True")
        else:
            if not self.required_evidence_chunk_ids and not self.required_evidence_source_spans:
                raise ValueError(f"{self.query_id}: non-abstain cases must list required chunks or source spans")
            if not self.required_evidence_document_ids:
                raise ValueError(f"{self.query_id}: non-abstain cases must list required_evidence_document_ids")

        if logic in (EvidenceLogic.ALL_REQUIRED, EvidenceLogic.MULTI_CHUNK_COMBINE):
            unique_chunks = set(self.required_evidence_chunk_ids) | {
                s.chunk_key for s in self.required_evidence_source_spans
            }
            if len(unique_chunks) < 2:
                raise ValueError(
                    f"{self.query_id}: {logic.value} requires at least 2 distinct required evidence chunks"
                )

        overlap = set(self.required_evidence_chunk_ids) & set(self.prohibited_chunk_ids)
        if overlap:
            raise ValueError(f"{self.query_id}: chunk_ids appear in both required and prohibited: {sorted(overlap)}")

        return self

    def effective_required_chunks(self) -> List[str]:
        seen: List[str] = []
        for cid in list(self.required_evidence_chunk_ids) + [s.chunk_key for s in self.required_evidence_source_spans]:
            if cid not in seen:
                seen.append(cid)
        return seen

    def relevance_grade_map(self) -> Dict[str, int]:
        grades: Dict[str, int] = {cid: 2 for cid in self.required_evidence_chunk_ids}
        for span in self.required_evidence_source_spans:
            grades[span.chunk_key] = max(grades.get(span.chunk_key, 0), span.relevance_grade)
        return grades


class GroundTruthDataset(BaseModel):
    """Versioned, checksum-verified collection of GroundTruthCase records."""

    benchmark_name: str = Field(default="lore-ground-truth-retrieval-benchmark")
    benchmark_version: str = Field(default=BENCHMARK_SCHEMA_VERSION)
    corpus_version: str = Field(default="1.0.0")
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    checksum_sha256: str = Field(default="")
    description: str = ""
    cases: List[GroundTruthCase] = Field(default_factory=list)

    @field_validator("cases")
    @classmethod
    def _validate_unique_ids(cls, cases: List[GroundTruthCase]) -> List[GroundTruthCase]:
        seen = set()
        for c in cases:
            if c.query_id in seen:
                raise ValueError(f"Duplicate query_id '{c.query_id}' in dataset")
            seen.add(c.query_id)
        return cases

    def compute_cases_checksum(self) -> str:
        canonical = json.dumps(
            [c.model_dump(mode="json") for c in sorted(self.cases, key=lambda x: x.query_id)],
            sort_keys=True,
            ensure_ascii=False,
        )
        return f"sha256:{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}"

    def verify_checksum(self) -> bool:
        if not self.checksum_sha256:
            return False
        return self.checksum_sha256 == self.compute_cases_checksum()

    def with_updated_checksum(self) -> "GroundTruthDataset":
        return self.model_copy(update={"checksum_sha256": self.compute_cases_checksum()})

    def save(self, path: Path) -> Path:
        stamped = self.with_updated_checksum()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(stamped.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: Path, verify_checksum: bool = True) -> "GroundTruthDataset":
        raw = json.loads(path.read_text(encoding="utf-8"))
        dataset = cls.model_validate(raw)
        if verify_checksum and dataset.checksum_sha256 and not dataset.verify_checksum():
            raise ValueError(
                f"Checksum mismatch loading '{path}': stored={dataset.checksum_sha256}, "
                f"computed={dataset.compute_cases_checksum()}"
            )
        return dataset


def export_json_schema(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    schema = GroundTruthDataset.model_json_schema()
    path.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
    return path
