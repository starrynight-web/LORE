"""DRF ViewSets and state-bridge endpoints for the Team Control Plane."""

from __future__ import annotations

from typing import Any

from django.db.models import QuerySet
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.request import Request
from rest_framework.response import Response

from orchestrator.bridge import apply_approved_amendment, sync_team_state
from orchestrator.models import PlanAmendment, TaskAssignment, TeamMember, TeamProject
from orchestrator.serializers import (
    PlanAmendmentSerializer,
    TaskAssignmentSerializer,
    TeamMemberSerializer,
    TeamProjectSerializer,
)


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
        if status_filter:
            qs = qs.filter(status=status_filter)
        if project_filter:
            qs = qs.filter(project_id=project_filter)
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
