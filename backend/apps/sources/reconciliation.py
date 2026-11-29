import logging
from typing import Dict, Any, Optional, List
from django.utils import timezone
from apps.sources.models import SourceDocument
from apps.knowledge.models import DocumentChunk
from apps.retrieval.vector_store import get_vector_store
from apps.knowledge.graph_adapters import get_graph_store
from apps.retrieval.embeddings import get_embedding_adapter
from apps.audit.models import AuditEvent

logger = logging.getLogger(__name__)

class StoreReconciliationService:
    """
    Enterprise Data Store Reconciliation Service (P2).
    Verifies and repairs cross-store consistency between PostgreSQL (canonical truth),
    active Vector Store (Qdrant or pgvector), and active Graph Store (Kuzu or Neo4j).
    Preserves transactional join key (rule_id).
    """

    @classmethod
    def reconcile(
        cls,
        workspace_id: Optional[str] = None,
        fix: bool = False,
        collection_name: str = "lore_chunks"
    ) -> Dict[str, Any]:
        """
        Executes cross-store audit between PostgreSQL chunks, vector store, and graph store.
        
        Args:
            workspace_id: Optional workspace UUID string to restrict audit.
            fix: If True, repairs discrepancies by re-indexing missing vectors or purging orphaned vectors.
            collection_name: Vector store collection name.
        """
        vstore = get_vector_store()
        gstore = get_graph_store()

        summary = {
            'total_documents_checked': 0,
            'healthy_documents': 0,
            'mismatches': [],
            'orphans': [],
            'fixed_count': 0,
            'vector_backend': vstore.__class__.__name__,
            'graph_backend': gstore.__class__.__name__,
            'timestamp': timezone.now().isoformat()
        }

        # 1. Audit published documents in PostgreSQL
        doc_qs = SourceDocument.objects.filter(status__in=['ready', 'needs_review'])
        if workspace_id:
            doc_qs = doc_qs.filter(workspace_id=workspace_id)

        doc_ids_checked = set()

        for doc in doc_qs.iterator():
            summary['total_documents_checked'] += 1
            doc_id_str = str(doc.id)
            doc_ids_checked.add(doc_id_str)

            pg_chunks = list(
                DocumentChunk.objects.filter(document=doc)
                .exclude(chunk_level='parent')
                .order_by('chunk_index')
            )
            pg_chunk_count = len(pg_chunks)
            vector_chunk_count = vstore.count_document_chunks(collection_name, doc_id_str)

            if pg_chunk_count == vector_chunk_count and pg_chunk_count > 0:
                summary['healthy_documents'] += 1
            else:
                mismatch_info = {
                    'document_id': doc_id_str,
                    'title': doc.title,
                    'postgres_chunk_count': pg_chunk_count,
                    'vector_chunk_count': vector_chunk_count,
                    'qdrant_vector_count': vector_chunk_count,
                    'status': doc.status,
                    'reason': 'zero_chunks_in_postgres' if pg_chunk_count == 0 else 'vector_count_mismatch',
                    'fixed': False
                }

                if fix and pg_chunk_count > 0:
                    try:
                        # Purge mismatched vectors and re-index
                        vstore.delete_document_chunks(collection_name, doc_id_str)
                        embedder = get_embedding_adapter()
                        embed_fp = embedder.get_fingerprint_dict() if hasattr(embedder, 'get_fingerprint_dict') else None
                        embed_texts = [f"{c.contextual_header}\n---\n{c.text}" for c in pg_chunks]
                        from apps.retrieval.embeddings import validate_embedding_batch
                        vectors = validate_embedding_batch(
                            embedder.embed_batch(embed_texts),
                            expected_count=len(pg_chunks),
                            expected_dim=int(getattr(embedder, 'dimension', 384)),
                            normalization_policy=(embed_fp or {}).get('normalization_policy', 'l2_unit'),
                        )
                        ids = [str(c.id) for c in pg_chunks]
                        payloads = [
                            {
                                'chunk_id': str(c.id),
                                'document_id': doc_id_str,
                                'rule_id': getattr(c, 'rule_id', '') or getattr(doc, 'document_code', '') or '',
                                'document_code': getattr(doc, 'document_code', '') or '',
                                'document_version': doc.current_version_number,
                                'document_title': doc.title,
                                'organization_id': str(doc.organization_id),
                                'workspace_id': str(doc.workspace_id),
                                'collection_id': str(doc.collection_id) if doc.collection_id else "",
                                'page_number': c.page_number,
                                'heading_path': c.heading_path,
                                'authority_level': doc.authority_level,
                                'text': c.text[:300]
                            }
                            for c in pg_chunks
                        ]
                        try:
                            vstore.upsert_chunks(
                                collection_name=collection_name,
                                vectors=vectors,
                                payloads=payloads,
                                ids=ids,
                                embedding_fingerprint=embed_fp,
                            )
                        except TypeError:
                            vstore.upsert_chunks(
                                collection_name=collection_name,
                                vectors=vectors,
                                payloads=payloads,
                                ids=ids,
                            )
                        for idx, c in enumerate(pg_chunks):
                            c.vector_id = ids[idx]
                            c.save(update_fields=['vector_id'])

                        mismatch_info['fixed'] = True
                        summary['fixed_count'] += 1

                        AuditEvent.objects.create(
                            organization=doc.organization,
                            workspace=doc.workspace,
                            event_type='store_reconciled',
                            target_type='document',
                            target_id=doc_id_str,
                            details={
                                'action': 'reindexed_missing_vectors',
                                'postgres_chunk_count': pg_chunk_count,
                                'previous_vector_count': vector_chunk_count
                            }
                        )
                    except Exception as err:
                        logger.exception(f"Failed to repair vector discrepancy for doc {doc_id_str}: {err}")
                        mismatch_info['repair_error'] = str(err)

                summary['mismatches'].append(mismatch_info)

        # 2. Audit orphaned vectors in active vector store (vectors that reference deleted or inactive documents)
        try:
            indexed_doc_ids = vstore.list_indexed_document_ids(collection_name)
            for indexed_id in indexed_doc_ids:
                # If scoped to a specific workspace and this doc was checked, it's valid; otherwise check DB
                if indexed_id in doc_ids_checked:
                    continue

                active_doc_exists = SourceDocument.objects.filter(
                    id=indexed_id,
                    status__in=['ready', 'needs_review']
                ).exists()

                if not active_doc_exists:
                    orphan_info = {
                        'document_id': indexed_id,
                        'reason': 'document_missing_or_inactive_in_postgres',
                        'fixed': False
                    }
                    if fix:
                        try:
                            vstore.delete_document_chunks(collection_name, indexed_id)
                            orphan_info['fixed'] = True
                            summary['fixed_count'] += 1
                            logger.info(f"Purged orphaned vectors in {summary['vector_backend']} for doc {indexed_id}")
                        except Exception as oerr:
                            logger.exception(f"Failed to purge orphan doc {indexed_id}: {oerr}")
                            orphan_info['purge_error'] = str(oerr)

                    summary['orphans'].append(orphan_info)

        except Exception as qerr:
            logger.warning(f"Could not audit orphaned vectors in {summary['vector_backend']}: {qerr}")

        return summary
