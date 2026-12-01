"""
LORE Enterprise — Tenant-Safe Cache Service
Specification: Master Prompt P2 §13, lore.md §4, Prompt 7.5 Security Stabilization.

Guarantees:
1. Strict partition isolation across tenant (organization), workspace, collection,
   user principal, role, filters, retrieval configuration, and index version.
2. Bypasses caching when responses depend on ACL-restricted or allowed_users documents.
3. Revalidates authorization and document publication status before serving any cached hit.
4. Deterministic epoch + tag invalidation upon document updates, deletion, or ACL changes.
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from typing import Any, Dict, List, Optional, Set
from django.core.cache import cache

logger = logging.getLogger(__name__)


def _canonical_json(obj: Any) -> str:
    if obj is None:
        return ""
    try:
        return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)
    except Exception:
        return str(obj)


class TenantSafeCacheService:
    """
    Enforces authorization-aware, tenant-, workspace-, collection-, and user-isolated caching.
    """

    DEFAULT_TTL = 3600  # 1 hour

    @classmethod
    def _epoch_key(cls, scope: str, scope_id: str) -> str:
        return f"lore:cache:epoch:{scope}:{scope_id}"

    @classmethod
    def _get_epoch(cls, scope: str, scope_id: str) -> str:
        if not scope_id:
            return "0"
        ekey = cls._epoch_key(scope, scope_id)
        try:
            val = cache.get(ekey)
            if val is None:
                val = "1"
                cache.set(ekey, val, timeout=cls.DEFAULT_TTL * 24)
            return str(val)
        except Exception:
            return "1"

    @classmethod
    def _bump_epoch(cls, scope: str, scope_id: str) -> None:
        if not scope_id:
            return
        ekey = cls._epoch_key(scope, scope_id)
        try:
            cur = cache.get(ekey)
            nxt = str((int(cur) + 1) if (cur is not None and str(cur).isdigit()) else uuid.uuid4().hex[:8])
            cache.set(ekey, nxt, timeout=cls.DEFAULT_TTL * 24)
        except Exception as ex:
            logger.warning("Cache epoch bump failed for %s:%s: %s", scope, scope_id, ex)

    @classmethod
    def _hash_query(
        cls,
        query: str,
        *,
        as_of: Optional[Any] = None,
        collection_id: Optional[str] = None,
        document_id: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        retrieval_config: Optional[Any] = None,
        index_version: Optional[str] = None,
        schema_version: Optional[str] = None,
        execution_mode: Optional[str] = None,
        synthesis_mode: Optional[str] = None,
    ) -> str:
        raw = "|".join([
            f"q={query.strip().lower()}",
            f"as_of={str(as_of or '')}",
            f"col={str(collection_id or '')}",
            f"doc={str(document_id or '')}",
            f"flt={_canonical_json(filters)}",
            f"cfg={_canonical_json(retrieval_config)}",
            f"idx={str(index_version or '')}",
            f"sch={str(schema_version or '')}",
            f"exec={str(execution_mode or '')}",
            f"syn={str(synthesis_mode or '')}",
        ])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    @classmethod
    def make_cache_key(
        cls,
        organization_id: str,
        workspace_id: str,
        user_role: str,
        query: str,
        as_of: Optional[Any] = None,
        *,
        user_id: Optional[str] = None,
        user: Optional[Any] = None,
        collection_id: Optional[str] = None,
        document_id: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        retrieval_config: Optional[Any] = None,
        index_version: Optional[str] = None,
        schema_version: Optional[str] = None,
        execution_mode: Optional[str] = None,
        synthesis_mode: Optional[str] = None,
    ) -> str:
        resolved_uid = str(user_id or (getattr(user, "id", None) if user is not None else "") or "")
        q_hash = cls._hash_query(
            query,
            as_of=as_of,
            collection_id=collection_id,
            document_id=document_id,
            filters=filters,
            retrieval_config=retrieval_config,
            index_version=index_version,
            schema_version=schema_version,
            execution_mode=execution_mode,
            synthesis_mode=synthesis_mode,
        )
        role = (user_role or "member").lower()
        ws_ep = cls._get_epoch("ws", str(workspace_id or ""))
        org_ep = cls._get_epoch("org", str(organization_id or ""))
        return (
            f"lore:cache:t_{organization_id}:ws_{workspace_id}"
            f":ep_{org_ep}.{ws_ep}:u_{resolved_uid}:role_{role}:{q_hash}"
        )

    @classmethod
    def _workspace_tag_key(cls, workspace_id: str) -> str:
        return f"lore:tags:ws_{workspace_id}"

    @classmethod
    def _extract_referenced_doc_ids(cls, data: Dict[str, Any]) -> List[str]:
        doc_ids: Set[str] = set()
        if not isinstance(data, dict):
            return []
        for field_name in ("_cached_doc_ids", "document_ids"):
            vals = data.get(field_name)
            if isinstance(vals, (list, tuple, set)):
                for v in vals:
                    if v:
                        doc_ids.add(str(v))
        for list_key in ("citations", "retrieved_documents", "evidence_documents", "candidate_chunks", "results", "chunks", "sources"):
            items = data.get(list_key)
            if isinstance(items, (list, tuple)):
                for item in items:
                    if isinstance(item, dict):
                        did = item.get("document_id") or item.get("source_id")
                        if did:
                            doc_ids.add(str(did))
        return sorted(doc_ids)

    @classmethod
    def _has_restricted_or_user_acl(cls, doc_ids: List[str]) -> bool:
        valid_uuids: List[str] = []
        for did in doc_ids:
            try:
                uuid.UUID(str(did))
                valid_uuids.append(str(did))
            except (ValueError, TypeError):
                continue
        if not valid_uuids:
            return False
        try:
            from apps.governance.models import AccessLevel, SourcePermission

            perms = SourcePermission.objects.filter(document_id__in=valid_uuids)
            for p in perms:
                if p.allowed_users:
                    return True
                if p.access_level in (AccessLevel.RESTRICTED, AccessLevel.CONFIDENTIAL):
                    return True
                if p.allowed_roles:
                    return True
        except Exception as ex:
            # Fail closed: do not cache if ACL state cannot be verified
            logger.warning("Failed checking SourcePermission before caching (bypassing cache): %s", ex)
            return True
        return False

    @classmethod
    def _revalidate_cached_authorization(
        cls,
        data: Dict[str, Any],
        *,
        user: Optional[Any],
        user_role: str,
        workspace_id: str,
    ) -> bool:
        doc_ids = cls._extract_referenced_doc_ids(data)
        if not doc_ids:
            return True

        valid_uuids: List[str] = []
        for did in doc_ids:
            try:
                uuid.UUID(str(did))
                valid_uuids.append(str(did))
            except (ValueError, TypeError):
                continue
        if not valid_uuids:
            return True

        try:
            from apps.governance.models import SourcePermission
            from apps.sources.models import SourceDocument

            docs = {
                str(d.id): d
                for d in SourceDocument.objects.filter(id__in=valid_uuids)
            }
            perms = {
                str(p.document_id): p
                for p in SourcePermission.objects.filter(document_id__in=valid_uuids)
            }
            role_norm = (user_role or "member").lower()
            is_anon = user is None and role_norm in ("anonymous", "guest", "unauthenticated")

            for did in valid_uuids:
                doc = docs.get(did)
                if not doc:
                    return False
                if workspace_id and str(doc.workspace_id) != str(workspace_id):
                    return False
                if doc.status not in ("ready", "approved", "active"):
                    return False
                if getattr(doc, "governance_status", "") in ("superseded", "quarantined", "deleted"):
                    return False
                perm = perms.get(did)
                if perm is not None:
                    if perm.allowed_users and user is None:
                        return False
                    if not perm.is_user_permitted(user=user, user_role=role_norm):
                        return False
                elif is_anon:
                    return False
            return True
        except Exception as ex:
            logger.warning("Cache authorization revalidation error (failing closed): %s", ex)
            return False

    @classmethod
    def get(
        cls,
        organization_id: Optional[str] = None,
        workspace_id: str = "",
        user_role: str = "member",
        query: str = "",
        as_of: Optional[Any] = None,
        org_id: Optional[str] = None,
        *,
        user_id: Optional[str] = None,
        user: Optional[Any] = None,
        collection_id: Optional[str] = None,
        document_id: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        retrieval_config: Optional[Any] = None,
        index_version: Optional[str] = None,
        schema_version: Optional[str] = None,
        execution_mode: Optional[str] = None,
        synthesis_mode: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        target_org = organization_id or org_id or ""
        key = cls.make_cache_key(
            organization_id=target_org,
            workspace_id=workspace_id,
            user_role=user_role,
            query=query,
            as_of=as_of,
            user_id=user_id,
            user=user,
            collection_id=collection_id,
            document_id=document_id,
            filters=filters,
            retrieval_config=retrieval_config,
            index_version=index_version,
            schema_version=schema_version,
            execution_mode=execution_mode,
            synthesis_mode=synthesis_mode,
        )
        try:
            cached_data = cache.get(key)
            if not cached_data:
                return None
            if not cls._revalidate_cached_authorization(
                cached_data,
                user=user,
                user_role=user_role,
                workspace_id=str(workspace_id or ""),
            ):
                cache.delete(key)
                return None
            logger.debug("[Cache Hit] Key=%s", key)
            return cached_data
        except Exception as ex:
            logger.warning("Cache get failed for key %s: %s", key, ex)
        return None

    @classmethod
    def set(
        cls,
        organization_id: Optional[str] = None,
        workspace_id: str = "",
        user_role: str = "member",
        query: str = "",
        envelope: Optional[Dict[str, Any]] = None,
        timeout: int = DEFAULT_TTL,
        as_of: Optional[Any] = None,
        org_id: Optional[str] = None,
        value: Optional[Dict[str, Any]] = None,
        *,
        user_id: Optional[str] = None,
        user: Optional[Any] = None,
        collection_id: Optional[str] = None,
        document_id: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        retrieval_config: Optional[Any] = None,
        index_version: Optional[str] = None,
        schema_version: Optional[str] = None,
        execution_mode: Optional[str] = None,
        synthesis_mode: Optional[str] = None,
        extra_doc_ids: Optional[List[str]] = None,
    ) -> bool:
        target_org = organization_id or org_id or ""
        data = envelope if envelope is not None else value
        if not data:
            return False

        # Never cache denied, restricted/ACL-sensitive, or error envelopes
        state = data.get("state")
        if state in ("denied",) or data.get("error_category"):
            return False

        ref_doc_ids = set(cls._extract_referenced_doc_ids(data))
        if extra_doc_ids:
            ref_doc_ids.update(str(d) for d in extra_doc_ids if d)
        if document_id and str(document_id).lower() != "all":
            ref_doc_ids.add(str(document_id))

        if ref_doc_ids and cls._has_restricted_or_user_acl(sorted(ref_doc_ids)):
            return False

        key = cls.make_cache_key(
            organization_id=target_org,
            workspace_id=workspace_id,
            user_role=user_role,
            query=query,
            as_of=as_of,
            user_id=user_id,
            user=user,
            collection_id=collection_id,
            document_id=document_id,
            filters=filters,
            retrieval_config=retrieval_config,
            index_version=index_version,
            schema_version=schema_version,
            execution_mode=execution_mode,
            synthesis_mode=synthesis_mode,
        )
        try:
            cache.set(key, data, timeout=timeout)
            tag_key = cls._workspace_tag_key(str(workspace_id or ""))
            tracked_keys = cache.get(tag_key) or []
            if key not in tracked_keys:
                tracked_keys.append(key)
                cache.set(tag_key, tracked_keys[-500:], timeout=timeout * 2)
            return True
        except Exception as ex:
            logger.warning("Cache set failed for key %s: %s", key, ex)
            return False

    @classmethod
    def _purge_tag(cls, tag_id: str) -> int:
        if not tag_id:
            return 0
        cls._bump_epoch("ws", tag_id)
        cls._bump_epoch("org", tag_id)
        tag_key = cls._workspace_tag_key(tag_id)
        count = 0
        try:
            tracked_keys = cache.get(tag_key) or []
            for k in tracked_keys:
                cache.delete(k)
                count += 1
            cache.delete(tag_key)
            if count > 0:
                logger.info("[Cache Invalidation] Purged %d keys for tag %s", count, tag_id)
        except Exception as ex:
            logger.warning("Cache purge failed for %s: %s", tag_id, ex)
        return count

    @classmethod
    def invalidate_workspace(
        cls,
        workspace_id: Optional[str] = None,
        organization_id: Optional[str] = None,
        *args,
        **kwargs,
    ) -> int:
        """Invalidates all cached entries for a given workspace."""
        total = 0
        if workspace_id:
            total += cls._purge_tag(workspace_id)
        if organization_id:
            total += cls._purge_tag(organization_id)
        for a in args:
            if isinstance(a, str):
                total += cls._purge_tag(a)
        for k in ("ws_id", "org_id"):
            val = kwargs.get(k)
            if val and isinstance(val, str):
                total += cls._purge_tag(val)
        return total

    @classmethod
    def invalidate_document(cls, workspace_id: str, document_id: str) -> int:
        """Document update or deletion invalidates the parent workspace cache."""
        return cls.invalidate_workspace(workspace_id)
