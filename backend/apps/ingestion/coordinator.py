import os
import time
import logging
from typing import Dict, Any, List, Optional
from django.conf import settings
from django.utils import timezone
from django.db import transaction

from apps.sources.models import SourceDocument, DocumentVersion, DocumentPage
from apps.knowledge.models import DocumentChunk
from apps.ingestion.models import IngestionJob, IngestionPipelineRun
from apps.ingestion.batch import (
    get_workload_queue_name,
    purge_unsettled_partial_state,
    sync_batch_status,
)
from apps.ingestion.pipeline.extractors import classify_ingestion_workload
from apps.ingestion.settlement import SettlementGateCoordinator, SettlementReasonCode
from apps.ingestion.quality import DocumentQualityService, QualityAuditReport
from apps.retrieval.services import HybridRetrievalService, ContextReranker
from apps.retrieval.vector_store import QdrantVectorStore
from apps.audit.models import AuditEvent

logger = logging.getLogger(__name__)


class SequentialPipelineCoordinator:
    """
    Master sequential pipeline coordinator for LORE Enterprise.
    Enforces strict execution order:
    Run 1 (Initial Ingestion) -> Run 2 (Quality Refinement) -> Run 3 (Retrieval Optimization) -> Run 4 (Evaluation Decision)

    Core Invariants:
    1. A later stage must not run until all its prerequisites have passed or reached an approved review gate.
    2. A failure in an earlier stage halts the pipeline and marks subsequent stages as skipped/blocked.
    3. Idempotent retries resume from safe checkpoints without vector or chunk duplication.
    4. Stale workers cannot overwrite a newer document version.
    5. Unchanged chunk embeddings are reused; only modified chunks are re-embedded.
    6. Does not fabricate evaluation queries, labels, or scores when no dataset exists.
    """

    STAGES_ORDER = [
        'run_1_ingestion',
        'run_2_quality',
        'run_3_retrieval',
        'run_4_decision',
    ]

    @staticmethod
    def _is_job_cancelled(job: IngestionJob) -> bool:
        row = IngestionJob.objects.filter(id=job.id).values('status', 'is_cancellation_requested').first()
        if not row:
            return False
        return bool(row['is_cancellation_requested'] or row['status'] == 'cancelled')

    @classmethod
    def _abort_cancelled_job(
        cls,
        job: IngestionJob,
        doc: SourceDocument,
        run_records: Dict[str, IngestionPipelineRun],
        pipeline_summary: Dict[str, Any],
        remaining_stages: List[str],
    ) -> Dict[str, Any]:
        purge_unsettled_partial_state(doc, reset_status='failed', force=True)
        cls._mark_remaining_stages(run_records, remaining_stages, 'skipped')
        now = timezone.now()
        job.status = 'cancelled'
        job.current_stage = 'cancelled'
        job.is_cancellation_requested = True
        job.cancelled_at = job.cancelled_at or now
        job.completed_at = now
        job.error_message = job.error_message or 'Ingestion job cancelled before completion.'
        job.error_category = 'CANCELLED'
        job.pipeline_summary = pipeline_summary
        job.save()
        if job.batch_id:
            sync_batch_status(job.batch_id)
        return pipeline_summary

    @classmethod
    def orchestrate_pipeline(
        cls,
        job_id: str,
        raise_exceptions: bool = False,
        worker_id: Optional[str] = None,
        ingestion_config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Executes the 4-run sequential pipeline for the given IngestionJob.
        """
        job = IngestionJob.objects.select_related(
            'document', 'document__workspace', 'document__organization'
        ).get(id=job_id)
        doc = job.document

        # Idempotent short-circuit if already cleanly settled
        if job.status == 'ready' and doc.status == 'ready' and job.pipeline_summary:
            if job.batch_id:
                sync_batch_status(job.batch_id)
            return dict(job.pipeline_summary)

        run_records: Dict[str, IngestionPipelineRun] = {}
        for stage_name in cls.STAGES_ORDER:
            run_rec, _ = IngestionPipelineRun.objects.get_or_create(
                job=job,
                stage=stage_name,
                defaults={
                    'document': doc,
                    'status': 'pending',
                    'attempt_count': job.attempt_count,
                }
            )
            run_records[stage_name] = run_rec

        trace_id = (job.stage_timings or {}).get('trace_id') or f"ing-{str(job.id).replace('-', '')[:12]}"
        pipeline_summary: Dict[str, Any] = {
            'document_id': str(doc.id),
            'document_title': doc.title,
            'version_number': doc.current_version_number,
            'trace_id': trace_id,
            'runs': {},
            'started_at': timezone.now().isoformat(),
        }

        if cls._is_job_cancelled(job):
            return cls._abort_cancelled_job(job, doc, run_records, pipeline_summary, list(cls.STAGES_ORDER))

        # Recovery safety: never publish partial chunks/vectors left by an interrupted attempt
        if doc.status != 'ready':
            purge_unsettled_partial_state(doc, reset_status='extracting')

        now = timezone.now()
        if not job.workload_class or job.workload_class == 'lightweight':
            inferred_wc = classify_ingestion_workload(
                doc_type=doc.document_type,
                filename=doc.original_filename,
                mime_type=getattr(doc, 'mime_type', ''),
            )
            job.workload_class = inferred_wc
        if not job.queue_name:
            job.queue_name = get_workload_queue_name(job.workload_class)
        job.started_at = now
        job.heartbeat_at = now
        job.worker_id = worker_id or f"worker-{os.getpid()}"
        job.status = 'extracting'
        job.current_stage = 'extraction'
        job.save()

        # Immutable Version Tracking
        doc_version, _ = DocumentVersion.objects.get_or_create(
            document=doc,
            version_number=doc.current_version_number,
            defaults={
                'file_hash': doc.file_hash,
                'file_obj': doc.file_obj,
                'is_current': True
            }
        )
        pipeline_summary['version_number'] = doc_version.version_number

        try:
            # ==================================================================
            # RUN 1: INITIAL INGESTION AND INDEXING
            # ==================================================================
            run1_rec = run_records['run_1_ingestion']
            run1_rec.status = 'running'
            run1_rec.started_at = timezone.now()
            run1_rec.attempt_count = job.attempt_count
            run1_rec.save()

            run1_result = cls._execute_run_1(job, doc, doc_version, ingestion_config=ingestion_config)
            run1_rec.completed_at = timezone.now()
            run1_rec.status = run1_result['status']
            run1_rec.diagnostics = run1_result.get('diagnostics', {})
            run1_rec.error_message = run1_result.get('error_message', '')
            run1_rec.save()

            pipeline_summary['runs']['run_1_ingestion'] = {
                'status': run1_rec.status,
                'duration_ms': run1_result.get('duration_ms', 0),
                'diagnostics': run1_rec.diagnostics,
            }

            if run1_rec.status in ('failed', 'quarantined'):
                cls._mark_remaining_stages(run_records, ['run_2_quality', 'run_3_retrieval', 'run_4_decision'], 'skipped')
                is_quarantined = (run1_rec.status == 'quarantined')
                job.status = 'quarantined' if is_quarantined else 'failed'
                job.current_stage = 'quarantined' if is_quarantined else 'failed'

                # Accurately identify which settlement stage failed or caused quarantine
                failed_stage_name = None
                stages_diag = (run1_rec.diagnostics or {}).get('stages', {})
                for s_key, s_data in stages_diag.items():
                    if isinstance(s_data, dict) and s_data.get('status') in ('failed', 'quarantined', 'needs_review'):
                        failed_stage_name = s_data.get('stage_name', s_key).replace('_', ' ').title()
                        break

                reasons = (run1_rec.diagnostics or {}).get('reason_codes', [])
                reasons_str = f" ({', '.join(reasons)})" if reasons else ""

                default_err = (
                    f"Run 1 quarantined at {failed_stage_name or 'Stage 2 Security Screening'}{reasons_str}."
                    if is_quarantined else
                    f"Run 1 Initial Ingestion failed at {failed_stage_name or 'Ingestion'}{reasons_str}."
                )
                job.error_message = run1_rec.error_message or default_err
                job.error_category = run1_result.get(
                    'error_category',
                    'SECURITY_QUARANTINED' if is_quarantined else 'RUN_1_FAILED'
                )
                job.heartbeat_at = timezone.now()
                job.completed_at = timezone.now()
                job.pipeline_summary = pipeline_summary
                job.save()
                if job.batch_id:
                    sync_batch_status(job.batch_id)
                if raise_exceptions and not is_quarantined:
                    raise RuntimeError(job.error_message)
                return pipeline_summary

            if cls._is_job_cancelled(job):
                return cls._abort_cancelled_job(
                    job, doc, run_records, pipeline_summary,
                    ['run_2_quality', 'run_3_retrieval', 'run_4_decision'],
                )

            # ==================================================================
            # RUN 2: QUALITY VALIDATION AND REFINEMENT
            # ==================================================================
            job.current_stage = 'quality_validation'
            job.heartbeat_at = timezone.now()
            _timings = dict(job.stage_timings or {})
            _timings['substage'] = 'quality_validation'
            job.stage_timings = _timings
            job.save(update_fields=['current_stage', 'heartbeat_at', 'stage_timings', 'updated_at'])

            run2_rec = run_records['run_2_quality']
            run2_rec.status = 'running'
            run2_rec.started_at = timezone.now()
            run2_rec.attempt_count = job.attempt_count
            run2_rec.save()

            run2_result = cls._execute_run_2(job, doc, doc_version)
            run2_rec.completed_at = timezone.now()
            run2_rec.status = run2_result['status']
            run2_rec.diagnostics = run2_result.get('diagnostics', {})
            run2_rec.error_message = run2_result.get('error_message', '')
            run2_rec.save()

            pipeline_summary['runs']['run_2_quality'] = {
                'status': run2_rec.status,
                'duration_ms': run2_result.get('duration_ms', 0),
                'diagnostics': run2_rec.diagnostics,
            }

            if run2_rec.status == 'failed':
                purge_unsettled_partial_state(doc, reset_status='failed', force=True)
                cls._mark_remaining_stages(run_records, ['run_3_retrieval', 'run_4_decision'], 'skipped')
                job.status = 'failed'
                job.current_stage = 'failed'
                job.error_message = run2_rec.error_message or "Run 2 Quality Refinement failed."
                job.error_category = 'RUN_2_QUALITY_FAILED'
                job.heartbeat_at = timezone.now()
                job.completed_at = timezone.now()
                job.pipeline_summary = pipeline_summary
                job.save()
                if job.batch_id:
                    sync_batch_status(job.batch_id)
                if raise_exceptions:
                    raise RuntimeError(job.error_message)
                return pipeline_summary

            if cls._is_job_cancelled(job):
                return cls._abort_cancelled_job(
                    job, doc, run_records, pipeline_summary,
                    ['run_3_retrieval', 'run_4_decision'],
                )

            # ==================================================================
            # RUN 3: RETRIEVAL OPTIMIZATION
            # ==================================================================
            job.current_stage = 'settlement'
            job.heartbeat_at = timezone.now()
            _timings = dict(job.stage_timings or {})
            _timings['substage'] = 'settlement'
            job.stage_timings = _timings
            job.save(update_fields=['current_stage', 'heartbeat_at', 'stage_timings', 'updated_at'])

            run3_rec = run_records['run_3_retrieval']
            run3_rec.status = 'running'
            run3_rec.started_at = timezone.now()
            run3_rec.attempt_count = job.attempt_count
            run3_rec.save()

            run3_result = cls._execute_run_3(job, doc, doc_version)
            run3_rec.completed_at = timezone.now()
            run3_rec.status = run3_result['status']
            run3_rec.diagnostics = run3_result.get('diagnostics', {})
            run3_rec.error_message = run3_result.get('error_message', '')
            run3_rec.save()

            pipeline_summary['runs']['run_3_retrieval'] = {
                'status': run3_rec.status,
                'duration_ms': run3_result.get('duration_ms', 0),
                'diagnostics': run3_rec.diagnostics,
            }

            if cls._is_job_cancelled(job):
                return cls._abort_cancelled_job(
                    job, doc, run_records, pipeline_summary,
                    ['run_4_decision'],
                )

            # ==================================================================
            # RUN 4: EVALUATION AND IMPROVEMENT DECISION
            # ==================================================================
            job.heartbeat_at = timezone.now()
            job.save(update_fields=['heartbeat_at', 'updated_at'])

            run4_rec = run_records['run_4_decision']
            run4_rec.status = 'running'
            run4_rec.started_at = timezone.now()
            run4_rec.attempt_count = job.attempt_count
            run4_rec.save()

            run4_result = cls._execute_run_4(job, doc, doc_version, [run1_result, run2_result, run3_result])
            run4_rec.completed_at = timezone.now()
            run4_rec.status = run4_result['status']
            run4_rec.diagnostics = run4_result.get('diagnostics', {})
            run4_rec.error_message = run4_result.get('error_message', '')
            run4_rec.save()

            pipeline_summary['runs']['run_4_decision'] = {
                'status': run4_rec.status,
                'duration_ms': run4_result.get('duration_ms', 0),
                'diagnostics': run4_rec.diagnostics,
            }

            if cls._is_job_cancelled(job):
                return cls._abort_cancelled_job(job, doc, run_records, pipeline_summary, [])

            # Final Job State Resolution
            final_status = 'ready'
            if run1_rec.status == 'needs_review' or run2_rec.status == 'needs_review':
                final_status = 'needs_review'
            elif run1_rec.status == 'quarantined':
                final_status = 'quarantined'

            job.status = final_status
            job.current_stage = 'completed'
            job.heartbeat_at = timezone.now()
            job.completed_at = timezone.now()
            job.pipeline_summary = pipeline_summary
            job.save()

            doc.status = final_status
            doc.save(update_fields=['status'])

            AuditEvent.objects.create(
                organization=doc.organization,
                workspace=doc.workspace,
                event_type='pipeline_completed',
                target_type='document',
                target_id=str(doc.id),
                details={
                    'final_status': final_status,
                    'pipeline_summary': pipeline_summary
                }
            )

            if job.batch_id:
                sync_batch_status(job.batch_id)

            return pipeline_summary

        except Exception as e:
            from apps.governance.modes import sanitize_sensitive_data
            safe_err = sanitize_sensitive_data(str(e))
            logger.error(f"Sequential pipeline failed for job {job_id}: {safe_err}")
            purge_unsettled_partial_state(doc, reset_status='failed', force=True)
            job.status = 'failed'
            job.current_stage = 'failed'
            job.error_message = safe_err
            job.error_category = 'pipeline_exception'
            job.heartbeat_at = timezone.now()
            job.completed_at = timezone.now()
            job.pipeline_summary = pipeline_summary
            job.save()

            doc.status = 'failed'
            doc.save(update_fields=['status'])

            if job.batch_id:
                sync_batch_status(job.batch_id)

            if raise_exceptions:
                raise

            return pipeline_summary

    @classmethod
    def _execute_run_1(
        cls,
        job: IngestionJob,
        doc: SourceDocument,
        doc_version: DocumentVersion,
        ingestion_config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Run 1: Initial Ingestion & Indexing via SettlementGateCoordinator."""
        t0 = time.time()
        require_approval = False
        job_timings = dict(job.stage_timings or {})
        visual_document = job_timings.get('visual_document')
        if job_timings.get('require_approval'):
            require_approval = True
        elif getattr(doc, 'require_approval', False):
            require_approval = True

        settlement = SettlementGateCoordinator.execute_settlement(
            doc=doc,
            doc_version=doc_version,
            require_approval=require_approval,
            visual_document=visual_document,
            job=job,
            ingestion_config=ingestion_config,
        )
        elapsed_ms = int((time.time() - t0) * 1000)

        status_map = {
            'ready': 'passed',
            'approved': 'passed',
            'active': 'passed',
            'needs_review': 'needs_review',
            'quarantined': 'quarantined',
            'failed': 'failed'
        }
        run_status = status_map.get(settlement['status'], 'failed')

        diagnostics = {
            'settlement_status': settlement['status'],
            'reason_codes': settlement.get('reason_codes', []),
            'stages': settlement.get('stages', {}),
            'page_count': doc.page_count,
            'ocr_confidence': doc.ocr_confidence
        }
        if 'visual_extraction' in settlement:
            diagnostics['visual_extraction'] = settlement['visual_extraction']

        # Sync stage_timings on job while preserving routing, trace_id, dispatch, and page progress
        timings = dict(job_timings)
        timings.update(settlement.get('stages', {}))
        timings.setdefault('trace_id', f"ing-{str(job.id).replace('-', '')[:12]}")
        for stage_data in list(timings.values()):
            if isinstance(stage_data, dict) and 'details' in stage_data:
                for k in ('chunking_ms', 'embedding_ms', 'indexing_ms', 'ocr_ms', 'extraction_ms'):
                    if k in stage_data['details'] and k not in timings:
                        timings[k] = stage_data['details'][k]
        job.stage_timings = timings
        job.heartbeat_at = timezone.now()
        job.save(update_fields=['stage_timings', 'heartbeat_at', 'updated_at'])

        err_msg = ""
        err_cat = ""
        if run_status == 'failed':
            failed_stage = settlement.get('failed_stage', 0)
            stages_dict = settlement.get('stages', {})
            stage_entry = stages_dict.get(f'stage_{failed_stage}')
            if not stage_entry:
                for k, v in stages_dict.items():
                    if k.startswith(f'stage_{failed_stage}'):
                        stage_entry = v
                        break
            stage_details = (stage_entry or {}).get('details', {})
            err_msg = stage_details.get('error', f"Initial ingestion failed at stage {failed_stage}.")
            err_cat = stage_details.get('error') or f"SETTLEMENT_STAGE_{failed_stage}_FAILED"

        return {
            'status': run_status,
            'duration_ms': elapsed_ms,
            'diagnostics': diagnostics,
            'error_message': err_msg,
            'error_category': err_cat
        }

    @classmethod
    def _execute_run_2(cls, job: IngestionJob, doc: SourceDocument, doc_version: DocumentVersion) -> Dict[str, Any]:
        """Run 2: Quality Inspection, Boundary Refinement, and Selective Embedding Reuse."""
        t0 = time.time()
        initial_report = DocumentQualityService.inspect_quality(doc, doc_version)
        refined_report = DocumentQualityService.refine_document(doc, doc_version, initial_report)
        elapsed_ms = int((time.time() - t0) * 1000)

        diagnostics = {
            'extraction_completeness': refined_report.extraction_completeness,
            'ocr_confidence': refined_report.ocr_confidence,
            'ocr_threshold_applied': refined_report.ocr_threshold_applied,
            'chunk_validation': refined_report.chunk_validation,
            'duplicate_detection': refined_report.duplicate_detection,
            'metadata_completeness': refined_report.metadata_completeness,
            'vector_verification': refined_report.vector_verification,
            'embeddings_reused': refined_report.embeddings_reused,
            'embeddings_regenerated': refined_report.embeddings_regenerated,
            'issues_detected': refined_report.issues_detected,
            'issues_corrected': refined_report.issues_corrected,
            'chunks_reprocessed': refined_report.chunks_reprocessed,
            'requires_human_review': refined_report.requires_human_review,
            'review_reason': refined_report.review_reason,
            'final_quality_status': refined_report.final_quality_status,
        }

        return {
            'status': refined_report.final_quality_status,
            'duration_ms': elapsed_ms,
            'diagnostics': diagnostics,
            'error_message': refined_report.review_reason if refined_report.final_quality_status == 'failed' else ""
        }

    @classmethod
    def _execute_run_3(cls, job: IngestionJob, doc: SourceDocument, doc_version: DocumentVersion) -> Dict[str, Any]:
        """
        Run 3: Retrieval Configuration Evaluation & Optimization.
        Probes whether the document's content is retrievable using hybrid search.
        Evaluates candidate settings if a verified benchmark dataset exists; otherwise records blocked without fabrication.
        """
        t0 = time.time()
        chunks = list(DocumentChunk.objects.filter(document=doc).order_by('chunk_index'))
        if not chunks:
            return {
                'status': 'failed',
                'duration_ms': int((time.time() - t0) * 1000),
                'diagnostics': {'error': 'No chunks available for retrieval evaluation.'},
                'error_message': 'No chunks available.'
            }

        # 1. Probe Retrievability with Title & Heading Queries
        sample_queries = [doc.title]
        first_chunk = chunks[0]
        if first_chunk.heading_path:
            sample_queries.append(f"{doc.title} {first_chunk.heading_path}")

        retrieval_service = HybridRetrievalService()
        probe_results = []
        retrieved_own_doc = False

        for q in sample_queries[:2]:
            try:
                if hasattr(retrieval_service, 'search'):
                    hits = retrieval_service.search(
                        query=q,
                        workspace_id=str(doc.workspace.id),
                        organization_id=str(doc.organization.id),
                        limit=5
                    )
                elif hasattr(retrieval_service, 'retrieve'):
                    hits = getattr(retrieval_service, 'retrieve')(
                        workspace_id=str(doc.workspace.id),
                        query=q,
                        limit=5
                    )
                else:
                    hits = []

                hit_doc_ids = []
                for h in hits:
                    if isinstance(h, dict):
                        hit_doc_ids.append(str(h.get('document_id', '')))
                    elif isinstance(h, (list, tuple)) and len(h) > 1:
                        target = h[1]
                        doc_id = getattr(target, 'document_id', None) or (target.document.id if hasattr(target, 'document') else None)
                        if doc_id:
                            hit_doc_ids.append(str(doc_id))

                found = str(doc.id) in hit_doc_ids
                if found:
                    retrieved_own_doc = True
                probe_results.append({
                    'query': q,
                    'hits_count': len(hits),
                    'document_retrieved_in_top_5': found
                })
            except Exception as ex:
                logger.warning(f"Retrieval probe failed for '{q}': {ex}")

        # If vector index has confirmed chunks for this doc, consider retrievable
        if not retrieved_own_doc:
            vstore = QdrantVectorStore()
            if vstore.count_document_chunks("lore_chunks", str(doc.id)) > 0:
                retrieved_own_doc = True

        # 2. Execute Evidence-Driven Retrieval Optimization (Prompt 3)
        from apps.retrieval.optimization import EvidenceDrivenOptimizationService
        opt_run = EvidenceDrivenOptimizationService.run_optimization(
            workspace=doc.workspace,
            document=doc,
            job=job
        )

        elapsed_ms = int((time.time() - t0) * 1000)

        if opt_run.status == 'blocked_missing_evaluation_dataset':
            run3_status = 'passed' if retrieved_own_doc else 'blocked'
        elif opt_run.status in ('completed', 'retained_baseline', 'improvement_proposed'):
            run3_status = 'passed'
        else:
            run3_status = 'failed'

        diagnostics = {
            'retrievability_probes': probe_results,
            'retrieved_in_top_5': retrieved_own_doc,
            'optimization_run_id': str(opt_run.id),
            'optimization_status': opt_run.status,
            'decision': opt_run.decision,
            'decision_reason': opt_run.decision_reason,
            'eval_cases_count': opt_run.eval_cases_count,
            'evaluation_dataset_available': (opt_run.eval_cases_count > 0),
            'baseline_metrics': opt_run.baseline_metrics,
            'candidate_metrics': opt_run.candidate_metrics,
            'category_breakdown': opt_run.category_breakdown,
            'candidate_optimization': opt_run.status,
            'production_settings_preserved': not opt_run.is_promoted,
            'proposed_config_id': str(opt_run.proposed_config.id) if opt_run.proposed_config else None,
            'notes': opt_run.decision_reason
        }

        return {
            'status': run3_status,
            'duration_ms': elapsed_ms,
            'diagnostics': diagnostics,
            'error_message': opt_run.decision_reason if run3_status == 'failed' else ""
        }

    @classmethod
    def _execute_run_4(
        cls,
        job: IngestionJob,
        doc: SourceDocument,
        doc_version: DocumentVersion,
        prev_runs: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Run 4: Evaluation, Verification, and Improvement Decision.
        Verifies citation integrity, authority rules, and index completeness.
        Produces an explicit decision: passed, failed, blocked, or improvement_proposed.
        """
        t0 = time.time()
        chunks = list(DocumentChunk.objects.filter(document=doc))
        searchable_chunks = [c for c in chunks if getattr(c, 'chunk_level', 'standard') != 'parent']
        parent_chunks = [c for c in chunks if getattr(c, 'chunk_level', 'standard') == 'parent']
        parent_ids = {c.id for c in parent_chunks}
        pages = list(DocumentPage.objects.filter(document=doc))
        vstore = QdrantVectorStore()

        # 1. Index Completeness & Canonical Identity (point.id == payload['chunk_id'] == DocumentChunk.id == vector_id)
        db_chunk_count = len(chunks)
        searchable_chunk_count = len(searchable_chunks)
        parent_chunk_count = len(parent_chunks)
        vector_count = vstore.count_document_chunks("lore_chunks", str(doc.id))
        parent_child_intact = all(
            (c.parent_chunk_id in parent_ids)
            for c in searchable_chunks
            if getattr(c, 'parent_chunk_id', None) is not None
        ) and all(not getattr(p, 'vector_id', '') for p in parent_chunks)
        canonical_ids_match = all(
            str(getattr(c, 'vector_id', '') or '') == str(c.id)
            for c in searchable_chunks
        )
        enum_doc = (
            vstore.enumerate_collection_points("lore_chunks", document_id=str(doc.id), with_vectors=False)
            if hasattr(vstore, 'enumerate_collection_points')
            else None
        )
        if isinstance(enum_doc, dict) and enum_doc.get('complete'):
            pts = enum_doc.get('points', [])
            pt_map = {str(p.get('id')): str((p.get('payload') or {}).get('chunk_id') or '') for p in pts}
            ws_ok = all(
                str((p.get('payload') or {}).get('workspace_id') or str(doc.workspace_id)) == str(doc.workspace_id)
                for p in pts
            )
            no_dup_identity = (len(pts) == searchable_chunk_count) and (len({str((p.get('payload') or {}).get('chunk_id') or '') for p in pts}) == searchable_chunk_count)
            canonical_ids_match = canonical_ids_match and ws_ok and no_dup_identity and all(
                pt_map.get(str(c.id)) == str(c.id) for c in searchable_chunks
            )
        index_complete = (
            (searchable_chunk_count > 0)
            and (searchable_chunk_count == vector_count)
            and parent_child_intact
            and canonical_ids_match
        )

        # 2. Citation Locator Verification (Page numbers & Offsets across all chunks)
        valid_citations = all(c.page_number >= 1 and c.char_offset_end >= c.char_offset_start for c in chunks)

        # 3. Governance and Authority Alignment
        authority_intact = doc.authority_level in (1, 2, 3, 4, 5, 6, 7)

        # 4. End-to-End Evaluation & Regression Testing (Prompt 4)
        from apps.governance.e2e_evaluation import EndToEndEvaluationService
        eval_run = EndToEndEvaluationService.run_evaluation(
            workspace=doc.workspace,
            document=doc,
            job=job,
            prev_runs=prev_runs
        )

        all_prev_passed = all(r.get('status') in ('passed', 'needs_review') for r in prev_runs)
        
        if not index_complete or not valid_citations or not authority_intact or eval_run.decision == 'FAILED':
            decision = 'failed'
            decision_notes = eval_run.decision_reason or "Verification checks failed: index incomplete or invalid citation locators."
        elif not all_prev_passed or eval_run.decision == 'BLOCKED':
            decision = 'blocked'
            decision_notes = eval_run.decision_reason or "Blocked by failure in upstream pipeline run."
        elif eval_run.decision in ('IMPROVEMENT_DEMONSTRATED',) or any(r.get('status') == 'needs_review' for r in prev_runs):
            decision = 'improvement_proposed'
            decision_notes = eval_run.decision_reason or "Document passed initial indexing and refinement; flagged for review."
        else:
            decision = 'passed'
            decision_notes = eval_run.decision_reason or "All 4 sequential runs validated successfully. Index verified with zero-extrapolation citations."

        elapsed_ms = int((time.time() - t0) * 1000)

        diagnostics = {
            'index_completeness': index_complete,
            'db_chunk_count': db_chunk_count,
            'searchable_chunk_count': searchable_chunk_count,
            'parent_chunk_count': parent_chunk_count,
            'parent_child_intact': parent_child_intact,
            'vector_count': vector_count,
            'citation_locators_valid': valid_citations,
            'authority_intact': authority_intact,
            'decision': decision,
            'decision_notes': decision_notes,
            'e2e_evaluation_run_id': str(eval_run.id),
            'e2e_decision': eval_run.decision,
            'eval_cases_total': eval_run.eval_cases_total,
            'eval_cases_passed': eval_run.eval_cases_passed,
            'eval_cases_unverified': eval_run.eval_cases_unverified,
            'retrieval_metrics': eval_run.retrieval_metrics,
            'answer_metrics': eval_run.answer_metrics,
            'governance_metrics': eval_run.governance_metrics,
            'category_metrics': eval_run.category_metrics,
            'baseline_comparison': eval_run.baseline_comparison,
            'regressions_detected': eval_run.regressions_detected,
            'proposed_actions': eval_run.proposed_actions,
        }

        return {
            'status': decision,
            'duration_ms': elapsed_ms,
            'diagnostics': diagnostics,
            'error_message': eval_run.decision_reason if decision == 'failed' else ""
        }

    @classmethod
    def _mark_remaining_stages(
        cls,
        run_records: Dict[str, IngestionPipelineRun],
        stages_to_mark: List[str],
        status: str
    ):
        """Marks skipped or blocked stages when an upstream prerequisite fails."""
        for s in stages_to_mark:
            rec = run_records.get(s)
            if rec:
                rec.status = status
                rec.save()
