"""
Reproducible Retrieval Experiment Harness for LORE Enterprise.

Provisions an isolated temporary SQLite database + isolated Qdrant local vector
directories so production data (`backend/db.sqlite3` and `backend/qdrant_storage`)
is never touched or mutated.

Evaluates 9 reproducible retrieval configurations separated from answer generation:
1. existing_lore          - LORE's live HybridRetrievalService defaults (limit=8, budget=800)
2. vector_only            - Dense cosine similarity on raw chunk text only
3. bm25_only              - Pure SQLite FTS5 BM25 on raw chunk text only
4. hybrid                 - Min-max normalized linear fusion (0.5 * vec + 0.5 * bm25)
5. hybrid_rrf             - Hybrid + Reciprocal Rank Fusion (k=60)
6. hybrid_reranker        - Hybrid + RRF + LORE HeuristicReranker
7. hybrid_contextual      - Hybrid + RRF + Reranker over contextual-header chunks
8. hybrid_metadata_filter - Contextual hybrid + strict status/version/temporal/collection filter
9. hybrid_graph_expansion - Metadata-filtered contextual hybrid + BoundedGraphTraversalService
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone as dt_timezone
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Tuple
import uuid

from django.utils.dateparse import parse_datetime

from .metrics import (
    QueryEvaluationResult,
    RetrievedHit,
    aggregate_metrics,
    evaluate_single_query,
)
from .schema import GroundTruthCase, GroundTruthDataset


EXPERIMENT_ORDER: List[str] = [
    "existing_lore",
    "vector_only",
    "bm25_only",
    "hybrid",
    "hybrid_rrf",
    "hybrid_reranker",
    "hybrid_contextual",
    "hybrid_metadata_filter",
    "hybrid_graph_expansion",
    # v2 experiments — Hybrid Engine upgrade
    "hybrid_rrf_weighted",
    "hybrid_exact_match",
]


@dataclass
class ExperimentConfig:
    name: str
    description: str
    top_k: int = 20
    candidate_pool: int = 40
    rrf_k: float = 60.0
    linear_vec_weight: float = 0.5
    # v2: per-experiment dense/lexical weighting for weighted RRF and hybrid modes
    dense_weight: float = 1.0
    lexical_weight: float = 1.0
    use_vector: bool = True
    use_lexical: bool = True
    use_rrf: bool = False
    use_weighted_rrf: bool = False
    use_reranker: bool = False
    use_contextual_chunks: bool = False
    use_metadata_filter: bool = False
    use_graph_expansion: bool = False
    use_existing_lore_service: bool = False
    # v2: enable the exact identifier/code/phrase match branch
    use_exact_match: bool = False
    # v2: search_mode passed through to HybridRetrievalService when use_existing_lore_service=True
    search_mode: str = "hybrid_rrf"
    exclude_statuses: Tuple[str, ...] = (
        "draft",
        "quarantined",
        "failed",
        "deleted",
        "archived",
        "uploaded",
        "needs_review",
    )

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["exclude_statuses"] = list(self.exclude_statuses)
        return d


def get_baseline_configs(top_k: int = 20) -> Dict[str, ExperimentConfig]:
    """Returns the 9 standardized benchmark baseline configurations."""
    return {
        "existing_lore": ExperimentConfig(
            name="existing_lore",
            description=(
                "Existing LORE HybridRetrievalService.search() with production defaults "
                "(limit=8, context_budget=800, rrf_k=60, graph_expansion=True, contextual index)."
            ),
            top_k=8,
            candidate_pool=24,
            use_contextual_chunks=True,
            use_existing_lore_service=True,
        ),
        "vector_only": ExperimentConfig(
            name="vector_only",
            description="Dense cosine vector search on raw chunk text only (no lexical, no filters).",
            top_k=top_k,
            candidate_pool=max(top_k * 2, 40),
            use_vector=True,
            use_lexical=False,
        ),
        "bm25_only": ExperimentConfig(
            name="bm25_only",
            description="Pure SQLite FTS5 BM25 lexical search on raw chunk text only.",
            top_k=top_k,
            candidate_pool=max(top_k * 2, 40),
            use_vector=False,
            use_lexical=True,
        ),
        "hybrid": ExperimentConfig(
            name="hybrid",
            description="Dense vector + BM25 fused via normalized linear score blend (0.5/0.5), no RRF.",
            top_k=top_k,
            candidate_pool=max(top_k * 2, 40),
            use_vector=True,
            use_lexical=True,
            use_rrf=False,
        ),
        "hybrid_rrf": ExperimentConfig(
            name="hybrid_rrf",
            description="Dense vector + BM25 fused via Reciprocal Rank Fusion (k=60), no reranker.",
            top_k=top_k,
            candidate_pool=max(top_k * 2, 40),
            use_vector=True,
            use_lexical=True,
            use_rrf=True,
        ),
        "hybrid_reranker": ExperimentConfig(
            name="hybrid_reranker",
            description="Hybrid + RRF (k=60) + LORE HeuristicReranker on plain chunk text.",
            top_k=top_k,
            candidate_pool=max(top_k * 2, 40),
            use_vector=True,
            use_lexical=True,
            use_rrf=True,
            use_reranker=True,
        ),
        "hybrid_contextual": ExperimentConfig(
            name="hybrid_contextual",
            description="Hybrid + RRF + Reranker over contextualized embeddings & FTS5 headers.",
            top_k=top_k,
            candidate_pool=max(top_k * 2, 40),
            use_vector=True,
            use_lexical=True,
            use_rrf=True,
            use_reranker=True,
            use_contextual_chunks=True,
        ),
        "hybrid_metadata_filter": ExperimentConfig(
            name="hybrid_metadata_filter",
            description=(
                "Contextual hybrid + RRF + Reranker with strict governance status, collection, "
                "version/supersession, and as_of temporal filtering."
            ),
            top_k=top_k,
            candidate_pool=max(top_k * 2, 40),
            use_vector=True,
            use_lexical=True,
            use_rrf=True,
            use_reranker=True,
            use_contextual_chunks=True,
            use_metadata_filter=True,
        ),
        "hybrid_graph_expansion": ExperimentConfig(
            name="hybrid_graph_expansion",
            description=(
                "Metadata-filtered contextual hybrid + Reranker + BoundedGraphTraversalService "
                "multi-hop expansion (depth=2, max_nodes=12)."
            ),
            top_k=top_k,
            candidate_pool=max(top_k * 2, 40),
            use_vector=True,
            use_lexical=True,
            use_rrf=True,
            use_reranker=True,
            use_contextual_chunks=True,
            use_metadata_filter=True,
            use_graph_expansion=True,
        ),
        # ---- v2 Hybrid Engine experiments ----
        "hybrid_rrf_weighted": ExperimentConfig(
            name="hybrid_rrf_weighted",
            description=(
                "Contextual hybrid + Weighted RRF (k=60) using query-type strategy weights: "
                "EXACT_IDENTIFIER/NUMERICAL queries boost lexical (lex_w=1.35, dense_w=0.90); "
                "SEMANTIC/COMPARATIVE queries boost dense (dense_w=1.15, lex_w=1.00). "
                "Uses per-query dynamic weighting evaluated by QueryUnderstandingService."
            ),
            top_k=top_k,
            candidate_pool=max(top_k * 2, 40),
            use_vector=True,
            use_lexical=True,
            use_rrf=True,
            use_weighted_rrf=True,
            use_reranker=True,
            use_contextual_chunks=True,
            use_metadata_filter=True,
            dense_weight=1.0,
            lexical_weight=1.0,
        ),
        "hybrid_exact_match": ExperimentConfig(
            name="hybrid_exact_match",
            description=(
                "Contextual hybrid + Weighted RRF + Reranker + exact identifier/code/phrase match branch. "
                "Activated for EXACT_IDENTIFIER, NUMERICAL, TECHNICAL_CODE queries. "
                "Three-way RRF fusion: dense + lexical + exact (k=60)."
            ),
            top_k=top_k,
            candidate_pool=max(top_k * 2, 40),
            use_vector=True,
            use_lexical=True,
            use_rrf=True,
            use_weighted_rrf=True,
            use_reranker=True,
            use_contextual_chunks=True,
            use_metadata_filter=True,
            use_exact_match=True,
        ),
    }


def _ensure_django_setup() -> None:
    backend_dir = str(Path(__file__).resolve().parents[2])
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "lore_enterprise.settings")
    import django
    from django.apps import apps
    if not apps.ready:
        django.setup()


class _IsolatedQdrantStore:
    """Isolated local Qdrant wrapper that avoids QdrantVectorStore._shared_client collisions."""

    def __init__(self, storage_path: str, vector_dim: int = 384):
        from qdrant_client import QdrantClient
        from qdrant_client.http import models as rest_models

        os.makedirs(storage_path, exist_ok=True)
        self.storage_path = storage_path
        self.vector_dim = vector_dim
        self.models = rest_models
        self.client = QdrantClient(path=storage_path)

    def ensure_collection(self, collection_name: str = "lore_chunks") -> None:
        existing = [c.name for c in self.client.get_collections().collections]
        if collection_name not in existing:
            self.client.create_collection(
                collection_name=collection_name,
                vectors_config=self.models.VectorParams(
                    size=self.vector_dim,
                    distance=self.models.Distance.COSINE,
                ),
            )

    def upsert_chunks(
        self,
        collection_name: str,
        vectors: List[List[float]],
        payloads: List[Dict[str, Any]],
        ids: List[str],
    ) -> None:
        self.ensure_collection(collection_name)
        points = [
            self.models.PointStruct(id=ids[i], vector=vectors[i], payload=payloads[i])
            for i in range(len(ids))
        ]
        if points:
            self.client.upsert(collection_name=collection_name, points=points)

    def search(
        self,
        collection_name: str,
        query_vector: List[float],
        filter_dict: Optional[Dict[str, Any]] = None,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        self.ensure_collection(collection_name)
        query_filter = None
        if filter_dict:
            must = []
            for k, v in filter_dict.items():
                if v is None or v == "":
                    continue
                if isinstance(v, (list, tuple, set)):
                    must.append(
                        self.models.FieldCondition(
                            key=k,
                            match=self.models.MatchAny(any=[str(x) for x in v]),
                        )
                    )
                else:
                    must.append(
                        self.models.FieldCondition(
                            key=k,
                            match=self.models.MatchValue(value=str(v)),
                        )
                    )
            if must:
                query_filter = self.models.Filter(must=must)

        if hasattr(self.client, "query_points"):
            resp = self.client.query_points(
                collection_name=collection_name,
                query=query_vector,
                query_filter=query_filter,
                limit=limit,
            )
            hits = getattr(resp, "points", resp)
        else:
            hits = self.client.search(
                collection_name=collection_name,
                query_vector=query_vector,
                query_filter=query_filter,
                limit=limit,
            )
        return [
            {
                "id": str(h.id),
                "score": float(h.score),
                "payload": dict(h.payload or {}),
            }
            for h in hits
        ]

    def close(self) -> None:
        try:
            self.client.close()
        except Exception:
            pass


class IsolatedCorpusEnvironment:
    """
    Context manager that builds an isolated SQLite DB + two Qdrant indexes
    (plain vs contextualized chunks) for deterministic retrieval evaluation.
    """

    def __init__(self, corpus_manifest: Dict[str, Any]):
        self.corpus_manifest = corpus_manifest
        self._tmpdir: Optional[tempfile.TemporaryDirectory] = None
        self._orig_db_name: Any = None
        self._orig_qdrant_path: Any = None
        self._orig_qdrant_url: Any = None
        self._orig_shared_client: Any = None

        self.org_id: str = ""
        self.workspace_id: str = ""
        self.collection_id_by_slug: Dict[str, str] = {}
        self.doc_id_by_key: Dict[str, str] = {}
        self.doc_key_by_id: Dict[str, str] = {}
        self.doc_meta_by_id: Dict[str, Dict[str, Any]] = {}
        self.chunk_id_by_key: Dict[str, str] = {}
        self.chunk_meta_by_id: Dict[str, Dict[str, Any]] = {}

        self.plain_store: Optional[_IsolatedQdrantStore] = None
        self.ctx_store: Optional[_IsolatedQdrantStore] = None
        self.embedder: Any = None
        self.reranker: Any = None

    def __enter__(self) -> "IsolatedCorpusEnvironment":
        _ensure_django_setup()
        from django.conf import settings
        from django.core.management import call_command
        from django.db import connections
        from apps.retrieval.embeddings import get_embedding_adapter
        from apps.retrieval.reranking import HeuristicReranker
        from apps.retrieval.vector_store import QdrantVectorStore

        self._tmpdir = tempfile.TemporaryDirectory(prefix="lore_gt_eval_", ignore_cleanup_errors=True)
        tmp_path = Path(self._tmpdir.name)

        self._orig_db_name = settings.DATABASES["default"]["NAME"]
        self._orig_qdrant_path = getattr(settings, "QDRANT_LOCAL_PATH", None)
        self._orig_qdrant_url = getattr(settings, "QDRANT_URL", "")
        self._orig_shared_client = QdrantVectorStore._shared_client

        try:
            # Switch Django default SQLite connection to an isolated temporary file
            connections["default"].close()
            eval_db_path = str(tmp_path / "eval_db.sqlite3")
            settings.DATABASES["default"]["NAME"] = eval_db_path
            settings.QDRANT_LOCAL_PATH = str(tmp_path / "qdrant_ctx")
            settings.QDRANT_URL = ""
            QdrantVectorStore._shared_client = None

            call_command("migrate", verbosity=0, interactive=False)

            self.embedder = get_embedding_adapter()
            dim = getattr(self.embedder, "dimension", 384)
            self.plain_store = _IsolatedQdrantStore(str(tmp_path / "qdrant_plain"), vector_dim=dim)
            self.ctx_store = _IsolatedQdrantStore(str(tmp_path / "qdrant_ctx"), vector_dim=dim)
            self.reranker = HeuristicReranker()

            self._seed_corpus()
            # Deterministic warm-up embedding so first query latency isn't inflated by lazy load
            _ = self.embedder.embed_text("warmup benchmark query")
            return self
        except Exception:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        from django.conf import settings
        from django.db import connections
        from apps.retrieval.vector_store import QdrantVectorStore

        if self.plain_store:
            self.plain_store.close()
        if self.ctx_store:
            self.ctx_store.close()

        connections["default"].close()
        if self._orig_db_name is not None:
            settings.DATABASES["default"]["NAME"] = self._orig_db_name
        if self._orig_qdrant_path is not None:
            settings.QDRANT_LOCAL_PATH = self._orig_qdrant_path
        if self._orig_qdrant_url is not None:
            settings.QDRANT_URL = self._orig_qdrant_url
        QdrantVectorStore._shared_client = self._orig_shared_client

        if self._tmpdir is not None:
            shutil.rmtree(self._tmpdir.name, ignore_errors=True)
            self._tmpdir = None

    def _seed_corpus(self) -> None:
        from django.contrib.auth.models import User
        from django.db import connection
        from apps.identity.models import Organization
        from apps.workspaces.models import Workspace, Collection
        from apps.sources.models import SourceDocument, DocumentVersion
        from apps.knowledge.models import DocumentChunk, KnowledgeRelationship
        from apps.retrieval.lexical import SqliteFullTextSearchBackend

        user = User.objects.create(username="eval_auditor", email="eval@lore.local")
        org = Organization.objects.create(
            name="LORE Benchmark Org",
            slug=f"eval-org-{uuid.uuid4().hex[:8]}",
        )
        ws_slug = self.corpus_manifest.get("workspace_slug", "lore-ground-truth-eval-v1")
        ws = Workspace.objects.create(
            organization=org,
            name="Ground Truth Benchmark Workspace",
            slug=ws_slug,
            is_default=True,
        )
        self.org_id = str(org.id)
        self.workspace_id = str(ws.id)

        # Ensure LORE's FTS5 table plus clean plain-text & contextual FTS5 tables exist
        SqliteFullTextSearchBackend.ensure_sqlite_fts_table()
        connection.ensure_connection()
        raw_conn = connection.connection
        raw_conn.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS eval_plain_chunk_fts USING fts5(
                chunk_id UNINDEXED,
                document_id UNINDEXED,
                workspace_id UNINDEXED,
                organization_id UNINDEXED,
                text,
                tokenize = 'unicode61'
            );
            """
        )
        raw_conn.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS eval_ctx_chunk_fts USING fts5(
                chunk_id UNINDEXED,
                document_id UNINDEXED,
                workspace_id UNINDEXED,
                organization_id UNINDEXED,
                contextual_header,
                text,
                tokenize = 'unicode61'
            );
            """
        )
        raw_conn.commit()

        plain_vectors: List[List[float]] = []
        plain_payloads: List[Dict[str, Any]] = []
        plain_ids: List[str] = []

        ctx_vectors: List[List[float]] = []
        ctx_payloads: List[Dict[str, Any]] = []
        ctx_ids: List[str] = []

        # Deterministic UUID5 namespace so UUIDs are identical across runs
        ns = uuid.UUID("a4b8f190-54d2-4d7d-9b3e-1b2c3d4e5f60")

        for doc_spec in self.corpus_manifest.get("documents", []):
            col_slug = doc_spec.get("collection_slug") or "general"
            if col_slug not in self.collection_id_by_slug:
                col = Collection.objects.create(
                    workspace=ws,
                    name=col_slug.replace("-", " ").title(),
                )
                self.collection_id_by_slug[col_slug] = str(col.id)
            else:
                col = Collection.objects.get(id=self.collection_id_by_slug[col_slug])

            doc_key = doc_spec["doc_key"]
            doc_uuid = uuid.uuid5(ns, f"doc:{doc_key}")
            eff_from = parse_datetime(doc_spec["effective_from"]) if doc_spec.get("effective_from") else None
            eff_to = parse_datetime(doc_spec["effective_to"]) if doc_spec.get("effective_to") else None
            ver_num = int(doc_spec.get("version", 1))
            is_cur = bool(doc_spec.get("is_current_version", True))
            gov_status = doc_spec.get("governance_status") or doc_spec.get("status", "ready")

            # Use current_version_number >= ver_num + 1 when historical non-current version
            cur_ver_num = ver_num if is_cur else ver_num + 1

            doc = SourceDocument.objects.create(
                id=doc_uuid,
                organization=org,
                workspace=ws,
                collection=col,
                owner=user,
                title=doc_spec["title"],
                canonical_title=doc_spec["title"],
                document_code=doc_spec.get("document_code", ""),
                original_filename=f"{doc_key}.txt",
                mime_type="text/plain",
                file_size=sum(len(c["text"].encode("utf-8")) for c in doc_spec["chunks"]),
                file_hash=hashlib.sha256(doc_key.encode("utf-8")).hexdigest(),
                document_type=doc_spec.get("document_type", "pdf"),
                status=doc_spec.get("status", "ready"),
                governance_status=gov_status,
                authority_level=int(doc_spec.get("authority_level", 3)),
                effective_from=eff_from,
                effective_to=eff_to,
                current_version_number=cur_ver_num,
                page_count=max((c.get("page_number", 1) for c in doc_spec["chunks"]), default=1),
                is_missing=bool(doc_spec.get("is_missing", False)),
            )
            doc_ver = DocumentVersion.objects.create(
                document=doc,
                version_number=ver_num,
                file_hash=doc.file_hash,
                change_summary=f"Seeded {doc_key} v{ver_num}",
                is_current=is_cur,
            )

            doc_id_str = str(doc.id)
            self.doc_id_by_key[doc_key] = doc_id_str
            self.doc_key_by_id[doc_id_str] = doc_key
            self.doc_meta_by_id[doc_id_str] = {
                "doc_key": doc_key,
                "collection_slug": col_slug,
                "collection_id": str(col.id),
                "status": doc.status,
                "governance_status": gov_status,
                "version": ver_num,
                "is_current_version": is_cur,
                "effective_from": doc_spec.get("effective_from") or "",
                "effective_to": doc_spec.get("effective_to") or "",
                "authority_level": doc.authority_level,
                "is_missing": bool(doc.is_missing),
            }

            raw_texts = [c["text"] for c in doc_spec["chunks"]]
            ctx_texts = [
                f"{c.get('contextual_header', '')}\n---\n{c['text']}".strip()
                for c in doc_spec["chunks"]
            ]
            batch_plain = self.embedder.embed_batch(raw_texts)
            batch_ctx = self.embedder.embed_batch(ctx_texts)

            for i, chk_spec in enumerate(doc_spec["chunks"]):
                ck = chk_spec["chunk_key"]
                c_uuid = uuid.uuid5(ns, f"chunk:{ck}")
                cid_str = str(c_uuid)
                text = chk_spec["text"]
                header = chk_spec.get("contextual_header", "")
                sec_id = chk_spec.get("section_identifier", "")
                heading = chk_spec.get("heading_path", "")
                page_num = int(chk_spec.get("page_number", 1))
                tokens = max(1, len(text.split()))

                chk_obj = DocumentChunk.objects.create(
                    id=c_uuid,
                    organization=org,
                    workspace=ws,
                    document=doc,
                    document_version=doc_ver,
                    chunk_index=int(chk_spec["chunk_index"]),
                    text=text,
                    contextual_header=header,
                    page_number=page_num,
                    heading_path=heading,
                    section_identifier=sec_id,
                    char_offset_start=0,
                    char_offset_end=len(text),
                    token_count=tokens,
                    vector_id=cid_str,
                    content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                )
                SqliteFullTextSearchBackend.sync_chunk_to_fts(chk_obj)
                raw_conn.execute(
                    """
                    INSERT INTO eval_plain_chunk_fts(
                        chunk_id, document_id, workspace_id, organization_id, text
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    [cid_str, doc_id_str, self.workspace_id, self.org_id, text],
                )
                raw_conn.execute(
                    """
                    INSERT INTO eval_ctx_chunk_fts(
                        chunk_id, document_id, workspace_id, organization_id, contextual_header, text
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [cid_str, doc_id_str, self.workspace_id, self.org_id, header, text],
                )

                self.chunk_id_by_key[ck] = cid_str
                self.chunk_meta_by_id[cid_str] = {
                    "chunk_id": cid_str,
                    "chunk_key": ck,
                    "doc_key": doc_key,
                    "document_id": doc_id_str,
                    "document_title": doc.title,
                    "document_code": doc.document_code,
                    "document_type": doc.document_type,
                    "document_version": ver_num,
                    "is_current_version": is_cur,
                    "collection_slug": col_slug,
                    "collection_id": str(col.id),
                    "status": doc.status,
                    "governance_status": gov_status,
                    "effective_from": doc_spec.get("effective_from") or "",
                    "effective_to": doc_spec.get("effective_to") or "",
                    "page_number": page_num,
                    "section_identifier": sec_id,
                    "heading_path": heading,
                    "contextual_header": header,
                    "text": text,
                    "token_count": tokens,
                    "authority_level": doc.authority_level,
                    "chunk_index": int(chk_spec["chunk_index"]),
                }

                payload = {
                    "chunk_id": cid_str,
                    "document_id": doc_id_str,
                    "document_code": doc.document_code,
                    "document_version": ver_num,
                    "document_title": doc.title,
                    "organization_id": self.org_id,
                    "workspace_id": self.workspace_id,
                    "collection_id": str(col.id),
                    "page_number": page_num,
                    "heading_path": heading,
                    "section_identifier": sec_id,
                    "authority_level": doc.authority_level,
                    "document_status": gov_status,
                    "effective_from": doc_spec.get("effective_from") or "",
                    "effective_to": doc_spec.get("effective_to") or "",
                    "text": text[:300],
                }
                plain_ids.append(cid_str)
                plain_vectors.append(batch_plain[i])
                plain_payloads.append(payload)

                ctx_ids.append(cid_str)
                ctx_vectors.append(batch_ctx[i])
                ctx_payloads.append(payload)

        raw_conn.commit()
        self.plain_store.upsert_chunks("lore_chunks", plain_vectors, plain_payloads, plain_ids)
        self.ctx_store.upsert_chunks("lore_chunks", ctx_vectors, ctx_payloads, ctx_ids)

        for rel_spec in self.corpus_manifest.get("relationships", []):
            src_id = self.doc_id_by_key.get(rel_spec["source_doc_key"])
            tgt_id = self.doc_id_by_key.get(rel_spec["target_doc_key"])
            if not src_id or not tgt_id:
                continue
            src_doc = SourceDocument.objects.get(id=src_id)
            tgt_doc = SourceDocument.objects.get(id=tgt_id)
            KnowledgeRelationship.objects.create(
                organization=org,
                workspace=ws,
                source_document=src_doc,
                target_document=tgt_doc,
                relationship_type=rel_spec["relationship_type"],
                confidence=float(rel_spec.get("confidence", 1.0)),
                provenance=rel_spec.get("provenance", "seed_manifest"),
            )

    def _meta_to_hit(
        self,
        meta: Dict[str, Any],
        score: float,
        *,
        rank: int = 1,
        vector_rank: Optional[int] = None,
        lexical_rank: Optional[int] = None,
        graph_expanded: bool = False,
    ) -> RetrievedHit:
        return RetrievedHit(
            chunk_key=meta["chunk_key"],
            doc_key=meta["doc_key"],
            document_version=meta["document_version"],
            page_number=meta["page_number"],
            section_identifier=meta["section_identifier"],
            authority_level=int(meta.get("authority_level", 3)),
            governance_status=meta["governance_status"],
            text=meta["text"],
            score=float(score),
            rank=rank,
            metadata={
                "chunk_id": meta["chunk_id"],
                "document_id": meta["document_id"],
                "is_superseded": (meta["governance_status"] == "superseded" or not meta["is_current_version"]),
                "graph_expanded": graph_expanded,
                "vector_rank": vector_rank,
                "lexical_rank": lexical_rank,
            },
        )


def _bm25_search_eval_table(
    env: IsolatedCorpusEnvironment,
    query: str,
    limit: int,
    *,
    table_name: str,
    bm25_weights: str,
) -> List[Tuple[str, float]]:
    """Shared SQLite FTS5 BM25 search with stopword removal, exact identifier quotes, and sign-safe scoring."""
    import re
    from django.db import connection
    from apps.retrieval.lexical import (
        _positive_bm25_from_sqlite,
        extract_exact_identifiers,
        tokenize_lexical,
    )

    tokens = tokenize_lexical(query, remove_stopwords=True, include_stems=False)
    if not tokens:
        tokens = tokenize_lexical(query, remove_stopwords=False, include_stems=False)
    exact_ids = extract_exact_identifiers(query)

    safe_tokens = [re.sub(r'["*:]', "", t) for t in tokens if re.sub(r"[^\w\u0980-\u09ff]", "", t)]
    if not safe_tokens and not exact_ids:
        return []

    subqueries: List[Tuple[str, float]] = []
    for eid in exact_ids[:4]:
        safe_eid = eid.replace('"', " ").strip()
        if len(safe_eid) >= 3:
            subqueries.append((f'"{safe_eid}"', 1.35))
    if 2 <= len(safe_tokens) <= 5:
        subqueries.append((" AND ".join(f'"{t}"' for t in safe_tokens), 1.25))
    if safe_tokens:
        subqueries.append((" OR ".join(f'"{t}"*' for t in safe_tokens[:16]), 1.0))

    merged: Dict[str, float] = {}
    try:
        connection.ensure_connection()
        for fts_expr, tier_mult in subqueries:
            try:
                rows = connection.connection.execute(
                    f"""
                    SELECT chunk_id, bm25({table_name}, {bm25_weights}) AS raw_bm25
                    FROM {table_name}
                    WHERE {table_name} MATCH ?
                      AND workspace_id = ?
                      AND organization_id = ?
                    ORDER BY raw_bm25 ASC
                    LIMIT ?
                    """,
                    [fts_expr, env.workspace_id, env.org_id, limit],
                ).fetchall()
            except Exception:
                continue
            for cid, raw_bm25 in rows:
                sc = round(_positive_bm25_from_sqlite(float(raw_bm25)) * tier_mult, 6)
                cid_s = str(cid)
                if sc > merged.get(cid_s, 0.0):
                    merged[cid_s] = sc
    except Exception:
        return []

    results = sorted(merged.items(), key=lambda pair: (-pair[1], pair[0]))
    return results[:limit]


def _bm25_search_plain(
    env: IsolatedCorpusEnvironment,
    query: str,
    limit: int,
) -> List[Tuple[str, float]]:
    """Pure SQLite FTS5 BM25 query over raw `text` only (no contextual headers)."""
    return _bm25_search_eval_table(
        env,
        query,
        limit,
        table_name="eval_plain_chunk_fts",
        bm25_weights="0.0, 0.0, 0.0, 0.0, 1.0",
    )


def _bm25_search_contextual(
    env: IsolatedCorpusEnvironment,
    query: str,
    limit: int,
) -> List[Tuple[str, float]]:
    """SQLite FTS5 BM25 over `contextual_header` (weight 2.0) + `text` (weight 1.0)."""
    return _bm25_search_eval_table(
        env,
        query,
        limit,
        table_name="eval_ctx_chunk_fts",
        bm25_weights="0.0, 0.0, 0.0, 0.0, 2.0, 1.0",
    )


def _normalize_scores(items: List[Tuple[str, float]]) -> Dict[str, float]:
    if not items:
        return {}
    vals = [s for _, s in items]
    lo, hi = min(vals), max(vals)
    if hi <= lo:
        return {cid: 1.0 for cid, _ in items}
    return {cid: (s - lo) / (hi - lo) for cid, s in items}


def _passes_metadata_filter(
    meta: Dict[str, Any],
    case: GroundTruthCase,
    cfg: ExperimentConfig,
) -> bool:
    """Enforces strict governance, collection, version, and temporal rules when enabled."""
    status = str(meta.get("status", "ready")).lower()
    gov = str(meta.get("governance_status", "ready")).lower()
    if status in cfg.exclude_statuses or gov in {"draft", "quarantined", "failed", "deleted", "archived"}:
        return False

    rb = case.expected_retrieval_behavior
    if rb.collection_scope and meta.get("collection_slug") != rb.collection_scope:
        return False

    # Temporal and version / supersession gate
    target_ver = rb.target_version
    as_of_str = rb.as_of
    if as_of_str:
        eff_from = (meta.get("effective_from") or "")[:10]
        eff_to = (meta.get("effective_to") or "")[:10]
        if eff_from and eff_from > as_of_str[:10]:
            return False
        if eff_to and eff_to < as_of_str[:10]:
            return False
    if target_ver is not None:
        if int(meta.get("document_version", 1)) != int(target_ver) and (
            gov == "superseded" or meta.get("is_current_version") is False
        ):
            return False
    elif not as_of_str:
        # Active-only default: block superseded documents & superseded versions
        if gov == "superseded" or meta.get("is_current_version") is False:
            return False

    return True


def _run_existing_lore(
    env: IsolatedCorpusEnvironment,
    case: GroundTruthCase,
    cfg: ExperimentConfig,
) -> List[RetrievedHit]:
    from apps.retrieval.services import HybridRetrievalService

    service = HybridRetrievalService(
        vector_store=env.ctx_store,
        embedder=env.embedder,
        reranker=env.reranker,
    )
    rb = case.expected_retrieval_behavior
    col_id = (
        env.collection_id_by_slug.get(rb.collection_scope)
        if rb.collection_scope
        else None
    )
    as_of_val = rb.as_of or None
    results = service.search(
        query=case.query,
        workspace_id=env.workspace_id,
        organization_id=env.org_id,
        collection_id=col_id,
        as_of=as_of_val,
        enable_graph_expansion=True,
        graph_timeout_ms=1000.0,
    )
    hits: List[RetrievedHit] = []
    for item in results:
        cid = str(item.get("chunk_id", ""))
        if cid.startswith("missing-"):
            continue
        meta = env.chunk_meta_by_id.get(cid)
        next_rank = len(hits) + 1
        if not meta:
            did = str(item.get("document_id", ""))
            doc_key = env.doc_key_by_id.get(did, did)
            hits.append(
                RetrievedHit(
                    chunk_key=cid,
                    doc_key=doc_key,
                    document_version=int(item.get("document_version", 1)),
                    page_number=int(item.get("page_number", 1)),
                    section_identifier=str(item.get("section_identifier", "")),
                    authority_level=int(item.get("authority_level", 3)),
                    governance_status=str(item.get("governance_status", "ready")),
                    text=str(item.get("text", "")),
                    score=float(item.get("score", 0.0)),
                    rank=next_rank,
                    metadata={
                        "chunk_id": cid,
                        "document_id": did,
                        "graph_expanded": bool(item.get("graph_expanded", False)),
                    },
                )
            )
            continue
        c_ranks = item.get("candidate_ranks") or {}
        hits.append(
            env._meta_to_hit(
                meta,
                float(item.get("score", 0.0)),
                rank=next_rank,
                vector_rank=c_ranks.get("vector_rank"),
                lexical_rank=c_ranks.get("lexical_rank"),
                graph_expanded=bool(item.get("graph_expanded", False)),
            )
        )
    return hits[: cfg.top_k]


def _run_controlled_experiment(
    env: IsolatedCorpusEnvironment,
    case: GroundTruthCase,
    cfg: ExperimentConfig,
) -> List[RetrievedHit]:
    from apps.retrieval.query_understanding import QueryUnderstandingService

    store = env.ctx_store if cfg.use_contextual_chunks else env.plain_store
    assert store is not None

    q_clean = case.query.strip()
    rb = case.expected_retrieval_behavior
    qdrant_filter: Dict[str, Any] = {
        "workspace_id": env.workspace_id,
        "organization_id": env.org_id,
    }
    if cfg.use_metadata_filter and rb.collection_scope:
        col_id = env.collection_id_by_slug.get(rb.collection_scope)
        if col_id:
            qdrant_filter["collection_id"] = col_id

    vec_pairs: List[Tuple[str, float]] = []
    lex_pairs: List[Tuple[str, float]] = []

    if cfg.use_vector:
        q_vec = env.embedder.embed_text(q_clean)
        raw_vhits = store.search(
            collection_name="lore_chunks",
            query_vector=q_vec,
            filter_dict=qdrant_filter,
            limit=cfg.candidate_pool,
        )
        for vh in raw_vhits:
            cid = str(vh.get("payload", {}).get("chunk_id") or vh.get("id"))
            vec_pairs.append((cid, float(vh.get("score", 0.0))))

    if cfg.use_lexical:
        if cfg.use_contextual_chunks:
            lex_pairs = _bm25_search_contextual(env, q_clean, limit=cfg.candidate_pool)
        else:
            lex_pairs = _bm25_search_plain(env, q_clean, limit=cfg.candidate_pool)

    vec_ranks = {cid: idx + 1 for idx, (cid, _) in enumerate(vec_pairs)}
    lex_ranks = {cid: idx + 1 for idx, (cid, _) in enumerate(lex_pairs)}

    # --- Exact-match branch (v2: use_exact_match experiments) ---
    exact_ranks: Dict[str, int] = {}
    if cfg.use_exact_match and cfg.use_lexical:
        try:
            from apps.retrieval.lexical import LexicalSearchService

            em_pairs = LexicalSearchService.exact_match_chunks(
                query=q_clean,
                workspace_id=env.workspace_id,
                organization_id=env.org_id,
                limit=min(cfg.candidate_pool, 15),
            )
            exact_ranks = {str(chk.id): idx + 1 for idx, (_, chk) in enumerate(em_pairs)}
        except Exception:
            pass

    # --- Strategy-weighted RRF (ONLY when cfg.use_weighted_rrf=True) ---
    effective_dense_w = getattr(cfg, "dense_weight", 1.0)
    effective_lex_w = getattr(cfg, "lexical_weight", 1.0)
    if cfg.use_rrf and getattr(cfg, "use_weighted_rrf", False):
        try:
            _analysis = QueryUnderstandingService().analyze(query=q_clean)
            strategy = getattr(_analysis, "retrieval_strategy", {}) or {}
            if strategy.get("dense_weight") and strategy.get("lexical_weight"):
                effective_dense_w = float(strategy["dense_weight"])
                effective_lex_w = float(strategy["lexical_weight"])
        except Exception:
            pass

    candidate_scores: Dict[str, float] = {}
    if cfg.use_vector and not cfg.use_lexical:
        candidate_scores = dict(vec_pairs)
    elif cfg.use_lexical and not cfg.use_vector:
        candidate_scores = dict(lex_pairs)
    elif cfg.use_rrf:
        all_cids = set(vec_ranks.keys()) | set(lex_ranks.keys()) | set(exact_ranks.keys())
        k = float(cfg.rrf_k)
        for cid in all_cids:
            rv = vec_ranks.get(cid, 999)
            rl = lex_ranks.get(cid, 999)
            re_ = exact_ranks.get(cid, 999)
            score = (
                (effective_dense_w / (k + rv) if cid in vec_ranks else 0.0)
                + (effective_lex_w / (k + rl) if cid in lex_ranks else 0.0)
                + (1.0 / (k + re_) if cid in exact_ranks else 0.0)
            )
            candidate_scores[cid] = score
    else:
        v_norm = _normalize_scores(vec_pairs)
        l_norm = _normalize_scores(lex_pairs)
        w = cfg.linear_vec_weight
        for cid in set(v_norm.keys()) | set(l_norm.keys()):
            candidate_scores[cid] = w * v_norm.get(cid, 0.0) + (1.0 - w) * l_norm.get(cid, 0.0)

    ranked_cids = sorted(candidate_scores.keys(), key=lambda cid: (-candidate_scores[cid], cid))

    # Apply metadata filter if enabled
    eligible_cids: List[str] = []
    for cid in ranked_cids:
        meta = env.chunk_meta_by_id.get(cid)
        if not meta:
            continue
        if cfg.use_metadata_filter and not _passes_metadata_filter(meta, case, cfg):
            continue
        eligible_cids.append(cid)

    graph_expanded_ids: set[str] = set()
    if cfg.use_graph_expansion and eligible_cids:
        from apps.knowledge.graph import BoundedGraphTraversalService

        seeds = [
            {
                "chunk_id": cid,
                "document_id": env.chunk_meta_by_id[cid]["document_id"],
            }
            for cid in eligible_cids[:6]
        ]
        g_col_id = (
            env.collection_id_by_slug.get(rb.collection_scope)
            if rb.collection_scope
            else None
        )
        gres = BoundedGraphTraversalService.expand(
            seed_chunks=seeds,
            workspace_id=env.workspace_id,
            organization_id=env.org_id,
            as_of=rb.as_of,
            max_depth=2,
            max_nodes=12,
            timeout_ms=1000.0,
            collection_id=g_col_id,
        )
        for exp in gres.get("expanded_chunks", []):
            exp_cid = str(exp.get("chunk_id", ""))
            meta = env.chunk_meta_by_id.get(exp_cid)
            if not meta:
                continue
            if cfg.use_metadata_filter and not _passes_metadata_filter(meta, case, cfg):
                continue
            if exp_cid not in eligible_cids:
                eligible_cids.append(exp_cid)
                candidate_scores[exp_cid] = float(exp.get("rrf_score", 0.02))
                graph_expanded_ids.add(exp_cid)

    if cfg.use_reranker and eligible_cids:
        analysis = QueryUnderstandingService.analyze(query=q_clean, caller_as_of=rb.as_of)
        rerank_input: List[Dict[str, Any]] = []
        for cid in eligible_cids:
            meta = dict(env.chunk_meta_by_id[cid])
            meta["rrf_score"] = candidate_scores.get(cid, 0.01)
            meta["graph_expanded"] = cid in graph_expanded_ids
            meta["candidate_ranks"] = {
                "vector_rank": vec_ranks.get(cid),
                "lexical_rank": lex_ranks.get(cid),
            }
            rerank_input.append(meta)

        reranked = env.reranker.rerank(
            query=q_clean,
            candidates=rerank_input,
            top_k=cfg.top_k,
            min_relevance_threshold=0.05 if cfg.use_metadata_filter else 0.0,
            query_analysis=analysis,
        )
        hits: List[RetrievedHit] = []
        for item in reranked:
            if isinstance(item, tuple):
                score = float(item[0])
                chk = item[1]
                cid = str(getattr(chk, "id", ""))
            else:
                score = float(item.get("score", 0.0))
                cid = str(item.get("chunk_id", ""))
            meta = env.chunk_meta_by_id.get(cid)
            if not meta:
                continue
            hits.append(
                env._meta_to_hit(
                    meta,
                    score,
                    rank=len(hits) + 1,
                    vector_rank=vec_ranks.get(cid),
                    lexical_rank=lex_ranks.get(cid),
                    graph_expanded=cid in graph_expanded_ids,
                )
            )
        return hits[: cfg.top_k]

    hits = []
    for cid in eligible_cids[: cfg.top_k]:
        meta = env.chunk_meta_by_id[cid]
        hits.append(
            env._meta_to_hit(
                meta,
                candidate_scores[cid],
                rank=len(hits) + 1,
                vector_rank=vec_ranks.get(cid),
                lexical_rank=lex_ranks.get(cid),
                graph_expanded=cid in graph_expanded_ids,
            )
        )
    return hits


def run_benchmark_suite(
    dataset: GroundTruthDataset,
    corpus_manifest: Dict[str, Any],
    *,
    experiments: Optional[List[str]] = None,
    top_k: int = 20,
) -> Dict[str, Any]:
    """
    Runs selected (or all 9) retrieval experiments deterministically on `dataset`
    inside an isolated temporary SQLite + Qdrant environment.
    """
    configs = get_baseline_configs(top_k=top_k)
    selected_names = experiments or list(EXPERIMENT_ORDER)
    unknown = [n for n in selected_names if n not in configs]
    if unknown:
        raise ValueError(f"Unknown experiment names: {unknown}")

    experiment_outputs: Dict[str, Any] = {}
    with IsolatedCorpusEnvironment(corpus_manifest) as env:
        for exp_name in selected_names:
            cfg = configs[exp_name]
            per_query: List[QueryEvaluationResult] = []
            for case in dataset.cases:
                t0 = time.perf_counter()
                if cfg.use_existing_lore_service:
                    hits = _run_existing_lore(env, case, cfg)
                else:
                    hits = _run_controlled_experiment(env, case, cfg)
                latency_ms = (time.perf_counter() - t0) * 1000.0
                q_res = evaluate_single_query(case, hits, latency_ms=latency_ms, max_k=top_k)
                per_query.append(q_res)

            agg = aggregate_metrics(per_query)
            experiment_outputs[exp_name] = {
                "config": cfg.to_dict(),
                "summary": agg["summary"],
                "by_category": agg["by_category"],
                "by_language": agg["by_language"],
                "by_evidence_logic": agg["by_evidence_logic"],
                "per_query": [r.to_dict() for r in per_query],
            }

    return {
        "benchmark_schema_version": dataset.benchmark_version,
        "dataset_name": dataset.benchmark_name,
        "dataset_version": dataset.benchmark_version,
        "dataset_checksum_sha256": dataset.checksum_sha256,
        "corpus_version": corpus_manifest.get("corpus_version", "1.0.0"),
        "total_cases": len(dataset.cases),
        "run_timestamp_utc": datetime.now(dt_timezone.utc).isoformat(),
        "experiments_order": selected_names,
        "experiments": experiment_outputs,
    }
