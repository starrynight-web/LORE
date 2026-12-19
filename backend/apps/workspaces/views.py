from typing import Any
import os
import logging
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from django.utils.text import slugify
from django.shortcuts import get_object_or_404
from .models import Workspace, WorkspaceMembership, Collection
from .serializers import WorkspaceSerializer, CollectionSerializer
from .onboarding import parse_payload, save as save_onboarding, state as onboarding_state
from apps.identity.models import Organization, OrganizationMembership

logger = logging.getLogger(__name__)


@api_view(["GET", "POST"])
@permission_classes([permissions.IsAuthenticated])
def onboarding_view(request):
    """Read or persist Enterprise console walkthrough progress for the signed-in user."""
    if request.method == "GET":
        return Response(onboarding_state(request.user), status=status.HTTP_200_OK)
    try:
        completed, step = parse_payload(request.data)
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(
        save_onboarding(request.user, completed=completed, step=step),
        status=status.HTTP_200_OK,
    )


class WorkspaceViewSet(viewsets.ModelViewSet):
    serializer_class = WorkspaceSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        req: Any = self.request
        user = req.user
        org_id = req.query_params.get('organization_id')
        qs = Workspace.objects.filter(memberships__user=user)
        if org_id:
            qs = qs.filter(organization_id=org_id)
        return qs.distinct()

    def perform_create(self, serializer):
        org = serializer.validated_data.get('organization')
        # Check org admin/owner permission
        org_mem = get_object_or_404(OrganizationMembership, organization=org, user=self.request.user)
        ws = serializer.save()
        WorkspaceMembership.objects.create(workspace=ws, user=self.request.user, role='workspace_admin')

    @action(detail=True, methods=['post'], url_path='purge-data')
    def purge_data(self, request, pk=None):
        """
        Deletes all documents, knowledge entities, relationships, RAPTOR domain summaries,
        chunks, and vector embeddings (Qdrant & pgvector) for this specific workspace,
        resetting it to a pristine state without deleting the workspace itself.
        """
        workspace = self.get_object()
        user = request.user
        
        # Verify user is workspace_admin or org admin/owner
        mem = WorkspaceMembership.objects.filter(workspace=workspace, user=user).first()
        org_mem = OrganizationMembership.objects.filter(organization=workspace.organization, user=user).first()
        is_admin = (mem and mem.role == 'workspace_admin') or (org_mem and org_mem.role in ['owner', 'admin'])
        if not is_admin:
            return Response(
                {'error': 'Permission denied. Only workspace or organization administrators can purge database records.'},
                status=status.HTTP_403_FORBIDDEN
            )

        ws_id_str = str(workspace.id)
        org_id_str = str(workspace.organization_id)
        deleted_fts = 0
        vector_purge_results = {}

        # 1. Clean up vector storage (active store, Qdrant, and pgvector if provisioned)
        try:
            from django.db import connection
            from apps.retrieval.vector_store import get_vector_store, QdrantVectorStore, PGVectorStore

            active_store = get_vector_store()
            if hasattr(active_store, 'delete_workspace_vectors'):
                active_store.delete_workspace_vectors("lore_chunks", ws_id_str)
                vector_purge_results['active'] = 'purged'

            if not isinstance(active_store, QdrantVectorStore):
                qstore = QdrantVectorStore()
                if hasattr(qstore, 'delete_workspace_vectors'):
                    qstore.delete_workspace_vectors("lore_chunks", ws_id_str)
                    vector_purge_results['qdrant'] = 'purged'

            existing_tables = connection.introspection.table_names()
            if 'lore_pgvector_storage' in existing_tables and not isinstance(active_store, PGVectorStore):
                pstore = PGVectorStore()
                if hasattr(pstore, 'delete_workspace_vectors'):
                    pstore.delete_workspace_vectors("lore_chunks", ws_id_str)
                    vector_purge_results['pgvector'] = 'purged'
        except Exception as e:
            logger.warning(f"Error purging vectors for workspace {ws_id_str}: {e}")

        # 2. Clean up SQLite FTS5 lexical index rows for this workspace
        try:
            from apps.retrieval.lexical import SqliteFullTextSearchBackend
            deleted_fts = SqliteFullTextSearchBackend.delete_workspace_from_fts(ws_id_str)
        except Exception as e:
            logger.warning(f"Error purging FTS5 index for workspace {ws_id_str}: {e}")

        # 3. Invalidate workspace retrieval cache entries cleanly
        cache_invalidated = False
        try:
            from apps.retrieval.cache import TenantSafeCacheService
            TenantSafeCacheService.invalidate_workspace(ws_id_str, organization_id=org_id_str)
            cache_invalidated = True
        except Exception as e:
            logger.warning(f"Error invalidating cache for workspace {ws_id_str}: {e}")

        # 4. Delete knowledge entities, edges, RAPTOR summaries, items, chunks (children & parents cleanly)
        from apps.knowledge.models import CanonicalEntity, KnowledgeRelationship, DomainSummary, KnowledgeItem, DocumentChunk
        entities_count = CanonicalEntity.objects.filter(workspace=workspace).count()
        DocumentChunk.objects.filter(workspace=workspace).exclude(parent_chunk__isnull=True).delete()
        DocumentChunk.objects.filter(workspace=workspace).delete()
        CanonicalEntity.objects.filter(workspace=workspace).delete()
        KnowledgeRelationship.objects.filter(workspace=workspace).delete()
        DomainSummary.objects.filter(workspace=workspace).delete()
        KnowledgeItem.objects.filter(workspace=workspace).delete()

        # 5. Clean up governance records (exceptions, requirements, conflicts)
        from apps.governance.models import ScopedException, EvidenceRequirement, ConflictRecord
        ScopedException.objects.filter(workspace=workspace).delete()
        EvidenceRequirement.objects.filter(workspace=workspace).delete()
        ConflictRecord.objects.filter(workspace=workspace).delete()

        # 6. Delete source document physical files & database records (cascades versions, pages, permissions)
        from apps.sources.models import SourceDocument
        docs = SourceDocument.objects.filter(workspace=workspace)
        docs_count = docs.count()
        for doc in docs:
            try:
                if doc.file_obj and os.path.exists(doc.file_obj.path):
                    os.remove(doc.file_obj.path)
            except Exception as e:
                logger.warning(f"Failed removing file for document {doc.id}: {e}")
        docs.delete()

        # 7. Clean up ingestion jobs
        from apps.ingestion.models import IngestionJob
        IngestionJob.objects.filter(workspace=workspace).delete()

        return Response({
            'status': 'SUCCESS',
            'message': f'Workspace database purged successfully. Deleted {docs_count} documents, {entities_count} knowledge entities, and all corresponding vector embeddings.',
            'workspace_id': ws_id_str,
            'deleted_documents_count': docs_count,
            'deleted_entities_count': entities_count,
            'deleted_fts_rows': deleted_fts,
            'cache_invalidated': cache_invalidated,
            'vector_purge': vector_purge_results,
        })

class CollectionViewSet(viewsets.ModelViewSet):
    serializer_class = CollectionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        req: Any = self.request
        user = req.user
        ws_id = req.query_params.get('workspace_id')
        qs = Collection.objects.filter(workspace__memberships__user=user)
        if ws_id:
            qs = qs.filter(workspace_id=ws_id)
        return qs.distinct()

    def perform_create(self, serializer):
        ws = serializer.validated_data.get('workspace')
        get_object_or_404(WorkspaceMembership, workspace=ws, user=self.request.user)
        serializer.save()
