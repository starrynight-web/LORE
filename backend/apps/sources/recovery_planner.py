"""
LORE Enterprise — Approval-Gated Crash-Safe Recovery State Machine & Planner.

Defines:
1. Strict per-operation transaction state machine (PENDING -> RECONCILED + explicit failure states).
2. Explicit 5-checkpoint Approval Gate registry (APPROVAL_A .. APPROVAL_E) that blocks execution
   unless the exact frozen manifest SHA-256 and operator sign-off are presented.
3. Authoritative DB re-embedding & verified re-key helpers usable ONLY inside an explicitly
   unlocked/isolated recovery target (never auto-executes against live storage).
"""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone as dt_tz
from typing import Any, Dict, List, Optional, Tuple

OP_STATE_PENDING = "PENDING"
OP_STATE_VALIDATED = "VALIDATED"
OP_STATE_UPSERTED = "UPSERTED"
OP_STATE_READBACK_VERIFIED = "READBACK_VERIFIED"
OP_STATE_OLD_POINT_REMOVAL_APPROVED = "OLD_POINT_REMOVAL_APPROVED"
OP_STATE_OLD_POINT_REMOVED = "OLD_POINT_REMOVED"
OP_STATE_RECONCILED = "RECONCILED"

OP_FAILURE_STATES = frozenset({
    "FAILED_VALIDATION",
    "FAILED_UPSERT",
    "FAILED_READBACK",
    "FAILED_DELETE",
    "ROLLBACK_REQUIRED",
    "MANUAL_REVIEW",
})

ALLOWED_OP_TRANSITIONS: Dict[str, frozenset] = {
    OP_STATE_PENDING: frozenset({OP_STATE_VALIDATED, "FAILED_VALIDATION", "MANUAL_REVIEW"}),
    OP_STATE_VALIDATED: frozenset({OP_STATE_UPSERTED, "FAILED_UPSERT", "ROLLBACK_REQUIRED"}),
    OP_STATE_UPSERTED: frozenset({OP_STATE_READBACK_VERIFIED, "FAILED_READBACK", "ROLLBACK_REQUIRED"}),
    OP_STATE_READBACK_VERIFIED: frozenset({OP_STATE_OLD_POINT_REMOVAL_APPROVED, "ROLLBACK_REQUIRED"}),
    OP_STATE_OLD_POINT_REMOVAL_APPROVED: frozenset({OP_STATE_OLD_POINT_REMOVED, "FAILED_DELETE", "ROLLBACK_REQUIRED"}),
    OP_STATE_OLD_POINT_REMOVED: frozenset({OP_STATE_RECONCILED, "ROLLBACK_REQUIRED"}),
    OP_STATE_RECONCILED: frozenset(),
}

APPROVAL_A = "APPROVAL_A"  # Backup and maintenance preparation
APPROVAL_B = "APPROVAL_B"  # Canonical vector recovery (verified re-key + eligible missing re-embed)
APPROVAL_C = "APPROVAL_C"  # Authoritative re-embedding of 2,121 truncated-payload chunks
APPROVAL_D = "APPROVAL_D"  # Orphan quarantine using frozen and reviewed manifest
APPROVAL_E = "APPROVAL_E"  # Final recovery validation

REQUIRED_APPROVALS_ORDER = (
    APPROVAL_A,
    APPROVAL_B,
    APPROVAL_C,
    APPROVAL_D,
    APPROVAL_E,
)


class RecoveryTransitionError(RuntimeError):
    """Raised when an invalid state transition or unsafe deletion order is attempted."""


class ApprovalRequiredError(PermissionError):
    """Raised when a gated recovery stage is attempted without explicit operator approval."""


@dataclass
class ApprovalRecord:
    checkpoint: str
    approved: bool
    approver: str
    manifest_sha256: str
    approved_at: str = field(default_factory=lambda: datetime.now(dt_tz.utc).isoformat())
    notes: str = ""


class ApprovalCheckpointRegistry:
    """Enforces sequential, non-inferable operator approvals across Approvals A..E."""

    def __init__(self, expected_manifest_sha256: str):
        self.expected_manifest_sha256 = expected_manifest_sha256
        self._grants: Dict[str, ApprovalRecord] = {}

    def grant(
        self,
        checkpoint: str,
        *,
        approver: str,
        manifest_sha256: str,
        notes: str = "",
    ) -> ApprovalRecord:
        if checkpoint not in REQUIRED_APPROVALS_ORDER:
            raise ApprovalRequiredError(f"Unknown approval checkpoint: {checkpoint}")
        if not approver or not str(approver).strip():
            raise ApprovalRequiredError(f"{checkpoint} requires non-empty operator identifier.")
        if manifest_sha256 != self.expected_manifest_sha256:
            raise ApprovalRequiredError(
                f"{checkpoint} manifest SHA-256 mismatch: {manifest_sha256} != {self.expected_manifest_sha256}"
            )
        idx = REQUIRED_APPROVALS_ORDER.index(checkpoint)
        for prior in REQUIRED_APPROVALS_ORDER[:idx]:
            if prior not in self._grants or not self._grants[prior].approved:
                raise ApprovalRequiredError(f"Cannot grant {checkpoint} before prior checkpoint {prior} is approved.")
        rec = ApprovalRecord(
            checkpoint=checkpoint,
            approved=True,
            approver=str(approver).strip(),
            manifest_sha256=manifest_sha256,
            notes=notes,
        )
        self._grants[checkpoint] = rec
        return rec

    def require(self, checkpoint: str) -> ApprovalRecord:
        rec = self._grants.get(checkpoint)
        if not rec or not rec.approved or rec.manifest_sha256 != self.expected_manifest_sha256:
            raise ApprovalRequiredError(
                f"Execution halted at boundary {checkpoint}: explicit operator approval required."
            )
        return rec

    def summary(self) -> Dict[str, Any]:
        return {
            cp: (
                {
                    "approved": True,
                    "approver": self._grants[cp].approver,
                    "approved_at": self._grants[cp].approved_at,
                    "manifest_sha256": self._grants[cp].manifest_sha256,
                }
                if cp in self._grants
                else {"approved": False}
            )
            for cp in REQUIRED_APPROVALS_ORDER
        }


def make_stable_operation_id(
    *,
    snapshot_id: str,
    op_type: str,
    source_point_id: str,
    target_canonical_id: str,
    content_hash: str,
) -> str:
    raw = f"{snapshot_id}|{op_type}|{source_point_id}|{target_canonical_id}|{content_hash}"
    return str(uuid.uuid5(uuid.NAMESPACE_URL, raw))


@dataclass
class RecoveryOperationRecord:
    operation_id: str
    op_type: str
    source_point_id: str
    target_canonical_id: str
    workspace_id: str
    document_id: str
    chunk_id: str
    content_hash: str
    vector_fingerprint: str
    status: str = OP_STATE_PENDING
    retry_behavior: str = "idempotent_upsert_verify_then_delete_old"
    rollback_operation: str = "restore_source_point_and_revert_db_vector_id"
    evidence: str = ""
    history: List[Dict[str, str]] = field(default_factory=list)

    def transition(self, next_state: str, note: str = "") -> None:
        if self.status in OP_FAILURE_STATES:
            raise RecoveryTransitionError(
                f"Operation {self.operation_id} is in terminal/failure state {self.status}; cannot transition to {next_state}."
            )
        if next_state == OP_STATE_OLD_POINT_REMOVED and self.status != OP_STATE_OLD_POINT_REMOVAL_APPROVED:
            raise RecoveryTransitionError(
                f"Refusing OLD_POINT_REMOVED before OLD_POINT_REMOVAL_APPROVED (current={self.status})."
            )
        allowed = ALLOWED_OP_TRANSITIONS.get(self.status, frozenset())
        if next_state not in allowed:
            raise RecoveryTransitionError(
                f"Illegal recovery state transition for {self.operation_id}: {self.status} -> {next_state}"
            )
        self.history.append({
            "from": self.status,
            "to": next_state,
            "at": datetime.now(dt_tz.utc).isoformat(),
            "note": note,
        })
        self.status = next_state


def compute_manifest_sha256(manifest: Dict[str, Any]) -> str:
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_vector_equivalence(
    v1: List[float],
    v2: List[float],
    *,
    max_abs_tol: float = 1e-5,
    min_cosine: float = 0.999999,
) -> Tuple[bool, float, float]:
    if not isinstance(v1, (list, tuple)) or not isinstance(v2, (list, tuple)) or len(v1) != len(v2) or not v1:
        return False, 1.0, 0.0
    max_d = max(abs(float(a) - float(b)) for a, b in zip(v1, v2))
    n1 = math.sqrt(sum(float(a) * float(a) for a in v1))
    n2 = math.sqrt(sum(float(b) * float(b) for b in v2))
    if n1 < 1e-8 or n2 < 1e-8:
        return False, max_d, 0.0
    cos = sum(float(a) * float(b) for a, b in zip(v1, v2)) / (n1 * n2)
    return (max_d <= max_abs_tol and cos >= min_cosine), max_d, cos
