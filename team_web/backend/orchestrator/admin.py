"""Django admin registrations for orchestrator models."""

from __future__ import annotations

from django.contrib import admin

from orchestrator.models import PlanAmendment, TaskAssignment, TeamMember, TeamProject


@admin.register(TeamProject)
class TeamProjectAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("id", "name")
    search_fields = ("name",)


@admin.register(TeamMember)
class TeamMemberAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("id", "email", "role")
    search_fields = ("email", "role")


@admin.register(TaskAssignment)
class TaskAssignmentAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("id", "title", "project", "member", "status")
    list_filter = ("status", "project")
    search_fields = ("title", "member__email")


@admin.register(PlanAmendment)
class PlanAmendmentAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("id", "project", "requested_by", "status", "created_at")
    list_filter = ("status", "project")
    search_fields = ("description", "requested_by__email")
