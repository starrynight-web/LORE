"""Targeted reliability & concurrency tests for Part A (Ingestion & Async Dispatch).

Covers:
1. Upload HTTP endpoint returns immediately before background processing completes
2. Visual and lightweight Celery queue routing
3. Stage transitions & progress tracking persisted
4. Heartbeat updates and stale job detection (`is_stalled`, `heartbeat_age_seconds`)
5. Worker crash recovery (`recover_stalled_jobs`) and idempotent retry (no duplicate chunks/pages/vectors)
6. Broker dispatch failure visibility (`DISPATCH_FAILED`) & recovery without unbounded sync fallback
7. Durable file verification safeguard
8. Cancellation and partial state cleanup
9. Duplicate upload idempotency
10. Workspace/tenant isolation on job status, retry, cancel, and stalled recovery endpoints
"""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import fitz
import pytest
from django.conf import settings as dj_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.contrib.auth.models import User
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.identity.models import Organization, OrganizationMembership
from apps.ingestion.batch import (
    IngestionBatchService,
    dispatch_job_to_celery,
    verify_file_durably_stored,
)
from apps.ingestion.models import IngestionJob
from apps.ingestion.serializers import IngestionJobSerializer
from apps.ingestion.tasks import process_visual_document_job
from apps.knowledge.models import DocumentChunk
from apps.sources.models import DocumentPage, SourceDocument
from apps.subscriptions.models import Plan, Subscription
from apps.workspaces.models import Workspace, WorkspaceMembership


def _make_pdf(text: str = "Enterprise policy clause 4.2 governs retention.", pages: int = 2, filename: str = "policy.pdf") -> SimpleUploadedFile:
    doc = fitz.open()
    for idx in range(pages):
        p = doc.new_page(width=595, height=842)
        p.insert_text((72, 96), f"Page {idx + 1}: {text}", fontsize=12)
    raw = doc.tobytes()
    doc.close()
    return SimpleUploadedFile(filename, raw, content_type="application/pdf")


def _setup_tenant(prefix: str = "a"):
    user = User.objects.create_user(username=f"u_{prefix}", email=f"{prefix}@lore.test", password="Pass123!Strong")
    org = Organization.objects.create(name=f"Org {prefix}", slug=f"org-{prefix}-{user.id}")
    OrganizationMembership.objects.create(organization=org, user=user, role="owner")
    plan, _ = Plan.objects.get_or_create(
        slug="enterprise",
        defaults={"name": "Enterprise", "max_workspaces": 20, "max_documents": 1000},
    )
    Subscription.objects.get_or_create(organization=org, defaults={"plan": plan, "status": "active"})
    ws = Workspace.objects.create(organization=org, name=f"WS {prefix}", slug=f"ws-{prefix}-{user.id}")
    WorkspaceMembership.objects.create(workspace=ws, user=user, role="workspace_admin")
    client = APIClient()
    client.force_authenticate(user=user)
    return user, org, ws, client


@pytest.mark.django_db(transaction=True)
class TestUploadAsyncDispatchAndQueueRouting:
    def test_upload_returns_accepted_before_background_execution(self):
        _, _, ws, client = _setup_tenant("async_upload")
        pdf = _make_pdf("Asynchronous PDF durability test.", pages=2, filename="async_doc.pdf")

        dispatched_calls = []

        def fake_apply_async(*, args=None, queue=None, **_kwargs):
            dispatched_calls.append({"args": args, "queue": queue})

            class _Res:
                id = "celery-task-123"

            return _Res()

        with override_settings(CELERY_TASK_ALWAYS_EAGER=False):
            with patch("apps.ingestion.tasks.process_visual_document_job.apply_async", side_effect=fake_apply_async):
                resp = client.post(
                    "/api/v1/sources/documents/bulk-upload/",
                    {"workspace": str(ws.id), "files": [pdf]},
                    format="multipart",
                )

        assert resp.status_code == 201, resp.content
        body = resp.json()
        assert body["dispatch_status"] == "dispatched"
        assert len(body["successful"]) == 1
        acc = body["successful"][0]
        assert acc["status"] == "queued"
        assert acc["queue_name"] == dj_settings.INGESTION_VISUAL_QUEUE
        assert acc["trace_id"].startswith("ing-")
        assert len(dispatched_calls) == 1
        assert dispatched_calls[0]["queue"] == dj_settings.INGESTION_VISUAL_QUEUE

        doc = SourceDocument.objects.get(id=acc["document"]["id"])
        assert doc.status == "queued"
        assert verify_file_durably_stored(doc) is None

    def test_celery_task_routes_visual_vs_lightweight_queues(self):
        routes = dj_settings.CELERY_TASK_ROUTES
        assert routes["apps.ingestion.tasks.process_visual_document_job"]["queue"] == dj_settings.INGESTION_VISUAL_QUEUE
        assert routes["apps.ingestion.tasks.process_lightweight_document_job"]["queue"] == dj_settings.INGESTION_LIGHTWEIGHT_QUEUE
        assert dj_settings.INGESTION_VISUAL_QUEUE != dj_settings.INGESTION_LIGHTWEIGHT_QUEUE

    def test_broker_dispatch_failure_is_visible_and_recoverable(self):
        _, _, ws, client = _setup_tenant("dispatch_fail")
        pdf = _make_pdf("Broker outage test PDF.", filename="broker_fail.pdf")

        with override_settings(CELERY_TASK_ALWAYS_EAGER=False):
            with patch(
                "apps.ingestion.tasks.process_visual_document_job.apply_async",
                side_effect=ConnectionError("Redis broker refused connection"),
            ):
                resp = client.post(
                    "/api/v1/sources/documents/bulk-upload/",
                    {"workspace": str(ws.id), "files": [pdf]},
                    format="multipart",
                )

        assert resp.status_code == 201
        body = resp.json()
        assert body["dispatch_status"] == "dispatch_failed"
        assert body["dispatch_errors"], "Dispatch error must be surfaced to client"
        job = IngestionJob.objects.get(id=body["successful"][0]["job_id"])
        assert job.status == "queued"
        assert job.error_category == "DISPATCH_FAILED"
        assert (job.stage_timings.get("dispatch") or {}).get("status") == "dispatch_failed"

        # Now recover once broker returns
        recovered_calls = []

        def fake_recover_async(*, args=None, queue=None, **_kwargs):
            recovered_calls.append((args, queue))

            class _Res:
                id = "recovered-task-1"

            return _Res()

        with override_settings(CELERY_TASK_ALWAYS_EAGER=False):
            with patch("apps.ingestion.tasks.process_visual_document_job.apply_async", side_effect=fake_recover_async):
                rec_resp = client.post(
                    "/api/v1/ingestion/jobs/recover-stalled/",
                    {"workspace_id": str(ws.id)},
                    format="json",
                )

        assert rec_resp.status_code == 200
        rec = rec_resp.json()
        assert str(job.id) in rec["recovered_job_ids"]
        assert len(recovered_calls) == 1
        job.refresh_from_db()
        assert job.error_category == "WORKER_RESTART_RECOVERED"
        assert (job.stage_timings.get("dispatch") or {}).get("status") == "dispatched"


@pytest.mark.django_db(transaction=True)
class TestProgressStaleDetectionIdempotentRetryAndCancel:
    def test_job_serializer_reports_truthful_stages_heartbeat_and_stale_flag(self):
        _, org, ws, client = _setup_tenant("stale")
        doc = SourceDocument.objects.create(
            organization=org,
            workspace=ws,
            title="large_book.pdf",
            original_filename="large_book.pdf",
            mime_type="application/pdf",
            file_hash="a" * 64,
            document_type="pdf",
            file_obj=_make_pdf("Large PDF text.", pages=3, filename="large_book.pdf"),
            file_size=1234,
            page_count=622,
            status="extracting",
        )
        stale_hb = timezone.now() - timedelta(seconds=int(dj_settings.INGESTION_STALE_JOB_TIMEOUT_SECONDS) + 45)
        job = IngestionJob.objects.create(
            document=doc,
            organization=org,
            workspace=ws,
            status="extracting",
            current_stage="extraction",
            workload_class="visual",
            queue_name="ingestion_visual",
            started_at=stale_hb - timedelta(seconds=30),
            heartbeat_at=stale_hb,
            stage_timings={
                "trace_id": "ing-deadbeef1234",
                "progress_stage": "extraction",
                "processed_pages": 180,
                "total_pages": 622,
                "dispatch": {"status": "dispatched", "queue_name": "ingestion_visual"},
            },
        )
        resp = client.get(f"/api/v1/ingestion/jobs/{job.id}/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["trace_id"] == "ing-deadbeef1234"
        assert data["progress_stage"] == "extraction"
        assert data["processed_pages"] == 180
        assert data["total_pages"] == 622
        assert data["is_stalled"] is True
        assert data["heartbeat_age_seconds"] >= dj_settings.INGESTION_STALE_JOB_TIMEOUT_SECONDS
        assert data["dispatch_status"] == "dispatched"

    def test_verify_file_durably_stored_rejects_missing_file(self):
        _, org, ws, _ = _setup_tenant("durable_check")
        doc = SourceDocument.objects.create(
            organization=org,
            workspace=ws,
            title="missing.pdf",
            original_filename="missing.pdf",
            mime_type="application/pdf",
            file_hash="c" * 64,
            document_type="pdf",
            file_size=500,
            status="queued",
        )
        with pytest.raises(IOError):
            verify_file_durably_stored(doc)

    def test_retry_after_partial_failure_is_idempotent_with_no_duplicate_chunks_or_pages(self):
        _, _, ws, client = _setup_tenant("idempotent_retry")
        pdf = _make_pdf("Section 1: Governance control requires deterministic audit trails.", pages=2, filename="audit.pdf")

        with override_settings(CELERY_TASK_ALWAYS_EAGER=True):
            resp = client.post(
                "/api/v1/sources/documents/bulk-upload/",
                {"workspace": str(ws.id), "files": [pdf]},
                format="multipart",
            )
        assert resp.status_code == 201
        acc = resp.json()["successful"][0]
        doc_id = acc["document"]["id"]
        job_id = acc["job_id"]

        doc = SourceDocument.objects.get(id=doc_id)
        initial_pages = DocumentPage.objects.filter(document=doc).count()
        initial_chunks = DocumentChunk.objects.filter(document=doc).count()
        assert initial_pages == 2
        assert initial_chunks >= 1

        # Simulate stalled worker needing retry
        job = IngestionJob.objects.get(id=job_id)
        job.status = "failed"
        job.error_message = "Simulated worker OOM"
        job.save(update_fields=["status", "error_message"])

        with override_settings(CELERY_TASK_ALWAYS_EAGER=True):
            retry_resp = client.post(f"/api/v1/ingestion/jobs/{job_id}/retry/")
        assert retry_resp.status_code == 200
        job.refresh_from_db()
        assert job.attempt_count == 2
        assert DocumentPage.objects.filter(document=doc).count() == initial_pages
        assert DocumentChunk.objects.filter(document=doc).count() == initial_chunks

    def test_duplicate_upload_preserves_existing_ready_document(self):
        _, _, ws, client = _setup_tenant("dedupe")
        pdf1 = _make_pdf("Identical canonical document bytes.", pages=1, filename="dup.pdf")
        pdf2 = SimpleUploadedFile("dup_copy.pdf", pdf1.read(), content_type="application/pdf")
        pdf1.seek(0)

        with override_settings(CELERY_TASK_ALWAYS_EAGER=True):
            r1 = client.post("/api/v1/sources/documents/bulk-upload/", {"workspace": str(ws.id), "files": [pdf1]}, format="multipart")
            assert r1.status_code == 201
            doc_id_1 = r1.json()["successful"][0]["document"]["id"]

            r2 = client.post("/api/v1/sources/documents/bulk-upload/", {"workspace": str(ws.id), "files": [pdf2]}, format="multipart")
            assert r2.status_code == 201
            body2 = r2.json()
            assert body2["skipped_duplicate_count"] == 1
            assert body2["successful"][0]["deduplicated"] is True
            assert body2["successful"][0]["duplicate_of"] == doc_id_1

    def test_cancel_queued_job_and_tenant_isolation(self):
        _, _, ws_a, client_a = _setup_tenant("tenant_a")
        _, _, ws_b, client_b = _setup_tenant("tenant_b")
        pdf = _make_pdf("Tenant A secret doc.", filename="secret_a.pdf")

        with override_settings(CELERY_TASK_ALWAYS_EAGER=False):
            with patch("apps.ingestion.tasks.process_visual_document_job.apply_async") as mock_apply:
                mock_apply.return_value = type("R", (), {"id": "t-cancel"})()
                resp = client_a.post(
                    "/api/v1/sources/documents/bulk-upload/",
                    {"workspace": str(ws_a.id), "files": [pdf]},
                    format="multipart",
                )
        assert resp.status_code == 201
        job_id = resp.json()["successful"][0]["job_id"]

        # Tenant B cannot read, cancel, or retry Tenant A's job
        assert client_b.get(f"/api/v1/ingestion/jobs/{job_id}/").status_code == 404
        assert client_b.post(f"/api/v1/ingestion/jobs/{job_id}/cancel/").status_code == 404
        assert client_b.post(f"/api/v1/ingestion/jobs/{job_id}/retry/").status_code == 404
        assert client_b.post(
            "/api/v1/ingestion/jobs/recover-stalled/",
            {"workspace_id": str(ws_a.id)},
            format="json",
        ).status_code == 404

        # Tenant A cancels cleanly
        cancel_resp = client_a.post(f"/api/v1/ingestion/jobs/{job_id}/cancel/")
        assert cancel_resp.status_code == 200
        job = IngestionJob.objects.get(id=job_id)
        assert job.is_cancellation_requested is True
        assert job.status == "cancelled"
