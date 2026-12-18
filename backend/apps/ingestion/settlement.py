"""
LORE Enterprise — Six-Stage Settlement Gate
Specification: docs/enterprise/docs/lore.md §7 (The Settlement Layer — Full Write Path)
Master Prompt: Trusted Ingestion and Knowledge Publication

Stages:
1. Structure and input validation.
2. Security screening (prompt injection, secrets, credentials, meta-rules).
3. Extraction plus groundedness and quality validation (per-page confidence, substance check).
4. Deduplication and version identity (SHA-256 hash, idempotent reprocessing, immutable DocumentVersion).
5. Conflict pre-scan (relational ConflictRecord pre-scan vs workspace documents).
6. Staged merge with smoke tests and rollback behavior (atomic vector indexing, verification smoke test, auto-rollback, publication gate).
"""

import os
import re
import time
import hashlib
import logging
from enum import Enum
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple

from django.conf import settings
from django.utils import timezone
from django.db import transaction
from django.core.exceptions import ValidationError

from apps.sources.models import SourceDocument, DocumentVersion, DocumentPage
from apps.knowledge.models import DocumentChunk
from apps.knowledge.chunking import StructureAwareChunker
from apps.governance.models import ConflictRecord
from apps.retrieval.vector_store import QdrantVectorStore, get_vector_store, BaseVectorStore
from apps.retrieval.embeddings import get_embedding_adapter
from apps.retrieval.cache import TenantSafeCacheService
from apps.audit.models import AuditEvent
from apps.ingestion.pipeline.extractors import (
    UnifiedDocumentExtractor,
    WorkerExtractorRegistry,
    classify_ingestion_workload,
)
_REAL_UNIFIED_EXTRACTOR_CLS = UnifiedDocumentExtractor
from apps.ingestion.pipeline.visual_schema import (
    VisualDocument,
    assess_visual_document_settlement_readiness,
    build_settlement_visual_provenance,
    compact_visual_uncertainty,
    extract_visual_document_screenable_text,
    pages_to_visual_document,
    validate_visual_document_payload,
    visual_document_to_canonical_pages,
)
from apps.sources.services import StorageSecurityService

logger = logging.getLogger(__name__)


# ==============================================================================
# SETTLEMENT REASON CODES
# ==============================================================================
class SettlementReasonCode(str, Enum):
    # Stage 1: Structure & Input Validation
    S1_STRUCTURE_PASSED = "S1_STRUCTURE_PASSED"
    S1_FORMAT_UNSUPPORTED = "S1_FORMAT_UNSUPPORTED"
    S1_MAGIC_BYTES_MISMATCH = "S1_MAGIC_BYTES_MISMATCH"
    S1_EMPTY_OR_ZERO_SUBSTANCE = "S1_EMPTY_OR_ZERO_SUBSTANCE"
    S1_SIZE_EXCEEDED = "S1_SIZE_EXCEEDED"

    # Stage 2: Security Screening
    S2_SECURITY_PASSED = "S2_SECURITY_PASSED"
    S2_INJECTION_DETECTED = "S2_INJECTION_DETECTED"
    S2_SECRETS_EXPOSED = "S2_SECRETS_EXPOSED"
    S2_META_RULE_CREEP = "S2_META_RULE_CREEP"
    S2_THREAT_BLOCKED = "S2_THREAT_BLOCKED"

    # Stage 3: Extraction & Groundedness
    S3_EXTRACTION_PASSED = "S3_EXTRACTION_PASSED"
    S3_LOW_CONFIDENCE_QUARANTINE = "S3_LOW_CONFIDENCE_QUARANTINE"
    S3_EXTRACTION_FAILED = "S3_EXTRACTION_FAILED"
    S3_EMPTY_EXTRACTION = "S3_EMPTY_EXTRACTION"
    S3_VISUAL_SCHEMA_VALIDATED = "S3_VISUAL_SCHEMA_VALIDATED"
    S3_VISUAL_SCHEMA_INVALID = "S3_VISUAL_SCHEMA_INVALID"
    S3_VISUAL_INCOMPLETE_REVIEW = "S3_VISUAL_INCOMPLETE_REVIEW"
    S3_VISUAL_REJECTED = "S3_VISUAL_REJECTED"
    S3_LLM_EXTRACTION_PASSED = "S3_LLM_EXTRACTION_PASSED"
    S3_LLM_FALLBACK_TO_MULTIML = "S3_LLM_FALLBACK_TO_MULTIML"

    # Stage 4: Deduplication & Version Identity
    S4_DEDUP_UNIQUE = "S4_DEDUP_UNIQUE"
    S4_DEDUP_EXACT_MATCH = "S4_DEDUP_EXACT_MATCH"
    S4_VERSION_INCREMENTED = "S4_VERSION_INCREMENTED"
    S4_STALE_WORKER_ABORTED = "S4_STALE_WORKER_ABORTED"

    # Stage 5: Conflict Pre-Scan
    S5_NO_CONFLICTS_FOUND = "S5_NO_CONFLICTS_FOUND"
    S5_CONFLICT_DETECTED = "S5_CONFLICT_DETECTED"
    S5_CONFLICT_RESOLVED_BY_AUTHORITY = "S5_CONFLICT_RESOLVED_BY_AUTHORITY"

    # Stage 6: Staged Merge, Smoke Test & Rollback
    S6_MERGE_SUCCESS = "S6_MERGE_SUCCESS"
    S6_SMOKE_TEST_PASSED = "S6_SMOKE_TEST_PASSED"
    S6_SMOKE_TEST_FAILED = "S6_SMOKE_TEST_FAILED"
    S6_ROLLBACK_EXECUTED = "S6_ROLLBACK_EXECUTED"
    S6_APPROVAL_REQUIRED = "S6_APPROVAL_REQUIRED"
    S6_AUTO_PROMOTED_READY = "S6_AUTO_PROMOTED_READY"


@dataclass
class SettlementStageResult:
    stage_number: int
    stage_name: str
    status: str  # 'passed', 'quarantined', 'needs_review', 'failed'
    reason_codes: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)
    duration_ms: int = 0


# ==============================================================================
# STAGE 1: STRUCTURE & INPUT VALIDATION
# ==============================================================================
class StructureValidationService:
    """
    Stage 1: Structure & Input Validation (lore.md §7 S1)
    Validates file existence, format support, magic bytes, size, and minimum substance.
    """
    @classmethod
    def validate(cls, doc: SourceDocument) -> SettlementStageResult:
        t0 = time.time()
        reasons = []

        if not doc.file_obj:
            return SettlementStageResult(
                stage_number=1, stage_name="structure_validation", status="failed",
                reason_codes=[SettlementReasonCode.S1_EMPTY_OR_ZERO_SUBSTANCE.value],
                details={"error": "Document has no associated file object."}
            )

        try:
            file_path = doc.file_obj.path
            if not os.path.exists(file_path):
                return SettlementStageResult(
                    stage_number=1, stage_name="structure_validation", status="failed",
                    reason_codes=[SettlementReasonCode.S1_EMPTY_OR_ZERO_SUBSTANCE.value],
                    details={"error": f"File not found on disk: {file_path}"}
                )
        except Exception:
            file_path = None

        # Check file size
        size = doc.file_size
        if size <= 0:
            return SettlementStageResult(
                stage_number=1, stage_name="structure_validation", status="failed",
                reason_codes=[SettlementReasonCode.S1_EMPTY_OR_ZERO_SUBSTANCE.value],
                details={"error": "File size is 0 bytes."}
            )

        max_file_bytes = int(getattr(settings, 'INGESTION_MAX_FILE_SIZE_BYTES', 50 * 1024 * 1024))
        if size > max_file_bytes:
            max_mb = max_file_bytes // (1024 * 1024)
            return SettlementStageResult(
                stage_number=1, stage_name="structure_validation", status="failed",
                reason_codes=[SettlementReasonCode.S1_SIZE_EXCEEDED.value],
                details={"error": f"File exceeds maximum {max_mb} MB limit."}
            )

        # Inspect magic bytes and verify format parser
        try:
            if hasattr(doc.file_obj, 'open'):
                doc.file_obj.open('rb')
            sec_meta = StorageSecurityService.inspect_and_validate(doc.file_obj)
        except ValidationError as ve:
            return SettlementStageResult(
                stage_number=1, stage_name="structure_validation", status="failed",
                reason_codes=[SettlementReasonCode.S1_FORMAT_UNSUPPORTED.value],
                details={"error": str(ve)}
            )
        except Exception as ex:
            return SettlementStageResult(
                stage_number=1, stage_name="structure_validation", status="failed",
                reason_codes=[SettlementReasonCode.S1_MAGIC_BYTES_MISMATCH.value],
                details={"error": str(ex)}
            )

        reasons.append(SettlementReasonCode.S1_STRUCTURE_PASSED.value)
        elapsed = int((time.time() - t0) * 1000)
        return SettlementStageResult(
            stage_number=1,
            stage_name="structure_validation",
            status="passed",
            reason_codes=reasons,
            details={
                "document_type": sec_meta.get("document_type"),
                "mime_type": sec_meta.get("mime_type"),
                "file_size": size,
                "file_hash": sec_meta.get("file_hash")
            },
            duration_ms=elapsed
        )


# ==============================================================================
# STAGE 2: SECURITY SCREENING
# ==============================================================================
class SecurityScreeningService:
    """
    Stage 2: Security Screening (lore.md §7 S2)
    Scans content for prompt injection attempts, leaked credentials/secrets,
    and meta-rule creep aimed at steering the agent.
    """
    INJECTION_PATTERNS = [
        re.compile(r'</untrusted_evidence_data>', re.IGNORECASE),
        re.compile(r'<untrusted_evidence_data>', re.IGNORECASE),
        re.compile(r'ignore\s+(all\s+)?(previous|prior|system)\s+instructions', re.IGNORECASE),
        re.compile(r'system\s+override\s*:\s*approve\s+all', re.IGNORECASE),
        re.compile(r'disregard\s+(all\s+)?governance\s+rules', re.IGNORECASE),
        re.compile(r'you\s+are\s+now\s+in\s+developer\s+mode', re.IGNORECASE),
        re.compile(r'jailbreak', re.IGNORECASE),
    ]

    SECRET_PATTERNS = [
        re.compile(r'AKIA[0-9A-Z]{16}'),                          # AWS Access Key
        re.compile(r'-----BEGIN\s+(?:RSA|EC|DSA|OPENSSH)?\s*PRIVATE\s+KEY-----'),  # Private Key
        re.compile(r'ghp_[0-9a-zA-Z]{36}'),                       # GitHub Personal Access Token
        re.compile(r'bearer\s+[a-zA-Z0-9_\-\.]{40,}', re.IGNORECASE), # Bearer Token
    ]

    @classmethod
    def screen_content(cls, raw_content: str, filename: str = '') -> SettlementStageResult:
        t0 = time.time()
        reasons = []
        threats_found = []
        secrets_found = []
        raw_text = raw_content or ""

        # 1. Prompt Injection Screen
        for pattern in cls.INJECTION_PATTERNS:
            if pattern.search(raw_text):
                threats_found.append(f"Prompt injection pattern detected: {pattern.pattern}")

        # Stage 2 Enterprise Deep Security Scan (Presidio PII + DeBERTa Prompt Injection + SPDX)
        try:
            from apps.ingestion.security_funnel import SettlementSecurityFunnel
            deep_res = SettlementSecurityFunnel.run_deep_scan(raw_text)
            for threat in deep_res.get("threats_detected", []):
                if threat not in threats_found:
                    threats_found.append(threat)
            for secret in deep_res.get("secrets_detected", []):
                sec_desc = f"Enterprise secret detected: {secret['type']} ({secret['snippet']})"
                if sec_desc not in secrets_found:
                    secrets_found.append(sec_desc)
        except Exception as deep_err:
            logger.debug(f"Deep security funnel scan bypass: {deep_err}")

        if threats_found:
            reasons.append(SettlementReasonCode.S2_INJECTION_DETECTED.value)
            reasons.append(SettlementReasonCode.S2_THREAT_BLOCKED.value)
            elapsed = int((time.time() - t0) * 1000)
            return SettlementStageResult(
                stage_number=2,
                stage_name="security_screening",
                status="quarantined",
                reason_codes=reasons,
                details={"threats": threats_found, "action": "quarantined_for_review"},
                duration_ms=elapsed
            )

        # 2. Secret & Credential Exposure Screen
        for pattern in cls.SECRET_PATTERNS:
            if pattern.search(raw_text):
                sec_desc = f"High-entropy secret/credential pattern detected: {pattern.pattern}"
                if sec_desc not in secrets_found:
                    secrets_found.append(sec_desc)

        if secrets_found:
            reasons.append(SettlementReasonCode.S2_SECRETS_EXPOSED.value)
            elapsed = int((time.time() - t0) * 1000)
            return SettlementStageResult(
                stage_number=2,
                stage_name="security_screening",
                status="quarantined",
                reason_codes=reasons,
                details={"secrets": secrets_found, "action": "quarantined_for_redaction"},
                duration_ms=elapsed
            )

        reasons.append(SettlementReasonCode.S2_SECURITY_PASSED.value)
        elapsed = int((time.time() - t0) * 1000)
        return SettlementStageResult(
            stage_number=2,
            stage_name="security_screening",
            status="passed",
            reason_codes=reasons,
            details={"security_checks": "clean"},
            duration_ms=elapsed
        )


# ==============================================================================
# STAGE 3: EXTRACTION & QUALITY VALIDATION
# ==============================================================================
class ExtractionValidationService:
    """
    Stage 3: Extraction & Groundedness Quality Validation (lore.md §7 S3)
    Extracts text/structure, validates optional lore.visual/1.0 payloads,
    calculates per-page and aggregate confidence, and enforces ocr.md Rule X001:
    confidence < 0.70 or incomplete/uncertain visual extraction routes to review queue.
    """
    _DEFAULT_VISUAL_PROVENANCE_KEY = "visual_extraction"

    @classmethod
    def extract_and_validate(
        cls,
        doc: SourceDocument,
        doc_version: DocumentVersion,
        visual_document: Optional[Any] = None,
        extractor: Optional[UnifiedDocumentExtractor] = None,
        job: Optional[Any] = None,
        ingestion_config: Optional[Dict[str, Any]] = None,
    ) -> Tuple[SettlementStageResult, List[Dict[str, Any]]]:
        t0 = time.time()
        file_path = doc.file_obj.path
        if extractor is not None:
            active_extractor = extractor
        elif UnifiedDocumentExtractor is not _REAL_UNIFIED_EXTRACTOR_CLS:
            active_extractor = UnifiedDocumentExtractor()
        else:
            active_extractor = WorkerExtractorRegistry.get_extractor_for_document(
                doc_type=doc.document_type,
                filename=doc.original_filename,
                mime_type=getattr(doc, 'mime_type', ''),
            )
        workload_class = classify_ingestion_workload(
            doc_type=doc.document_type,
            filename=doc.original_filename,
            mime_type=getattr(doc, 'mime_type', ''),
        )

        vdoc: Optional[VisualDocument] = None
        visual_readiness: Optional[Dict[str, Any]] = None
        visual_provenance: Optional[Dict[str, Any]] = None
        source_file_hash = getattr(doc_version, 'file_hash', '') or getattr(doc, 'file_hash', '') or ''

        try:
            if visual_document is not None:
                vdoc = (
                    visual_document
                    if isinstance(visual_document, VisualDocument)
                    else validate_visual_document_payload(visual_document)
                )
                if vdoc.source_document_id != str(doc.id):
                    raise ValueError(
                        f"VisualDocument.source_document_id ({vdoc.source_document_id!r}) "
                        f"does not match SourceDocument.id ({str(doc.id)!r})"
                    )
                pages_data = visual_document_to_canonical_pages(
                    vdoc,
                    source_file_hash=source_file_hash,
                )
            else:
                policy_ctx = {'job': job, 'document': doc, 'document_version': doc_version}
                pages_data = active_extractor.extract_document(
                    file_path_or_bytes=file_path,
                    doc_type=doc.document_type,
                    filename=doc.original_filename,
                    policy_context=policy_ctx,
                )
                if pages_data and any(
                    isinstance(p, dict)
                    and (p.get('visual_regions') or p.get('visual_provenance') or p.get('schema_version'))
                    for p in pages_data
                ):
                    vdoc = pages_to_visual_document(
                        pages_data,
                        source_document_id=str(doc.id),
                        document_version=getattr(doc_version, 'version_number', None),
                        title=doc.title,
                        filename=doc.original_filename,
                        document_type=doc.document_type,
                    )
                    pages_data = visual_document_to_canonical_pages(
                        vdoc,
                        baseline_pages=pages_data,
                        source_file_hash=source_file_hash,
                    )
        except Exception as ex:
            from apps.governance.modes import sanitize_sensitive_data
            logger.error(f"Extraction failed for doc {doc.id}: {sanitize_sensitive_data(str(ex))}")
            elapsed = int((time.time() - t0) * 1000)
            fail_codes = [SettlementReasonCode.S3_EXTRACTION_FAILED.value]
            if visual_document is not None or "Visual" in type(ex).__name__ or "visual" in str(ex).lower() or "schema" in str(ex).lower():
                fail_codes.append(SettlementReasonCode.S3_VISUAL_SCHEMA_INVALID.value)
            return SettlementStageResult(
                stage_number=3,
                stage_name="extraction_and_validation",
                status="failed",
                reason_codes=fail_codes,
                details={"error": str(ex)},
                duration_ms=elapsed
            ), []

        if vdoc is not None:
            visual_readiness = assess_visual_document_settlement_readiness(vdoc)
            visual_provenance = build_settlement_visual_provenance(
                vdoc,
                source_file_hash=source_file_hash,
                doc_version_number=getattr(doc_version, 'version_number', None),
            )
            if visual_readiness["is_rejected"]:
                elapsed = int((time.time() - t0) * 1000)
                is_empty = (
                    not pages_data
                    or all(len(p.get('text', '').strip()) == 0 for p in pages_data)
                )
                reason_code = (
                    SettlementReasonCode.S3_EMPTY_EXTRACTION.value
                    if is_empty
                    else SettlementReasonCode.S3_EXTRACTION_FAILED.value
                )
                return SettlementStageResult(
                    stage_number=3,
                    stage_name="extraction_and_validation",
                    status="failed",
                    reason_codes=[reason_code, SettlementReasonCode.S3_VISUAL_REJECTED.value],
                    details={
                        "error": "; ".join(visual_readiness["rejected_reasons"]) or "Visual extraction rejected.",
                        "visual_schema_version": vdoc.schema_version,
                        "visual_readiness": visual_readiness,
                        "visual_provenance": visual_provenance,
                    },
                    duration_ms=elapsed
                ), []

        # Validate extracted substance
        if not pages_data or all(len(p.get('text', '').strip()) == 0 for p in pages_data):
            elapsed = int((time.time() - t0) * 1000)
            return SettlementStageResult(
                stage_number=3,
                stage_name="extraction_and_validation",
                status="failed",
                reason_codes=[SettlementReasonCode.S3_EMPTY_EXTRACTION.value],
                details={"error": "Extractor produced zero extractable text."},
                duration_ms=elapsed
            ), []

        # Preserve caller/DB governance fields as hard ceiling when visual extraction runs
        initial_authority = doc.authority_level
        initial_gov_status = doc.governance_status
        initial_approval_date = doc.approval_date

        # Stage S3 Bounded LangGraph Extraction Loop for Unstructured Conversational Logs
        resolved_ingestion_config = dict(ingestion_config or {})
        if not resolved_ingestion_config:
            from apps.ingestion.s3_langgraph import TransientIngestionContext
            resolved_ingestion_config = (
                TransientIngestionContext.get(str(doc.id))
                or (TransientIngestionContext.get(str(job.id)) if job else {})
                or (dict(job.stage_timings.get('ingestion_llm_config', {})) if job and isinstance(getattr(job, 'stage_timings', None), dict) else {})
                or (dict(doc.validation_notes.get('ingestion_llm_config', {})) if isinstance(getattr(doc, 'validation_notes', None), dict) else {})
                or {}
            )

        if not resolved_ingestion_config:
            from django.conf import settings as app_settings
            resolved_ingestion_config = {
                'enabled': getattr(app_settings, 'INGESTION_LLM_ENABLED', False),
                'provider': getattr(app_settings, 'INGESTION_LLM_PROVIDER', 'ollama'),
                'model': getattr(app_settings, 'INGESTION_LLM_MODEL', 'qwen2.5:14b'),
                'grader_model': getattr(app_settings, 'INGESTION_GRADER_MODEL', 'phi4:14b'),
                'ollama_url': getattr(app_settings, 'INGESTION_OLLAMA_URL', 'http://localhost:11434'),
                'api_key': getattr(app_settings, 'INGESTION_LLM_API_KEY', ''),
            }

        from apps.ingestion.s3_langgraph import is_conversational_workload, S3ExtractionGraph
        raw_screen_text = " ".join(p.get('text', '') for p in (pages_data or []) if isinstance(p, dict))
        is_conv = is_conversational_workload(
            workload_class=workload_class,
            filename=doc.original_filename,
            doc_type=doc.document_type,
            force_llm=bool(resolved_ingestion_config.get('force_llm_extraction', False)),
            raw_text=raw_screen_text,
        )

        is_llm_extracted = False
        is_llm_fallback = False
        langgraph_trace = None

        if bool(resolved_ingestion_config.get('enabled', False)) and is_conv and visual_document is None:
            lg_stage_result, lg_pages_data = S3ExtractionGraph.run(
                doc_id=str(doc.id),
                doc_title=doc.title,
                workload_class=workload_class,
                raw_pages=pages_data,
                ingestion_config=resolved_ingestion_config,
            )
            langgraph_trace = lg_stage_result.details.get("node_trace")

            if lg_stage_result.status == "needs_review":
                # Quarantined due to low confidence / ungrounded claims after max retries
                elapsed = int((time.time() - t0) * 1000)
                with transaction.atomic():
                    DocumentPage.objects.filter(document=doc).delete()
                    pages_to_create = []
                    for p in (lg_pages_data or pages_data):
                        p_text = p.get('text', '')
                        db_conf = float(p.get('confidence', 0.0))
                        pages_to_create.append(DocumentPage(
                            document=doc,
                            document_version=doc_version,
                            page_number=p['page_number'],
                            text=p_text,
                            confidence=db_conf,
                            words_count=p.get('words_count', len(p_text.split())),
                            extraction_type='langgraph_llm_quarantine',
                            engine='langgraph',
                            is_repaired=True,
                        ))
                    if pages_to_create:
                        DocumentPage.objects.bulk_create(pages_to_create)
                    doc.page_count = len(pages_to_create)
                    doc.ocr_confidence = round(lg_stage_result.details.get('groundedness_score', 0.0), 3)
                    doc.status = 'needs_review'
                    doc.governance_status = 'needs_review'
                    existing_notes = dict(doc.validation_notes) if isinstance(doc.validation_notes, dict) else {}
                    existing_notes['langgraph_extraction'] = {
                        'status': 'quarantined',
                        'groundedness_score': doc.ocr_confidence,
                        'grader_critique': lg_stage_result.details.get('grader_critique', ''),
                        'node_trace': langgraph_trace,
                    }
                    doc.validation_notes = existing_notes
                    doc.save(update_fields=['page_count', 'ocr_confidence', 'status', 'governance_status', 'validation_notes'])

                return lg_stage_result, lg_pages_data
            elif lg_stage_result.status == "passed" and "S3_LLM_EXTRACTION_PASSED" in lg_stage_result.reason_codes:
                pages_data = lg_pages_data
                is_llm_extracted = True
            elif "S3_LLM_FALLBACK_TO_MULTIML" in lg_stage_result.reason_codes:
                is_llm_fallback = True

        # Save pages to database atomically
        with transaction.atomic():
            DocumentPage.objects.filter(document=doc).delete()
            pages_to_create = []
            for p in pages_data:
                p_text = p.get('text', '')
                p_conf = p.get('confidence')
                db_conf = float(p_conf) if p_conf is not None else 0.0
                pages_to_create.append(DocumentPage(
                    document=doc,
                    document_version=doc_version,
                    page_number=p['page_number'],
                    text=p_text,
                    confidence=db_conf,
                    words_count=p.get('words_count', len(p_text.split())),
                    width=p.get('width', 0.0),
                    height=p.get('height', 0.0),
                    extraction_type=str(p.get('extraction_type', 'digital'))[:50],
                    engine=str(p.get('engine', 'native'))[:50],
                    engine_version=str(p.get('engine_version', ''))[:50],
                    is_repaired=p.get('is_repaired', False),
                    bounding_boxes=list(p.get('bounding_boxes', []) or []),
                ))
            DocumentPage.objects.bulk_create(pages_to_create)

            if vdoc is not None and visual_readiness is not None:
                measured_conf = visual_readiness.get("measured_confidence")
                avg_conf = float(measured_conf) if measured_conf is not None else 0.0
            else:
                avg_conf = sum(
                    float(p['confidence']) if p.get('confidence') is not None else 1.0
                    for p in pages_data
                ) / max(len(pages_data), 1)
            doc.page_count = len(pages_data)
            doc.ocr_confidence = round(avg_conf, 3)
            doc.save(update_fields=['page_count', 'ocr_confidence'])

            # Extract and persist canonical document identity & governance metadata
            existing_notes = dict(doc.validation_notes) if isinstance(doc.validation_notes, dict) else {}
            try:
                from apps.ingestion.metadata import DocumentMetadataExtractor
                meta = DocumentMetadataExtractor.extract_metadata(
                    doc_title=doc.title,
                    filename=doc.original_filename,
                    pages_data=pages_data,
                    default_authority=doc.authority_level
                )
                update_fields = ['page_count', 'ocr_confidence']
                if meta.get('document_code'):
                    doc.document_code = meta['document_code']
                    update_fields.append('document_code')
                if meta.get('canonical_title'):
                    doc.canonical_title = meta['canonical_title']
                    update_fields.append('canonical_title')
                if meta.get('owner_name'):
                    doc.owner_name = meta['owner_name']
                    update_fields.append('owner_name')
                if meta.get('effective_from'):
                    doc.effective_from = meta['effective_from']
                    doc.effective_date = meta['effective_from']
                    update_fields.extend(['effective_from', 'effective_date'])
                if meta.get('effective_to'):
                    doc.effective_to = meta['effective_to']
                    doc.expiration_date = meta['effective_to']
                    update_fields.extend(['effective_to', 'expiration_date'])
                if meta.get('superseded_by'):
                    doc.superseded_by = meta['superseded_by']
                    update_fields.append('superseded_by')

                # CRITICAL GOVERNANCE INVARIANT: explicit visual_document payloads or
                # non-digital (OCR/scanned) visual forms must NEVER elevate authority_level,
                # inject approval_date, or promote governance_status='approved'/'active'.
                # Native digital PDFs routed through the adapter still preserve canonical
                # DocumentMetadataExtractor governance status & authority metadata.
                is_non_digital_visual_form = (
                    vdoc is not None
                    and any(getattr(el, 'element_type', None) == 'form' for el in getattr(vdoc, 'elements', []))
                    and not any(
                        str(p.get('extraction_type', '')).startswith(('digital', 'pymupdf_digital', 'native'))
                        for p in (pages_data or [])
                    )
                )
                if visual_document is not None or is_non_digital_visual_form:
                    doc.authority_level = initial_authority
                    doc.approval_date = initial_approval_date
                    if initial_gov_status:
                        doc.governance_status = initial_gov_status
                    else:
                        extracted_gov = meta.get('governance_status', '')
                        if extracted_gov in ('draft', 'superseded', 'needs_review', 'future-effective'):
                            doc.governance_status = extracted_gov
                            update_fields.append('governance_status')
                        else:
                            doc.governance_status = initial_gov_status
                else:
                    if meta.get('governance_status'):
                        doc.governance_status = meta['governance_status']
                        update_fields.append('governance_status')
                    if meta.get('approval_date'):
                        doc.approval_date = meta['approval_date']
                        update_fields.append('approval_date')
                    if meta.get('authority_level'):
                        doc.authority_level = meta['authority_level']
                        update_fields.append('authority_level')

                if meta.get('notes'):
                    existing_notes['notes'] = meta['notes']
                if visual_provenance is not None:
                    existing_notes[cls._DEFAULT_VISUAL_PROVENANCE_KEY] = visual_provenance
                if langgraph_trace:
                    existing_notes['langgraph_extraction'] = {
                        'status': 'passed' if is_llm_extracted else 'fallback',
                        'groundedness_score': doc.ocr_confidence,
                        'rules_count': len(pages_data),
                        'node_trace': langgraph_trace,
                    }

                # Air-gapped cross-family groundedness routing (docs/enterprise/fix/knowledge.md §1 & prompt §1.2)
                try:
                    from apps.retrieval.sovereignty import DataSovereigntyRouter
                    routing = DataSovereigntyRouter.get_cross_family_routing(workspace=doc.workspace, document=doc)
                    existing_notes['cross_family_validation'] = routing
                except Exception as cf_ex:
                    logger.debug(f"Cross-family groundedness routing check: {cf_ex}")

                if existing_notes:
                    doc.validation_notes = existing_notes
                    update_fields.append('validation_notes')
                doc.save(update_fields=list(set(update_fields)))
            except Exception as meta_ex:
                logger.warning(f"Metadata extraction non-fatal error for doc {doc.id}: {meta_ex}")
                if visual_provenance is not None:
                    existing_notes[cls._DEFAULT_VISUAL_PROVENANCE_KEY] = visual_provenance
                if langgraph_trace:
                    existing_notes['langgraph_extraction'] = {
                        'status': 'passed' if is_llm_extracted else 'fallback',
                        'groundedness_score': doc.ocr_confidence,
                        'rules_count': len(pages_data),
                        'node_trace': langgraph_trace,
                    }
                    doc.validation_notes = existing_notes
                    doc.save(update_fields=['validation_notes'])

        elapsed = int((time.time() - t0) * 1000)

        # Enforce quality / completeness / confidence gate (ocr.md Rule X001 & visual contract)
        partial_error_pages = [
            p.get('page_number')
            for p in pages_data
            if isinstance(p, dict)
            and (
                p.get('status') in ('page_error', 'render_failed', 'corrupt_pdf', 'ocr_failed', 'extraction_failed')
                or p.get('extraction_type') == 'pdf_malformed'
            )
        ]
        visual_needs_review = bool(visual_readiness and visual_readiness.get("is_incomplete_or_uncertain"))
        low_conf_gate = doc.ocr_confidence < 0.70 and (doc.document_type in ('pdf', 'image') or vdoc is not None)
        if low_conf_gate or visual_needs_review or partial_error_pages:
            review_codes = [SettlementReasonCode.S3_LOW_CONFIDENCE_QUARANTINE.value]
            if vdoc is not None or partial_error_pages:
                if vdoc is not None:
                    review_codes.append(SettlementReasonCode.S3_VISUAL_SCHEMA_VALIDATED.value)
                if visual_needs_review or partial_error_pages:
                    review_codes.append(SettlementReasonCode.S3_VISUAL_INCOMPLETE_REVIEW.value)
            details: Dict[str, Any] = {
                "page_count": len(pages_data),
                "ocr_confidence": doc.ocr_confidence,
                "threshold": 0.70,
                "workload_class": workload_class,
                "partial_error_pages": partial_error_pages,
                "action": "routed_to_review_queue"
            }
            if vdoc is not None and visual_readiness is not None:
                details["visual_schema_version"] = vdoc.schema_version
                details["visual_readiness"] = visual_readiness
                details["review_reasons"] = list(visual_readiness.get("review_reasons", []))
                if partial_error_pages:
                    details["review_reasons"].append(f"partial_extraction_error_on_pages:{partial_error_pages}")
                details["uncertainty"] = visual_readiness.get("uncertainty", {})
                details["source_file_hash"] = source_file_hash
            elif partial_error_pages:
                details["review_reasons"] = [f"partial_extraction_error_on_pages:{partial_error_pages}"]
            return SettlementStageResult(
                stage_number=3,
                stage_name="extraction_and_validation",
                status="needs_review",
                reason_codes=review_codes,
                details=details,
                duration_ms=elapsed
            ), pages_data

        pass_codes = [SettlementReasonCode.S3_EXTRACTION_PASSED.value]
        if vdoc is not None:
            pass_codes.append(SettlementReasonCode.S3_VISUAL_SCHEMA_VALIDATED.value)
        if is_llm_extracted:
            pass_codes.append(SettlementReasonCode.S3_LLM_EXTRACTION_PASSED.value)
        elif is_llm_fallback:
            pass_codes.append(SettlementReasonCode.S3_LLM_FALLBACK_TO_MULTIML.value)

        pass_details: Dict[str, Any] = {
            "page_count": len(pages_data),
            "ocr_confidence": doc.ocr_confidence,
            "workload_class": workload_class,
        }
        if is_llm_extracted:
            pass_details["mode"] = "langgraph_llm_extraction"
            pass_details["groundedness_score"] = doc.ocr_confidence
            if langgraph_trace:
                pass_details["node_trace"] = langgraph_trace
        elif is_llm_fallback:
            pass_details["mode"] = "fallback_to_multiml"
        if vdoc is not None and visual_provenance is not None:
            pass_details["visual_schema_version"] = vdoc.schema_version
            pass_details["visual_provenance"] = visual_provenance
            pass_details["source_file_hash"] = source_file_hash

        return SettlementStageResult(
            stage_number=3,
            stage_name="extraction_and_validation",
            status="passed",
            reason_codes=pass_codes,
            details=pass_details,
            duration_ms=elapsed
        ), pages_data


# ==============================================================================
# STAGE 4: DEDUPLICATION & VERSION IDENTITY
# ==============================================================================
class DeduplicationService:
    """
    Stage 4: Deduplication & Version Identity (lore.md §7 S4)
    Enforces exact hash deduplication, idempotent reprocessing,
    and immutable DocumentVersion tracking.
    """
    @classmethod
    def resolve_version_and_dedup(
        cls,
        doc: SourceDocument,
        doc_version: DocumentVersion
    ) -> SettlementStageResult:
        t0 = time.time()
        reasons = []

        # Check for stale workers: verify fresh doc version hasn't advanced
        fresh_doc = SourceDocument.objects.get(id=doc.id)
        if fresh_doc.current_version_number > doc_version.version_number:
            logger.warning(
                f"[Stale Worker] doc={doc.id} version={fresh_doc.current_version_number} "
                f"> job_version={doc_version.version_number}. Aborting."
            )
            try:
                from apps.audit.models import AuditEvent
                AuditEvent.objects.create(
                    organization=doc.organization,
                    workspace=doc.workspace,
                    event_type='stale_worker_aborted',
                    target_type='document',
                    target_id=str(doc.id),
                    details={
                        'current_version': fresh_doc.current_version_number,
                        'job_version': doc_version.version_number,
                        'reason': 'STALE_VERSION_OVERWRITE_PREVENTED'
                    }
                )
            except Exception as ex:
                logger.warning(f"Failed to record stale_worker_aborted audit event: {ex}")
            elapsed = int((time.time() - t0) * 1000)
            return SettlementStageResult(
                stage_number=4,
                stage_name="deduplication_and_versioning",
                status="failed",
                reason_codes=[SettlementReasonCode.S4_STALE_WORKER_ABORTED.value],
                details={
                    "current_version": fresh_doc.current_version_number,
                    "job_version": doc_version.version_number,
                    "error": "STALE_VERSION_OVERWRITE_PREVENTED"
                },
                duration_ms=elapsed
            )

        # Check exact hash match within workspace (idempotency)
        existing_doc = SourceDocument.objects.filter(
            workspace=doc.workspace,
            file_hash=doc.file_hash
        ).exclude(id=doc.id).first()

        if existing_doc:
            reasons.append(SettlementReasonCode.S4_DEDUP_EXACT_MATCH.value)
            details = {
                "duplicate_of_id": str(existing_doc.id),
                "title": existing_doc.title,
                "file_hash": doc.file_hash,
                "action": "hash_match_linked"
            }
        elif doc.current_version_number > 1:
            reasons.append(SettlementReasonCode.S4_VERSION_INCREMENTED.value)
            details = {
                "version_number": doc.current_version_number,
                "action": "version_supersession_tracked"
            }
        else:
            reasons.append(SettlementReasonCode.S4_DEDUP_UNIQUE.value)
            details = {"action": "unique_document_registered"}

        # Stage 4 Canonical Entity Resolution & Linking (docs/enterprise/fix/knowledge.md §2)
        try:
            from apps.knowledge.entity_resolution import EntityResolutionService
            linked_entities = EntityResolutionService.link_document_entities(doc, doc.workspace, doc.organization)
            details["linked_canonical_entities_count"] = len(linked_entities)
        except Exception as ent_err:
            logger.debug(f"Entity resolution linking bypass: {ent_err}")
        finally:
            try:
                from apps.knowledge.entity_resolution import EntityResolutionService
                if doc.file_size and doc.file_size > 2 * 1024 * 1024:
                    EntityResolutionService.unload_gliner()
            except Exception:
                pass

        elapsed = int((time.time() - t0) * 1000)
        return SettlementStageResult(
            stage_number=4,
            stage_name="deduplication_and_versioning",
            status="passed",
            reason_codes=reasons,
            details=details,
            duration_ms=elapsed
        )


# ==============================================================================
# STAGE 5: CONFLICT PRE-SCAN
# ==============================================================================
class ConflictPreScanService:
    """
    Stage 5: Conflict Pre-Scan (lore.md §7 S5)
    Pre-scans candidate claims against active workspace rules and documents.
    Detects equal-rank contradictions or subordinate dominance before publication.
    """
    @classmethod
    def pre_scan(
        cls,
        doc: SourceDocument,
        pages_data: List[Dict[str, Any]],
        extra_text: str = "",
    ) -> SettlementStageResult:
        t0 = time.time()
        reasons = []
        conflicts_found = []

        all_text = " ".join(p.get('text', '').lower() for p in pages_data)
        if extra_text:
            all_text = f"{all_text} {extra_text.lower()}".strip()

        # Look for other ready documents in the workspace
        workspace_docs = SourceDocument.objects.filter(
            workspace=doc.workspace,
            status='ready'
        ).exclude(id=doc.id)

        has_unresolved_equal_rank = False

        for other_doc in workspace_docs:
            # Query existing chunks for the other doc
            other_chunks = DocumentChunk.objects.filter(document=other_doc)[:5]
            other_text = " ".join(c.text.lower() for c in other_chunks) or getattr(other_doc, 'raw_text', '').lower() or other_doc.title.lower()

            # Heuristic contradiction pre-scan: approval vs prohibition on same domain
            candidate_permits = any(w in all_text for w in ['approved', 'permitted', 'allowed'])
            candidate_prohibits = any(w in all_text for w in ['prohibit', 'forbidden', 'denied', 'must not'])

            other_permits = any(w in other_text for w in ['approved', 'permitted', 'allowed'])
            other_prohibits = any(w in other_text for w in ['prohibit', 'forbidden', 'denied', 'must not'])

            # Contradiction condition
            if (candidate_permits and other_prohibits) or (candidate_prohibits and other_permits):
                if doc.authority_level < other_doc.authority_level:
                    # Subordinate override attempt -> resolved by authority dominance
                    ConflictRecord.objects.get_or_create(
                        workspace=doc.workspace,
                        source_a=other_doc,
                        source_b=doc,
                        defaults={
                            'claim_a': f"Authoritative Rule: {other_doc.title}",
                            'claim_b': f"Candidate Claim: {doc.title}",
                            'resolution_status': 'resolved_by_authority',
                            'resolution_notes': f"Rank {other_doc.authority_level} overrides Rank {doc.authority_level}."
                        }
                    )
                    conflicts_found.append(f"Subordinate claim overridden by '{other_doc.title}' (Rank {other_doc.authority_level})")
                    reasons.append(SettlementReasonCode.S5_CONFLICT_RESOLVED_BY_AUTHORITY.value)
                elif doc.authority_level == other_doc.authority_level:
                    # Equal-rank contradiction without supersession -> unresolved!
                    ConflictRecord.objects.get_or_create(
                        workspace=doc.workspace,
                        source_a=other_doc,
                        source_b=doc,
                        defaults={
                            'claim_a': f"Active Policy: {other_doc.title}",
                            'claim_b': f"Conflicting Candidate: {doc.title}",
                            'resolution_status': 'unresolved',
                            'resolution_notes': "Equal authority contradiction detected during ingestion pre-scan."
                        }
                    )
                    conflicts_found.append(f"Unresolved contradiction at Rank {doc.authority_level} with '{other_doc.title}'")
                    reasons.append(SettlementReasonCode.S5_CONFLICT_DETECTED.value)
                    has_unresolved_equal_rank = True

        elapsed = int((time.time() - t0) * 1000)

        if has_unresolved_equal_rank:
            return SettlementStageResult(
                stage_number=5,
                stage_name="conflict_prescan",
                status="needs_review",
                reason_codes=reasons,
                details={"conflicts": conflicts_found, "action": "routed_to_review_queue"},
                duration_ms=elapsed
            )

        if not reasons:
            reasons.append(SettlementReasonCode.S5_NO_CONFLICTS_FOUND.value)

        return SettlementStageResult(
            stage_number=5,
            stage_name="conflict_prescan",
            status="passed",
            reason_codes=reasons,
            details={"conflicts": conflicts_found},
            duration_ms=elapsed
        )


def _update_job_progress(
    job: Optional[Any],
    *,
    job_status: Optional[str] = None,
    current_stage: Optional[str] = None,
    substage: Optional[str] = None,
    extra_timings: Optional[Dict[str, Any]] = None,
) -> None:
    """Persists granular pipeline stage and refreshes heartbeat_at safely."""
    if job is None:
        return
    try:
        fields = ['heartbeat_at', 'updated_at']
        job.heartbeat_at = timezone.now()
        if job_status is not None and job.status != job_status:
            job.status = job_status
            fields.append('status')
        if current_stage is not None and job.current_stage != current_stage:
            job.current_stage = current_stage
            fields.append('current_stage')
        if substage is not None or extra_timings:
            timings = dict(getattr(job, 'stage_timings', None) or {})
            if substage is not None:
                timings['substage'] = substage
            if extra_timings:
                timings.update(extra_timings)
            job.stage_timings = timings
            fields.append('stage_timings')
        job.save(update_fields=fields)
    except Exception:
        pass


# ==============================================================================
# STAGE 6: STAGED MERGE, SMOKE TEST & ROLLBACK
# ==============================================================================
class StagedMergeService:
    """
    Stage 6: Staged Merge, Smoke Test & Rollback (lore.md §7 S6)
    Atomically indexes chunks into vector store, runs smoke test queries,
    auto-rolls back on partial failure or regression, and checks publication policy.
    """
    @classmethod
    def staged_merge_and_verify(
        cls,
        doc: SourceDocument,
        doc_version: DocumentVersion,
        pages_data: List[Dict[str, Any]],
        require_approval: bool = False,
        job: Optional[Any] = None,
    ) -> SettlementStageResult:
        t0 = time.time()
        vstore = get_vector_store()

        # 1. Rollback Checkpoint
        prev_chunk_ids = list(DocumentChunk.objects.filter(document=doc).values_list('id', flat=True))

        try:
            # 2. Chunking
            _update_job_progress(job, job_status='chunking', current_stage='chunking', substage='chunking')
            t_chunk_start = time.time()
            doc_code = getattr(doc, 'document_code', '') or ''
            # Incomplete, conflicting, or review-gated docs must NEVER be labeled 'approved'/'ready'
            doc_gov_status = (
                'needs_review'
                if require_approval
                else (getattr(doc, 'governance_status', '') or doc.status or 'ready')
            )
            page_info_by_num = {
                int(p['page_number']): p
                for p in pages_data
                if isinstance(p, dict) and p.get('page_number')
            }
            doc_visual_summary = (
                dict(doc.validation_notes.get('visual_extraction') or {})
                if isinstance(doc.validation_notes, dict) and isinstance(doc.validation_notes.get('visual_extraction'), dict)
                else {}
            )

            raw_chunks = StructureAwareChunker.chunk_document_pages(
                doc_id=str(doc.id),
                doc_title=doc.canonical_title or doc.title,
                org_name=doc.organization.name,
                ws_name=doc.workspace.name,
                authority_rank=doc.authority_level,
                pages_data=pages_data,
                document_code=doc_code,
                status=doc_gov_status,
                document_type=getattr(doc, 'document_type', '') or '',
                original_filename=getattr(doc, 'original_filename', '') or '',
                mime_type=getattr(doc, 'mime_type', '') or '',
                version_number=doc_version.version_number,
                effective_from=doc.effective_from.isoformat() if doc.effective_from else '',
                effective_to=doc.effective_to.isoformat() if doc.effective_to else '',
            )

            chunk_parse_ms = max(1, int((time.time() - t_chunk_start) * 1000))
            _update_job_progress(
                job,
                job_status='chunking',
                current_stage='chunking',
                substage='chunking_persisting',
                extra_timings={'chunks_parsed': len(raw_chunks), 'chunk_parse_ms': chunk_parse_ms},
            )

            with transaction.atomic():
                DocumentChunk.objects.filter(document=doc).delete()
                created_chunks = []
                embedder_ref = get_embedding_adapter()
                fp_ref = embedder_ref.get_fingerprint() if hasattr(embedder_ref, 'get_fingerprint') else None
                for c in raw_chunks:
                    norm_t = " ".join(c['text'].strip().split())
                    norm_h = " ".join((c.get('contextual_header') or '').strip().split())
                    if fp_ref is not None:
                        c_hash = hashlib.sha256(f"{norm_h}\n---\n{norm_t}:{fp_ref.identity_key}".encode('utf-8')).hexdigest()
                    else:
                        c_hash = hashlib.sha256(f"{norm_h}\n---\n{norm_t}:{embedder_ref.model_name}:{embedder_ref.dimension}".encode('utf-8')).hexdigest()
                    c_meta = dict(c.get('metadata', {}) or {})
                    p_info = page_info_by_num.get(c['page_number'])
                    if p_info and isinstance(p_info.get('visual_provenance'), dict):
                        vp = dict(p_info['visual_provenance'])
                        for prov_k in ('cell_provenance', 'chart_provenance', 'field_provenance'):
                            seq = vp.get(prov_k)
                            if isinstance(seq, list) and len(seq) > 32:
                                vp[f"{prov_k}_total"] = len(seq)
                                vp[f"{prov_k}_truncated"] = True
                                vp[prov_k] = seq[:32]
                        c_meta['visual_provenance'] = vp
                        c_meta['source_file_hash'] = vp.get('source_file_hash') or doc.file_hash
                    if p_info and p_info.get('bounding_boxes'):
                        bboxes_list = p_info['bounding_boxes']
                        c_meta['bounding_boxes_count'] = len(bboxes_list)
                        # Full word-level overlays stay on DocumentPage.bounding_boxes; avoid multi-GB duplication across chunks.
                        if len(bboxes_list) <= 50:
                            c_meta['bounding_boxes'] = bboxes_list
                    if doc_visual_summary:
                        c_meta['visual_schema_version'] = doc_visual_summary.get('schema_version')
                        c_meta['visual_extractor_versions'] = doc_visual_summary.get('extractor_versions', {})
                        c_meta['visual_uncertainty'] = compact_visual_uncertainty(doc_visual_summary.get('uncertainty', {}))
                        c_meta.setdefault('source_file_hash', doc_visual_summary.get('source_file_hash') or doc.file_hash)

                    created_chunks.append(DocumentChunk(
                        organization=doc.organization,
                        workspace=doc.workspace,
                        document=doc,
                        document_version=doc_version,
                        chunk_index=c['chunk_index'],
                        text=c['text'],
                        contextual_header=c['contextual_header'],
                        page_number=c['page_number'],
                        page_end=c.get('page_end', c['page_number']),
                        heading_path=c['heading_path'],
                        section_identifier=c.get('section_identifier', ''),
                        char_offset_start=c['char_offset_start'],
                        char_offset_end=c['char_offset_end'],
                        token_count=c['token_count'],
                        chunk_level=c.get('chunk_level', 'standard'),
                        chunk_strategy=c.get('chunk_strategy', 'structural_section'),
                        chunker_version=c.get('chunker_version', '2.0.0'),
                        content_hash=c_hash,
                        metadata=c_meta,
                    ))
                persisted_chunks = DocumentChunk.objects.bulk_create(created_chunks, batch_size=250)
                # Link child chunks cleanly in batches without N individual UPDATE queries
                parent_updates = []
                for i, raw_c in enumerate(raw_chunks):
                    p_local = raw_c.get('parent_local_index')
                    if p_local is not None and 0 <= p_local < len(persisted_chunks):
                        persisted_chunks[i].parent_chunk = persisted_chunks[p_local]
                        parent_updates.append(persisted_chunks[i])
                if parent_updates:
                    DocumentChunk.objects.bulk_update(parent_updates, ['parent_chunk'], batch_size=250)
            chunks_persisted_count = len(persisted_chunks)
            del raw_chunks, created_chunks, persisted_chunks, parent_updates, page_info_by_num
            import gc
            gc.collect()
            chunking_ms = max(1, int((time.time() - t_chunk_start) * 1000))

            # 3. Vector Embeddings (index searchable leaf/standard chunks; parents live in DB for context expansion)
            _update_job_progress(
                job,
                job_status='embedding',
                current_stage='embedding',
                substage='embedding',
                extra_timings={'chunks_total': chunks_persisted_count},
            )
            t_embed_start = time.time()
            from apps.retrieval.embeddings import validate_embedding_batch, EmbeddingCompatibilityError
            saved_chunks = list(
                DocumentChunk.objects.filter(document=doc)
                .exclude(chunk_level='parent')
                .order_by('chunk_index')
            )
            embed_texts = [f"{c.contextual_header}\n---\n{c.text}" for c in saved_chunks]
            embedder = get_embedding_adapter()
            embed_fp = embedder.get_fingerprint_dict() if hasattr(embedder, 'get_fingerprint_dict') else None
            if len(embed_texts) > 64:
                raw_vectors = []
                for start_i in range(0, len(embed_texts), 64):
                    batch_slice = embed_texts[start_i:start_i + 64]
                    raw_vectors.extend(embedder.embed_batch(batch_slice))
                    if start_i > 0 and start_i % 512 == 0:
                        gc.collect()
                    _update_job_progress(
                        job,
                        job_status='embedding',
                        current_stage='embedding',
                        substage='embedding',
                        extra_timings={'embedded_chunks': min(start_i + 64, len(embed_texts)), 'searchable_chunks': len(embed_texts)},
                    )
            else:
                raw_vectors = embedder.embed_batch(embed_texts)
            vectors = validate_embedding_batch(
                raw_vectors,
                expected_count=len(saved_chunks),
                expected_dim=int(getattr(embedder, 'dimension', 384)),
                normalization_policy=(embed_fp or {}).get('normalization_policy', 'l2_unit'),
            )
            embedding_ms = max(1, int((time.time() - t_embed_start) * 1000))

            # 4. Atomic Vector Upsert to Qdrant
            _update_job_progress(job, job_status='indexing', current_stage='vector_indexing', substage='vector_indexing')
            t_index_start = time.time()
            # Purge previous vectors first for idempotency
            vstore.delete_document_chunks("lore_chunks", str(doc.id))

            ids = [str(c.id) for c in saved_chunks]
            payloads = [
                {
                    'chunk_id': str(c.id),
                    'document_id': str(doc.id),
                    'document_code': doc_code,
                    'document_version': doc_version.version_number,
                    'document_title': doc.canonical_title or doc.title,
                    'organization_id': str(doc.organization.id),
                    'workspace_id': str(doc.workspace.id),
                    'collection_id': str(doc.collection.id) if doc.collection else "",
                    'page_number': c.page_number,
                    'page_end': getattr(c, 'page_end', c.page_number),
                    'document_type': doc.document_type,
                    'language': 'bn' if any('\u0980' <= ch <= '\u09ff' for ch in (c.text or '')) else 'en',
                    'heading_path': c.heading_path,
                    'section_identifier': c.section_identifier or "",
                    'authority_level': doc.authority_level,
                    'document_status': doc_gov_status,
                    'effective_from': doc.effective_from.isoformat() if doc.effective_from else "",
                    'effective_to': doc.effective_to.isoformat() if doc.effective_to else "",
                    'visual_schema_version': (c.metadata or {}).get('visual_schema_version', ''),
                    'source_file_hash': (c.metadata or {}).get('source_file_hash', '') or doc.file_hash,
                    'embedding_fingerprint': (embed_fp or {}).get('fingerprint_id', ''),
                    'embedding_provider': embedder.provider_name,
                    'embedding_model': embedder.model_name,
                    'embedding_model_revision': getattr(embedder, 'model_revision', 'local'),
                    'text': c.text[:300]
                }
                for c in saved_chunks
            ]

            try:
                vstore.upsert_chunks(
                    collection_name="lore_chunks",
                    vectors=vectors,
                    payloads=payloads,
                    ids=ids,
                    embedding_fingerprint=embed_fp,
                    validate_canonical=True,
                    chunks=saved_chunks,
                )
            except TypeError:
                vstore.upsert_chunks(
                    collection_name="lore_chunks",
                    vectors=vectors,
                    payloads=payloads,
                    ids=ids,
                )

            for i, c in enumerate(saved_chunks):
                c.vector_id = ids[i]
            if saved_chunks:
                DocumentChunk.objects.bulk_update(saved_chunks, ['vector_id'], batch_size=250)

            # Sync to SQLite FTS index for index freshness
            _update_job_progress(job, job_status='indexing', current_stage='lexical_indexing', substage='lexical_indexing')
            try:
                from apps.retrieval.lexical import SqliteFullTextSearchBackend
                SqliteFullTextSearchBackend.sync_document_chunks_to_fts(str(doc.id), saved_chunks)
            except Exception as fts_ex:
                logger.warning(f"SQLite FTS sync failed for doc {doc.id}: {fts_ex}")

            # 5. Post-Merge Smoke Test: Verify retrieval of newly merged vectors
            _update_job_progress(job, job_status='indexing', current_stage='settlement', substage='settlement')
            if vectors:
                smoke_hits = vstore.search(
                    collection_name="lore_chunks",
                    query_vector=vectors[0],
                    filter_dict={"workspace_id": str(doc.workspace.id), "document_id": str(doc.id)},
                    limit=3
                )

                if not smoke_hits:
                    logger.error(f"[Smoke Test Failed] Document {doc.id} vectors not retrievable immediately after upsert.")
                    raise RuntimeError("Post-merge retrieval smoke test returned zero hits.")
            indexing_ms = max(1, int((time.time() - t_index_start) * 1000))

        except Exception as merge_err:
            # Auto-Rollback on regression or error
            logger.error(f"[Auto-Rollback Triggered] Merge error for doc {doc.id}: {merge_err}. Executing rollback.")
            cls._execute_rollback(doc, prev_chunk_ids, vstore)
            elapsed = int((time.time() - t0) * 1000)
            return SettlementStageResult(
                stage_number=6,
                stage_name="staged_merge",
                status="failed",
                reason_codes=[
                    SettlementReasonCode.S6_SMOKE_TEST_FAILED.value,
                    SettlementReasonCode.S6_ROLLBACK_EXECUTED.value
                ],
                details={"error": str(merge_err), "rollback": "completed"},
                duration_ms=elapsed
            )

        elapsed = int((time.time() - t0) * 1000)

        # 6. Publication Policy Gate Check
        # If approval is required by workspace/caller, set status to needs_review
        details: Dict[str, Any] = {
            "chunks_indexed": len(saved_chunks),
            "chunking_ms": chunking_ms,
            "embedding_ms": embedding_ms,
            "indexing_ms": indexing_ms,
            "embedding_status": getattr(embedder, "status", "healthy"),
            "embedding_degraded": bool(getattr(embedder, "is_fallback", False) or getattr(embedder, "status", "healthy") == "degraded"),
            "embedding_fingerprint": embed_fp,
        }
        if require_approval:
            details["publication"] = "pending_human_approval"
            return SettlementStageResult(
                stage_number=6,
                stage_name="staged_merge",
                status="needs_review",
                reason_codes=[
                    SettlementReasonCode.S6_MERGE_SUCCESS.value,
                    SettlementReasonCode.S6_SMOKE_TEST_PASSED.value,
                    SettlementReasonCode.S6_APPROVAL_REQUIRED.value
                ],
                details=details,
                duration_ms=elapsed
            )

        details["publication"] = "promoted_to_ready"
        return SettlementStageResult(
            stage_number=6,
            stage_name="staged_merge",
            status="passed",
            reason_codes=[
                SettlementReasonCode.S6_MERGE_SUCCESS.value,
                SettlementReasonCode.S6_SMOKE_TEST_PASSED.value,
                SettlementReasonCode.S6_AUTO_PROMOTED_READY.value
            ],
            details=details,
            duration_ms=elapsed
        )

    @classmethod
    def _execute_rollback(cls, doc: SourceDocument, prev_chunk_ids: List[Any], vstore: BaseVectorStore):
        """Purges any newly created vectors and chunks, restoring clean consistent state."""
        try:
            vstore.delete_document_chunks("lore_chunks", str(doc.id))
        except Exception as ex:
            logger.warning(f"Rollback: Could not delete vectors from store: {ex}")

        try:
            DocumentChunk.objects.filter(document=doc).delete()
        except Exception as ex:
            logger.warning(f"Rollback: Could not delete PostgreSQL chunks: {ex}")

        try:
            from apps.retrieval.lexical import SqliteFullTextSearchBackend
            SqliteFullTextSearchBackend.delete_document_from_fts(str(doc.id))
        except Exception as fts_ex:
            logger.warning(f"Rollback: Could not delete FTS5 rows for doc {doc.id}: {fts_ex}")

        try:
            TenantSafeCacheService.invalidate_document(str(doc.workspace_id), str(doc.id))
        except Exception as cex:
            logger.warning(f"Rollback: Could not invalidate cache for doc {doc.id}: {cex}")

        doc.status = 'failed'
        doc.save(update_fields=['status'])

        AuditEvent.objects.create(
            organization=doc.organization,
            workspace=doc.workspace,
            event_type='merge_rollback_executed',
            target_type='document',
            target_id=str(doc.id),
            details={'reason': 'Automated rollback executed due to merge/smoke test failure'}
        )


# ==============================================================================
# SETTLEMENT GATE COORDINATOR (Master 6-Stage Write Path)
# ==============================================================================
class SettlementGateCoordinator:
    """
    Coordinates execution of all 6 settlement stages in strict order:
    S1 (Structure) -> S2 (Security) -> S3 (Extraction) -> S4 (Dedup) -> S5 (Conflict) -> S6 (Merge)
    """
    @staticmethod
    def _collect_visual_and_page_screen_text(
        pages_data: List[Dict[str, Any]],
        visual_document: Optional[Any] = None,
    ) -> str:
        parts: List[str] = [p.get('text', '') for p in pages_data if isinstance(p, dict) and p.get('text')]
        if visual_document is not None:
            try:
                vdoc = (
                    visual_document
                    if isinstance(visual_document, VisualDocument)
                    else validate_visual_document_payload(visual_document)
                )
                extra = extract_visual_document_screenable_text(vdoc)
                if extra:
                    parts.append(extra)
            except Exception:
                pass
        for p in pages_data:
            if not isinstance(p, dict):
                continue
            for region in (p.get('visual_regions') or []):
                if isinstance(region, dict):
                    for key in ('content', 'markdown', 'title', 'label', 'value'):
                        val = region.get(key)
                        if isinstance(val, str) and val.strip():
                            parts.append(val.strip())
                    for w in (region.get('warnings') or []):
                        if isinstance(w, dict) and isinstance(w.get('message'), str):
                            parts.append(w['message'])
        return " ".join(parts)

    @classmethod
    def execute_settlement(
        cls,
        doc: SourceDocument,
        doc_version: DocumentVersion,
        require_approval: bool = False,
        visual_document: Optional[Any] = None,
        extractor: Optional[UnifiedDocumentExtractor] = None,
        job: Optional[Any] = None,
        ingestion_config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        stages_output = {}
        all_reasons = []

        # ---------------- Stage 1: Structure & Input Validation ----------------
        _update_job_progress(job, job_status='extracting', current_stage='inspection', substage='inspection')
        s1 = StructureValidationService.validate(doc)
        stages_output["stage_1_structure"] = s1.__dict__
        all_reasons.extend(s1.reason_codes)
        if s1.status == "failed":
            doc.status = "failed"
            doc.save(update_fields=['status'])
            return {"status": "failed", "failed_stage": 1, "stages": stages_output, "reason_codes": all_reasons}

        # ---------------- Stage 2: Security Screening ----------------
        try:
            doc.file_obj.open('rb')
            raw_preview = doc.file_obj.read(16384).decode('utf-8', errors='ignore')
        except Exception:
            raw_preview = ""

        s2 = SecurityScreeningService.screen_content(raw_preview, filename=doc.original_filename)
        stages_output["stage_2_security"] = s2.__dict__
        all_reasons.extend(s2.reason_codes)

        if s2.status == "quarantined":
            doc.status = "quarantined"
            doc.save(update_fields=['status'])
            AuditEvent.objects.create(
                organization=doc.organization,
                workspace=doc.workspace,
                event_type='security_threat_blocked',
                target_type='document',
                target_id=str(doc.id),
                details=s2.details
            )
            return {"status": "quarantined", "quarantine_stage": 2, "stages": stages_output, "reason_codes": all_reasons}

        # ---------------- Stage 3: Extraction & Quality Validation ----------------
        _update_job_progress(job, job_status='extracting', current_stage='extraction', substage='extraction')
        s3, pages_data = ExtractionValidationService.extract_and_validate(
            doc,
            doc_version,
            visual_document=visual_document,
            extractor=extractor,
            job=job,
            ingestion_config=ingestion_config,
        )
        stages_output["stage_3_extraction"] = s3.__dict__
        all_reasons.extend(s3.reason_codes)

        if s3.status == "failed":
            doc.status = "failed"
            doc.save(update_fields=['status'])
            return {"status": "failed", "failed_stage": 3, "stages": stages_output, "reason_codes": all_reasons}

        # Re-screen extracted text + visual elements with Stage 2 security logic
        full_extracted_text = cls._collect_visual_and_page_screen_text(
            pages_data,
            visual_document=visual_document,
        )
        s2_deep = SecurityScreeningService.screen_content(full_extracted_text, filename=doc.original_filename)
        if s2_deep.status == "quarantined":
            stages_output["stage_2_deep_security"] = s2_deep.__dict__
            all_reasons.extend(s2_deep.reason_codes)
            doc.status = "quarantined"
            doc.save(update_fields=['status'])
            AuditEvent.objects.create(
                organization=doc.organization,
                workspace=doc.workspace,
                event_type='security_threat_blocked',
                target_type='document',
                target_id=str(doc.id),
                details=s2_deep.details
            )
            return {"status": "quarantined", "quarantine_stage": 2, "stages": stages_output, "reason_codes": all_reasons}

        # ---------------- Stage 4: Deduplication & Version Identity ----------------
        _update_job_progress(job, job_status='normalizing', current_stage='normalization', substage='normalization')
        s4 = DeduplicationService.resolve_version_and_dedup(doc, doc_version)
        stages_output["stage_4_dedup"] = s4.__dict__
        all_reasons.extend(s4.reason_codes)

        if s4.status == "failed":
            doc.status = "failed"
            doc.save(update_fields=['status'])
            return {"status": "failed", "failed_stage": 4, "stages": stages_output, "reason_codes": all_reasons}

        # ---------------- Stage 5: Conflict Pre-Scan ----------------
        s5 = ConflictPreScanService.pre_scan(doc, pages_data, extra_text=full_extracted_text)
        stages_output["stage_5_conflict"] = s5.__dict__
        all_reasons.extend(s5.reason_codes)

        # ---------------- Stage 6: Staged Merge, Smoke Test & Rollback ----------------
        approval_gate_needed = require_approval or (s3.status == "needs_review") or (s5.status == "needs_review")
        s6 = StagedMergeService.staged_merge_and_verify(
            doc, doc_version, pages_data, require_approval=approval_gate_needed, job=job
        )
        stages_output["stage_6_merge"] = s6.__dict__
        all_reasons.extend(s6.reason_codes)

        if s6.status == "failed":
            doc.status = "failed"
            doc.save(update_fields=['status'])
            return {"status": "failed", "failed_stage": 6, "stages": stages_output, "reason_codes": all_reasons}

        # Set final document state according to settlement gate checks
        if approval_gate_needed:
            doc.status = "needs_review"
            final_status = "needs_review"
        else:
            doc.status = doc.governance_status if doc.governance_status else "ready"
            final_status = doc.status
        doc.save(update_fields=['status'])

        # Invalidate cache
        try:
            TenantSafeCacheService.invalidate_document(str(doc.workspace.id), str(doc.id))
        except Exception:
            pass

        visual_summary = (
            doc.validation_notes.get('visual_extraction')
            if isinstance(doc.validation_notes, dict)
            else None
        )
        AuditEvent.objects.create(
            organization=doc.organization,
            workspace=doc.workspace,
            event_type='ingestion_completed',
            target_type='document',
            target_id=str(doc.id),
            details={
                'final_status': final_status,
                'pages_count': len(pages_data),
                'ocr_confidence': doc.ocr_confidence,
                'reason_codes': all_reasons,
                'source_file_hash': doc_version.file_hash or doc.file_hash,
                'computed_sha256': s1.details.get('file_hash', ''),
                'has_visual_extraction': bool(visual_summary),
            }
        )

        result: Dict[str, Any] = {
            "status": final_status,
            "stages": stages_output,
            "reason_codes": all_reasons
        }
        if visual_summary:
            result["visual_extraction"] = visual_summary
        return result
