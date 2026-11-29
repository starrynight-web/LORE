"""
LORE Ground-Truth Retrieval Evaluation System.

Provides:
- Versioned evaluation dataset schema & JSON schema contract
- Manually validated bilingual & multi-domain seed corpus and ground-truth queries
- Pure retrieval-only IR metrics (Recall@K, Precision@K, MRR, MAP, nDCG@K, completeness, latency)
- Extensible corpus-verified annotation workflow
- 9-configuration reproducible benchmark runner (vector, BM25, hybrid, RRF, reranker, contextual, metadata filter, graph, existing LORE)
- Run comparison & regression gate analyzer
"""

from .schema import (
    BENCHMARK_SCHEMA_VERSION,
    DIFFICULTY_LEVELS,
    EVIDENCE_LOGIC_MODES,
    LANGUAGES,
    QUERY_CATEGORIES,
    AnnotationMetadata,
    EvidenceSpan,
    GroundTruthCase,
    GroundTruthDataset,
    RetrievalBehaviorSpec,
)

__all__ = [
    "BENCHMARK_SCHEMA_VERSION",
    "DIFFICULTY_LEVELS",
    "EVIDENCE_LOGIC_MODES",
    "LANGUAGES",
    "QUERY_CATEGORIES",
    "AnnotationMetadata",
    "EvidenceSpan",
    "GroundTruthCase",
    "GroundTruthDataset",
    "RetrievalBehaviorSpec",
]
