import time
import hashlib
import logging
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple

from django.db import transaction
from django.utils import timezone

from apps.sources.models import SourceDocument, DocumentVersion, DocumentPage
from apps.knowledge.models import DocumentChunk
from apps.knowledge.chunking import StructureAwareChunker
from apps.retrieval.vector_store import QdrantVectorStore
from apps.retrieval.embeddings import (
    get_embedding_adapter,
    validate_embedding_batch,
    validate_embedding_vector,
)
from apps.audit.models import AuditEvent

logger = logging.getLogger(__name__)


@dataclass
class QualityAuditReport:
    """
    Measurable, auditable document quality report for Run 2: Quality Validation & Refinement.
    Never lumps distinct signals into an opaque composite score.
    """
    extraction_completeness: float = 1.0
    ocr_confidence: float = 1.0
    ocr_threshold_applied: float = 0.70
    chunk_validation: Dict[str, Any] = field(default_factory=dict)
    duplicate_detection: Dict[str, Any] = field(default_factory=dict)
    metadata_completeness: float = 1.0
    vector_verification: Dict[str, Any] = field(default_factory=dict)
    
    embeddings_reused: int = 0
    embeddings_regenerated: int = 0
    
    issues_detected: List[str] = field(default_factory=list)
    issues_corrected: List[str] = field(default_factory=list)
    chunks_reprocessed: int = 0
    
    requires_human_review: bool = False
    review_reason: str = ""
    
    final_quality_status: str = "pending"  # passed, needs_review, failed
    details: Dict[str, Any] = field(default_factory=dict)


class DocumentQualityService:
    """
    Quality inspection, validation, and intelligent refinement service for LORE.
    Detects and safely repairs document processing defects that damage retrieval quality:
    - Empty or truncated text
    - Low OCR confidence below per-type threshold
    - Poor chunk boundaries or missing context headers
    - Duplicate chunks
    - Missing metadata/provenance
    - Chunk-to-vector parity discrepancies
    - Selective embedding reuse & regeneration
    - Protection of last known-good index
    """

    # Configurable OCR thresholds based on document format and assurance level
    OCR_THRESHOLDS = {
        'pdf_scanned': 0.70,
        'image': 0.70,
        'legal_deed': 0.80,
        'digital_pdf': 0.90,
        'docx': 0.95,
        'txt': 0.95,
        'json': 0.95,
        'default': 0.70,
    }

    @classmethod
    def compute_chunk_content_hash(
        cls,
        text: str,
        contextual_header: str,
        model_name: str,
        dimension: int,
        provider: str = "",
        model_revision: str = "",
        config_version: str = "",
    ) -> str:
        """
        Deterministic SHA-256 fingerprint incorporating normalized chunk content,
        contextual heading, embedding provider/model/revision/config identity, and dimension.
        """
        norm_text = " ".join(text.strip().split())
        norm_header = " ".join(contextual_header.strip().split())
        extra = f":{provider}:{model_revision}:{config_version}" if (provider or model_revision or config_version) else ""
        payload = f"{norm_header}\n---\n{norm_text}:{model_name}:{dimension}{extra}"
        return hashlib.sha256(payload.encode('utf-8')).hexdigest()

    @classmethod
    def get_ocr_threshold(cls, doc: SourceDocument) -> float:
        """Determines the appropriate OCR confidence threshold for the document."""
        title_lower = (doc.title or '').lower()
        if any(term in title_lower for term in ['saf kabla', 'deed', 'khatian', 'statutory', 'title deed', 'dalil']):
            return cls.OCR_THRESHOLDS['legal_deed']
        if doc.document_type in ('pdf', 'image'):
            # If doc has native pages marked digital, higher threshold
            pages = DocumentPage.objects.filter(document=doc)
            if pages.exists() and all(p.extraction_type == 'digital' for p in pages):
                return cls.OCR_THRESHOLDS['digital_pdf']
            return cls.OCR_THRESHOLDS['pdf_scanned']
        return cls.OCR_THRESHOLDS.get(doc.document_type, cls.OCR_THRESHOLDS['default'])

    @classmethod
    def inspect_quality(
        cls,
        doc: SourceDocument,
        doc_version: DocumentVersion
    ) -> QualityAuditReport:
        """
        Performs comprehensive quality inspection across extraction, OCR, chunks,
        metadata, and vector store parity without altering state.
        """
        report = QualityAuditReport()
        pages = list(DocumentPage.objects.filter(document=doc).order_by('page_number'))
        chunks = list(
            DocumentChunk.objects.filter(document=doc)
            .exclude(chunk_level='parent')
            .order_by('chunk_index')
        )
        vstore = QdrantVectorStore()

        # 1. Extraction Completeness & Substance Validation
        if not pages:
            report.extraction_completeness = 0.0
            report.issues_detected.append("Empty extraction: zero DocumentPage records found.")
        else:
            total_chars = sum(len(p.text.strip()) for p in pages)
            avg_page_chars = total_chars / max(len(pages), 1)
            report.extraction_completeness = min(1.0, round(avg_page_chars / 200.0, 3)) if avg_page_chars > 0 else 0.0
            if total_chars < 20:
                report.issues_detected.append(f"Severely truncated or malformed text: only {total_chars} total characters.")

        # 2. OCR Confidence Threshold Verification
        threshold = cls.get_ocr_threshold(doc)
        report.ocr_threshold_applied = threshold
        report.ocr_confidence = doc.ocr_confidence

        if doc.document_type in ('pdf', 'image') and doc.ocr_confidence < threshold:
            report.requires_human_review = True
            report.review_reason = (
                f"OCR confidence ({doc.ocr_confidence:.3f}) is below the required threshold ({threshold:.2f}) "
                f"for document type '{doc.document_type}'."
            )
            report.issues_detected.append(report.review_reason)

        # 3. Chunk Boundary & Structural Integrity Audit
        short_chunks = [c for c in chunks if len(c.text.strip()) < 50]
        missing_header_chunks = [c for c in chunks if not c.contextual_header.strip()]
        
        report.chunk_validation = {
            "total_chunks": len(chunks),
            "short_chunks_count": len(short_chunks),
            "missing_headers_count": len(missing_header_chunks),
            "short_chunk_indices": [c.chunk_index for c in short_chunks[:10]]
        }

        if short_chunks:
            report.issues_detected.append(
                f"Poor chunk boundaries detected: {len(short_chunks)} chunks are excessively short (<50 chars)."
            )
        if missing_header_chunks:
            report.issues_detected.append(
                f"Missing context headers: {len(missing_header_chunks)} chunks lack structural context headers."
            )

        # 4. Duplicate Chunk Detection
        text_hashes: Dict[str, List[int]] = {}
        for c in chunks:
            h = hashlib.sha256(c.text.strip().lower().encode('utf-8')).hexdigest()
            text_hashes.setdefault(h, []).append(c.chunk_index)

        duplicates = {h: indices for h, indices in text_hashes.items() if len(indices) > 1}
        duplicate_chunk_count = sum(len(indices) - 1 for indices in duplicates.values())

        report.duplicate_detection = {
            "duplicate_groups": len(duplicates),
            "redundant_chunks_count": duplicate_chunk_count,
            "duplicated_indices": [idx for indices in duplicates.values() for idx in indices[1:]][:10]
        }

        if duplicate_chunk_count > 0:
            report.issues_detected.append(
                f"Duplicate content detected: {duplicate_chunk_count} redundant chunks found within document."
            )

        # 5. Metadata & Provenance Completeness
        valid_meta_count = 0
        for c in chunks:
            has_page = c.page_number >= 1
            has_offsets = c.char_offset_end >= c.char_offset_start
            has_doc = c.document_id == doc.id
            if has_page and has_offsets and has_doc:
                valid_meta_count += 1

        report.metadata_completeness = round(valid_meta_count / max(len(chunks), 1), 3)
        if report.metadata_completeness < 1.0:
            missing_count = len(chunks) - valid_meta_count
            report.issues_detected.append(
                f"Missing metadata or provenance: {missing_count} chunks have incomplete page or offset references."
            )

        # 6. Vector Index Parity Verification
        qdrant_count = vstore.count_document_chunks("lore_chunks", str(doc.id))
        db_count = len(chunks)
        parity = (qdrant_count == db_count) and (db_count > 0)

        report.vector_verification = {
            "db_chunk_count": db_count,
            "vector_chunk_count": qdrant_count,
            "parity_verified": parity
        }

        if not parity:
            report.issues_detected.append(
                f"Vector parity mismatch: PostgreSQL has {db_count} chunks, but Qdrant index has {qdrant_count} vectors."
            )

        # Determine Initial Status
        if report.requires_human_review:
            report.final_quality_status = "needs_review"
        elif not report.issues_detected:
            report.final_quality_status = "passed"
        else:
            report.final_quality_status = "needs_refinement"

        return report

    @classmethod
    def refine_document(
        cls,
        doc: SourceDocument,
        doc_version: DocumentVersion,
        initial_report: QualityAuditReport
    ) -> QualityAuditReport:
        """
        Executes safe, intelligent refinement:
        1. Corrects recoverable defects (poor chunk boundaries, missing headers, redundant duplicate chunks).
        2. Implements selective embedding reuse: reuses vectors for unchanged chunks, regenerates only modified chunks.
        3. Protects last known-good index: verifies replacement data before committing, cleanly removes obsolete vectors.
        4. Fails safe and routes unrecoverable issues to human review.
        """
        report = initial_report
        from apps.retrieval.vector_store import get_vector_store
        vstore = get_vector_store()
        embedder = get_embedding_adapter()

        all_existing_chunks = list(
            DocumentChunk.objects.filter(document=doc)
            .order_by('chunk_index')
        )
        chunks = [c for c in all_existing_chunks if getattr(c, 'chunk_level', 'standard') != 'parent']
        pages = list(DocumentPage.objects.filter(document=doc).order_by('page_number'))

        # If zero chunks or empty pages, inspection is fatal
        if not pages or not chunks:
            report.final_quality_status = "failed"
            return report

        # Check if refinement is needed
        needs_chunk_repair = (
            report.chunk_validation.get("short_chunks_count", 0) > 0 or
            report.chunk_validation.get("missing_headers_count", 0) > 0
        )
        needs_dedup = report.duplicate_detection.get("redundant_chunks_count", 0) > 0
        needs_vector_sync = not report.vector_verification.get("parity_verified", False)

        embed_fp = embedder.get_fingerprint_dict() if hasattr(embedder, 'get_fingerprint_dict') else None
        embed_provider = getattr(embedder, 'provider_name', '')
        embed_revision = getattr(embedder, 'model_revision', '')
        embed_cfg_ver = getattr(embedder, 'embedding_config_version', '')

        if not (needs_chunk_repair or needs_dedup or needs_vector_sync):
            # No structural refinement required; assign hashes and ensure FTS5 parity
            for c in all_existing_chunks:
                if not c.content_hash:
                    c.content_hash = cls.compute_chunk_content_hash(
                        c.text,
                        c.contextual_header,
                        embedder.model_name,
                        embedder.dimension,
                        provider=embed_provider,
                        model_revision=embed_revision,
                        config_version=embed_cfg_ver,
                    )
                    c.save(update_fields=['content_hash'])
            try:
                from apps.retrieval.lexical import SqliteFullTextSearchBackend
                SqliteFullTextSearchBackend.sync_document_chunks_to_fts(str(doc.id), chunks)
            except Exception as fts_ex:
                logger.warning(f"FTS sync check failed during quality verification for doc {doc.id}: {fts_ex}")
            report.embeddings_reused = len(chunks)
            report.final_quality_status = "needs_review" if report.requires_human_review else "passed"
            return report

        # --- REFINEMENT STEP 1: Recover Chunk Boundaries & Remove Duplicates ---
        refined_chunks_data = []
        seen_texts = set()

        # Build pages data dictionary for structure re-chunker
        pages_data = [
            {
                'page_number': p.page_number,
                'text': p.text,
                'confidence': p.confidence,
                'words_count': p.words_count,
                'heading_path': getattr(p, 'heading_path', '')
            }
            for p in pages
        ]

        if needs_chunk_repair:
            # Re-chunk with enhanced boundary guards using StructureAwareChunker
            raw_rechunked = StructureAwareChunker.chunk_document_pages(
                doc_id=str(doc.id),
                doc_title=doc.canonical_title or doc.title,
                org_name=doc.organization.name,
                ws_name=doc.workspace.name,
                authority_rank=doc.authority_level,
                pages_data=pages_data,
                document_code=getattr(doc, 'document_code', '') or '',
                status=(
                    'needs_review'
                    if report.requires_human_review or doc.status == 'needs_review'
                    else (getattr(doc, 'governance_status', '') or doc.status or 'ready')
                ),
                document_type=getattr(doc, 'document_type', '') or '',
                original_filename=getattr(doc, 'original_filename', '') or '',
                mime_type=getattr(doc, 'mime_type', '') or '',
                version_number=doc_version.version_number,
                effective_from=doc.effective_from.isoformat() if doc.effective_from else '',
                effective_to=doc.effective_to.isoformat() if doc.effective_to else '',
            )
            page_bboxes_map = {p.page_number: p.bounding_boxes for p in pages if p.bounding_boxes}
            doc_visual_meta = (
                dict(doc.validation_notes.get('visual_extraction') or {})
                if isinstance(doc.validation_notes, dict) and isinstance(doc.validation_notes.get('visual_extraction'), dict)
                else {}
            )
            from apps.ingestion.pipeline.visual_schema import compact_visual_uncertainty
            for item in raw_rechunked:
                m = dict(item.get('metadata') or {})
                if doc_visual_meta:
                    m['visual_schema_version'] = doc_visual_meta.get('schema_version')
                    m['visual_extractor_versions'] = doc_visual_meta.get('extractor_versions', {})
                    m['visual_uncertainty'] = compact_visual_uncertainty(doc_visual_meta.get('uncertainty', {}))
                    m['source_file_hash'] = doc_visual_meta.get('source_file_hash') or doc.file_hash
                if item.get('page_number') in page_bboxes_map:
                    bboxes_list = page_bboxes_map[item['page_number']]
                    m['bounding_boxes_count'] = len(bboxes_list)
                    if len(bboxes_list) <= 50:
                        m['bounding_boxes'] = bboxes_list
                item['metadata'] = m
            candidate_list = raw_rechunked
            report.issues_corrected.append(f"Re-chunked document with {len(raw_rechunked)} structure-aligned chunks.")
        else:
            existing_id_to_pos = {
                str(c.id): pos for pos, c in enumerate(all_existing_chunks)
            }
            candidate_list = [
                {
                    'existing_id': str(c.id),
                    'chunk_index': c.chunk_index,
                    'text': c.text,
                    'contextual_header': c.contextual_header,
                    'page_number': c.page_number,
                    'page_end': getattr(c, 'page_end', c.page_number),
                    'heading_path': c.heading_path,
                    'section_identifier': c.section_identifier,
                    'char_offset_start': c.char_offset_start,
                    'char_offset_end': c.char_offset_end,
                    'token_count': c.token_count,
                    'chunk_level': getattr(c, 'chunk_level', 'standard'),
                    'chunk_strategy': getattr(c, 'chunk_strategy', 'structural_section'),
                    'chunker_version': getattr(c, 'chunker_version', '2.0.0'),
                    'parent_local_index': (
                        existing_id_to_pos.get(str(c.parent_chunk_id))
                        if getattr(c, 'parent_chunk_id', None)
                        else None
                    ),
                    'vector_id': c.vector_id,
                    'content_hash': c.content_hash,
                    'metadata': dict(c.metadata or {}),
                }
                for c in all_existing_chunks
            ]

        # Tag raw list position for exact parent_local_index mapping regardless of chunk_index numbering
        for raw_pos, item in enumerate(candidate_list):
            item['_raw_pos'] = raw_pos

        # Prune duplicate non-parent chunks while preserving unique order and parent-child index mapping
        pruned_count = 0
        idx = 1
        for item in candidate_list:
            is_parent = item.get('chunk_level', 'standard') == 'parent'
            norm_t = " ".join(str(item.get('text', '') or '').strip().lower().split())
            if not is_parent and norm_t in seen_texts:
                pruned_count += 1
                continue
            if not is_parent:
                seen_texts.add(norm_t)

            # Ensure contextual header is non-empty
            header = item.get('contextual_header') or f"Document: {doc.title} | Section: {item.get('heading_path') or 'General'} | Page: {item.get('page_number', 1)}"
            item['contextual_header'] = header
            item['chunk_index'] = idx
            idx += 1
            refined_chunks_data.append(item)

        if pruned_count > 0:
            report.issues_corrected.append(f"Pruned {pruned_count} duplicate chunks.")

        report.chunks_reprocessed = len(refined_chunks_data)

        # --- REFINEMENT STEP 2: Selective Embedding Reuse vs Regeneration ---
        # Map existing chunk content hashes to their canonical (chunk_id, vector_id) when aligned
        existing_hash_to_identity: Dict[str, Tuple[str, str]] = {}
        for c in chunks:
            if c.content_hash and c.vector_id:
                existing_hash_to_identity[c.content_hash] = (str(c.id), str(c.vector_id))

        reused_count = 0
        regenerated_count = 0

        chunks_to_embed_texts = []
        chunks_to_embed_indices = []

        for i, item in enumerate(refined_chunks_data):
            if item.get('chunk_level', 'standard') == 'parent':
                item['vector_id'] = ""
                item['vector'] = None
                item['content_hash'] = cls.compute_chunk_content_hash(
                    item['text'],
                    item['contextual_header'],
                    embedder.model_name,
                    embedder.dimension,
                    provider=embed_provider,
                    model_revision=embed_revision,
                    config_version=embed_cfg_ver,
                )
                continue

            h = cls.compute_chunk_content_hash(
                item['text'],
                item['contextual_header'],
                embedder.model_name,
                embedder.dimension,
                provider=embed_provider,
                model_revision=embed_revision,
                config_version=embed_cfg_ver,
            )
            item['content_hash'] = h

            matched_pair = existing_hash_to_identity.get(h)
            if matched_pair and matched_pair[0] == matched_pair[1] and not needs_vector_sync:
                # UNCHANGED & canonical UUID matches vector_id in Qdrant: preserve exact chunk UUID & vector_id
                item['preserve_id'] = matched_pair[0]
                item['vector_id'] = matched_pair[1]
                item['vector'] = None
                reused_count += 1
            else:
                # CHANGED or vector sync needed: generate embedding & upsert under canonical chunk UUID
                item['preserve_id'] = item.get('existing_id') if item.get('existing_id') else None
                item['vector_id'] = ""
                embed_text = f"{item['contextual_header']}\n---\n{item['text']}"
                chunks_to_embed_texts.append(embed_text)
                chunks_to_embed_indices.append(i)
                regenerated_count += 1

        # Batch encode only the changed/unsynced chunks and validate outputs strictly
        if chunks_to_embed_texts:
            new_vectors = validate_embedding_batch(
                embedder.embed_batch(chunks_to_embed_texts),
                expected_count=len(chunks_to_embed_texts),
                expected_dim=int(getattr(embedder, 'dimension', 384)),
                normalization_policy=(embed_fp or {}).get('normalization_policy', 'l2_unit'),
            )
            for j, vec in enumerate(new_vectors):
                orig_idx = chunks_to_embed_indices[j]
                refined_chunks_data[orig_idx]['vector'] = vec

        report.embeddings_reused = reused_count
        report.embeddings_regenerated = regenerated_count
        report.issues_corrected.append(
            f"Selective embeddings: {reused_count} reused from cache, {regenerated_count} freshly generated."
        )

        # --- REFINEMENT STEP 3: Atomic Replacement + Cross-Store Parity ---
        old_vector_ids = [c.vector_id for c in chunks if c.vector_id]
        doc_code = getattr(doc, 'document_code', '') or ''
        doc_gov_status = (
            'needs_review'
            if (report.requires_human_review or doc.status == 'needs_review')
            else (getattr(doc, 'governance_status', '') or doc.status or 'ready')
        )

        def _build_qdrant_payload(chk_obj: DocumentChunk) -> Dict[str, Any]:
            cid_s = str(chk_obj.id)
            return {
                'chunk_id': cid_s,
                'document_id': str(doc.id),
                'document_code': doc_code,
                'document_version': doc_version.version_number,
                'document_title': doc.canonical_title or doc.title,
                'organization_id': str(doc.organization.id),
                'workspace_id': str(doc.workspace.id),
                'collection_id': str(doc.collection.id) if doc.collection else "",
                'page_number': chk_obj.page_number,
                'page_end': getattr(chk_obj, 'page_end', chk_obj.page_number),
                'document_type': doc.document_type,
                'language': 'bn' if any('\u0980' <= ch <= '\u09ff' for ch in (chk_obj.text or '')) else 'en',
                'heading_path': chk_obj.heading_path,
                'section_identifier': chk_obj.section_identifier or "",
                'chunk_level': getattr(chk_obj, 'chunk_level', 'standard'),
                'parent_chunk_id': str(chk_obj.parent_chunk_id) if getattr(chk_obj, 'parent_chunk_id', None) else "",
                'authority_level': doc.authority_level,
                'document_status': doc_gov_status,
                'effective_from': doc.effective_from.isoformat() if doc.effective_from else "",
                'effective_to': doc.effective_to.isoformat() if doc.effective_to else "",
                'visual_schema_version': (chk_obj.metadata or {}).get('visual_schema_version', ''),
                'source_file_hash': (chk_obj.metadata or {}).get('source_file_hash', '') or doc.file_hash,
                'embedding_fingerprint': (embed_fp or {}).get('fingerprint_id', ''),
                'embedding_provider': embed_provider,
                'embedding_model': embedder.model_name,
                'embedding_model_revision': embed_revision or 'local',
                'text': chk_obj.text[:300],
            }

        try:
            with transaction.atomic():
                DocumentChunk.objects.filter(document=doc).delete()

                created_chunks = []
                used_ids: set = set()
                for item in refined_chunks_data:
                    kw: Dict[str, Any] = dict(
                        organization=doc.organization,
                        workspace=doc.workspace,
                        document=doc,
                        document_version=doc_version,
                        chunk_index=item['chunk_index'],
                        text=item['text'],
                        contextual_header=item['contextual_header'],
                        page_number=item.get('page_number', 1),
                        page_end=item.get('page_end', item.get('page_number', 1)),
                        heading_path=item.get('heading_path', ''),
                        section_identifier=item.get('section_identifier', ''),
                        char_offset_start=item.get('char_offset_start', 0),
                        char_offset_end=item.get('char_offset_end', len(item['text'])),
                        token_count=item.get('token_count', len(item['text'].split())),
                        chunk_level=item.get('chunk_level', 'standard'),
                        chunk_strategy=item.get('chunk_strategy', 'structural_section'),
                        chunker_version=item.get('chunker_version', '2.0.0'),
                        content_hash=item['content_hash'],
                        vector_id=item.get('vector_id', ''),
                        metadata=dict(item.get('metadata') or {}),
                    )
                    pres_id = item.get('preserve_id')
                    if pres_id and str(pres_id) not in used_ids:
                        import uuid as _uuid
                        kw['id'] = _uuid.UUID(str(pres_id))
                        used_ids.add(str(pres_id))
                    created_chunks.append(DocumentChunk(**kw))
                saved_chunks = DocumentChunk.objects.bulk_create(created_chunks)

                raw_pos_to_saved = {
                    item.get('_raw_pos'): saved_chunks[pos]
                    for pos, item in enumerate(refined_chunks_data)
                    if item.get('_raw_pos') is not None
                }
                for pos, item in enumerate(refined_chunks_data):
                    p_local = item.get('parent_local_index')
                    if p_local is not None:
                        parent_obj = raw_pos_to_saved.get(p_local)
                        if parent_obj is not None and parent_obj.id != saved_chunks[pos].id:
                            saved_chunks[pos].parent_chunk = parent_obj
                            saved_chunks[pos].save(update_fields=['parent_chunk'])

            # Assign vector IDs matching canonical chunk UUIDs (skipping non-indexed parent shells)
            chunks_to_upsert_vectors = []
            chunks_to_upsert_payloads = []
            chunks_to_upsert_ids = []
            active_vector_ids = set()

            for i, c in enumerate(saved_chunks):
                if getattr(c, 'chunk_level', 'standard') == 'parent':
                    continue
                vec = refined_chunks_data[i].get('vector')

                if vec is not None:
                    chunk_id_str = str(c.id)
                    if c.vector_id != chunk_id_str:
                        c.vector_id = chunk_id_str
                        c.save(update_fields=['vector_id'])
                    chunks_to_upsert_vectors.append(vec)
                    chunks_to_upsert_ids.append(chunk_id_str)
                    chunks_to_upsert_payloads.append(_build_qdrant_payload(c))
                    active_vector_ids.add(chunk_id_str)
                elif c.vector_id and c.vector_id == str(c.id):
                    active_vector_ids.add(c.vector_id)
                else:
                    chunk_id_str = str(c.id)
                    vec = validate_embedding_vector(
                        embedder.embed_text(f"{c.contextual_header}\n---\n{c.text}"),
                        expected_dim=int(getattr(embedder, 'dimension', 384)),
                        normalization_policy=(embed_fp or {}).get('normalization_policy', 'l2_unit'),
                        context_label='refinement_single_chunk',
                    )
                    c.vector_id = chunk_id_str
                    c.save(update_fields=['vector_id'])
                    chunks_to_upsert_vectors.append(vec)
                    chunks_to_upsert_ids.append(chunk_id_str)
                    chunks_to_upsert_payloads.append(_build_qdrant_payload(c))
                    active_vector_ids.add(chunk_id_str)

            # Upsert replacement vectors with index fingerprint & canonical identity verification
            if chunks_to_upsert_vectors:
                upsert_chunk_objs = [c for c in saved_chunks if str(c.id) in set(chunks_to_upsert_ids)]
                try:
                    vstore.upsert_chunks(
                        collection_name="lore_chunks",
                        vectors=chunks_to_upsert_vectors,
                        payloads=chunks_to_upsert_payloads,
                        ids=chunks_to_upsert_ids,
                        embedding_fingerprint=embed_fp,
                        validate_canonical=True,
                        chunks=upsert_chunk_objs if len(upsert_chunk_objs) == len(chunks_to_upsert_ids) else None,
                    )
                except TypeError:
                    vstore.upsert_chunks(
                        collection_name="lore_chunks",
                        vectors=chunks_to_upsert_vectors,
                        payloads=chunks_to_upsert_payloads,
                        ids=chunks_to_upsert_ids,
                    )

            # Clean up obsolete vectors from Qdrant that were deleted or re-chunked (verified deletion)
            obsolete_vectors = [v_id for v_id in old_vector_ids if v_id and v_id not in active_vector_ids]
            if obsolete_vectors:
                try:
                    if hasattr(vstore, 'delete_verified'):
                        del_res = vstore.delete_verified(
                            "lore_chunks", chunk_ids=obsolete_vectors, document_id=str(doc.id)
                        )
                        if not del_res.get("verified", True):
                            logger.warning(f"Incomplete obsolete vector cleanup for doc {doc.id}: {del_res}")
                    elif getattr(vstore, 'client', None):
                        from qdrant_client.http import models as rest_models
                        vstore.client.delete(
                            collection_name="lore_chunks",
                            points_selector=rest_models.PointIdsList(points=obsolete_vectors),
                        )
                except Exception as clean_err:
                    logger.warning(f"Could not purge obsolete vectors {obsolete_vectors}: {clean_err}")

            # Sync SQLite FTS5 & invalidate cache across stores
            searchable_saved = [c for c in saved_chunks if getattr(c, 'chunk_level', 'standard') != 'parent']
            try:
                from apps.retrieval.lexical import SqliteFullTextSearchBackend
                SqliteFullTextSearchBackend.sync_document_chunks_to_fts(str(doc.id), searchable_saved)
            except Exception as fts_ex:
                logger.warning(f"Post-refinement FTS sync failed for doc {doc.id}: {fts_ex}")

            try:
                from apps.retrieval.cache import TenantSafeCacheService
                TenantSafeCacheService.invalidate_document(str(doc.workspace_id), str(doc.id))
            except Exception as cache_ex:
                logger.warning(f"Post-refinement cache invalidation failed for doc {doc.id}: {cache_ex}")

            # Verify Post-Refinement Parity across searchable leaf/standard chunks
            final_vector_count = vstore.count_document_chunks("lore_chunks", str(doc.id))
            final_db_count = len(searchable_saved)
            parity_ok = (final_vector_count == final_db_count)

            report.vector_verification = {
                "db_chunk_count": final_db_count,
                "vector_chunk_count": final_vector_count,
                "parity_verified": parity_ok
            }

            if not parity_ok:
                raise RuntimeError(
                    f"Post-refinement vector verification failed: DB has {final_db_count} chunks, "
                    f"Qdrant has {final_vector_count} vectors."
                )

            report.issues_corrected.append("Vector index parity verified successfully.")

        except Exception as ref_err:
            logger.error(f"Refinement error for doc {doc.id}: {ref_err}")
            report.final_quality_status = "failed"
            report.issues_detected.append(f"Refinement failure: {str(ref_err)}")
            return report

        # Final quality verdict
        if report.requires_human_review:
            report.final_quality_status = "needs_review"
            doc.status = "needs_review"
            doc.save(update_fields=['status'])
        else:
            report.final_quality_status = "passed"

        return report
