"""DRF serializers for orchestrator models."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from orchestrator.models import PlanAmendment, TaskAssignment, TeamMember, TeamProject


class TeamProjectSerializer(serializers.ModelSerializer[TeamProject]):
    """Serializer for TeamProject."""

    class Meta:
        model = TeamProject
        fields = ("id", "name", "master_plan", "api_schema")


class TeamMemberSerializer(serializers.ModelSerializer[TeamMember]):
    """Serializer for TeamMember."""

    class Meta:
        model = TeamMember
        fields = ("id", "email", "role", "allowed_paths")

    def validate_allowed_paths(self, value: Any) -> list[str]:
        if not isinstance(value, list) or not all(isinstance(p, str) for p in value):
            raise serializers.ValidationError("allowed_paths must be a list of glob strings.")
        return value


class TaskAssignmentSerializer(serializers.ModelSerializer[TaskAssignment]):
    """Serializer for TaskAssignment with member and project details."""

    project_name = serializers.CharField(source="project.name", read_only=True)
    member_email = serializers.EmailField(source="member.email", read_only=True)
    member_role = serializers.CharField(source="member.role", read_only=True)
    allowed_paths = serializers.JSONField(source="member.allowed_paths", read_only=True)

    class Meta:
        model = TaskAssignment
        fields = (
            "id",
            "project",
            "project_name",
            "member",
            "member_email",
            "member_role",
            "allowed_paths",
            "title",
            "description",
            "status",
        )


class PlanAmendmentSerializer(serializers.ModelSerializer[PlanAmendment]):
    """Serializer for PlanAmendment with requester and project details."""

    project_name = serializers.CharField(source="project.name", read_only=True)
    requested_by = serializers.PrimaryKeyRelatedField(
        queryset=TeamMember.objects.all(),
        required=False,
    )
    requested_by_email = serializers.EmailField(required=False)
    requested_by_role = serializers.CharField(source="requested_by.role", read_only=True)
    requested_by_allowed_paths = serializers.JSONField(
        source="requested_by.allowed_paths",
        read_only=True,
    )

    class Meta:
        model = PlanAmendment
        fields = (
            "id",
            "project",
            "project_name",
            "requested_by",
            "requested_by_email",
            "requested_by_role",
            "requested_by_allowed_paths",
            "description",
            "status",
            "created_at",
        )
        read_only_fields = ("created_at",)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        requested_by = attrs.get("requested_by")
        email = attrs.pop("requested_by_email", None)
        if requested_by is None:
            if email:
                member, _ = TeamMember.objects.get_or_create(
                    email=str(email),
                    defaults={"role": "member", "allowed_paths": []},
                )
                attrs["requested_by"] = member
            elif self.instance is None:
                raise serializers.ValidationError(
                    {"requested_by": "Provide requested_by or requested_by_email."}
                )
        return attrs

    def to_representation(self, instance: PlanAmendment) -> dict[str, Any]:
        data = super().to_representation(instance)
        data["requested_by_email"] = instance.requested_by.email
        return data


class MemberAssignmentSerializer(serializers.Serializer[dict[str, Any]]):
    """Read-only assignment payload returned by GET /api/v1/me/."""

    project_id = serializers.IntegerField()
    task_id = serializers.CharField()
    title = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    allowed_paths = serializers.ListField(child=serializers.CharField())
    role = serializers.CharField()
    brain_contract_version = serializers.CharField()
