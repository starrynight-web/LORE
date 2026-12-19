"""DRF ViewSets and state-bridge endpoints for the Team Control Plane."""

from __future__ import annotations

import hmac
import os
from typing import Any

from django.db.models import Case, IntegerField, QuerySet, Value, When
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.request import Request
from rest_framework.response import Response

from orchestrator.bridge import apply_approved_amendment, sync_team_state
from orchestrator.models import PlanAmendment, TaskAssignment, TeamMember, TeamProject
from orchestrator.onboarding import parse_payload, save as save_onboarding, state as onboarding_state
from orchestrator.serializers import (
    MemberAssignmentSerializer,
    PlanAmendmentSerializer,
    TaskAssignmentSerializer,
    TeamMemberSerializer,
    TeamProjectSerializer,
)

BRAIN_CONTRACT_VERSION = "lore.team/1"


class TeamProjectViewSet(viewsets.ModelViewSet[TeamProject]):
    """CRUD API for TeamProject."""

    queryset = TeamProject.objects.all().order_by("id")
    serializer_class = TeamProjectSerializer


class TeamMemberViewSet(viewsets.ModelViewSet[TeamMember]):
    """CRUD API for TeamMember."""

    queryset = TeamMember.objects.all().order_by("id")
    serializer_class = TeamMemberSerializer


class TaskAssignmentViewSet(viewsets.ModelViewSet[TaskAssignment]):
    """CRUD API for TaskAssignment with optional status/project filtering."""

    serializer_class = TaskAssignmentSerializer

    def get_queryset(self) -> QuerySet[TaskAssignment]:
        qs = TaskAssignment.objects.select_related("project", "member").order_by("id")
        status_filter = self.request.query_params.get("status")
        project_filter = self.request.query_params.get("project")
        member_filter = self.request.query_params.get("member")
        if status_filter:
            qs = qs.filter(status=status_filter)
        if project_filter:
            qs = qs.filter(project_id=project_filter)
        if member_filter:
            qs = qs.filter(member_id=member_filter)
        return qs


class PlanAmendmentViewSet(viewsets.ModelViewSet[PlanAmendment]):
    """CRUD + approve/reject endpoints for PlanAmendment with contract bridge."""

    serializer_class = PlanAmendmentSerializer

    def get_queryset(self) -> QuerySet[PlanAmendment]:
        qs = PlanAmendment.objects.select_related("project", "requested_by").order_by(
            "-created_at",
            "-id",
        )
        status_filter = self.request.query_params.get("status")
        project_filter = self.request.query_params.get("project")
        if status_filter:
            qs = qs.filter(status=status_filter)
        if project_filter:
            qs = qs.filter(project_id=project_filter)
        return qs

    def perform_update(self, serializer: PlanAmendmentSerializer) -> None:  # type: ignore[override]
        previous_status = serializer.instance.status if serializer.instance else None
        amendment = serializer.save()
        if (
            amendment.status == PlanAmendment.Status.APPROVED
            and previous_status != PlanAmendment.Status.APPROVED
        ):
            apply_approved_amendment(amendment)

    @action(detail=True, methods=["post"])
    def approve(self, request: Request, pk: str | None = None) -> Response:
        """Approve a PlanAmendment and sync the updated contract to disk."""
        _ = request
        _ = pk
        amendment = self.get_object()
        amendment.status = PlanAmendment.Status.APPROVED
        amendment.save(update_fields=["status"])
        contract_path = apply_approved_amendment(amendment)
        amendment.refresh_from_db()
        serializer = self.get_serializer(amendment)
        return Response(
            {
                **serializer.data,
                "contract_path": str(contract_path),
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"])
    def reject(self, request: Request, pk: str | None = None) -> Response:
        """Reject a PlanAmendment without modifying the project API contract."""
        _ = request
        _ = pk
        amendment = self.get_object()
        amendment.status = PlanAmendment.Status.REJECTED
        amendment.save(update_fields=["status"])
        serializer = self.get_serializer(amendment)
        return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(["POST"])
def sync_team_state_view(request: Request) -> Response:
    """Explicitly sync approved amendments into TeamProject.api_schema and api_schema.yaml."""
    raw_project_id: Any = request.data.get("project_id") if isinstance(request.data, dict) else None
    project_id = int(raw_project_id) if raw_project_id is not None else None
    summary = sync_team_state(project_id=project_id)
    return Response(summary, status=status.HTTP_200_OK)


@api_view(["GET", "POST"])
def onboarding_view(request: Request) -> Response:
    """Read or persist Control Plane walkthrough progress."""
    if request.method == "GET":
        return Response(onboarding_state(), status=status.HTTP_200_OK)
    try:
        completed, step = parse_payload(request.data)
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(save_onboarding(completed=completed, step=step), status=status.HTTP_200_OK)


@api_view(["GET"])
def me_assignment_view(request: Request) -> Response:
    """Resolve member assignment and allowed_paths by email for CLI/MCP bootstrap."""
    expected_token = os.environ.get("LORE_TEAM_TOKEN", "").strip()
    if expected_token:
        provided_token = (
            request.headers.get("X-LORE-TOKEN")
            or request.query_params.get("token")
            or ""
        ).strip()
        if not hmac.compare_digest(provided_token, expected_token):
            return Response(
                {"detail": "Invalid or missing team invite token."},
                status=status.HTTP_403_FORBIDDEN,
            )

    email = (request.query_params.get("email") or "").strip()
    if not email:
        return Response(
            {"detail": "Query parameter 'email' is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    member = TeamMember.objects.filter(email__iexact=email).first()
    if member is None:
        return Response(
            {"detail": f"Team member {email!r} is not registered."},
            status=status.HTTP_404_NOT_FOUND,
        )

    assignment = (
        TaskAssignment.objects.filter(member=member)
        .annotate(
            status_rank=Case(
                When(status=TaskAssignment.Status.IN_PROGRESS, then=Value(0)),
                When(status=TaskAssignment.Status.PENDING, then=Value(1)),
                default=Value(2),
                output_field=IntegerField(),
            )
        )
        .order_by("status_rank", "-id")
        .first()
    )
    if assignment is None:
        return Response(
            {"detail": f"No task assignment found for member {email!r}."},
            status=status.HTTP_404_NOT_FOUND,
        )

    payload = {
        "project_id": assignment.project_id,
        "task_id": str(assignment.pk),
        "title": assignment.title,
        "description": assignment.description,
        "allowed_paths": list(member.allowed_paths) if isinstance(member.allowed_paths, list) else [],
        "role": member.role,
        "brain_contract_version": BRAIN_CONTRACT_VERSION,
    }
    serializer = MemberAssignmentSerializer(payload)
    return Response(serializer.data, status=status.HTTP_200_OK)
