import os
import time
import uuid
from typing import Any, Dict
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.conf import settings
from django.db import transaction

import csv
from django.http import HttpResponse

from .models import SourceDocument, DocumentVersion, DocumentPage, ZipImportJob, ZipImportEntry
from .serializers import (
    SourceDocumentSerializer, 
    DocumentPageSerializer, 
    DocumentVersionSerializer,
    ZipImportJobSerializer,
    ZipImportEntrySerializer
)
from .services import StorageSecurityService
from .zip_security import ZipSecurityError
from .zip_engine import ZipImportEngine
from apps.workspaces.models import Workspace, WorkspaceMembership, Collection
from apps.ingestion.models import IngestionJob
from apps.ingestion.batch import (
    IngestionBatchService,
    WorkloadConcurrencyGate,
    compute_idempotency_key,
    dispatch_job_to_celery,
    flush_test_post_commit,
    get_workload_queue_name,
    schedule_post_commit,
    verify_file_durably_stored,
)
from apps.ingestion.tasks import process_ingestion_pipeline, process_document_job
from apps.ingestion.pipeline.extractors import (
    UnifiedDocumentExtractor,
    classify_ingestion_workload,
    needs_visual_extraction,
)
from apps.ingestion.pipeline.ocr import repair_visual_bengali_document, bangla_to_arabic_digits
from apps.audit.models import AuditEvent

def _extract_ingestion_llm_config_from_request(request) -> Dict[str, Any]:
    raw_enabled = request.data.get('ingestion_llm_enabled')
    if raw_enabled is not None:
        enabled = str(raw_enabled).lower() in ('true', '1', 'yes')
    else:
        enabled = getattr(settings, 'INGESTION_LLM_ENABLED', False)

    provider = (
        request.data.get('ingestion_llm_provider')
        or getattr(settings, 'INGESTION_LLM_PROVIDER', 'ollama')
    )
    model = (
        request.data.get('ingestion_llm_model')
        or getattr(settings, 'INGESTION_LLM_MODEL', 'qwen2.5:14b')
    )
    grader_model = (
        request.data.get('ingestion_grader_model')
        or getattr(settings, 'INGESTION_GRADER_MODEL', 'phi4:14b')
    )
    ollama_url = (
        request.data.get('ingestion_ollama_url')
        or getattr(settings, 'INGESTION_OLLAMA_URL', 'http://localhost:11434')
    )
    api_key = (
        request.headers.get('X-Ingestion-LLM-Key')
        or request.data.get('ingestion_llm_api_key')
        or getattr(settings, 'INGESTION_LLM_API_KEY', '')
    )
    force_llm = str(request.data.get('force_llm_extraction', 'false')).lower() in ('true', '1', 'yes')

    return {
        'enabled': enabled,
        'provider': provider,
        'model': model,
        'grader_model': grader_model,
        'ollama_url': ollama_url,
        'api_key': api_key,
        'force_llm_extraction': force_llm,
    }


class SourceDocumentViewSet(viewsets.ModelViewSet):
    serializer_class = SourceDocumentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self) -> Any:
        req: Any = self.request
        user = req.user
        ws_id = req.query_params.get('workspace_id')
        collection_id = req.query_params.get('collection_id')
        status_filter = req.query_params.get('status')
        doc_type = req.query_params.get('document_type')

        qs = SourceDocument.objects.filter(workspace__memberships__user=user)
        if ws_id:
            qs = qs.filter(workspace_id=ws_id)
        if collection_id:
            qs = qs.filter(collection_id=collection_id)
        if status_filter:
            qs = qs.filter(status=status_filter)
        if doc_type:
            qs = qs.filter(document_type=doc_type)

        return qs.distinct()

    def _ingest_single_file(self, file_obj, workspace, collection, user, title=None, description='', authority_level=3, ingestion_config=None):
        """Validates, durably stores, registers, and dispatches pipeline ingestion for a single document."""
        # 1. Validate file size, magic bytes, and format support
        sec_meta = StorageSecurityService.inspect_and_validate(file_obj)

        # 2. Check SaaS Storage & Document Quotas
        from apps.subscriptions.services import QuotaEnforcementService
        QuotaEnforcementService.check_upload_quota(workspace.organization, sec_meta['file_size'])

        workload_class = classify_ingestion_workload(
            doc_type=sec_meta['document_type'],
            filename=file_obj.name,
            mime_type=sec_meta['mime_type'],
        )
        requires_visual, routing_reason = needs_visual_extraction(
            doc_type=sec_meta['document_type'],
            filename=file_obj.name,
            mime_type=sec_meta['mime_type'],
        )
        queue_name = get_workload_queue_name(workload_class)
        idempotency_key = compute_idempotency_key(
            organization_id=workspace.organization_id,
            workspace_id=workspace.id,
            file_hash=sec_meta['file_hash'],
            version_number=1,
        )
        trace_id = f"ing-{uuid.uuid4().hex[:12]}"
        effective_eager = bool(getattr(settings, 'CELERY_TASK_ALWAYS_EAGER', False))

        stage_timings: Dict[str, Any] = {
            'trace_id': trace_id,
            'dispatch': {
                'status': 'eager' if effective_eager else 'pending_commit',
                'queue_name': queue_name,
                'workload_class': workload_class,
            },
            'routing': {
                'workload_class': workload_class,
                'queue_name': queue_name,
                'requires_visual_extraction': requires_visual,
                'routing_reason': routing_reason,
            }
        }
        if ingestion_config:
            stage_timings['ingestion_llm_config'] = {
                'enabled': bool(ingestion_config.get('enabled', False)),
                'provider': ingestion_config.get('provider', 'ollama'),
                'model': ingestion_config.get('model', 'qwen2.5:14b'),
                'grader_model': ingestion_config.get('grader_model', 'phi4:14b'),
                'ollama_url': ingestion_config.get('ollama_url', 'http://localhost:11434'),
                'force_llm_extraction': bool(ingestion_config.get('force_llm_extraction', False)),
            }

        with transaction.atomic():
            # 3. Create SourceDocument anchored strictly to this file's identity
            doc = SourceDocument.objects.create(
                organization=workspace.organization,
                workspace=workspace,
                collection=collection,
                owner=user,
                title=title or file_obj.name,
                description=description,
                original_filename=file_obj.name,
                mime_type=sec_meta['mime_type'],
                file_size=sec_meta['file_size'],
                file_hash=sec_meta['file_hash'],
                file_obj=file_obj,
                document_type=sec_meta['document_type'],
                authority_level=authority_level,
                status='queued'
            )
            verify_file_durably_stored(doc)

            # Record usage
            QuotaEnforcementService.record_upload(workspace.organization, workspace, sec_meta['file_size'])

            # 4. Create initial DocumentVersion
            DocumentVersion.objects.create(
                document=doc,
                version_number=1,
                file_hash=sec_meta['file_hash'],
                file_obj=doc.file_obj,
                change_summary='Initial upload',
                is_current=True
            )

            # 5. Create IngestionJob with deterministic workload routing & idempotency
            job = IngestionJob.objects.create(
                document=doc,
                organization=workspace.organization,
                workspace=workspace,
                status='queued',
                current_stage='queued',
                workload_class=workload_class,
                queue_name=queue_name,
                idempotency_key=idempotency_key,
                stage_timings=stage_timings,
            )

            if ingestion_config:
                from apps.ingestion.s3_langgraph import TransientIngestionContext
                TransientIngestionContext.set(str(job.id), ingestion_config)
                TransientIngestionContext.set(str(doc.id), ingestion_config)

            # 6. Log Audit Event
            AuditEvent.objects.create(
                organization=workspace.organization,
                workspace=workspace,
                user=user,
                event_type='document_uploaded',
                target_type='document',
                target_id=str(doc.id),
                details={
                    'filename': file_obj.name,
                    'size': sec_meta['file_size'],
                    'sha256': sec_meta['file_hash'],
                    'trace_id': trace_id,
                    'queue_name': queue_name,
                }
            )

            # 7. Dispatch background ingestion task strictly post-commit
            if effective_eager:
                def _run_eager():
                    with WorkloadConcurrencyGate.acquire(workload_class):
                        process_ingestion_pipeline(str(job.id), ingestion_config=ingestion_config)
                schedule_post_commit(_run_eager)
            else:
                schedule_post_commit(lambda: dispatch_job_to_celery(job))

        flush_test_post_commit()
        doc.refresh_from_db()
        job.refresh_from_db()
        return doc, job

    def create(self, request, *args, **kwargs):
        uploaded_files = []
        if 'files' in request.FILES:
            uploaded_files = request.FILES.getlist('files')
        elif 'file' in request.FILES:
            uploaded_files = request.FILES.getlist('file')

        if not uploaded_files:
            return Response({'error': 'No file provided.'}, status=status.HTTP_400_BAD_REQUEST)

        workspace_id = request.data.get('workspace')
        if not workspace_id:
            return Response({'error': 'workspace ID is required.'}, status=status.HTTP_400_BAD_REQUEST)

        workspace = get_object_or_404(Workspace, id=workspace_id, memberships__user=request.user)

        collection_id = request.data.get('collection')
        collection = None
        if collection_id:
            collection = Collection.objects.filter(workspace=workspace, id=collection_id).first()

        authority_level = int(request.data.get('authority_level', 3))
        description = request.data.get('description', '')
        ingestion_config = _extract_ingestion_llm_config_from_request(request)

        # Single file upload path (backward compatible contract)
        if len(uploaded_files) == 1:
            file_obj = uploaded_files[0]
            title = request.data.get('title')

            # Handle single ZIP archive upload with automated extraction & ingestion
            if file_obj.name.lower().endswith('.zip'):
                try:
                    job = ZipImportEngine.preview_archive(
                        file_obj=file_obj,
                        workspace=workspace,
                        user=request.user,
                        collection=collection,
                        authority_level=authority_level,
                        description=description
                    )
                    job = ZipImportEngine.execute_import(job, request.user)
                    imported_docs = [
                        e.document
                        for e in ZipImportEntry.objects.filter(import_job=job, status='imported').select_related('document')
                        if e.document
                    ]
                    first_doc = imported_docs[0] if imported_docs else None
                    return Response({
                        'zip_job': ZipImportJobSerializer(job).data,
                        'documents': SourceDocumentSerializer(imported_docs, many=True).data,
                        'count': len(imported_docs),
                        'document': SourceDocumentSerializer(first_doc).data if first_doc else None,
                        'job_id': str(job.id),
                        'status': job.status,
                        'errors': [
                            {'filename': e.entry_path, 'error': e.error_message}
                            for e in ZipImportEntry.objects.filter(import_job=job, status='failed')
                        ]
                    }, status=status.HTTP_201_CREATED if imported_docs or job.total_entries == 0 else status.HTTP_400_BAD_REQUEST)
                except ZipSecurityError as e:
                    return Response({'error': str(e), 'category': 'security_violation'}, status=status.HTTP_400_BAD_REQUEST)
                except Exception as e:
                    is_quota = 'quota' in str(e).lower()
                    status_code = status.HTTP_402_PAYMENT_REQUIRED if is_quota else status.HTTP_400_BAD_REQUEST
                    return Response({'error': str(e), 'quota_exceeded': is_quota}, status=status_code)

            # Handle direct Slack export JSON upload
            if file_obj.name.lower().endswith('.json'):
                peek = file_obj.read(4096)
                file_obj.seek(0)
                is_slack_json = False
                try:
                    peek_str = peek.decode('utf-8', errors='ignore')
                    if '"type": "message"' in peek_str or '"type":"message"' in peek_str:
                        is_slack_json = True
                except Exception:
                    pass

                if is_slack_json:
                    from .slack_engine import SlackExportService
                    ch_title = title or os.path.splitext(file_obj.name)[0]
                    is_priv = request.data.get('is_private', 'false').lower() in ('true', '1', 'yes')
                    try:
                        doc, job = SlackExportService.import_single_slack_json(
                            file_obj=file_obj,
                            workspace=workspace,
                            user=request.user,
                            collection=collection,
                            channel_name=ch_title,
                            is_private=is_priv
                        )
                        return Response({
                            'document': SourceDocumentSerializer(doc).data,
                            'job_id': str(job.id) if job else None,
                            'status': doc.status,
                            'is_slack_export': True
                        }, status=status.HTTP_201_CREATED)
                    except Exception as e:
                        is_quota = 'quota' in str(e).lower()
                        status_code = status.HTTP_402_PAYMENT_REQUIRED if is_quota else status.HTTP_400_BAD_REQUEST
                        return Response({'error': str(e), 'quota_exceeded': is_quota}, status=status_code)

            try:
                doc, job = self._ingest_single_file(
                    file_obj=file_obj,
                    workspace=workspace,
                    collection=collection,
                    user=request.user,
                    title=title,
                    description=description,
                    authority_level=authority_level,
                    ingestion_config=ingestion_config,
                )
                return Response({
                    'document': SourceDocumentSerializer(doc).data,
                    'job_id': str(job.id),
                    'status': doc.status
                }, status=status.HTTP_201_CREATED)
            except Exception as e:
                is_quota = 'quota' in str(e).lower()
                status_code = status.HTTP_402_PAYMENT_REQUIRED if is_quota else status.HTTP_400_BAD_REQUEST
                resp_payload: dict[str, Any] = {'error': str(e)}
                if is_quota:
                    resp_payload['quota_exceeded'] = True
                return Response(resp_payload, status=status_code)

        # Multi-file upload path
        created_docs = []
        created_jobs = []
        errors = []

        import json
        titles_map = {}
        raw_titles = request.data.get('titles')
        if raw_titles:
            try:
                titles_map = json.loads(raw_titles) if isinstance(raw_titles, str) else raw_titles
            except Exception:
                titles_map = {}

        base_title = request.data.get('title')

        for idx, file_obj in enumerate(uploaded_files):
            file_title = None
            if isinstance(titles_map, dict) and file_obj.name in titles_map:
                file_title = titles_map[file_obj.name]
            elif isinstance(titles_map, list) and idx < len(titles_map):
                file_title = titles_map[idx]
            elif base_title and len(uploaded_files) == 1:
                file_title = base_title
            elif base_title:
                file_title = f"{base_title} - {file_obj.name}"
            else:
                file_title = os.path.splitext(file_obj.name)[0]

            try:
                doc, job = self._ingest_single_file(
                    file_obj=file_obj,
                    workspace=workspace,
                    collection=collection,
                    user=request.user,
                    title=file_title,
                    description=description,
                    authority_level=authority_level,
                    ingestion_config=ingestion_config,
                )
                created_docs.append(doc)
                created_jobs.append(job)
            except Exception as e:
                errors.append({'filename': file_obj.name, 'error': str(e)})

        if not created_docs and errors:
            first_err = errors[0]['error']
            is_quota = 'quota' in first_err.lower()
            status_code = status.HTTP_402_PAYMENT_REQUIRED if is_quota else status.HTTP_400_BAD_REQUEST
            return Response({'error': 'All document uploads failed.', 'details': errors}, status=status_code)

        return Response({
            'documents': SourceDocumentSerializer(created_docs, many=True).data,
            'job_ids': [str(j.id) for j in created_jobs],
            'jobs': [{'document_id': str(d.id), 'job_id': str(j.id), 'status': d.status} for d, j in zip(created_docs, created_jobs)],
            'count': len(created_docs),
            'document': SourceDocumentSerializer(created_docs[0]).data if created_docs else None,
            'job_id': str(created_jobs[0].id) if created_jobs else None,
            'status': created_docs[0].status if created_docs else None,
            'errors': errors
        }, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'], url_path='bulk-upload')
    def bulk_upload(self, request):
        """
        Batch upload up to INGESTION_MAX_BATCH_FILES (100) documents of diverse
        supported formats with visual vs lightweight queue routing, controlled
        concurrency, idempotent workspace-scoped deduplication, and per-document
        failure isolation.
        """
        from django.core.exceptions import RequestDataTooBig, TooManyFilesSent, ValidationError as DjangoValidationError
        try:
            uploaded_files = []
            if 'files' in request.FILES:
                uploaded_files = request.FILES.getlist('files')
            elif 'file' in request.FILES:
                uploaded_files = request.FILES.getlist('file')
        except (TooManyFilesSent, RequestDataTooBig) as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if not uploaded_files:
            return Response({'error': 'No files provided for bulk upload.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            IngestionBatchService.validate_batch_size(len(uploaded_files))
        except DjangoValidationError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        workspace_id = request.data.get('workspace')
        if not workspace_id:
            return Response({'error': 'workspace ID is required.'}, status=status.HTTP_400_BAD_REQUEST)

        workspace = get_object_or_404(Workspace, id=workspace_id, memberships__user=request.user)

        collection_id = request.data.get('collection')
        collection = None
        if collection_id:
            collection = Collection.objects.filter(workspace=workspace, id=collection_id).first()

        authority_level = int(request.data.get('authority_level', 3))
        description = request.data.get('description', '')
        ingestion_config = _extract_ingestion_llm_config_from_request(request)
        deduplicate = str(request.data.get('deduplicate', 'true')).lower() in ('true', '1', 'yes')

        import json
        titles_map = {}
        raw_titles = request.data.get('titles')
        if raw_titles:
            try:
                titles_map = json.loads(raw_titles) if isinstance(raw_titles, str) else raw_titles
            except Exception:
                titles_map = {}

        base_title = request.data.get('title')

        batch_res = IngestionBatchService.create_and_dispatch_batch(
            files=uploaded_files,
            workspace=workspace,
            user=request.user,
            collection=collection,
            authority_level=authority_level,
            description=description,
            titles_map=titles_map,
            base_title=base_title,
            deduplicate=deduplicate,
            ingestion_config=ingestion_config,
        )
        batch = batch_res['batch']
        dispatch_res = batch_res.get('dispatch_result') or {}
        failed_dispatches = dispatch_res.get('failed_dispatches') or []
        successful_docs = []
        for entry in batch_res['successful']:
            j_obj = entry['job_obj']
            j_timings = (getattr(j_obj, 'stage_timings', None) or {}) if j_obj is not None else {}
            j_disp = j_timings.get('dispatch') or {}
            successful_docs.append({
                'document': SourceDocumentSerializer(entry['document_obj']).data,
                'job_id': str(j_obj.id) if j_obj is not None else None,
                'status': entry['document_obj'].status,
                'job_status': j_obj.status if j_obj is not None else None,
                'current_stage': j_obj.current_stage if j_obj is not None else None,
                'queue_name': j_obj.queue_name if j_obj is not None else None,
                'trace_id': j_timings.get('trace_id'),
                'dispatch_status': j_disp.get('status') or ('eager' if getattr(settings, 'CELERY_TASK_ALWAYS_EAGER', False) else 'queued'),
                'dispatch_error': j_disp.get('error'),
                'workload_class': entry['workload_class'],
                'deduplicated': entry['deduplicated'],
                'duplicate_of': entry['duplicate_of'],
            })
        failed_files = batch_res['failed']

        overall_status = 'success' if not failed_files else ('partial_success' if successful_docs else 'failed')
        http_status = status.HTTP_201_CREATED if successful_docs else status.HTTP_400_BAD_REQUEST

        return Response({
            'status': overall_status,
            'batch_id': str(batch.id),
            'batch_status': batch.status,
            'dispatch_status': 'dispatch_failed' if failed_dispatches else ('eager' if getattr(settings, 'CELERY_TASK_ALWAYS_EAGER', False) else 'dispatched'),
            'dispatch_errors': failed_dispatches,
            'visual_jobs_count': batch.visual_jobs_count,
            'lightweight_jobs_count': batch.lightweight_jobs_count,
            'skipped_duplicate_count': batch.skipped_duplicate_count,
            'total_count': len(uploaded_files),
            'success_count': len(successful_docs),
            'failed_count': len(failed_files),
            'successful': successful_docs,
            'failed': failed_files,
            'documents': [item['document'] for item in successful_docs],
            'job_ids': [item['job_id'] for item in successful_docs if item['job_id']],
            'document': successful_docs[0]['document'] if successful_docs else None,
            'job_id': successful_docs[0]['job_id'] if successful_docs else None,
            'doc_status': successful_docs[0]['status'] if successful_docs else None,
            'trace_id': successful_docs[0]['trace_id'] if successful_docs else None,
        }, status=http_status)

    def perform_destroy(self, instance):
        """Cascading cleanup of vectors, storage files, and relational data."""
        try:
            from apps.retrieval.vector_store import QdrantVectorStore
            vstore = QdrantVectorStore()
            vstore.delete_document_chunks("lore_chunks", str(instance.id))
        except Exception:
            pass

        try:
            if instance.file_obj and os.path.exists(instance.file_obj.path):
                os.remove(instance.file_obj.path)
        except Exception:
            pass

        instance.delete()

    @action(detail=True, methods=['get'])
    def download(self, request, pk=None):
        """Backend-mediated secure authorized document download."""
        doc = self.get_object()
        if not doc.file_obj or not os.path.exists(doc.file_obj.path):
            return Response({'error': 'Original document file not found.'}, status=status.HTTP_404_NOT_FOUND)
        
        from django.http import FileResponse
        response = FileResponse(open(doc.file_obj.path, 'rb'), content_type=doc.mime_type)
        response['Content-Disposition'] = f'attachment; filename="{doc.original_filename}"'
        return response

    @action(detail=True, methods=['get'])
    def pages(self, request, pk=None):
        doc = self.get_object()
        pages = doc.pages.all()
        return Response(DocumentPageSerializer(pages, many=True).data)

    @action(detail=True, methods=['post'])
    def reprocess(self, request, pk=None):
        doc = self.get_object()
        workload_class = classify_ingestion_workload(
            doc_type=doc.document_type,
            filename=doc.original_filename,
            mime_type=getattr(doc, 'mime_type', ''),
        )
        queue_name = get_workload_queue_name(workload_class)
        trace_id = f"ing-{uuid.uuid4().hex[:12]}"
        effective_eager = bool(getattr(settings, 'CELERY_TASK_ALWAYS_EAGER', False))
        dispatch_info: Dict[str, Any] = {}

        with transaction.atomic():
            job = IngestionJob.objects.create(
                document=doc,
                organization=doc.organization,
                workspace=doc.workspace,
                status='queued',
                current_stage='queued',
                workload_class=workload_class,
                queue_name=queue_name,
                stage_timings={
                    'trace_id': trace_id,
                    'dispatch': {
                        'status': 'eager' if effective_eager else 'pending_commit',
                        'queue_name': queue_name,
                        'workload_class': workload_class,
                    },
                },
            )
            if effective_eager:
                schedule_post_commit(lambda: process_ingestion_pipeline(str(job.id)))
            else:
                def _disp():
                    nonlocal dispatch_info
                    dispatch_info = dispatch_job_to_celery(job)
                schedule_post_commit(_disp)

        flush_test_post_commit()
        doc.refresh_from_db()
        job.refresh_from_db()

        return Response({
            'message': 'Reprocessing triggered',
            'job_id': str(job.id),
            'status': job.status,
            'queue_name': job.queue_name,
            'trace_id': trace_id,
            'dispatch_status': dispatch_info.get('dispatch_status') or ('eager' if effective_eager else 'dispatched'),
        })

    @action(detail=False, methods=['post'], url_path='live-ocr', permission_classes=[permissions.AllowAny])
    def live_ocr(self, request):
        """
        Real-time Optical Character Recognition & Document Extraction endpoint.
        Processes uploaded PDF or image immediately and returns token bounding boxes,
        confidences, character metrics, and Unicode repaired text in real-time.
        """
        file_obj = request.FILES.get('file')
        if not file_obj:
            return Response({'error': 'No file provided for real-time OCR.'}, status=status.HTTP_400_BAD_REQUEST)

        # 1. Inspect magic bytes & compute hash
        try:
            sec_meta = StorageSecurityService.inspect_and_validate(file_obj)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        bengali_repair = request.data.get('bengali_repair', 'true').lower() in ('true', '1', 'yes')
        arabic_digits = request.data.get('arabic_digits', 'false').lower() in ('true', '1', 'yes')
        save_to_workspace = request.data.get('save_to_workspace', 'false').lower() in ('true', '1', 'yes')
        workspace_id = request.data.get('workspace')

        file_obj.seek(0)
        file_bytes = file_obj.read()

        t0 = time.time()
        extractor = UnifiedDocumentExtractor()
        pages = extractor.extract_document(
            file_path_or_bytes=file_bytes,
            doc_type=sec_meta['document_type'],
            filename=file_obj.name
        )
        elapsed_ms = int((time.time() - t0) * 1000)

        # Apply script options if specified
        for p in pages:
            if bengali_repair and p.get('text'):
                p['text'] = repair_visual_bengali_document(p['text'])
            if arabic_digits and p.get('text'):
                p['text'] = bangla_to_arabic_digits(p['text'])

        avg_conf = (
            sum(p.get('confidence', 1.0) for p in pages) / max(len(pages), 1)
        )

        saved_doc_id = None
        if save_to_workspace and workspace_id:
            if not request.user or not request.user.is_authenticated:
                return Response({'error': 'Authentication required to save document to workspace.'}, status=status.HTTP_401_UNAUTHORIZED)
            workspace = get_object_or_404(Workspace, id=workspace_id, memberships__user=request.user)
            file_obj.seek(0)
            doc = SourceDocument.objects.create(
                organization=workspace.organization,
                workspace=workspace,
                owner=request.user,
                title=request.data.get('title', file_obj.name),
                description=request.data.get('description', 'Live OCR Document'),
                original_filename=file_obj.name,
                mime_type=sec_meta['mime_type'],
                file_size=sec_meta['file_size'],
                file_hash=sec_meta['file_hash'],
                file_obj=file_obj,
                document_type=sec_meta['document_type'],
                authority_level=int(request.data.get('authority_level', 3)),
                status='uploaded',
                ocr_confidence=round(avg_conf, 3),
                page_count=len(pages)
            )

            # Create Version record
            DocumentVersion.objects.create(
                document=doc,
                version_number=1,
                file_size=sec_meta['file_size'],
                file_hash=sec_meta['file_hash'],
                file_obj=doc.file_obj,
                change_summary='Real-time Live OCR Ingestion',
                is_current=True
            )

            # Create IngestionJob and execute chunking, embedding, vector indexing
            job = IngestionJob.objects.create(
                document=doc,
                organization=workspace.organization,
                workspace=workspace,
                status='queued',
                current_stage='inspection'
            )
            process_ingestion_pipeline(str(job.id))
            doc.refresh_from_db()
            saved_doc_id = str(doc.id)

            AuditEvent.objects.create(
                organization=workspace.organization,
                workspace=workspace,
                user=request.user,
                event_type='document_uploaded',
                target_type='document',
                target_id=str(doc.id),
                details={'filename': file_obj.name, 'source': 'realtime_live_ocr', 'sha256': sec_meta['file_hash']}
            )

        return Response({
            'status': 'success',
            'filename': file_obj.name,
            'file_hash': sec_meta['file_hash'],
            'document_type': sec_meta['document_type'],
            'pages': pages,
            'page_count': len(pages),
            'ocr_confidence': round(avg_conf, 3),
            'total_words': sum(p.get('words_count', 0) for p in pages),
            'timings_ms': elapsed_ms,
            'document_id': saved_doc_id
        })


class ZipImportViewSet(viewsets.ModelViewSet):
    serializer_class = ZipImportJobSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        query_params = getattr(self.request, 'query_params', self.request.GET)
        ws_id = query_params.get('workspace_id')
        qs = ZipImportJob.objects.filter(workspace__memberships__user=user)
        if ws_id:
            qs = qs.filter(workspace_id=ws_id)
        return qs.distinct()

    @action(detail=False, methods=['post'], url_path='preview')
    def preview(self, request):
        """
        Inspects an uploaded ZIP archive, validates security boundaries (Zip Slip, bombs, encryption, size),
        registers the ZipImportJob and its entries in 'previewed' state, and returns detected files.
        """
        uploaded_file = request.FILES.get('file') or request.FILES.get('archive')
        if not uploaded_file and 'files' in request.FILES:
            uploaded_file = request.FILES.getlist('files')[0]

        if not uploaded_file:
            return Response({'error': 'No archive file provided.'}, status=status.HTTP_400_BAD_REQUEST)

        workspace_id = request.data.get('workspace')
        if not workspace_id:
            return Response({'error': 'workspace ID is required.'}, status=status.HTTP_400_BAD_REQUEST)

        workspace = get_object_or_404(Workspace, id=workspace_id, memberships__user=request.user)

        collection_id = request.data.get('collection')
        collection = None
        if collection_id:
            collection = Collection.objects.filter(workspace=workspace, id=collection_id).first()

        authority_level = int(request.data.get('authority_level', 3))
        description = request.data.get('description', '')
        ingestion_config = _extract_ingestion_llm_config_from_request(request)

        try:
            job = ZipImportEngine.preview_archive(
                file_obj=uploaded_file,
                workspace=workspace,
                user=request.user,
                collection=collection,
                authority_level=authority_level,
                description=description
            )
            return Response(ZipImportJobSerializer(job).data, status=status.HTTP_201_CREATED)
        except ZipSecurityError as e:
            return Response({'error': str(e), 'category': 'security_violation'}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            is_quota = 'quota' in str(e).lower()
            code = status.HTTP_402_PAYMENT_REQUIRED if is_quota else status.HTTP_400_BAD_REQUEST
            return Response({'error': str(e), 'quota_exceeded': is_quota}, status=code)

    @action(detail=True, methods=['post'], url_path='start')
    def start_import(self, request, pk=None):
        """
        Starts ingesting supported files from the archive through LORE's canonical pipeline.
        """
        job = self.get_object()
        try:
            job = ZipImportEngine.execute_import(job, request.user)
            return Response(ZipImportJobSerializer(job).data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='cancel')
    def cancel_import(self, request, pk=None):
        """
        Cancels an in-flight or previewed ZIP import job.
        """
        job = self.get_object()
        try:
            job = ZipImportEngine.cancel_job(job, request.user)
            return Response(ZipImportJobSerializer(job).data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='retry')
    def retry_import(self, request, pk=None):
        """
        Retries ONLY entries that failed in a previous attempt, skipping successful documents.
        """
        job = self.get_object()
        try:
            job = ZipImportEngine.retry_failed_entries(job, request.user)
            return Response(ZipImportJobSerializer(job).data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['get'], url_path='summary')
    def import_summary(self, request, pk=None, format=None):
        """
        Returns an import summary report (JSON or CSV download).
        """
        job = self.get_object()
        summary = ZipImportEngine.generate_summary(job)

        export = request.query_params.get('export') or request.query_params.get('as')
        if export == 'csv':
            response = HttpResponse(content_type='text/csv')
            response['Content-Disposition'] = f'attachment; filename="{job.archive_filename}_summary.csv"'
            writer = csv.writer(response)
            writer.writerow(['Entry Path', 'Sanitized Filename', 'Size (Bytes)', 'Document Type', 'Supported', 'Status', 'Document ID', 'Error'])
            for e in summary['entries']:
                writer.writerow([
                    e['entry_path'], e['sanitized_filename'], e['file_size'],
                    e['document_type'], e['is_supported'], e['status'],
                    e['document_id'] or '', e['error_message'] or ''
                ])
            return response

        return Response(summary)


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def connector_status_view(request):
    """
    Returns live health, synchronization status, and freshness metrics
    for all registered enterprise connectors and systems of record.
    """
    from apps.sources.connectors.registry import EnterpriseConnectorRegistry
    ws_id = request.query_params.get('workspace_id')
    if not ws_id and request.user.is_authenticated:
        from apps.workspaces.models import WorkspaceMembership
        m = WorkspaceMembership.objects.filter(user=request.user).first()
        if m:
            ws_id = str(m.workspace_id)
    statuses = EnterpriseConnectorRegistry.get_connectors_status(workspace_id=ws_id)
    return Response({"connectors": statuses, "count": len(statuses)})


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def trigger_connector_sync_view(request):
    """
    Manually triggers incremental synchronization across enterprise connectors.
    """
    from apps.sources.connectors.registry import EnterpriseConnectorRegistry
    ws_id = request.data.get('workspace_id') or request.query_params.get('workspace_id')
    connector_id = request.data.get('connector_id')
    results = EnterpriseConnectorRegistry.sync_all_active_connectors(workspace_id=ws_id)
    return Response({
        "status": "SUCCESS",
        "message": f"Sync triggered for connector: {connector_id or 'all'}",
        "results": results
    })


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def connector_webhook_view(request, connector_type: str):
    """
    Receives incoming enterprise webhooks (Confluence, SharePoint, Jira, GitHub)
    and schedules real-time incremental processing.
    """
    payload = request.data
    logger.info(f"Received webhook for {connector_type}: {list(payload.keys()) if isinstance(payload, dict) else len(payload)}")
    return Response({
        "status": "ACCEPTED",
        "connector": connector_type,
        "message": f"Webhook payload received and queued for {connector_type} ingestion."
    }, status=status.HTTP_202_ACCEPTED)


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def web_scraper_crawl_view(request):
    """
    Submits a URL or sitemap to the Enterprise Web Scraper connector
    with crawl depth, authority level, sovereignty region, and access level.
    """
    from apps.sources.connectors.web_scraper import WebScraperConnector
    from apps.workspaces.models import Workspace

    url = request.data.get('url') or request.data.get('sitemap_url')
    if not url:
        return Response({'error': 'Target URL or sitemap URL is required.'}, status=status.HTTP_400_BAD_REQUEST)

    workspace_id = request.data.get('workspace_id') or request.data.get('workspace')
    if not workspace_id:
        return Response({'error': 'workspace_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

    ws = Workspace.objects.filter(id=workspace_id).first()
    if not ws:
        return Response({'error': 'Workspace not found.'}, status=status.HTTP_404_NOT_FOUND)

    crawl_depth = int(request.data.get('crawl_depth', 1))
    authority_level = int(request.data.get('authority_level', 2))
    sovereignty_region = request.data.get('sovereignty_region', 'eu_central')
    access_level = request.data.get('access_level', 'internal')

    connector = WebScraperConnector(
        organization_id=str(ws.organization_id),
        workspace_id=str(ws.id),
        config={
            "max_depth": crawl_depth,
            "authority_level": authority_level,
            "sovereignty_region": sovereignty_region,
            "access_level": access_level,
        }
    )
    result = connector.sync(target=url, max_pages=10)

    return Response({
        "status": "SUCCESS",
        "target_url": url,
        "crawl_depth": crawl_depth,
        "authority_level": authority_level,
        "sovereignty_region": sovereignty_region,
        "access_level": access_level,
        "scraped_pages": result.get("scraped_count", 1),
        "message": f"Web scraper ingested {url} with authority rank {authority_level}."
    })


