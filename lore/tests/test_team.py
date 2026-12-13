"""Tests for Phase 1 team execution plane CLI, schema, and MCP tool stubs."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import yaml
from lore.__main__ import main
from lore.team_mcp_tools import (
    lore_check_boundary,
    lore_get_task_context,
    lore_request_amendment,
)

SCHEMA_PATH = Path("schemas/lore.result.v1.json")


def _base_result_envelope() -> dict[str, Any]:
    return {
        "schema": "lore.result/1",
        "tool": "lore_get_task_context",
        "verdict": "ok",
        "directive": "proceed",
        "summary": "Scoped task context.",
        "items": [],
        "conflicts": [],
        "excluded": {
            "superseded": 0,
            "draft": 0,
            "quarantine": 0,
            "out_of_scope": 0,
            "stale": 0,
            "low_confidence": 0,
            "denied": 0,
        },
        "budget": {"limit": 800, "used": 10},
        "links": [],
        "as_of": "2026-12-13T00:00:00Z",
        "constants": {
            "abstain_band": [0.35, 0.55],
            "conflict_min_conf": 0.6,
            "token_budget": 800,
            "confidence_mode": "deterministic",
        },
    }


def test_team_join_creates_member_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LORE_WORKSPACE", raising=False)

    assert main(["team", "join", "tok-123"]) == 0
    out = capsys.readouterr().out
    assert "task-001" in out
    assert "frontend/**" in out

    config_file = tmp_path / ".lore" / "team" / "member_config.yaml"
    assert config_file.is_file()
    loaded = yaml.safe_load(config_file.read_text(encoding="utf-8"))
    assert loaded["task_id"] == "task-001"
    assert loaded["allowed_paths"] == ["frontend/**"]
    assert loaded["invite_token"] == "tok-123"


def test_team_join_url_saves_brain_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LORE_WORKSPACE", raising=False)

    assert main(["team", "join", "http://192.168.1.42:8000/"]) == 0
    out = capsys.readouterr().out
    assert "brain_url: http://192.168.1.42:8000" in out

    config_file = tmp_path / ".lore" / "team" / "member_config.yaml"
    loaded = yaml.safe_load(config_file.read_text(encoding="utf-8"))
    assert loaded["brain_url"] == "http://192.168.1.42:8000"

    assert main(["team", "status"]) == 0
    status_out = capsys.readouterr().out
    assert "brain_url: http://192.168.1.42:8000" in status_out


def test_team_serve_prints_lan_url_and_runs_django(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    manage_py = tmp_path / "team_web" / "backend" / "manage.py"
    manage_py.parent.mkdir(parents=True)
    manage_py.write_text("# stub manage.py\n", encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LORE_WORKSPACE", raising=False)
    monkeypatch.setattr("lore.team_cmd._detect_local_ip", lambda: "192.168.1.77")

    captured: dict[str, Any] = {}

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(args=cmd, returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)

    assert main(["team", "serve"]) == 0
    out = capsys.readouterr().out
    assert "LORE Local Brain is starting..." in out
    assert "http://192.168.1.77:8000" in out
    assert "lore-solo team join http://192.168.1.77:8000" in out
    assert (
        "NEXT_PUBLIC_API_URL=http://192.168.1.77:8000/api/v1 in team_web/frontend/.env"
        in out
    )
    assert captured["cmd"][1:] == [str(manage_py), "runserver", "0.0.0.0:8000"]


def test_team_dev_prints_mock_server_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LORE_WORKSPACE", raising=False)

    assert main(["team", "dev"]) == 0
    out = capsys.readouterr().out
    assert (
        "Reading .lore/team/contracts/api_schema.yaml... "
        "Mock server running on localhost:8080"
    ) in out


def test_team_status_reads_member_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LORE_WORKSPACE", raising=False)

    assert main(["team", "status"]) == 1
    assert "No team config found" in capsys.readouterr().err

    assert main(["team", "join", "tok-abc"]) == 0
    capsys.readouterr()

    assert main(["team", "status"]) == 0
    out = capsys.readouterr().out
    assert "task-001" in out
    assert "frontend/**" in out

    assert main(["team", "status", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["data"]["task_id"] == "task-001"
    assert payload["data"]["allowed_paths"] == ["frontend/**"]


def test_result_schema_supports_optional_team_context() -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)

    envelope = _base_result_envelope()
    jsonschema.validate(envelope, schema)

    envelope["team_context"] = {
        "task_id": "task-001",
        "allowed_paths": ["frontend/**"],
        "owner": "alice",
    }
    jsonschema.validate(envelope, schema)

    invalid_envelope = _base_result_envelope()
    invalid_envelope["team_context"] = {
        "task_id": "task-001",
        "allowed_paths": ["frontend/**"],
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(invalid_envelope, schema)


def test_team_mcp_tool_interfaces() -> None:
    ctx = lore_get_task_context("task-001")
    assert isinstance(ctx, dict)
    assert ctx["task_id"] == "task-001"

    boundary = lore_check_boundary("frontend/App.tsx")
    assert boundary["verdict"] in {"allowed", "denied"}

    amendment = lore_request_amendment("Need read access to backend/api.py")
    assert amendment["verdict"] == "conflict"
    assert amendment["directive"] == "ask_user"
    assert isinstance(amendment["amendment_id"], str)
