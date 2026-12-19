"""URL routes for the orchestrator REST API."""

from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from orchestrator.views import (
    PlanAmendmentViewSet,
    TaskAssignmentViewSet,
    TeamMemberViewSet,
    TeamProjectViewSet,
    me_assignment_view,
    onboarding_view,
    sync_team_state_view,
)

router = DefaultRouter()
router.register("projects", TeamProjectViewSet, basename="team-project")
router.register("members", TeamMemberViewSet, basename="team-member")
router.register("tasks", TaskAssignmentViewSet, basename="task-assignment")
router.register("amendments", PlanAmendmentViewSet, basename="plan-amendment")

urlpatterns = [
    path("onboarding/", onboarding_view, name="team-onboarding"),
    path("me/", me_assignment_view, name="me-assignment"),
    path("sync_team_state/", sync_team_state_view, name="sync-team-state-underscore"),
    path("sync-team-state/", sync_team_state_view, name="sync-team-state"),
    path("", include(router.urls)),
]
