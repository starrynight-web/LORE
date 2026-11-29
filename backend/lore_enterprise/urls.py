from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

@api_view(['GET'])
@permission_classes([AllowAny])
def health_check(request):
    """LORE Enterprise liveness probe."""
    return Response({
        'status': 'healthy',
        'service': 'lore-enterprise-backend',
        'version': '2.0.0',
    })

@api_view(['GET'])
@permission_classes([AllowAny])
def readiness_check(request):
    """Deep readiness probe validating database, vector engine, and storage."""
    from django.db import connection
    from apps.retrieval.vector_store import QdrantVectorStore

    from apps.retrieval.embeddings import get_embedding_adapter, get_embedding_health

    db_ok = True
    try:
        connection.cursor().execute("SELECT 1")
    except Exception:
        db_ok = False

    vstore = QdrantVectorStore()
    qdrant_ok = vstore.client is not None

    embed_degraded = False
    embed_status = 'connected'
    try:
        adapter = get_embedding_adapter()
        if getattr(adapter, 'is_fallback', False) or getattr(adapter, 'status', 'healthy') == 'degraded':
            embed_status = 'degraded'
            embed_degraded = True
    except Exception:
        embed_status = 'unavailable'
        embed_degraded = True

    emb_health = get_embedding_health()
    index_compat_ok = True
    index_compat_reason = None
    if (
        embed_status != 'unavailable'
        and qdrant_ok
        and emb_health.get('active_fingerprint')
        and hasattr(vstore, 'verify_collection_compatibility')
    ):
        index_compat_ok, index_compat_reason = vstore.verify_collection_compatibility(
            'lore_chunks', emb_health['active_fingerprint']
        )
        if not index_compat_ok:
            embed_status = 'incompatible_index'
            embed_degraded = True

    is_ready = db_ok and qdrant_ok and embed_status != 'unavailable' and index_compat_ok
    status_code = 200 if is_ready else 503

    return Response({
        'status': 'ready' if (is_ready and not embed_degraded) else 'degraded',
        'service': 'lore-enterprise-backend',
        'dependencies': {
            'postgresql_database': 'connected' if db_ok else 'unreachable',
            'qdrant_vector_store': 'connected' if qdrant_ok else 'unreachable',
            'embedding_service': embed_status,
            'tesseract_ocr': 'available' if getattr(settings, 'TESSERACT_CMD', '') else 'disabled',
        },
        'embedding_health': emb_health,
        'index_compatibility': {
            'collection': 'lore_chunks',
            'compatible': index_compat_ok,
            'reason': index_compat_reason,
        },
    }, status=status_code)

from apps.governance.views import telemetry_view
from apps.docs.views import docs_manifest_view

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/v1/health/', health_check, name='health-check'),
    path('api/v1/health/ready/', readiness_check, name='readiness-check'),
    path('api/v1/health/telemetry/', telemetry_view, name='health-telemetry'),
    path('api/v1/identity/', include('apps.identity.urls')),
    path('api/v1/workspaces/', include('apps.workspaces.urls')),
    path('api/v1/sources/', include('apps.sources.urls')),
    path('api/v1/ingestion/', include('apps.ingestion.urls')),
    path('api/v1/retrieval/', include('apps.retrieval.urls')),
    path('api/v1/governance/', include('apps.governance.urls')),
    path('api/v1/decisions/', include('apps.decisions.urls')),
    path('api/v1/knowledge/', include('apps.knowledge.urls')),
    path('api/v1/audit/', include('apps.audit.urls')),
    path('api/v1/subscriptions/', include('apps.subscriptions.urls')),
    path('api/v1/docs', docs_manifest_view, name='docs-manifest-noslash'),
    path('api/v1/docs/', include('apps.docs.urls')),
    # Direct /api/ aliases for enterprise client compatibility
    path('api/governance/', include('apps.governance.urls')),
    path('api/knowledge/', include('apps.knowledge.urls')),
    path('api/sources/', include('apps.sources.urls')),
    path('api/ingestion/', include('apps.ingestion.urls')),
    path('api/docs', docs_manifest_view, name='docs-manifest-alias-noslash'),
    path('api/docs/', include('apps.docs.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

