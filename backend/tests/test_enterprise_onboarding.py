import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from apps.identity.models import Organization, OrganizationMembership
from apps.sources.models import SourceDocument
from apps.workspaces.models import Workspace, WorkspaceMembership


@pytest.mark.django_db
def test_onboarding_requires_authentication(tmp_path, settings):
    settings.LORE_ENTERPRISE_ONBOARDING_PATH = str(tmp_path / "enterprise_onboarding.json")
    client = APIClient()
    assert client.get("/api/v1/onboarding/").status_code in (401, 403)


@pytest.mark.django_db
def test_onboarding_empty_install_starts_at_welcome(tmp_path, settings):
    settings.LORE_ENTERPRISE_ONBOARDING_PATH = str(tmp_path / "enterprise_onboarding.json")
    user = User.objects.create_user(username="setup_admin", email="setup@example.com", password="password123")
    org = Organization.objects.create(name="Setup Org", slug="setup-org")
    OrganizationMembership.objects.create(organization=org, user=user, role="admin")
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get("/api/v1/onboarding/")
    assert response.status_code == 200
    assert response.json() == {"completed": False, "step": "welcome"}


@pytest.mark.django_db
def test_onboarding_populated_install_defaults_completed(tmp_path, settings):
    settings.LORE_ENTERPRISE_ONBOARDING_PATH = str(tmp_path / "enterprise_onboarding.json")
    user = User.objects.create_user(username="seeded_admin", email="seeded@example.com", password="password123")
    org = Organization.objects.create(name="Seeded Org", slug="seeded-org")
    OrganizationMembership.objects.create(organization=org, user=user, role="admin")
    workspace = Workspace.objects.create(organization=org, name="Governance", slug="governance")
    WorkspaceMembership.objects.create(workspace=workspace, user=user, role="workspace_admin")
    SourceDocument.objects.create(
        organization=org,
        workspace=workspace,
        title="Existing Policy",
        original_filename="policy.pdf",
        mime_type="application/pdf",
        file_size=1024,
        file_hash="hash-existing",
        owner=user,
        status="ready",
    )
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get("/api/v1/onboarding/")
    assert response.status_code == 200
    assert response.json() == {"completed": True, "step": "done"}


@pytest.mark.django_db
def test_onboarding_post_persists_per_user_and_rejects_unknown_step(tmp_path, settings):
    onboarding_file = tmp_path / "enterprise_onboarding.json"
    settings.LORE_ENTERPRISE_ONBOARDING_PATH = str(onboarding_file)
    user = User.objects.create_user(username="walker", email="walker@example.com", password="password123")
    other = User.objects.create_user(username="other", email="other@example.com", password="password123")
    org = Organization.objects.create(name="Walk Org", slug="walk-org")
    OrganizationMembership.objects.create(organization=org, user=user, role="admin")
    OrganizationMembership.objects.create(organization=org, user=other, role="member")
    client = APIClient()
    client.force_authenticate(user=user)

    saved = client.post("/api/v1/onboarding/", {"step": "ingest", "completed": False}, format="json")
    assert saved.status_code == 200
    assert saved.json() == {"completed": False, "step": "ingest"}
    assert onboarding_file.is_file()

    resumed = client.get("/api/v1/onboarding/")
    assert resumed.json() == {"completed": False, "step": "ingest"}

    other_client = APIClient()
    other_client.force_authenticate(user=other)
    other_state = other_client.get("/api/v1/onboarding/")
    assert other_state.json() == {"completed": False, "step": "welcome"}

    finished = client.post("/api/v1/onboarding/", {"step": "connect", "completed": True}, format="json")
    assert finished.status_code == 200
    assert finished.json() == {"completed": True, "step": "done"}

    invalid = client.post("/api/v1/onboarding/", {"step": "skills", "completed": False}, format="json")
    assert invalid.status_code == 400
