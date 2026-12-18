from django.conf import settings
from django.utils import timezone
from rest_framework import serializers
from .models import IngestionBatch, IngestionJob, IngestionPipelineRun


class IngestionPipelineRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = IngestionPipelineRun
        fields = [
            'id', 'stage', 'status', 'attempt_count',
            'started_at', 'completed_at', 'diagnostics', 'error_message',
            'created_at', 'updated_at'
        ]


class IngestionJobSerializer(serializers.ModelSerializer):
    document_title = serializers.CharField(source='document.title', read_only=True)
    document_type = serializers.CharField(source='document.document_type', read_only=True)
    document_status = serializers.CharField(source='document.status', read_only=True)
    original_filename = serializers.CharField(source='document.original_filename', read_only=True)
    file_size = serializers.IntegerField(source='document.file_size', read_only=True)
    ocr_confidence = serializers.FloatField(source='document.ocr_confidence', read_only=True)
    pipeline_runs = IngestionPipelineRunSerializer(many=True, read_only=True)

    trace_id = serializers.SerializerMethodField()
    elapsed_seconds = serializers.SerializerMethodField()
    heartbeat_age_seconds = serializers.SerializerMethodField()
    is_stalled = serializers.SerializerMethodField()
    dispatch_status = serializers.SerializerMethodField()
    progress_stage = serializers.SerializerMethodField()
    processed_pages = serializers.SerializerMethodField()
    total_pages = serializers.SerializerMethodField()

    class Meta:
        model = IngestionJob
        fields = [
            'id', 'batch', 'document', 'document_title', 'document_type', 'document_status',
            'original_filename', 'file_size', 'ocr_confidence',
            'status', 'current_stage', 'progress_stage', 'workload_class', 'queue_name',
            'worker_id', 'heartbeat_at', 'heartbeat_age_seconds', 'is_stalled',
            'elapsed_seconds', 'trace_id', 'dispatch_status',
            'processed_pages', 'total_pages',
            'idempotency_key', 'is_cancellation_requested', 'cancelled_at',
            'stage_timings', 'pipeline_summary', 'pipeline_runs',
            'error_message', 'error_category', 'attempt_count', 'max_retries',
            'started_at', 'completed_at', 'created_at', 'updated_at'
        ]

    def get_trace_id(self, obj: IngestionJob) -> str:
        timings = obj.stage_timings if isinstance(obj.stage_timings, dict) else {}
        return str(timings.get('trace_id') or f"ing-{str(obj.id).replace('-', '')[:12]}")

    def get_elapsed_seconds(self, obj: IngestionJob) -> float:
        start = obj.started_at or obj.created_at
        if not start:
            return 0.0
        end = obj.completed_at or timezone.now()
        return max(0.0, round((end - start).total_seconds(), 2))

    def get_heartbeat_age_seconds(self, obj: IngestionJob) -> float | None:
        if obj.status in ('ready', 'failed', 'needs_review', 'quarantined', 'cancelled'):
            return None
        ref = obj.heartbeat_at or obj.started_at or obj.updated_at or obj.created_at
        if not ref:
            return None
        return max(0.0, round((timezone.now() - ref).total_seconds(), 2))

    def get_dispatch_status(self, obj: IngestionJob) -> str:
        timings = obj.stage_timings if isinstance(obj.stage_timings, dict) else {}
        disp = timings.get('dispatch')
        if isinstance(disp, dict) and disp.get('status'):
            return str(disp['status'])
        if obj.error_category == 'DISPATCH_FAILED':
            return 'dispatch_failed'
        if obj.status in ('ready', 'failed', 'needs_review', 'quarantined', 'cancelled'):
            return 'completed'
        if obj.started_at:
            return 'running'
        return 'dispatched'

    def get_is_stalled(self, obj: IngestionJob) -> bool:
        if obj.status in ('ready', 'failed', 'needs_review', 'quarantined', 'cancelled'):
            return False
        if self.get_dispatch_status(obj) == 'dispatch_failed':
            return True
        age = self.get_heartbeat_age_seconds(obj)
        if age is None:
            return False
        timeout = max(30, int(getattr(settings, 'INGESTION_STALE_JOB_TIMEOUT_SECONDS', 300)))
        return age > timeout

    def get_processed_pages(self, obj: IngestionJob) -> int:
        timings = obj.stage_timings if isinstance(obj.stage_timings, dict) else {}
        return int(timings.get('processed_pages') or 0)

    def get_total_pages(self, obj: IngestionJob) -> int:
        timings = obj.stage_timings if isinstance(obj.stage_timings, dict) else {}
        return int(timings.get('total_pages') or getattr(obj.document, 'page_count', 0) or 0)

    def get_progress_stage(self, obj: IngestionJob) -> str:
        if obj.status in ('ready', 'failed', 'cancelled', 'needs_review', 'quarantined'):
            return obj.status
        if obj.status == 'queued':
            if self.get_dispatch_status(obj) == 'dispatch_failed':
                return 'dispatch_failed'
            return 'queued'
        timings = obj.stage_timings if isinstance(obj.stage_timings, dict) else {}
        substage = str(timings.get('substage') or '').strip()
        if substage:
            return substage
        if obj.current_stage:
            return str(obj.current_stage)
        return str(obj.status)


class IngestionBatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = IngestionBatch
        fields = [
            'id', 'organization', 'workspace', 'created_by',
            'status', 'total_files', 'visual_jobs_count', 'lightweight_jobs_count',
            'completed_count', 'failed_count', 'needs_review_count',
            'quarantined_count', 'cancelled_count', 'skipped_duplicate_count',
            'max_concurrent_visual', 'max_concurrent_lightweight',
            'metadata', 'created_at', 'updated_at', 'completed_at',
        ]
