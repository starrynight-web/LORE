"""
LORE Enterprise — Authoritative Searchable & Vector-Indexing Eligibility Policy.

Single source of truth shared by:
- StoreReconciliationService (reconciliation.py)
- RecoveryManifestBuilder (recovery_manifest.py)
- IndexHealthGate (index_health.py)
- Recovery Planner (recovery_planner.py)

Every document and chunk resolves into one of 10 explicit states. Unknown or
malformed governance states FAIL CLOSED as MANUAL_REVIEW / INVALID_METADATA so
they are never silently skipped.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Dict, Optional

ELIGIBILITY_SEARCHABLE_INDEXABLE = "SEARCHABLE_INDEXABLE"
ELIGIBILITY_DRAFT = "DRAFT"
ELIGIBILITY_NEEDS_REVIEW = "NEEDS_REVIEW"
ELIGIBILITY_PENDING_REVIEW = "PENDING_REVIEW"
ELIGIBILITY_ARCHIVED = "ARCHIVED"
ELIGIBILITY_SUPERSEDED = "SUPERSEDED"
ELIGIBILITY_FUTURE_EFFECTIVE = "FUTURE_EFFECTIVE"
ELIGIBILITY_EXPLICITLY_EXCLUDED = "EXPLICITLY_EXCLUDED"
ELIGIBILITY_INVALID_METADATA = "INVALID_METADATA"
ELIGIBILITY_MANUAL_REVIEW = "MANUAL_REVIEW"

ALL_ELIGIBILITY_STATES = (
    ELIGIBILITY_SEARCHABLE_INDEXABLE,
    ELIGIBILITY_DRAFT,
    ELIGIBILITY_NEEDS_REVIEW,
    ELIGIBILITY_PENDING_REVIEW,
    ELIGIBILITY_ARCHIVED,
    ELIGIBILITY_SUPERSEDED,
    ELIGIBILITY_FUTURE_EFFECTIVE,
    ELIGIBILITY_EXPLICITLY_EXCLUDED,
    ELIGIBILITY_INVALID_METADATA,
    ELIGIBILITY_MANUAL_REVIEW,
)

ACTIVE_SEARCHABLE_STATUSES = frozenset({"ready", "approved", "active"})
EXCLUDED_PIPELINE_STATUSES = frozenset({"quarantined", "failed", "deleted", "uploaded", "queued", "missing"})


@dataclass(frozen=True)
class EligibilityDecision:
    category: str
    requires_vector_index: bool
    is_searchable_now: bool
    is_intentionally_held: bool
    is_explicitly_excluded: bool
    fail_closed_block: bool
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "category": self.category,
            "requires_vector_index": self.requires_vector_index,
            "is_searchable_now": self.is_searchable_now,
            "is_intentionally_held": self.is_intentionally_held,
            "is_explicitly_excluded": self.is_explicitly_excluded,
            "fail_closed_block": self.fail_closed_block,
            "reason": self.reason,
        }


def _is_valid_uuid(val: Any) -> bool:
    if not val:
        return False
    try:
        uuid.UUID(str(val).strip())
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def classify_document_eligibility(
    *,
    doc_id: Any,
    workspace_id: Any,
    status: Optional[str],
    governance_status: Optional[str] = "",
    version_number: Optional[int] = 1,
) -> EligibilityDecision:
    """
    Deterministically classifies document-level search/index eligibility.
    Never silently skips unrecognized statuses.
    """
    if not _is_valid_uuid(doc_id) or not _is_valid_uuid(workspace_id):
        return EligibilityDecision(
            category=ELIGIBILITY_INVALID_METADATA,
            requires_vector_index=False,
            is_searchable_now=False,
            is_intentionally_held=False,
            is_explicitly_excluded=False,
            fail_closed_block=True,
            reason="invalid_document_or_workspace_uuid",
        )
    if version_number is None or int(version_number) < 1:
        return EligibilityDecision(
            category=ELIGIBILITY_INVALID_METADATA,
            requires_vector_index=False,
            is_searchable_now=False,
            is_intentionally_held=False,
            is_explicitly_excluded=False,
            fail_closed_block=True,
            reason=f"invalid_document_version:{version_number}",
        )

    st = str(status or "").strip().lower()
    gov = str(governance_status or "").strip().lower()

    # Check explicit exclusion / pending / review / draft gates first across both fields
    if st == "pending_review" or gov == "pending_review":
        return EligibilityDecision(
            category=ELIGIBILITY_PENDING_REVIEW,
            requires_vector_index=False,
            is_searchable_now=False,
            is_intentionally_held=False,
            is_explicitly_excluded=True,
            fail_closed_block=False,
            reason="pending_review_excluded_until_reviewed",
        )
    if st in EXCLUDED_PIPELINE_STATUSES or gov in EXCLUDED_PIPELINE_STATUSES:
        eff = st if st in EXCLUDED_PIPELINE_STATUSES else gov
        return EligibilityDecision(
            category=ELIGIBILITY_EXPLICITLY_EXCLUDED,
            requires_vector_index=False,
            is_searchable_now=False,
            is_intentionally_held=False,
            is_explicitly_excluded=True,
            fail_closed_block=False,
            reason=f"pipeline_status_excluded:{eff}",
        )
    if st == "needs_review" or gov == "needs_review":
        return EligibilityDecision(
            category=ELIGIBILITY_NEEDS_REVIEW,
            requires_vector_index=False,
            is_searchable_now=False,
            is_intentionally_held=True,
            is_explicitly_excluded=False,
            fail_closed_block=False,
            reason="held_needs_human_review",
        )
    if st == "draft" or gov == "draft":
        return EligibilityDecision(
            category=ELIGIBILITY_DRAFT,
            requires_vector_index=False,
            is_searchable_now=False,
            is_intentionally_held=True,
            is_explicitly_excluded=False,
            fail_closed_block=False,
            reason="held_unapproved_draft",
        )
    if st == "archived" or gov == "archived":
        return EligibilityDecision(
            category=ELIGIBILITY_ARCHIVED,
            requires_vector_index=False,
            is_searchable_now=False,
            is_intentionally_held=True,
            is_explicitly_excluded=False,
            fail_closed_block=False,
            reason="held_archived_non_active",
        )
    if st == "superseded" or gov == "superseded":
        # LORE supports explicit versioned/historical retrieval of superseded policies
        return EligibilityDecision(
            category=ELIGIBILITY_SUPERSEDED,
            requires_vector_index=True,
            is_searchable_now=False,
            is_intentionally_held=False,
            is_explicitly_excluded=False,
            fail_closed_block=False,
            reason="superseded_historical_version_indexable",
        )
    if st == "future-effective" or gov == "future-effective" or st == "future_effective" or gov == "future_effective":
        # LORE indexes future amendments so users see non-governing future warnings
        return EligibilityDecision(
            category=ELIGIBILITY_FUTURE_EFFECTIVE,
            requires_vector_index=True,
            is_searchable_now=False,
            is_intentionally_held=False,
            is_explicitly_excluded=False,
            fail_closed_block=False,
            reason="future_effective_amendment_indexable",
        )
    if st in ACTIVE_SEARCHABLE_STATUSES and (not gov or gov in ACTIVE_SEARCHABLE_STATUSES):
        return EligibilityDecision(
            category=ELIGIBILITY_SEARCHABLE_INDEXABLE,
            requires_vector_index=True,
            is_searchable_now=True,
            is_intentionally_held=False,
            is_explicitly_excluded=False,
            fail_closed_block=False,
            reason=f"active_searchable:{gov or st}",
        )

    # Unknown / unrecognized state -> FAIL CLOSED
    return EligibilityDecision(
        category=ELIGIBILITY_MANUAL_REVIEW,
        requires_vector_index=False,
        is_searchable_now=False,
        is_intentionally_held=False,
        is_explicitly_excluded=False,
        fail_closed_block=True,
        reason=f"unknown_governance_state:status={st!r},gov={gov!r}",
    )


def classify_chunk_eligibility(
    *,
    chunk_id: Any,
    doc_id: Any,
    workspace_id: Any,
    chunk_level: Optional[str],
    text: Optional[str],
    status: Optional[str],
    governance_status: Optional[str] = "",
    version_number: Optional[int] = 1,
) -> EligibilityDecision:
    """
    Chunk-level eligibility layered on top of document eligibility.
    Parent structural shells are never vector-indexed; empty text or invalid chunk UUID fails closed.
    """
    if not _is_valid_uuid(chunk_id):
        return EligibilityDecision(
            category=ELIGIBILITY_INVALID_METADATA,
            requires_vector_index=False,
            is_searchable_now=False,
            is_intentionally_held=False,
            is_explicitly_excluded=False,
            fail_closed_block=True,
            reason="invalid_chunk_uuid",
        )
    lvl = str(chunk_level or "standard").strip().lower()
    if lvl == "parent":
        return EligibilityDecision(
            category=ELIGIBILITY_EXPLICITLY_EXCLUDED,
            requires_vector_index=False,
            is_searchable_now=False,
            is_intentionally_held=False,
            is_explicitly_excluded=True,
            fail_closed_block=False,
            reason="parent_structural_chunk_never_indexed",
        )
    doc_dec = classify_document_eligibility(
        doc_id=doc_id,
        workspace_id=workspace_id,
        status=status,
        governance_status=governance_status,
        version_number=version_number,
    )
    if doc_dec.fail_closed_block or not doc_dec.requires_vector_index:
        return doc_dec
    if not str(text or "").strip():
        return EligibilityDecision(
            category=ELIGIBILITY_INVALID_METADATA,
            requires_vector_index=False,
            is_searchable_now=False,
            is_intentionally_held=False,
            is_explicitly_excluded=False,
            fail_closed_block=True,
            reason="empty_chunk_text_on_indexable_document",
        )
    return doc_dec
