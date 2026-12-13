"""Data models for LORE Team Control Plane orchestration."""

from __future__ import annotations

from django.db import models


class TeamProject(models.Model):
    """Shared team project containing the master plan and API contract."""

    name = models.CharField(max_length=255)
    master_plan = models.TextField(blank=True, default="")
    api_schema = models.TextField(blank=True, default="")

    def __str__(self) -> str:
        return str(self.name)


class TeamMember(models.Model):
    """Registered developer/agent member with path boundary globs."""

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=64)
    allowed_paths = models.JSONField(default=list)

    def __str__(self) -> str:
        return f"{self.email} ({self.role})"


class TaskAssignment(models.Model):
    """Task distributed to a team member within a project."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        IN_PROGRESS = "in_progress", "In Progress"
        COMPLETED = "completed", "Completed"

    project = models.ForeignKey(
        TeamProject,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    member = models.ForeignKey(
        TeamMember,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.PENDING,
    )

    def __str__(self) -> str:
        return f"{self.title} [{self.status}]"


class PlanAmendment(models.Model):
    """Agent-requested contract or boundary amendment awaiting PM approval."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    project = models.ForeignKey(
        TeamProject,
        on_delete=models.CASCADE,
        related_name="amendments",
    )
    requested_by = models.ForeignKey(
        TeamMember,
        on_delete=models.CASCADE,
        related_name="amendments",
    )
    description = models.TextField()
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")

    def __str__(self) -> str:
        return f"Amendment #{self.pk} ({self.status})"
