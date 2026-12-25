"""Tests for team_mcp boundary enforcement, FastMCP tools, and schema compliance."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import httpx
import jsonschema
import pytest
import yaml
from team_mcp.enforcer import check_boundary
from team_mcp.server import (
    lore_check_boundary,
    lore_get_task_context,
    lore_request_amendment,
    mcp,
)

SCHEMA = json.loads(Path("schemas/lore.result.v1.json").read_text(encoding="utf-8"))


def _write_team_files(
    root: Path,
    *,
    allowed_paths: list[str] | None = None,
    api_schema: str | None = "openapi: '3.1.0'\npaths:\n  /health:\n    get: {}\n",
    brain_url: str | None = "http://192.168.1.42:8000",
) -> None:
    team_dir = root / ".lore" / "team"
    team_dir.mkdir(parents=True, exist_ok=True)
    config: dict[str, Any] = {
        "task_id": "task-001",
        "owner": "alice@lore.dev",
        "invite_token": "tok-123",
        "allowed_paths": allowed_paths if allowed_paths is not None else ["frontend/**"],
    }
    if brain_url is not None:
        config["brain_url"] = brain_url
    (team_dir / "member_config.yaml").write_text(
        yaml.safe_dump(config, sort_keys=False),
        encoding="utf-8",
    )
    if api_schema is not None:
        contracts_dir = team_dir / "contracts"
        contracts_dir.mkdir(parents=True, exist_ok=True)
        (contracts_dir / "api_schema.yaml").write_text(api_schema, encoding="utf-8")


def test_missing_member_config_returns_schema_compliant_violation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    res_ctx = lore_get_task_context()
    jsonschema.validate(res_ctx, SCHEMA)
    assert res_ctx["verdict"] == "violation"
    assert "lore-solo team join" in res_ctx["summary"]

    res_chk = lore_check_boundary("frontend/App.tsx")
    jsonschema.validate(res_chk, SCHEMA)
    assert res_chk["verdict"] == "violation"
    assert res_chk["directive"] == "stop"

    res_amd = lore_request_amendment("Need access to backend/api.py")
    jsonschema.validate(res_amd, SCHEMA)
    assert res_amd["verdict"] == "violation"


def test_check_boundary_allowed_denied_and_traversal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_team_files(tmp_path, allowed_paths=["frontend/**", "shared/*.ts"])

    allowed = check_boundary("frontend/src/App.tsx")
    jsonschema.validate(allowed, SCHEMA)
    assert allowed["verdict"] == "ok"
    assert allowed["directive"] == "proceed"
    assert allowed["summary"] == "Path is within assigned boundaries."

    single_level = check_boundary("shared/types.ts")
    jsonschema.validate(single_level, SCHEMA)
    assert single_level["verdict"] == "ok"

    denied_nested = check_boundary("shared/nested/types.ts")
    jsonschema.validate(denied_nested, SCHEMA)
    assert denied_nested["verdict"] == "denied"
    assert denied_nested["directive"] == "stop"

    denied = check_boundary("backend/models.py")
    jsonschema.validate(denied, SCHEMA)
    assert denied["verdict"] == "denied"
    assert denied["directive"] == "stop"
    assert denied["summary"] == "Access denied. Path is outside assigned boundaries."

    traversal = check_boundary("frontend/../backend/models.py")
    jsonschema.validate(traversal, SCHEMA)
    assert traversal["verdict"] == "denied"
    assert traversal["directive"] == "stop"


def test_lore_get_task_context_returns_config_and_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_team_files(tmp_path)

    # When Brain is reachable, permissions are refreshed and verdict is "ok".
    def fake_get_ok(url: str, **_kwargs: Any) -> httpx.Response:
        assert _kwargs.get("headers", {}).get("X-LORE-TOKEN") == "tok-123"
        assert "token" not in (_kwargs.get("params") or {})
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            json={
                "project_id": 2,
                "task_id": "task-002",
                "allowed_paths": ["frontend/**", "shared/**"],
                "role": "frontend",
            },
        )

    monkeypatch.setattr(httpx, "get", fake_get_ok)
    refreshed = lore_get_task_context()
    jsonschema.validate(refreshed, SCHEMA)
    assert refreshed["verdict"] == "ok"
    assert refreshed["directive"] == "proceed"
    assert refreshed["team_context"]["allowed_paths"] == ["frontend/**", "shared/**"]
    assert refreshed["data"]["refresh_status"] == "refreshed"

    # When Brain is unreachable, cached local permissions are returned with "ok_with_notes".
    def fake_get_down(url: str, **_kwargs: Any) -> httpx.Response:
        raise httpx.ConnectError("offline", request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", fake_get_down)
    stale = lore_get_task_context()
    jsonschema.validate(stale, SCHEMA)
    assert stale["verdict"] == "ok_with_notes"
    assert stale["directive"] == "proceed"
    assert stale["team_context"]["allowed_paths"] == ["frontend/**"]
    assert stale["data"]["refresh_status"] == "stale_local"
    assert "/health" in stale["data"]["api_schema"]["paths"]


def test_lore_request_amendment_posts_to_backend_and_conforms_to_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_team_files(tmp_path)

    captured: dict[str, Any] = {}

    def fake_run(
        cmd: list[str], **_kwargs: Any
    ) -> subprocess.CompletedProcess[str]:
        captured["git_cmd"] = cmd
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout="dev@lore.dev\n",
            stderr="",
        )

    def fake_post(url: str, *, json: dict[str, Any], timeout: float) -> httpx.Response:
        captured["url"] = url
        captured["payload"] = json
        captured["timeout"] = timeout
        request = httpx.Request("POST", url)
        return httpx.Response(
            201,
            request=request,
            json={
                "id": 7,
                "project": 1,
                "requested_by_email": json["requested_by_email"],
                "description": json["description"],
                "status": "pending",
            },
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(httpx, "post", fake_post)

    result = lore_request_amendment("Allow reading backend/contracts.py")
    jsonschema.validate(result, SCHEMA)
    assert captured["git_cmd"] == ["git", "config", "user.email"]
    assert captured["url"] == "http://192.168.1.42:8000/api/amendments/"
    assert captured["payload"] == {
        "project": 1,
        "requested_by_email": "dev@lore.dev",
        "description": "Allow reading backend/contracts.py",
        "status": "pending",
    }
    assert result["verdict"] == "conflict"
    assert result["directive"] == "ask_user"
    assert (
        result["summary"]
        == "Amendment requested. Awaiting admin approval in the LORE Team Web App."
    )
    assert result["data"]["amendment"]["id"] == 7


def test_fastmcp_registers_three_tools() -> None:
    assert mcp.name == "lore-team"
    tool_names = {tool.name for tool in mcp._tool_manager.list_tools()}
    assert {
        "lore_get_task_context",
        "lore_check_boundary",
        "lore_request_amendment",
    }.issubset(tool_names)


def test_email_fallback_and_project_id_parsing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    team_dir = tmp_path / ".lore" / "team"
    team_dir.mkdir(parents=True)
    (team_dir / "member_config.yaml").write_text(
        yaml.safe_dump(
            {
                "task_id": "task-001",
                "owner": "member",
                "project_id": "3",
                "brain_url": "https://demo.ngrok.io",
                "allowed_paths": ["frontend/**"],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    captured: dict[str, Any] = {}

    def fake_run(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args=cmd, returncode=1, stdout="", stderr="")

    def fake_post(url: str, *, json: dict[str, Any], timeout: float) -> httpx.Response:
        _ = timeout
        captured["url"] = url
        captured["payload"] = json
        return httpx.Response(201, request=httpx.Request("POST", url), json={"id": 9})

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(httpx, "post", fake_post)

    result = lore_request_amendment("Need shared schema update")
    jsonschema.validate(result, SCHEMA)
    assert captured["url"] == "https://demo.ngrok.io/api/amendments/"
    assert captured["payload"]["project"] == 3
    assert captured["payload"]["requested_by_email"] == "member@lore.local"


def test_missing_brain_url_returns_violation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_team_files(tmp_path, brain_url=None)

    result = lore_request_amendment("Need shared schema update")
    jsonschema.validate(result, SCHEMA)
    assert result["verdict"] == "violation"
    assert (
        result["summary"]
        == "No brain_url configured. Ask your admin to run 'lore-solo team serve'."
    )


def test_offline_local_brain_returns_helpful_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_team_files(tmp_path, brain_url="http://192.168.1.99:8000")

    def fake_post(url: str, *, json: dict[str, Any], timeout: float) -> httpx.Response:
        _ = json, timeout
        raise httpx.ConnectError("connection refused", request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake_post)

    result = lore_request_amendment("Need shared endpoint")
    jsonschema.validate(result, SCHEMA)
    assert result["verdict"] == "abstain"
    assert result["directive"] == "ask_user"
    assert "Could not reach Local Brain at http://192.168.1.99:8000/api/amendments/." in result["summary"]
    assert "lore-solo team serve" in result["summary"]
