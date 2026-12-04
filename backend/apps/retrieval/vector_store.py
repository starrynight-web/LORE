import os
import sys
import json
import math
import uuid
import logging
import threading
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple, Sequence, Union
from django.conf import settings

from apps.retrieval.embeddings import (
    DEFAULT_NORMALIZATION_POLICY,
    EMBEDDING_CONFIG_VERSION,
    EmbeddingCompatibilityError,
    EmbeddingFingerprint,
    EmbeddingIntegrityError,
    validate_embedding_batch,
    validate_embedding_vector,
)

logger = logging.getLogger(__name__)


class VectorStoreIsolationError(RuntimeError):
    """Raised when a test environment attempts to touch a live/protected vector store path."""


class VectorIdentityError(EmbeddingIntegrityError):
    """Raised when vector point IDs, payload chunk_ids, or canonical DB identities conflict."""


def normalize_uuid_str(val: Any) -> str:
    if val is None or val == "":
        return ""
    try:
        return str(uuid.UUID(str(val).strip()))
    except (ValueError, TypeError, AttributeError):
        return str(val).strip().lower()


def get_protected_live_qdrant_paths() -> List[Path]:
    paths: List[Path] = []
    base_dir = Path(getattr(settings, "BASE_DIR", Path(__file__).resolve().parent.parent.parent))
    candidates = [base_dir / "qdrant_storage"]
    custom_protected = os.environ.get("LORE_PROTECTED_QDRANT_PATH")
    if custom_protected:
        candidates.append(Path(custom_protected))
    for cand in candidates:
        try:
            resolved = Path(os.path.realpath(str(cand)))
            if resolved not in paths:
                paths.append(resolved)
        except Exception:
            pass
    return paths


def is_test_runtime() -> bool:
    if getattr(settings, "TESTING", False):
        return True
    if "pytest" in sys.modules or os.environ.get("PYTEST_CURRENT_TEST"):
        return True
    argv = [str(a).lower() for a in sys.argv[:3]]
    if any(a == "test" or a.endswith("pytest") or "pytest" in a for a in argv):
        return True
    return False


def _paths_overlap(a: Path, b: Path) -> bool:
    try:
        ra = Path(os.path.normcase(os.path.realpath(str(a))))
        rb = Path(os.path.normcase(os.path.realpath(str(b))))
    except Exception:
        return True
    if ra == rb:
        return True
    return (ra in rb.parents) or (rb in ra.parents)


def assert_test_vector_store_isolated(
    candidate_path: Optional[Union[str, Path]] = None,
    *,
    qdrant_url: Optional[str] = None,
) -> Path:
    """
    Fail-closed guard verifying test vector operations cannot resolve to or overlap
    the protected live qdrant_storage directory (including symlink/junction aliases).
    """
    eff_url = qdrant_url if qdrant_url is not None else getattr(settings, "QDRANT_URL", "")
    if eff_url and os.environ.get("LORE_ALLOW_REMOTE_TEST_QDRANT", "").lower() not in ("1", "true", "yes"):
        raise VectorStoreIsolationError(
            "Test runtime configured remote QDRANT_URL without LORE_ALLOW_REMOTE_TEST_QDRANT=1; refusing non-isolated vector access."
        )

    raw_path = (
        str(candidate_path)
        if candidate_path is not None
        else str(getattr(settings, "QDRANT_LOCAL_PATH", "") or os.environ.get("QDRANT_LOCAL_PATH", "") or "")
    )
    if not raw_path.strip():
        raise VectorStoreIsolationError(
            "Test QDRANT_LOCAL_PATH is empty; cannot fall back to live qdrant_storage directory."
        )
    if raw_path.strip() == ":memory:":
        return Path(":memory:")

    resolved = Path(os.path.realpath(raw_path))
    for protected in get_protected_live_qdrant_paths():
        if _paths_overlap(resolved, protected):
            raise VectorStoreIsolationError(
                f"Blocked test vector store initialization at '{resolved}': overlaps protected live storage '{protected}'. "
                "Configure an isolated temporary QDRANT_LOCAL_PATH."
            )
    return resolved


def validate_canonical_chunk_records(
    ids: Sequence[str],
    payloads: Sequence[Dict[str, Any]],
    *,
    chunks: Optional[Sequence[Any]] = None,
    allow_parent: bool = False,
) -> None:
    """
    Enforces LORE's canonical chunk/vector identity contract:
      str(DocumentChunk.id) == DocumentChunk.vector_id == point.id == payload['chunk_id']
    plus valid document_id/workspace_id ownership and non-parent eligibility.
    """
    if len(ids) != len(payloads):
        raise VectorIdentityError(f"Mismatched ids ({len(ids)}) and payloads ({len(payloads)}).")
    if chunks is not None and len(chunks) != len(ids):
        raise VectorIdentityError(f"Mismatched chunks ({len(chunks)}) and ids ({len(ids)}).")

    seen_ids = set()
    for i, raw_pid in enumerate(ids):
        pid = normalize_uuid_str(raw_pid)
        if not pid:
            raise VectorIdentityError(f"Empty vector point ID at index {i}.")
        try:
            uuid.UUID(pid)
        except ValueError as exc:
            raise VectorIdentityError(f"Vector point ID at index {i} is not a valid UUID: {raw_pid!r}") from exc
        if pid in seen_ids:
            raise VectorIdentityError(f"Duplicate canonical vector point ID '{pid}' in upsert batch.")
        seen_ids.add(pid)

        pl = payloads[i] or {}
        pl_cid = normalize_uuid_str(pl.get("chunk_id"))
        if not pl_cid or pl_cid != pid:
            raise VectorIdentityError(
                f"Canonical identity mismatch at index {i}: point_id='{pid}' != payload['chunk_id']='{pl_cid}'."
            )
        if not allow_parent and str(pl.get("chunk_level") or "").lower() == "parent":
            raise VectorIdentityError(f"Parent chunk '{pid}' cannot be indexed into searchable vectors.")
        if not normalize_uuid_str(pl.get("document_id")):
            raise VectorIdentityError(f"Payload missing document_id for canonical chunk '{pid}'.")
        if not normalize_uuid_str(pl.get("workspace_id")):
            raise VectorIdentityError(f"Payload missing workspace_id for canonical chunk '{pid}'.")

        if chunks is not None:
            chk = chunks[i]
            chk_id = normalize_uuid_str(getattr(chk, "id", ""))
            chk_vid = normalize_uuid_str(getattr(chk, "vector_id", ""))
            chk_level = str(getattr(chk, "chunk_level", "standard") or "standard").lower()
            if not allow_parent and chk_level == "parent":
                raise VectorIdentityError(f"Refusing vector upsert for parent DocumentChunk '{chk_id}'.")
            if chk_id != pid:
                raise VectorIdentityError(f"DB chunk ID '{chk_id}' != target vector point ID '{pid}'.")
            if chk_vid and chk_vid != pid:
                raise VectorIdentityError(f"DB vector_id '{chk_vid}' != canonical chunk ID '{pid}'.")
            chk_doc = normalize_uuid_str(getattr(chk, "document_id", ""))
            chk_ws = normalize_uuid_str(getattr(chk, "workspace_id", ""))
            if chk_doc and normalize_uuid_str(pl.get("document_id")) != chk_doc:
                raise VectorIdentityError(f"Payload document_id mismatch for chunk '{pid}'.")
            if chk_ws and normalize_uuid_str(pl.get("workspace_id")) != chk_ws:
                raise VectorIdentityError(f"Payload workspace_id mismatch for chunk '{pid}'.")

SECURITY_LOCKED_FILTER_KEYS = frozenset({
    'organization_id',
    'workspace_id',
    'collection_id',
    'allowed_roles',
    'access_level',
    'allowed_users',
})

UNSAFE_DOCUMENT_STATUSES = frozenset({
    'quarantined',
    'failed',
    'deleted',
    'uploaded',
    'draft',
    'needs_review',
    'queued',
})

SUPPORTED_METADATA_FILTER_KEYS = frozenset({
    'document',
    'document_id',
    'document_code',
    'page',
    'page_number',
    'page_range',
    'section',
    'section_identifier',
    'entity',
    'version',
    'document_version',
    'date',
    'effective_as_of',
    'language',
    'status',
    'governance_status',
    'document_status',
    'source_type',
    'document_type',
})


def validate_and_merge_filters(
    locked_security_filters: Dict[str, Any],
    user_metadata_filters: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any], List[str]]:
    """
    Validates optional metadata filters and guarantees caller-locked tenant, workspace,
    collection, and ACL boundary filters can NEVER be overridden.
    Returns (qdrant_exact_filters, validated_metadata_filters, rejected_override_reasons).
    """
    qdrant_filters: Dict[str, Any] = {}
    for k, v in (locked_security_filters or {}).items():
        if v is not None and v != "":
            qdrant_filters[k] = v

    validated: Dict[str, Any] = {}
    rejected: List[str] = []

    if not user_metadata_filters or not isinstance(user_metadata_filters, dict):
        return qdrant_filters, validated, rejected

    for raw_k, raw_v in user_metadata_filters.items():
        if raw_v is None or raw_v == "":
            continue
        key = str(raw_k).strip().lower()
        if key in SECURITY_LOCKED_FILTER_KEYS or key in {'org_id', 'workspace', 'organization', 'collection'}:
            rejected.append(f"REJECTED_SECURITY_OVERRIDE:{raw_k}")
            continue
        if key not in SUPPORTED_METADATA_FILTER_KEYS:
            rejected.append(f"REJECTED_UNSUPPORTED_FILTER:{raw_k}")
            continue

        # Normalize aliases cleanly; never overwrite a caller-locked document_id scope
        if key in ('document', 'document_id'):
            if 'document_id' in qdrant_filters:
                rejected.append(f"REJECTED_SECURITY_OVERRIDE:{raw_k}")
                continue
            validated['document_id'] = str(raw_v) if not isinstance(raw_v, (list, tuple, set)) else [str(x) for x in raw_v]
            qdrant_filters['document_id'] = validated['document_id']
        elif key == 'document_code':
            validated['document_code'] = str(raw_v).upper()
            qdrant_filters['document_code'] = validated['document_code']
        elif key in ('page', 'page_number'):
            try:
                pnum = int(raw_v)
                if pnum >= 1:
                    validated['page_number'] = pnum
                    qdrant_filters['page_number'] = pnum
                else:
                    rejected.append("REJECTED_INVALID_PAGE_NUMBER")
            except (TypeError, ValueError):
                rejected.append("REJECTED_INVALID_PAGE_NUMBER")
        elif key == 'page_range' and isinstance(raw_v, (list, tuple)) and len(raw_v) == 2:
            try:
                lo, hi = int(raw_v[0]), int(raw_v[1])
                if 1 <= lo <= hi:
                    validated['page_range'] = (lo, hi)
                else:
                    rejected.append("REJECTED_INVALID_PAGE_RANGE")
            except (TypeError, ValueError):
                rejected.append("REJECTED_INVALID_PAGE_RANGE")
        elif key in ('section', 'section_identifier'):
            validated['section_identifier'] = str(raw_v).strip()
        elif key in ('version', 'document_version'):
            try:
                ver = int(raw_v)
                if ver >= 1:
                    validated['document_version'] = ver
                    qdrant_filters['document_version'] = ver
                else:
                    rejected.append("REJECTED_INVALID_VERSION")
            except (TypeError, ValueError):
                rejected.append("REJECTED_INVALID_VERSION")
        elif key in ('status', 'governance_status', 'document_status'):
            vals = list(raw_v) if isinstance(raw_v, (list, tuple, set)) else [raw_v]
            safe_vals = [str(x).strip().lower() for x in vals if str(x).strip().lower() not in UNSAFE_DOCUMENT_STATUSES]
            blocked_vals = [str(x).strip().lower() for x in vals if str(x).strip().lower() in UNSAFE_DOCUMENT_STATUSES]
            if blocked_vals:
                rejected.append(f"REJECTED_UNSAFE_STATUS:{','.join(blocked_vals)}")
            if safe_vals:
                validated['status'] = safe_vals[0] if len(safe_vals) == 1 else safe_vals
        elif key in ('source_type', 'document_type'):
            validated['source_type'] = str(raw_v).strip().lower()
        elif key == 'language':
            validated['language'] = str(raw_v).strip().lower()
        elif key in ('date', 'effective_as_of'):
            validated['effective_as_of'] = str(raw_v).strip()[:10]
        elif key == 'entity':
            validated['entity'] = str(raw_v).strip()

    return qdrant_filters, validated, rejected


def apply_diversity_and_calibration(
    hits: List[Dict[str, Any]],
    *,
    limit: int,
    min_score: Optional[float] = None,
    max_per_document: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Applies optional calibrated similarity threshold and per-document diversity bounds
    to dense candidate pools before fusion.
    """
    filtered: List[Dict[str, Any]] = []
    doc_counts: Dict[str, int] = {}
    overflow: List[Dict[str, Any]] = []

    for h in hits:
        raw_score = float(h.get('score', 0.0))
        if min_score is not None and raw_score < float(min_score):
            continue
        # Preserve raw cosine score and calibrated [0, 1] similarity
        h_copy = dict(h)
        h_copy['calibrated_score'] = round(max(0.0, min(1.0, (raw_score + 1.0) / 2.0 if raw_score < 0 else raw_score)), 6)
        doc_id = str((h_copy.get('payload') or {}).get('document_id', ''))
        if max_per_document and doc_id:
            cnt = doc_counts.get(doc_id, 0)
            if cnt >= max_per_document:
                overflow.append(h_copy)
                continue
            doc_counts[doc_id] = cnt + 1
        filtered.append(h_copy)
        if len(filtered) >= limit:
            break

    # Backfill from overflow only if diverse set has fewer than requested limit
    if len(filtered) < limit and overflow:
        for h_copy in overflow:
            filtered.append(h_copy)
            if len(filtered) >= limit:
                break
    return filtered[:limit]


class BaseVectorStore:
    vector_dim: int = 384

    def upsert_chunks(
        self,
        collection_name: str,
        vectors: List[List[float]],
        payloads: List[Dict[str, Any]],
        ids: List[str],
        embedding_fingerprint: Optional[Dict[str, Any]] = None,
    ):
        raise NotImplementedError

    def search(
        self,
        collection_name: str,
        query_vector: List[float],
        filter_dict: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        embedding_fingerprint: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def search_lexical(self, collection_name: str, query_text: str, filter_dict: Optional[Dict[str, Any]] = None, limit: int = 10) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def search_hybrid(self, collection_name: str, query_vector: List[float], query_text: str, filter_dict: Optional[Dict[str, Any]] = None, alpha: float = 0.5, limit: int = 10) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def delete_document_chunks(self, collection_name: str, document_id: str):
        raise NotImplementedError

    def count_document_chunks(self, collection_name: str, document_id: str) -> int:
        raise NotImplementedError

    def list_indexed_document_ids(self, collection_name: str) -> set:
        raise NotImplementedError

    def get_collection_fingerprint(self, collection_name: str) -> Optional[Dict[str, Any]]:
        return None

    def clear_collection_fingerprint(self, collection_name: str) -> None:
        return None

    def verify_collection_compatibility(
        self,
        collection_name: str,
        incoming_fingerprint: Optional[Dict[str, Any]],
    ) -> Tuple[bool, Optional[str]]:
        if not incoming_fingerprint:
            return True, None
        bound = self.get_collection_fingerprint(collection_name)
        if not bound:
            return True, None
        return EmbeddingFingerprint.from_dict(bound).is_compatible_with(incoming_fingerprint)


class QdrantVectorStore(BaseVectorStore):
    """
    Qdrant vector store adapter:
    Supports local embedded file storage or remote Qdrant service.
    Reuses a process-wide shared client to prevent storage folder locks
    and disparate in-memory fallback instances.
    """
    _shared_client = None
    _shared_client_target: Optional[str] = None
    _client_lock = threading.RLock()
    _client_fingerprints: Dict[int, Dict[str, Dict[str, Any]]] = {}
    _known_collections: Dict[int, set] = {}

    def __init__(self, vector_dim: int = 384):
        self.vector_dim = vector_dim
        self.client = None
        self._storage_path: Optional[str] = None
        self._bridge: Any = None
        self._init_client()

    def _init_client(self):
        with QdrantVectorStore._client_lock:
            qdrant_url = getattr(settings, 'QDRANT_URL', '')
            bridge_url = (
                getattr(settings, 'LORE_LOCAL_QDRANT_BRIDGE_URL', '')
                or os.environ.get('LORE_LOCAL_QDRANT_BRIDGE_URL', '')
            ).strip()
            bridge_owned = os.environ.get('LORE_LOCAL_QDRANT_BRIDGE_OWNED', '').lower() in ('1', 'true', 'yes')
            if (
                not qdrant_url
                and bridge_url
                and not bridge_owned
                and not is_test_runtime()
            ):
                from apps.retrieval.local_qdrant_bridge import LocalQdrantBridgeClient
                bridge_token = (
                    getattr(settings, 'LORE_LOCAL_QDRANT_BRIDGE_TOKEN', '')
                    or os.environ.get('LORE_LOCAL_QDRANT_BRIDGE_TOKEN', '')
                )
                self._bridge = LocalQdrantBridgeClient(bridge_url, token=bridge_token)
                self.client = self._bridge
                return

            self._bridge = None
            if qdrant_url:
                storage_path = None
                if is_test_runtime():
                    assert_test_vector_store_isolated(qdrant_url=qdrant_url)
                desired_target = f"url:{qdrant_url}"
            else:
                default_live = os.path.join(settings.BASE_DIR, 'qdrant_storage')
                storage_path = getattr(settings, 'QDRANT_LOCAL_PATH', '') or os.environ.get('QDRANT_LOCAL_PATH', '') or default_live
                if is_test_runtime():
                    isolated_path = assert_test_vector_store_isolated(storage_path, qdrant_url='')
                    storage_path = str(isolated_path)
                desired_target = f"path:{os.path.realpath(storage_path) if storage_path != ':memory:' else ':memory:'}"

            if QdrantVectorStore._shared_client is not None:
                if QdrantVectorStore._shared_client_target == desired_target:
                    self.client = QdrantVectorStore._shared_client
                    self._storage_path = None if qdrant_url or storage_path == ':memory:' else storage_path
                    return
                # Target path/URL changed cleanly close previous client before re-opening
                old_cid = id(QdrantVectorStore._shared_client)
                try:
                    if hasattr(QdrantVectorStore._shared_client, 'close'):
                        QdrantVectorStore._shared_client.close()
                except Exception:
                    pass
                QdrantVectorStore._client_fingerprints.pop(old_cid, None)
                QdrantVectorStore._known_collections.pop(old_cid, None)
                QdrantVectorStore._shared_client = None
                QdrantVectorStore._shared_client_target = None

            try:
                from qdrant_client import QdrantClient
                from qdrant_client.http import models as rest_models
                self.models = rest_models

                if qdrant_url:
                    api_key = getattr(settings, 'QDRANT_API_KEY', None)
                    self.client = QdrantClient(url=qdrant_url, api_key=api_key)
                elif storage_path == ':memory:':
                    self._storage_path = None
                    self.client = QdrantClient(':memory:')
                else:
                    os.makedirs(storage_path, exist_ok=True)
                    self._storage_path = storage_path
                    self.client = QdrantClient(path=storage_path)

                QdrantVectorStore._shared_client = self.client
                QdrantVectorStore._shared_client_target = desired_target

            except Exception as e:
                err_msg = str(e)
                logger.warning(f"Could not initialize primary QdrantClient: {err_msg}.")
                replica_client = None
                if not is_test_runtime() and ("already accessed by another instance" in err_msg or "locked" in err_msg.lower()):
                    try:
                        import shutil, tempfile
                        replica_dir = os.path.join(tempfile.gettempdir(), f"lore_qdrant_replica_{os.getpid()}")
                        shutil.rmtree(replica_dir, ignore_errors=True)
                        shutil.copytree(storage_path, replica_dir, ignore=shutil.ignore_patterns('*.lock', '.lock'))
                        from qdrant_client import QdrantClient
                        self._storage_path = replica_dir
                        replica_client = QdrantClient(path=replica_dir)
                        logger.info(f"Initialized concurrent Qdrant replica client at {replica_dir}")
                    except Exception as re_err:
                        logger.warning(f"Could not initialize Qdrant replica: {re_err}")

                if replica_client is not None:
                    self.client = replica_client
                    QdrantVectorStore._shared_client = self.client
                    QdrantVectorStore._shared_client_target = f"path:{os.path.realpath(self._storage_path)}"
                elif is_test_runtime():
                    raise VectorStoreIsolationError(
                        f"Isolated test Qdrant initialization failed at '{storage_path}': {e}"
                    ) from e
                else:
                    logger.warning("Falling back to shared in-memory mode.")
                    try:
                        from qdrant_client import QdrantClient
                        self._storage_path = None
                        self.client = QdrantClient(":memory:")
                        QdrantVectorStore._shared_client = self.client
                        QdrantVectorStore._shared_client_target = "path::memory:"
                    except Exception:
                        self.client = None

    def _fingerprint_file_path(self) -> Optional[str]:
        if not self._storage_path:
            return None
        return os.path.join(self._storage_path, ".lore_index_fingerprints.json")

    def _load_fingerprints_map(self) -> Dict[str, Dict[str, Any]]:
        if not self.client:
            return {}
        cid = id(self.client)
        in_mem = QdrantVectorStore._client_fingerprints.get(cid)
        if in_mem is not None:
            return dict(in_mem)
        fp_path = self._fingerprint_file_path()
        if fp_path and os.path.exists(fp_path):
            try:
                with open(fp_path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    QdrantVectorStore._client_fingerprints[cid] = dict(data)
                    return dict(data)
            except Exception as ex:
                logger.warning("Could not load Qdrant index fingerprint metadata: %s", ex)
        return {}

    def _save_fingerprints_map(self, data: Dict[str, Dict[str, Any]]) -> None:
        if not self.client:
            return
        with QdrantVectorStore._client_lock:
            QdrantVectorStore._client_fingerprints[id(self.client)] = dict(data)
            fp_path = self._fingerprint_file_path()
            if fp_path:
                try:
                    os.makedirs(os.path.dirname(fp_path), exist_ok=True)
                    with open(fp_path, "w", encoding="utf-8") as fh:
                        json.dump(data, fh, indent=2, sort_keys=True)
                except Exception as ex:
                    logger.warning("Could not persist Qdrant index fingerprint metadata: %s", ex)

    def get_collection_fingerprint(self, collection_name: str) -> Optional[Dict[str, Any]]:
        if self._bridge is not None:
            return self._bridge.call("get_collection_fingerprint", {"collection_name": collection_name})
        return self._load_fingerprints_map().get(collection_name)

    def clear_collection_fingerprint(self, collection_name: str) -> None:
        if self._bridge is not None:
            self._bridge.call("clear_collection_fingerprint", {"collection_name": collection_name})
            return
        with QdrantVectorStore._client_lock:
            fp_map = self._load_fingerprints_map()
            if collection_name in fp_map:
                fp_map.pop(collection_name, None)
                self._save_fingerprints_map(fp_map)

    def _bind_or_verify_fingerprint(
        self,
        collection_name: str,
        incoming_fingerprint: Optional[Dict[str, Any]],
        *,
        bind_if_absent: bool,
    ) -> Optional[Dict[str, Any]]:
        if not incoming_fingerprint:
            return self.get_collection_fingerprint(collection_name)
        fp_map = self._load_fingerprints_map()
        existing = fp_map.get(collection_name)
        incoming_obj = EmbeddingFingerprint.from_dict(incoming_fingerprint)
        if int(incoming_obj.dimensions) != int(self.vector_dim):
            raise EmbeddingCompatibilityError(
                f"Vector dimension mismatch for collection '{collection_name}': "
                f"embedding produces {incoming_obj.dimensions}, store expects {self.vector_dim}."
            )
        if existing is not None:
            ok, reason = EmbeddingFingerprint.from_dict(existing).is_compatible_with(incoming_obj)
            if not ok:
                raise EmbeddingCompatibilityError(
                    f"Incompatible embedding fingerprint for collection '{collection_name}': {reason}. "
                    "Full workspace/collection reindex is required before mixing models or providers."
                )
            return existing
        if bind_if_absent:
            normalized_fp = incoming_obj.to_dict()
            fp_map[collection_name] = normalized_fp
            self._save_fingerprints_map(fp_map)
            return normalized_fp
        return None

    def recreate_collection_for_reindex(
        self,
        collection_name: str,
        *,
        vector_dim: Optional[int] = None,
        embedding_fingerprint: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Drops all existing points and recreates a collection cleanly for full model-upgrade reindexing."""
        if self._bridge is not None:
            self._bridge.call("recreate_collection_for_reindex", {
                "collection_name": collection_name,
                "vector_dim": vector_dim,
                "embedding_fingerprint": embedding_fingerprint,
            })
            return
        if vector_dim is not None:
            self.vector_dim = int(vector_dim)
        self.clear_collection_fingerprint(collection_name)
        if self.client:
            try:
                from qdrant_client.http import models as rest_models
                # Purge points explicitly before deleting collection (local Qdrant retains orphaned SQLite rows otherwise)
                while True:
                    scroll_res = self.client.scroll(
                        collection_name=collection_name,
                        limit=250,
                        with_payload=False,
                        with_vectors=False,
                    )
                    pts = scroll_res[0] if isinstance(scroll_res, tuple) else scroll_res
                    if not pts:
                        break
                    self.client.delete(
                        collection_name=collection_name,
                        points_selector=rest_models.PointIdsList(points=[p.id for p in pts]),
                    )
            except Exception:
                pass
            try:
                self.client.delete_collection(collection_name=collection_name)
                QdrantVectorStore._known_collections.get(id(self.client), set()).discard(collection_name)
            except Exception:
                pass
            self._ensure_collection(collection_name)
        if embedding_fingerprint:
            self._bind_or_verify_fingerprint(collection_name, embedding_fingerprint, bind_if_absent=True)

    def _ensure_collection(self, collection_name: str):
        if not self.client:
            return
        client_id = id(self.client)
        known = QdrantVectorStore._known_collections.get(client_id)
        if known and collection_name in known:
            return
        try:
            from qdrant_client.http import models as rest_models
            collections = self.client.get_collections().collections
            known_set = {c.name for c in collections}
            if collection_name not in known_set:
                self.client.create_collection(
                    collection_name=collection_name,
                    vectors_config=rest_models.VectorParams(
                        size=self.vector_dim,
                        distance=rest_models.Distance.COSINE
                    )
                )
                known_set.add(collection_name)
            QdrantVectorStore._known_collections[client_id] = known_set
        except Exception as e:
            logger.warning(f"Error ensuring collection {collection_name}: {e}")

    def upsert_chunks(
        self,
        collection_name: str,
        vectors: List[List[float]],
        payloads: List[Dict[str, Any]],
        ids: List[str],
        embedding_fingerprint: Optional[Dict[str, Any]] = None,
        *,
        validate_canonical: bool = False,
        chunks: Optional[Sequence[Any]] = None,
        allow_parent: bool = False,
    ):
        if self._bridge is not None:
            from apps.retrieval.local_qdrant_bridge import _serialize_chunk_for_bridge
            if not vectors and not ids:
                return True
            if len(ids) != len(vectors) or len(payloads) != len(vectors):
                raise EmbeddingIntegrityError(
                    f"Mismatched upsert lengths: ids={len(ids)}, vectors={len(vectors)}, payloads={len(payloads)}."
                )
            batch_size = 256
            res = True
            for start_i in range(0, len(vectors), batch_size):
                end_i = start_i + batch_size
                res = self._bridge.call("upsert_chunks", {
                    "collection_name": collection_name,
                    "vectors": vectors[start_i:end_i],
                    "payloads": payloads[start_i:end_i],
                    "ids": ids[start_i:end_i],
                    "embedding_fingerprint": embedding_fingerprint,
                    "validate_canonical": validate_canonical,
                    "chunks": [_serialize_chunk_for_bridge(c) for c in chunks[start_i:end_i]] if chunks is not None else None,
                    "allow_parent": allow_parent,
                })
            return res
        if not vectors and not ids:
            return
        if len(ids) != len(vectors) or len(payloads) != len(vectors):
            raise EmbeddingIntegrityError(
                f"Mismatched upsert lengths: ids={len(ids)}, vectors={len(vectors)}, payloads={len(payloads)}."
            )
        if validate_canonical or chunks is not None:
            validate_canonical_chunk_records(
                ids, payloads, chunks=chunks, allow_parent=allow_parent
            )

        norm_policy = (embedding_fingerprint or {}).get("normalization_policy", DEFAULT_NORMALIZATION_POLICY)
        validated_vectors = validate_embedding_batch(
            vectors,
            expected_count=len(ids),
            expected_dim=self.vector_dim,
            normalization_policy=norm_policy,
        )
        bound_fp = self._bind_or_verify_fingerprint(
            collection_name, embedding_fingerprint, bind_if_absent=True
        )

        if not self.client:
            return
        self._ensure_collection(collection_name)
        try:
            from qdrant_client.http import models as rest_models
            points = []
            for i in range(len(ids)):
                pt_payload = dict(payloads[i] or {})
                if bound_fp:
                    pt_payload.setdefault("embedding_fingerprint", bound_fp.get("fingerprint_id", ""))
                    pt_payload.setdefault("embedding_provider", bound_fp.get("provider", ""))
                    pt_payload.setdefault("embedding_model", bound_fp.get("model_name", ""))
                    pt_payload.setdefault("embedding_model_revision", bound_fp.get("model_revision", ""))
                    pt_payload.setdefault("embedding_provenance", "FRESH_VERIFIED")
                points.append(
                    rest_models.PointStruct(
                        id=ids[i],
                        vector=validated_vectors[i],
                        payload=pt_payload,
                    )
                )
            for start_p in range(0, len(points), 512):
                self.client.upsert(collection_name=collection_name, points=points[start_p:start_p + 512])
            return True
        except Exception as e:
            logger.error(f"Error upserting vectors to Qdrant: {e}")
            raise

    def upsert_canonical_chunks(
        self,
        collection_name: str,
        chunks: Sequence[Any],
        vectors: List[List[float]],
        payloads: List[Dict[str, Any]],
        *,
        embedding_fingerprint: Optional[Dict[str, Any]] = None,
    ):
        ids = [str(getattr(c, "id", "")) for c in chunks]
        return self.upsert_chunks(
            collection_name=collection_name,
            vectors=vectors,
            payloads=payloads,
            ids=ids,
            embedding_fingerprint=embedding_fingerprint,
            validate_canonical=True,
            chunks=chunks,
            allow_parent=False,
        )

    def replace_document_chunks_safely(
        self,
        collection_name: str,
        document_id: str,
        chunks: Sequence[Any],
        vectors: List[List[float]],
        payloads: List[Dict[str, Any]],
        *,
        embedding_fingerprint: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Validates replacement embeddings and canonical identity BEFORE deleting any existing
        vectors, ensuring a validation failure never leaves a document unindexed.
        """
        if self._bridge is not None:
            from apps.retrieval.local_qdrant_bridge import _serialize_chunk_for_bridge
            return self._bridge.call("replace_document_chunks_safely", {
                "collection_name": collection_name,
                "document_id": document_id,
                "chunks": [_serialize_chunk_for_bridge(c) for c in chunks],
                "vectors": vectors,
                "payloads": payloads,
                "embedding_fingerprint": embedding_fingerprint,
            })
        doc_id_norm = normalize_uuid_str(document_id)
        if not doc_id_norm:
            raise VectorIdentityError("replace_document_chunks_safely requires a valid document_id.")
        ids = [str(getattr(c, "id", "")) for c in chunks]
        validate_canonical_chunk_records(ids, payloads, chunks=chunks, allow_parent=False)
        norm_policy = (embedding_fingerprint or {}).get("normalization_policy", DEFAULT_NORMALIZATION_POLICY)
        validated_vectors = validate_embedding_batch(
            vectors,
            expected_count=len(ids),
            expected_dim=self.vector_dim,
            normalization_policy=norm_policy,
        )
        # Verify fingerprint compatibility before mutating existing points
        self._bind_or_verify_fingerprint(collection_name, embedding_fingerprint, bind_if_absent=True)

        existing = self.enumerate_collection_points(
            collection_name, document_id=doc_id_norm, with_vectors=False
        )
        new_id_set = {normalize_uuid_str(i) for i in ids}
        obsolete_ids = [
            p["id"] for p in existing.get("points", []) if normalize_uuid_str(p["id"]) not in new_id_set
        ]

        if chunks:
            self.upsert_chunks(
                collection_name=collection_name,
                vectors=validated_vectors,
                payloads=payloads,
                ids=ids,
                embedding_fingerprint=embedding_fingerprint,
                validate_canonical=True,
                chunks=chunks,
                allow_parent=False,
            )
        if obsolete_ids:
            self.delete_verified(collection_name, chunk_ids=obsolete_ids, document_id=doc_id_norm)
        elif not chunks:
            self.delete_verified(collection_name, document_id=doc_id_norm)
        return {
            "document_id": doc_id_norm,
            "upserted_count": len(ids),
            "deleted_obsolete_count": len(obsolete_ids),
        }

    def search(
        self,
        collection_name: str,
        query_vector: List[float],
        filter_dict: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        embedding_fingerprint: Optional[Dict[str, Any]] = None,
        min_score: Optional[float] = None,
        max_per_document: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        if self._bridge is not None:
            return self._bridge.call("search", {
                "collection_name": collection_name,
                "query_vector": query_vector,
                "filter_dict": filter_dict,
                "limit": limit,
                "embedding_fingerprint": embedding_fingerprint,
                "min_score": min_score,
                "max_per_document": max_per_document,
            })
        norm_policy = (embedding_fingerprint or {}).get("normalization_policy", DEFAULT_NORMALIZATION_POLICY)
        validated_query = validate_embedding_vector(
            query_vector,
            expected_dim=self.vector_dim,
            normalization_policy=norm_policy,
            context_label="query_vector",
        )
        self._bind_or_verify_fingerprint(
            collection_name, embedding_fingerprint, bind_if_absent=False
        )

        if not self.client:
            return []
        self._ensure_collection(collection_name)
        try:
            from qdrant_client.http import models as rest_models
            query_filter = None
            post_filters: Dict[str, Any] = {}
            if filter_dict:
                must_conditions = []
                for k, v in filter_dict.items():
                    if v is None or v == "":
                        continue
                    if k in ('page_range', 'entity', 'effective_as_of'):
                        post_filters[k] = v
                        continue
                    if isinstance(v, (list, tuple, set)):
                        v_list = [str(x) for x in v]
                        must_conditions.append(
                            rest_models.FieldCondition(key=k, match=rest_models.MatchAny(any=v_list))
                        )
                    else:
                        must_conditions.append(
                            rest_models.FieldCondition(key=k, match=rest_models.MatchValue(value=v))
                        )
                if must_conditions:
                    query_filter = rest_models.Filter(must=must_conditions)

            fetch_limit = max(limit * 2, limit + 15) if (max_per_document or post_filters) else limit

            if hasattr(self.client, 'query_points'):
                response = self.client.query_points(
                    collection_name=collection_name,
                    query=validated_query,
                    query_filter=query_filter,
                    limit=fetch_limit
                )
                hits = getattr(response, 'points', response)
            elif hasattr(self.client, 'search'):
                hits = self.client.search(
                    collection_name=collection_name,
                    query_vector=validated_query,
                    query_filter=query_filter,
                    limit=fetch_limit
                )
            else:
                hits = []

            out = []
            for hit in hits:
                payload = hit.payload or {}
                if post_filters:
                    p_num = int(payload.get('page_number', 1) or 1)
                    if 'page_range' in post_filters:
                        lo, hi = post_filters['page_range']
                        if not (lo <= p_num <= hi):
                            continue
                    if 'entity' in post_filters:
                        ent = str(post_filters['entity']).lower()
                        blob = f"{payload.get('document_title', '')} {payload.get('text', '')}".lower()
                        if ent not in blob:
                            continue
                out.append({
                    'id': str(hit.id),
                    'score': float(hit.score),
                    'payload': payload
                })
            return apply_diversity_and_calibration(
                out,
                limit=limit,
                min_score=min_score,
                max_per_document=max_per_document,
            )
        except Exception as e:
            logger.warning(f"Error searching Qdrant: {e}")
            return []

    def search_lexical(self, collection_name: str, query_text: str, filter_dict: Optional[Dict[str, Any]] = None, limit: int = 10) -> List[Dict[str, Any]]:
        if self._bridge is not None:
            return self._bridge.call("search_lexical", {
                "collection_name": collection_name,
                "query_text": query_text,
                "filter_dict": filter_dict,
                "limit": limit,
            })
        if not self.client:
            return []
        self._ensure_collection(collection_name)
        try:
            scroll_res = self.client.scroll(
                collection_name=collection_name,
                limit=max(limit * 5, 50),
                with_payload=True,
                with_vectors=False
            )
            points = scroll_res[0] if isinstance(scroll_res, tuple) else scroll_res
            query_terms = set(query_text.lower().split())
            results = []
            for p in points:
                payload = p.payload or {}
                if filter_dict:
                    match = True
                    for fk, fv in filter_dict.items():
                        if isinstance(fv, (list, tuple, set)):
                            val = payload.get(fk)
                            if isinstance(val, (list, tuple, set)):
                                if not any(x in fv for x in val):
                                    match = False
                                    break
                            elif val not in fv and str(val) not in [str(x) for x in fv]:
                                match = False
                                break
                        else:
                            if str(payload.get(fk, '')) != str(fv):
                                match = False
                                break
                    if not match:
                        continue
                text = str(payload.get('text', '')).lower()
                overlap = sum(1 for term in query_terms if term in text)
                if overlap > 0:
                    score = overlap / max(1, len(query_terms))
                    results.append({'id': str(p.id), 'score': float(score), 'payload': payload})
            results.sort(key=lambda x: x['score'], reverse=True)
            return results[:limit]
        except Exception as e:
            logger.warning(f"Error in Qdrant search_lexical: {e}")
            return []

    def search_hybrid(
        self,
        collection_name: str,
        query_vector: List[float],
        query_text: str,
        filter_dict: Optional[Dict[str, Any]] = None,
        alpha: float = 0.5,
        limit: int = 10,
        use_rrf: bool = True,
        rrf_k: float = 60.0,
        dense_top_k: Optional[int] = None,
        lexical_top_k: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        d_k = dense_top_k or max(limit * 3, 25)
        l_k = lexical_top_k or max(limit * 3, 25)
        dense_hits = self.search(collection_name=collection_name, query_vector=query_vector, filter_dict=filter_dict, limit=d_k)
        lexical_hits = self.search_lexical(collection_name=collection_name, query_text=query_text, filter_dict=filter_dict, limit=l_k)

        if use_rrf:
            k_val = float(rrf_k)
            combined: Dict[str, Dict[str, Any]] = {}
            for rank, d in enumerate(dense_hits, start=1):
                cid = d['id']
                combined[cid] = {
                    'score': 1.0 / (k_val + rank),
                    'payload': d['payload'],
                    'dense_rank': rank,
                    'lexical_rank': None,
                }
            for rank, l in enumerate(lexical_hits, start=1):
                cid = l['id']
                lex_rrf = 1.0 / (k_val + rank)
                if cid in combined:
                    combined[cid]['score'] += lex_rrf
                    combined[cid]['lexical_rank'] = rank
                else:
                    combined[cid] = {
                        'score': lex_rrf,
                        'payload': l['payload'],
                        'dense_rank': None,
                        'lexical_rank': rank,
                    }
            out = [
                {
                    'id': k,
                    'score': round(v['score'], 6),
                    'payload': v['payload'],
                    'dense_rank': v['dense_rank'],
                    'lexical_rank': v['lexical_rank'],
                }
                for k, v in combined.items()
            ]
        else:
            # Validated min-max score normalization before convex blend
            d_vals = [float(d['score']) for d in dense_hits]
            l_vals = [float(l['score']) for l in lexical_hits]
            d_lo, d_hi = (min(d_vals), max(d_vals)) if d_vals else (0.0, 1.0)
            l_lo, l_hi = (min(l_vals), max(l_vals)) if l_vals else (0.0, 1.0)
            combined = {}
            for d in dense_hits:
                d_norm = 1.0 if d_hi <= d_lo else (float(d['score']) - d_lo) / (d_hi - d_lo)
                combined[d['id']] = {'score': alpha * d_norm, 'payload': d['payload']}
            for l in lexical_hits:
                l_norm = 1.0 if l_hi <= l_lo else (float(l['score']) - l_lo) / (l_hi - l_lo)
                if l['id'] in combined:
                    combined[l['id']]['score'] += (1.0 - alpha) * l_norm
                else:
                    combined[l['id']] = {'score': (1.0 - alpha) * l_norm, 'payload': l['payload']}
            out = [{'id': k, 'score': round(v['score'], 6), 'payload': v['payload']} for k, v in combined.items()]

        out.sort(key=lambda x: (-x['score'], x['id']))
        return out[:limit]

    def delete_document_chunks(self, collection_name: str, document_id: str):
        if self._bridge is not None:
            return self._bridge.call("delete_document_chunks", {
                "collection_name": collection_name,
                "document_id": document_id,
            })
        if not self.client:
            return
        self._ensure_collection(collection_name)
        try:
            from qdrant_client.http import models as rest_models
            self.client.delete(
                collection_name=collection_name,
                points_selector=rest_models.Filter(
                    must=[rest_models.FieldCondition(key="document_id", match=rest_models.MatchValue(value=document_id))]
                )
            )
        except Exception as e:
            logger.warning(f"Error deleting chunks for document {document_id}: {e}")

    def delete_workspace_vectors(self, collection_name: str, workspace_id: str):
        if self._bridge is not None:
            return self._bridge.call("delete_workspace_vectors", {
                "collection_name": collection_name,
                "workspace_id": workspace_id,
            })
        if not self.client:
            return
        self._ensure_collection(collection_name)
        try:
            from qdrant_client.http import models as rest_models
            self.client.delete(
                collection_name=collection_name,
                points_selector=rest_models.Filter(
                    must=[rest_models.FieldCondition(key="workspace_id", match=rest_models.MatchValue(value=str(workspace_id)))]
                )
            )
        except Exception as e:
            logger.warning(f"Error deleting vectors for workspace {workspace_id}: {e}")

    def count_document_chunks(self, collection_name: str, document_id: str) -> int:
        if self._bridge is not None:
            return int(self._bridge.call("count_document_chunks", {
                "collection_name": collection_name,
                "document_id": document_id,
            }) or 0)
        if not self.client:
            return 0
        self._ensure_collection(collection_name)
        try:
            from qdrant_client.http import models as rest_models
            res = self.client.count(
                collection_name=collection_name,
                count_filter=rest_models.Filter(
                    must=[rest_models.FieldCondition(key="document_id", match=rest_models.MatchValue(value=document_id))]
                )
            )
            return getattr(res, 'count', 0)
        except Exception as e:
            logger.warning(f"Error counting chunks for document {document_id}: {e}")
            return 0

    def list_indexed_document_ids(self, collection_name: str) -> set:
        enum_res = self.enumerate_collection_points(collection_name, with_vectors=False)
        return {
            str((p.get("payload") or {}).get("document_id"))
            for p in enum_res.get("points", [])
            if (p.get("payload") or {}).get("document_id")
        }

    def enumerate_collection_points(
        self,
        collection_name: str,
        *,
        workspace_id: Optional[str] = None,
        document_id: Optional[str] = None,
        with_vectors: bool = False,
        batch_size: int = 250,
    ) -> Dict[str, Any]:
        """
        Paginated read-only enumeration verifying completeness against Qdrant count().
        Never relies on partial/truncated samples when reporting collection state.
        """
        if self._bridge is not None:
            return self._bridge.call("enumerate_collection_points", {
                "collection_name": collection_name,
                "workspace_id": workspace_id,
                "document_id": document_id,
                "with_vectors": with_vectors,
                "batch_size": batch_size,
            })
        if not self.client:
            return {"points": [], "enumerated_count": 0, "expected_count": 0, "complete": False, "error": "client_unavailable"}
        self._ensure_collection(collection_name)
        try:
            from qdrant_client.http import models as rest_models
            must = []
            if workspace_id:
                must.append(rest_models.FieldCondition(key="workspace_id", match=rest_models.MatchValue(value=str(workspace_id))))
            if document_id:
                must.append(rest_models.FieldCondition(key="document_id", match=rest_models.MatchValue(value=str(document_id))))
            flt = rest_models.Filter(must=must) if must else None

            expected_count = int(getattr(self.client.count(collection_name=collection_name, count_filter=flt, exact=True), "count", 0))
            points_out: List[Dict[str, Any]] = []
            seen_ids = set()
            offset = None
            while True:
                batch, next_offset = self.client.scroll(
                    collection_name=collection_name,
                    scroll_filter=flt,
                    limit=max(1, int(batch_size)),
                    offset=offset,
                    with_payload=True,
                    with_vectors=with_vectors,
                )
                for pt in batch:
                    pid = str(pt.id)
                    if pid in seen_ids:
                        continue
                    seen_ids.add(pid)
                    points_out.append({
                        "id": pid,
                        "payload": dict(pt.payload or {}),
                        "vector": list(pt.vector) if (with_vectors and pt.vector is not None) else None,
                    })
                if next_offset is None:
                    break
                offset = next_offset

            complete = (len(points_out) == expected_count)
            return {
                "points": points_out,
                "enumerated_count": len(points_out),
                "expected_count": expected_count,
                "complete": complete,
                "error": None if complete else f"enumerated {len(points_out)} != expected {expected_count}",
            }
        except Exception as e:
            logger.warning(f"Error enumerating Qdrant collection '{collection_name}': {e}")
            return {"points": [], "enumerated_count": 0, "expected_count": -1, "complete": False, "error": str(e)}

    def delete_verified(
        self,
        collection_name: str,
        *,
        chunk_ids: Optional[Sequence[str]] = None,
        document_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        expected_doc_workspace_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Scoped, verified deletion rejecting unbounded or ambiguous requests."""
        if self._bridge is not None:
            return self._bridge.call("delete_verified", {
                "collection_name": collection_name,
                "chunk_ids": list(chunk_ids) if chunk_ids is not None else None,
                "document_id": document_id,
                "workspace_id": workspace_id,
                "expected_doc_workspace_id": expected_doc_workspace_id,
            })
        if not chunk_ids and not document_id and not workspace_id:
            raise ValueError("Refusing unbounded vector deletion without chunk_ids, document_id, or workspace_id.")
        if expected_doc_workspace_id and workspace_id and normalize_uuid_str(expected_doc_workspace_id) != normalize_uuid_str(workspace_id):
            raise VectorIdentityError("Workspace verification mismatch on vector deletion.")
        if not self.client:
            return {"deleted": False, "verified": False, "remaining": -1, "reason": "client_unavailable"}
        self._ensure_collection(collection_name)
        if expected_doc_workspace_id and document_id:
            exp_ws = normalize_uuid_str(expected_doc_workspace_id)
            doc_enum = self.enumerate_collection_points(
                collection_name, document_id=str(document_id), with_vectors=False
            )
            for pt in doc_enum.get("points") or []:
                pt_ws = normalize_uuid_str((pt.get("payload") or {}).get("workspace_id"))
                if pt_ws and pt_ws != exp_ws:
                    raise VectorIdentityError(
                        f"Workspace verification mismatch for doc {document_id}: point {pt.get('id')} belongs to {pt_ws} != {exp_ws}."
                    )
        from qdrant_client.http import models as rest_models

        if chunk_ids:
            id_list = [str(cid) for cid in chunk_ids if cid]
            if not id_list:
                return {"deleted": False, "verified": True, "remaining": 0}
            self.client.delete(
                collection_name=collection_name,
                points_selector=rest_models.PointIdsList(points=id_list),
            )
            rem = self.client.retrieve(collection_name=collection_name, ids=id_list, with_payload=False, with_vectors=False)
            return {"deleted": True, "verified": len(rem) == 0, "remaining": len(rem), "requested_count": len(id_list)}

        must = []
        if document_id:
            must.append(rest_models.FieldCondition(key="document_id", match=rest_models.MatchValue(value=str(document_id))))
        if workspace_id:
            must.append(rest_models.FieldCondition(key="workspace_id", match=rest_models.MatchValue(value=str(workspace_id))))
        flt = rest_models.Filter(must=must)
        self.client.delete(collection_name=collection_name, points_selector=flt)
        rem_cnt = int(getattr(self.client.count(collection_name=collection_name, count_filter=flt, exact=True), "count", 0))
        return {"deleted": True, "verified": rem_cnt == 0, "remaining": rem_cnt}

    def plan_purge(
        self,
        collection_name: str,
        *,
        workspace_id: Optional[str] = None,
        document_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not workspace_id and not document_id:
            raise ValueError("Purge requires an explicit workspace_id or document_id scope.")
        enum_res = self.enumerate_collection_points(
            collection_name, workspace_id=workspace_id, document_id=document_id, with_vectors=False
        )
        pts = enum_res.get("points", [])
        return {
            "collection_name": collection_name,
            "scope": {"workspace_id": workspace_id, "document_id": document_id},
            "enumeration_complete": enum_res.get("complete", False),
            "target_point_count": len(pts),
            "target_point_ids": [p["id"] for p in pts],
            "affected_document_ids": sorted({str((p.get("payload") or {}).get("document_id", "")) for p in pts if (p.get("payload") or {}).get("document_id")}),
            "dry_run": True,
        }

    def execute_purge(
        self,
        collection_name: str,
        *,
        workspace_id: Optional[str] = None,
        document_id: Optional[str] = None,
        dry_run: bool = True,
    ) -> Dict[str, Any]:
        manifest = self.plan_purge(collection_name, workspace_id=workspace_id, document_id=document_id)
        if dry_run:
            return manifest
        if not manifest["enumeration_complete"]:
            raise RuntimeError("Refusing purge execution because target vector enumeration was incomplete.")
        del_res = self.delete_verified(collection_name, workspace_id=workspace_id, document_id=document_id)
        manifest["dry_run"] = False
        manifest["deletion_result"] = del_res
        logger.info(
            "[Vector Purge] collection=%s ws=%s doc=%s purged=%s verified=%s",
            collection_name, workspace_id, document_id, manifest["target_point_count"], del_res.get("verified"),
        )
        return manifest


class PGVectorStore(BaseVectorStore):
    """
    PostgreSQL Vector & Lexical Store Adapter (pgvector + pg_search / BM25).
    Preserves LORE's transactional join key (rule_id and document_id),
    enables row-level security (RLS) scoping (workspace_id + org_id),
    and supports hybrid dense+lexical retrieval.
    """

    def __init__(self, vector_dim: int = 384):
        self.vector_dim = vector_dim
        self._ensure_table()

    def _ensure_table(self):
        from django.db import connection
        with connection.cursor() as cursor:
            vendor = connection.vendor
            if vendor == 'postgresql':
                try:
                    cursor.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                except Exception as ex:
                    logger.debug(f"pgvector extension creation: {ex}")
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS lore_pgvector_storage (
                        id VARCHAR(64) PRIMARY KEY,
                        collection_name VARCHAR(100) NOT NULL,
                        vector_data TEXT NOT NULL,
                        payload_data TEXT NOT NULL,
                        document_id VARCHAR(64),
                        rule_id VARCHAR(64),
                        workspace_id VARCHAR(64),
                        organization_id VARCHAR(64),
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """)
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_pgvector_coll ON lore_pgvector_storage (collection_name);")
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_pgvector_doc ON lore_pgvector_storage (document_id);")
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_pgvector_ws ON lore_pgvector_storage (workspace_id, organization_id);")
            else:
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS lore_pgvector_storage (
                        id VARCHAR(64) PRIMARY KEY,
                        collection_name VARCHAR(100) NOT NULL,
                        vector_data TEXT NOT NULL,
                        payload_data TEXT NOT NULL,
                        document_id VARCHAR(64),
                        rule_id VARCHAR(64),
                        workspace_id VARCHAR(64),
                        organization_id VARCHAR(64),
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS lore_pgvector_index_fingerprints (
                    collection_name VARCHAR(100) PRIMARY KEY,
                    fingerprint_json TEXT NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

    def get_collection_fingerprint(self, collection_name: str) -> Optional[Dict[str, Any]]:
        from django.db import connection
        self._ensure_table()
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT fingerprint_json FROM lore_pgvector_index_fingerprints WHERE collection_name = %s;",
                [collection_name],
            )
            row = cursor.fetchone()
            if row and row[0]:
                try:
                    return json.loads(row[0])
                except Exception:
                    return None
        return None

    def clear_collection_fingerprint(self, collection_name: str) -> None:
        from django.db import connection
        self._ensure_table()
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM lore_pgvector_index_fingerprints WHERE collection_name = %s;",
                [collection_name],
            )

    def _bind_or_verify_fingerprint(
        self,
        collection_name: str,
        incoming_fingerprint: Optional[Dict[str, Any]],
        *,
        bind_if_absent: bool,
    ) -> Optional[Dict[str, Any]]:
        if not incoming_fingerprint:
            return self.get_collection_fingerprint(collection_name)
        existing = self.get_collection_fingerprint(collection_name)
        incoming_obj = EmbeddingFingerprint.from_dict(incoming_fingerprint)
        if int(incoming_obj.dimensions) != int(self.vector_dim):
            raise EmbeddingCompatibilityError(
                f"Vector dimension mismatch for collection '{collection_name}': "
                f"{incoming_obj.dimensions} != {self.vector_dim}."
            )
        if existing is not None:
            ok, reason = EmbeddingFingerprint.from_dict(existing).is_compatible_with(incoming_obj)
            if not ok:
                raise EmbeddingCompatibilityError(
                    f"Incompatible embedding fingerprint for collection '{collection_name}': {reason}."
                )
            return existing
        if bind_if_absent:
            from django.db import connection
            fp_dict = incoming_obj.to_dict()
            with connection.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM lore_pgvector_index_fingerprints WHERE collection_name = %s;",
                    [collection_name],
                )
                cursor.execute(
                    "INSERT INTO lore_pgvector_index_fingerprints (collection_name, fingerprint_json) VALUES (%s, %s);",
                    [collection_name, json.dumps(fp_dict, sort_keys=True)],
                )
            return fp_dict
        return None

    def upsert_chunks(
        self,
        collection_name: str,
        vectors: List[List[float]],
        payloads: List[Dict[str, Any]],
        ids: List[str],
        embedding_fingerprint: Optional[Dict[str, Any]] = None,
    ):
        from django.db import connection
        if not vectors and not ids:
            return
        if len(ids) != len(vectors) or len(payloads) != len(vectors):
            raise EmbeddingIntegrityError(
                f"Mismatched upsert lengths: ids={len(ids)}, vectors={len(vectors)}, payloads={len(payloads)}."
            )
        norm_policy = (embedding_fingerprint or {}).get("normalization_policy", DEFAULT_NORMALIZATION_POLICY)
        validated_vectors = validate_embedding_batch(
            vectors,
            expected_count=len(ids),
            expected_dim=self.vector_dim,
            normalization_policy=norm_policy,
        )
        self._ensure_table()
        bound_fp = self._bind_or_verify_fingerprint(
            collection_name, embedding_fingerprint, bind_if_absent=True
        )
        with connection.cursor() as cursor:
            for i, chunk_id in enumerate(ids):
                vec = validated_vectors[i]
                payload = dict(payloads[i] if i < len(payloads) else {})
                if bound_fp:
                    payload.setdefault("embedding_fingerprint", bound_fp.get("fingerprint_id", ""))
                    payload.setdefault("embedding_model", bound_fp.get("model_name", ""))
                    payload.setdefault("embedding_provenance", "FRESH_VERIFIED")
                doc_id = str(payload.get('document_id', ''))
                rule_id = str(payload.get('rule_id', payload.get('code', '')))
                ws_id = str(payload.get('workspace_id', ''))
                org_id = str(payload.get('organization_id', ''))
                vec_json = json.dumps(vec)
                payload_json = json.dumps(payload)

                cursor.execute("DELETE FROM lore_pgvector_storage WHERE id = %s;", [chunk_id])

                cursor.execute("""
                    INSERT INTO lore_pgvector_storage 
                    (id, collection_name, vector_data, payload_data, document_id, rule_id, workspace_id, organization_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s);
                """, [chunk_id, collection_name, vec_json, payload_json, doc_id, rule_id, ws_id, org_id])

    def search(
        self,
        collection_name: str,
        query_vector: List[float],
        filter_dict: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        embedding_fingerprint: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        from django.db import connection
        norm_policy = (embedding_fingerprint or {}).get("normalization_policy", DEFAULT_NORMALIZATION_POLICY)
        validated_query = validate_embedding_vector(
            query_vector,
            expected_dim=self.vector_dim,
            normalization_policy=norm_policy,
            context_label="query_vector",
        )
        self._ensure_table()
        self._bind_or_verify_fingerprint(
            collection_name, embedding_fingerprint, bind_if_absent=False
        )
        sql = "SELECT id, vector_data, payload_data FROM lore_pgvector_storage WHERE collection_name = %s"
        params: List[Any] = [collection_name]

        extra_filters = {}
        if filter_dict:
            for k, v in filter_dict.items():
                if k in ['document_id', 'rule_id', 'workspace_id', 'organization_id']:
                    if isinstance(v, (list, tuple, set)):
                        v_list = [str(item) for item in v]
                        if v_list:
                            placeholders = ', '.join(['%s'] * len(v_list))
                            sql += f" AND {k} IN ({placeholders})"
                            params.extend(v_list)
                        else:
                            sql += " AND 1=0"
                    else:
                        sql += f" AND {k} = %s"
                        params.append(str(v))
                else:
                    extra_filters[k] = v

        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()

        results = []
        q_norm = math.sqrt(sum(x * x for x in validated_query)) or 1.0

        for r_id, r_vec_str, r_payload_str in rows:
            try:
                payload = json.loads(r_payload_str)
                if extra_filters:
                    match = True
                    for fk, fv in extra_filters.items():
                        if fk == 'allowed_roles' and isinstance(fv, (list, set, tuple)):
                            doc_roles = payload.get('allowed_roles') or []
                            if doc_roles and not any(r in fv for r in doc_roles):
                                match = False
                                break
                        elif fk == 'access_level' and isinstance(fv, (list, set, tuple)):
                            doc_al = payload.get('access_level')
                            if doc_al and doc_al not in fv:
                                match = False
                                break
                        elif isinstance(fv, (list, set, tuple)):
                            val = payload.get(fk)
                            if isinstance(val, (list, set, tuple)):
                                if not any(r in fv for r in val):
                                    match = False
                                    break
                            elif val not in fv and str(val) not in [str(x) for x in fv]:
                                match = False
                                break
                        elif str(payload.get(fk, '')) != str(fv):
                            match = False
                            break
                    if not match:
                        continue

                vec = json.loads(r_vec_str)
                dot = sum(a * b for a, b in zip(validated_query, vec))
                v_norm = math.sqrt(sum(x * x for x in vec)) or 1.0
                score = dot / (q_norm * v_norm)
                results.append({
                    'id': str(r_id),
                    'score': float(score),
                    'payload': payload
                })
            except Exception:
                continue

        results.sort(key=lambda x: x['score'], reverse=True)
        return results[:limit]

    def search_lexical(self, collection_name: str, query_text: str, filter_dict: Optional[Dict[str, Any]] = None, limit: int = 10) -> List[Dict[str, Any]]:
        from django.db import connection

        self._ensure_table()
        sql = "SELECT id, payload_data FROM lore_pgvector_storage WHERE collection_name = %s"
        params: List[Any] = [collection_name]

        extra_filters = {}
        if filter_dict:
            for k, v in filter_dict.items():
                if k in ['document_id', 'rule_id', 'workspace_id', 'organization_id']:
                    if isinstance(v, (list, tuple, set)):
                        v_list = [str(item) for item in v]
                        if v_list:
                            placeholders = ', '.join(['%s'] * len(v_list))
                            sql += f" AND {k} IN ({placeholders})"
                            params.extend(v_list)
                        else:
                            sql += " AND 1=0"
                    else:
                        sql += f" AND {k} = %s"
                        params.append(str(v))
                else:
                    extra_filters[k] = v

        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()

        query_terms = set(query_text.lower().split())
        scored = []
        for r_id, r_payload_str in rows:
            try:
                payload = json.loads(r_payload_str)
                if extra_filters:
                    match = True
                    for fk, fv in extra_filters.items():
                        if fk == 'allowed_roles' and isinstance(fv, (list, set, tuple)):
                            doc_roles = payload.get('allowed_roles') or []
                            if doc_roles and not any(r in fv for r in doc_roles):
                                match = False
                                break
                        elif fk == 'access_level' and isinstance(fv, (list, set, tuple)):
                            doc_al = payload.get('access_level')
                            if doc_al and doc_al not in fv:
                                match = False
                                break
                        elif isinstance(fv, (list, set, tuple)):
                            val = payload.get(fk)
                            if isinstance(val, (list, set, tuple)):
                                if not any(r in fv for r in val):
                                    match = False
                                    break
                            elif val not in fv and str(val) not in [str(x) for x in fv]:
                                match = False
                                break
                        elif str(payload.get(fk, '')) != str(fv):
                            match = False
                            break
                    if not match:
                        continue

                text = str(payload.get('text', '')).lower()
                matches = sum(1 for term in query_terms if term in text)
                if matches > 0:
                    score = matches / max(1, len(query_terms))
                    scored.append({
                        'id': str(r_id),
                        'score': float(score),
                        'payload': payload
                    })
            except Exception:
                continue

        scored.sort(key=lambda x: x['score'], reverse=True)
        return scored[:limit]

    def search_hybrid(
        self,
        collection_name: str,
        query_vector: List[float],
        query_text: str,
        filter_dict: Optional[Dict[str, Any]] = None,
        alpha: float = 0.5,
        limit: int = 10,
        use_rrf: bool = True,
        rrf_k: int = 60,
    ) -> List[Dict[str, Any]]:
        """
        Hybrid search combining cosine similarity ANN embeddings with lexical search.
        Supports Reciprocal Rank Fusion (RRF, k=60) or convex alpha blending.
        """
        dense_hits = self.search(collection_name=collection_name, query_vector=query_vector, filter_dict=filter_dict, limit=limit * 2)
        lexical_hits = self.search_lexical(collection_name=collection_name, query_text=query_text, filter_dict=filter_dict, limit=limit * 2)

        if use_rrf:
            # Reciprocal Rank Fusion (RRF, k=60)
            rrf_scores: Dict[str, Dict[str, Any]] = {}
            for rank, d in enumerate(dense_hits, start=1):
                cid = d['id']
                rrf_score = 1.0 / (rrf_k + rank)
                rrf_scores[cid] = {'score': rrf_score, 'payload': d['payload']}

            for rank, l in enumerate(lexical_hits, start=1):
                cid = l['id']
                rrf_score = 1.0 / (rrf_k + rank)
                if cid in rrf_scores:
                    rrf_scores[cid]['score'] += rrf_score
                else:
                    rrf_scores[cid] = {'score': rrf_score, 'payload': l['payload']}

            out = [{'id': k, 'score': round(v['score'], 6), 'payload': v['payload']} for k, v in rrf_scores.items()]
        else:
            combined: Dict[str, Dict[str, Any]] = {}
            for d in dense_hits:
                combined[d['id']] = {'score': alpha * d['score'], 'payload': d['payload']}
            for l in lexical_hits:
                if l['id'] in combined:
                    combined[l['id']]['score'] += (1.0 - alpha) * l['score']
                else:
                    combined[l['id']] = {'score': (1.0 - alpha) * l['score'], 'payload': l['payload']}

            out = [{'id': k, 'score': round(v['score'], 4), 'payload': v['payload']} for k, v in combined.items()]

        out.sort(key=lambda x: x['score'], reverse=True)
        return out[:limit]

    def delete_document_chunks(self, collection_name: str, document_id: str):
        from django.db import connection
        self._ensure_table()
        with connection.cursor() as cursor:
            cursor.execute("""
                DELETE FROM lore_pgvector_storage WHERE collection_name = %s AND document_id = %s;
            """, [collection_name, str(document_id)])

    def delete_workspace_vectors(self, collection_name: str, workspace_id: str):
        from django.db import connection
        self._ensure_table()
        with connection.cursor() as cursor:
            cursor.execute("""
                DELETE FROM lore_pgvector_storage WHERE workspace_id = %s;
            """, [str(workspace_id)])

    def count_document_chunks(self, collection_name: str, document_id: str) -> int:
        from django.db import connection
        self._ensure_table()
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT COUNT(*) FROM lore_pgvector_storage WHERE collection_name = %s AND document_id = %s;
            """, [collection_name, str(document_id)])
            row = cursor.fetchone()
            return row[0] if row else 0

    def list_indexed_document_ids(self, collection_name: str) -> set:
        from django.db import connection
        self._ensure_table()
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT DISTINCT document_id FROM lore_pgvector_storage 
                WHERE collection_name = %s AND document_id IS NOT NULL AND document_id != '';
            """, [collection_name])
            rows = cursor.fetchall()
            return {str(r[0]) for r in rows if r[0]}

    def enumerate_collection_points(
        self,
        collection_name: str,
        *,
        workspace_id: Optional[str] = None,
        document_id: Optional[str] = None,
        with_vectors: bool = False,
        batch_size: int = 250,
    ) -> Dict[str, Any]:
        from django.db import connection
        self._ensure_table()
        sql = "SELECT id, payload_data" + (", vector_data" if with_vectors else "") + " FROM lore_pgvector_storage WHERE collection_name = %s"
        params: List[Any] = [collection_name]
        if workspace_id:
            sql += " AND workspace_id = %s"
            params.append(str(workspace_id))
        if document_id:
            sql += " AND document_id = %s"
            params.append(str(document_id))
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()
        pts = []
        for row in rows:
            pl = json.loads(row[1]) if row[1] else {}
            vec = json.loads(row[2]) if with_vectors and len(row) > 2 and row[2] else None
            pts.append({"id": str(row[0]), "payload": pl, "vector": vec})
        return {"points": pts, "enumerated_count": len(pts), "expected_count": len(pts), "complete": True, "error": None}


# Class Aliases for Enterprise Storage Parity
PgVectorLexicalAdapter = PGVectorStore
SqliteVecFtsAdapter = BaseVectorStore
VectorLexicalStoreAdapter = BaseVectorStore


_VECTOR_STORE_REGISTRY: Dict[str, BaseVectorStore] = {}


def get_vector_store(backend: Optional[str] = None, vector_dim: int = 384) -> BaseVectorStore:
    """
    Factory to retrieve configured Vector Store.
    Supported backends: 'qdrant' (default), 'pgvector', 'postgres', 'sqlite_vec'.
    Respects LORE_VECTOR_BACKEND and VECTOR_STORE_BACKEND environment settings.
    """
    chosen = (
        backend
        or getattr(settings, 'LORE_VECTOR_BACKEND', None)
        or getattr(settings, 'VECTOR_STORE_BACKEND', 'qdrant')
    ).lower()
    if chosen in _VECTOR_STORE_REGISTRY:
        store = _VECTOR_STORE_REGISTRY[chosen]
        if isinstance(store, QdrantVectorStore):
            # Re-verify runtime target & test isolation guard if settings/env changed
            store._init_client()
        return store

    if chosen in ('pgvector', 'postgres', 'postgresql'):
        store = PGVectorStore(vector_dim=vector_dim)
    else:
        store = QdrantVectorStore(vector_dim=vector_dim)

    _VECTOR_STORE_REGISTRY[chosen] = store
    return store
