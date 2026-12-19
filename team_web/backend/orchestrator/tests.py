"""Tests for orchestrator models, DRF endpoints, and state-bridge sync."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from django.core.management import call_command
from rest_framework.test import APIClient

from orchestrator.models import PlanAmendment, TaskAssignment, TeamMember, TeamProject


@pytest.mark.django_db
def test_approve_amendment_via_action_updates_project_and_writes_yaml(
    tmp_path: Path, settings: Any
) -> None:
    contract_file = tmp_path / ".lore" / "team" / "contracts" / "api_schema.yaml"
    settings.LORE_TEAM_CONTRACT_PATH = contract_file

    project = TeamProject.objects.create(
        name="LORE Checkout",
        master_plan="Build governed checkout flow",
        api_schema="openapi: '3.1.0'\npaths:\n  /health:\n    get: {}\n",
    )
    member = TeamMember.objects.create(
        email="alice@lore.dev",
        role="frontend",
        allowed_paths=["frontend/**"],
    )
    amendment = PlanAmendment.objects.create(
        project=project,
        requested_by=member,
        description="paths:\n  /api/v1/cart:\n    post:\n      summary: Add item to cart\n",
    )

    client = APIClient()
    response = client.post(f"/api/v1/amendments/{amendment.pk}/approve/", format="json")
    assert response.status_code == 200
    assert response.data["status"] == PlanAmendment.Status.APPROVED
    assert response.data["contract_path"] == str(contract_file)

    project.refresh_from_db()
    assert "/api/v1/cart" in project.api_schema
    assert contract_file.is_file()

    disk_data = yaml.safe_load(contract_file.read_text(encoding="utf-8"))
    assert "/health" in disk_data["paths"]
    assert "/api/v1/cart" in disk_data["paths"]
    assert disk_data["approved_amendments"][0]["id"] == amendment.pk


@pytest.mark.django_db
def test_patch_amendment_to_approved_triggers_bridge(tmp_path: Path, settings: Any) -> None:
    contract_file = tmp_path / ".lore" / "team" / "contracts" / "api_schema.yaml"
    settings.LORE_TEAM_CONTRACT_PATH = contract_file

    project = TeamProject.objects.create(name="Billing", master_plan="Invoices", api_schema="")
    member = TeamMember.objects.create(
        email="bob@lore.dev",
        role="backend",
        allowed_paths=["backend/**"],
    )
    amendment = PlanAmendment.objects.create(
        project=project,
        requested_by=member,
        description="Expose GET /invoices/{id} returning invoice status.",
    )

    client = APIClient()
    response = client.patch(
        f"/api/v1/amendments/{amendment.pk}/",
        {"status": "approved"},
        format="json",
    )
    assert response.status_code == 200
    assert contract_file.is_file()

    disk_data = yaml.safe_load(contract_file.read_text(encoding="utf-8"))
    assert disk_data["approved_amendments"][0]["requested_by"] == "bob@lore.dev"
    assert "GET /invoices/{id}" in disk_data["approved_amendments"][0]["description"]


@pytest.mark.django_db
def test_sync_team_state_command_and_endpoint(tmp_path: Path, settings: Any) -> None:
    contract_file = tmp_path / ".lore" / "team" / "contracts" / "api_schema.yaml"
    settings.LORE_TEAM_CONTRACT_PATH = contract_file

    project = TeamProject.objects.create(name="Core API", master_plan="Plan", api_schema="")
    member = TeamMember.objects.create(
        email="carol@lore.dev",
        role="fullstack",
        allowed_paths=["frontend/**", "backend/**"],
    )
    TaskAssignment.objects.create(
        project=project,
        member=member,
        title="Wire contract viewer",
        description="Show live API schema",
        status=TaskAssignment.Status.IN_PROGRESS,
    )
    PlanAmendment.objects.create(
        project=project,
        requested_by=member,
        description="Add pagination cursor to /tasks",
        status=PlanAmendment.Status.APPROVED,
    )

    call_command("sync_team_state")
    assert contract_file.is_file()
    disk_data = yaml.safe_load(contract_file.read_text(encoding="utf-8"))
    assert len(disk_data["approved_amendments"]) == 1

    client = APIClient()
    tasks_res = client.get("/api/v1/tasks/")
    assert tasks_res.status_code == 200
    assert tasks_res.data[0]["allowed_paths"] == ["frontend/**", "backend/**"]

    sync_res = client.post("/api/v1/sync-team-state/", format="json")
    assert sync_res.status_code == 200
    assert sync_res.data["contract_path"] == str(contract_file)


@pytest.mark.django_db
def test_create_amendment_with_requested_by_email() -> None:
    project = TeamProject.objects.create(name="MCP Bridge", master_plan="Plan", api_schema="")
    client = APIClient()
    response = client.post(
        "/api/amendments/",
        {
            "project": project.pk,
            "requested_by_email": "mcp-dev@lore.dev",
            "description": "Add GET /api/v1/profile",
            "status": "pending",
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.data["requested_by_email"] == "mcp-dev@lore.dev"
    assert response.data["status"] == "pending"


@pytest.mark.django_db
def test_lan_token_permission_gates_writes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LORE_TEAM_TOKEN", "secret-123")
    project = TeamProject.objects.create(name="Token Gate", master_plan="Plan", api_schema="")
    member = TeamMember.objects.create(
        email="gated@lore.dev",
        role="frontend",
        allowed_paths=["frontend/**"],
    )

    client = APIClient()
    # GET remains open for member bootstrap.
    assert client.get("/api/v1/tasks/").status_code == 200

    # POST without token -> 403.
    denied = client.post(
        "/api/v1/tasks/",
        {
            "project": project.pk,
            "member": member.pk,
            "title": "Blocked task",
            "status": "pending",
        },
        format="json",
    )
    assert denied.status_code == 403

    # POST with valid X-LORE-TOKEN -> 201.
    allowed = client.post(
        "/api/v1/tasks/",
        {
            "project": project.pk,
            "member": member.pk,
            "title": "Allowed task",
            "status": "pending",
        },
        format="json",
        HTTP_X_LORE_TOKEN="secret-123",
    )
    assert allowed.status_code == 201


@pytest.mark.django_db
def test_me_endpoint_resolves_assignment_and_enforces_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LORE_TEAM_TOKEN", "invite-xyz")
    project = TeamProject.objects.create(name="Brain", master_plan="Plan", api_schema="")
    bob = TeamMember.objects.create(
        email="bob@example.com",
        role="member",
        allowed_paths=["backend/**"],
    )
    unassigned = TeamMember.objects.create(
        email="idle@example.com",
        role="member",
        allowed_paths=[],
    )
    task = TaskAssignment.objects.create(
        project=project,
        member=bob,
        title="Build API",
        description="Backend models and routes",
        status=TaskAssignment.Status.IN_PROGRESS,
    )

    client = APIClient()
    # Invalid/missing token -> 403.
    assert client.get("/api/v1/me/?email=bob@example.com").status_code == 403
    assert client.get("/api/v1/me/?email=bob@example.com&token=wrong").status_code == 403

    # Unknown member -> 404 (and must NOT auto-create).
    missing_res = client.get("/api/v1/me/?email=nobody@example.com&token=invite-xyz")
    assert missing_res.status_code == 404
    assert not TeamMember.objects.filter(email="nobody@example.com").exists()

    # Member with no assignment -> 404.
    assert (
        client.get(f"/api/v1/me/?email={unassigned.email}&token=invite-xyz").status_code == 404
    )

    # Valid member + assignment -> 200 with full contract payload.
    ok_res = client.get("/api/v1/me/?email=bob@example.com&token=invite-xyz")
    assert ok_res.status_code == 200
    assert ok_res.data == {
        "project_id": project.pk,
        "task_id": str(task.pk),
        "title": "Build API",
        "description": "Backend models and routes",
        "allowed_paths": ["backend/**"],
        "role": "member",
        "brain_contract_version": "lore.team/1",
    }


@pytest.mark.django_db
def test_onboarding_empty_install_starts_at_welcome(tmp_path: Path, settings: Any) -> None:
    settings.LORE_TEAM_ONBOARDING_PATH = tmp_path / "onboarding.json"
    client = APIClient()
    response = client.get("/api/v1/onboarding/")
    assert response.status_code == 200
    assert response.data == {"completed": False, "step": "welcome"}


@pytest.mark.django_db
def test_onboarding_populated_install_defaults_completed(tmp_path: Path, settings: Any) -> None:
    settings.LORE_TEAM_ONBOARDING_PATH = tmp_path / "onboarding.json"
    TeamProject.objects.create(name="Existing", master_plan="Plan", api_schema="")
    TeamMember.objects.create(email="lead@lore.dev", role="frontend", allowed_paths=["frontend/**"])
    client = APIClient()
    response = client.get("/api/v1/onboarding/")
    assert response.status_code == 200
    assert response.data == {"completed": True, "step": "done"}


@pytest.mark.django_db
def test_onboarding_post_persists_progress_and_rejects_unknown_step(
    tmp_path: Path, settings: Any
) -> None:
    onboarding_file = tmp_path / "onboarding.json"
    settings.LORE_TEAM_ONBOARDING_PATH = onboarding_file
    client = APIClient()

    saved = client.post(
        "/api/v1/onboarding/",
        {"step": "members", "completed": False},
        format="json",
    )
    assert saved.status_code == 200
    assert saved.data == {"completed": False, "step": "members"}
    assert onboarding_file.is_file()

    resumed = client.get("/api/v1/onboarding/")
    assert resumed.data == {"completed": False, "step": "members"}

    finished = client.post(
        "/api/v1/onboarding/",
        {"step": "connect", "completed": True},
        format="json",
    )
    assert finished.status_code == 200
    assert finished.data == {"completed": True, "step": "done"}

    invalid = client.post(
        "/api/v1/onboarding/",
        {"step": "skills", "completed": False},
        format="json",
    )
    assert invalid.status_code == 400
