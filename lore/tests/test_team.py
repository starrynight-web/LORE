"""Tests for Phase 1 team execution plane CLI, schema, and MCP tool stubs."""

from __future__ import annotations

import http.server
import importlib.util
import json
import socket
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import httpx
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


def test_team_join_url_requires_assignment_unless_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LORE_WORKSPACE", raising=False)

    def fail_connect(*_args: Any, **_kwargs: Any) -> Any:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx.Client, "get", fail_connect)

    # Without --offline, network failure or 404 must fail loudly and NOT write defaults.
    assert main(["team", "join", "http://192.168.1.42:8000/"]) == 1
    assert "register" in capsys.readouterr().err.lower()
    assert not (tmp_path / ".lore" / "team" / "member_config.yaml").exists()

    # With --offline, intentional local defaults are written.
    assert main(["team", "join", "http://192.168.1.42:8000/", "--offline"]) == 0
    out = capsys.readouterr().out
    assert "brain_url: http://192.168.1.42:8000" in out
    assert "unmanaged mode" in out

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
    monkeypatch.setattr("lore.team_cmd._is_port_in_use", lambda _host, _port: False)

    captured: dict[str, Any] = {}

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(args=cmd, returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)

    assert main(["team", "serve"]) == 0
    out = capsys.readouterr().out
    assert "LORE Team Control Plane starting" in out
    assert "control_plane.settings" in out
    assert "http://192.168.1.77:8000" in out
    assert "lore-solo team join http://192.168.1.77:8000?token=" in out
    assert "NEXT_PUBLIC_API_URL=http://192.168.1.77:8000/api/v1" in out
    assert captured["cmd"][1:] == [str(manage_py), "runserver", "0.0.0.0:8000"]
    assert captured["kwargs"]["env"]["DJANGO_SETTINGS_MODULE"] == "control_plane.settings"
    assert captured["kwargs"]["env"]["PYTHONUNBUFFERED"] == "1"
    assert captured["kwargs"]["env"]["LORE_TEAM_TOKEN"]


def test_is_port_in_use_detects_bound_and_free_ports() -> None:
    from lore.team_cmd import _is_port_in_use

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        bound_port = int(sock.getsockname()[1])
        assert _is_port_in_use("127.0.0.1", bound_port) is True

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as free_sock:
        free_sock.bind(("127.0.0.1", 0))
        free_port = int(free_sock.getsockname()[1])
    assert _is_port_in_use("127.0.0.1", free_port) is False


def test_team_serve_fails_loudly_when_port_is_in_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    manage_py = tmp_path / "team_web" / "backend" / "manage.py"
    manage_py.parent.mkdir(parents=True)
    manage_py.write_text("import time; time.sleep(60)\n", encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LORE_WORKSPACE", raising=False)
    monkeypatch.setattr("lore.team_cmd._resolve_backend_manage_py", lambda _root: manage_py)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        occupied_port = int(sock.getsockname()[1])

        assert main(["team", "serve", "--port", str(occupied_port), "--json"]) == 1
        payload = json.loads(capsys.readouterr().out)
        assert payload["ok"] is False
        assert payload["error"]["code"] == "port_in_use"
        assert str(occupied_port) in payload["error"]["message"]


def _init_git_repo(repo: Path) -> None:
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "tester@lore.dev"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Tester"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    (repo / "README.md").write_text("# test\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "init"],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def test_team_join_checks_out_branch_and_installs_hook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_git_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LORE_WORKSPACE", raising=False)

    def fail_connect(*_args: Any, **_kwargs: Any) -> Any:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx.Client, "get", fail_connect)

    assert main(["team", "join", "http://192.168.1.50:8000", "--offline"]) == 0
    out = capsys.readouterr().out
    assert "Automatically created and switched to branch: lore/task-task-001-tester" in out
    assert "Installed LORE Git pre-commit hook to enforce team boundaries." in out

    branch = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert branch == "lore/task-task-001-tester"

    hook_path = tmp_path / ".git" / "hooks" / "pre-commit"
    assert hook_path.is_file()
    assert "check_staged_files" in hook_path.read_text(encoding="utf-8")


def test_team_join_fetches_member_and_task_from_server(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _init_git_repo(tmp_path)
    subprocess.run(
        ["git", "config", "user.email", "alice@lore.dev"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LORE_WORKSPACE", raising=False)

    seen_headers: list[str] = []
    seen_emails: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers.get("X-LORE-TOKEN", ""))
        if request.url.path == "/api/v1/me/":
            seen_emails.append(request.url.params.get("email", ""))
            return httpx.Response(
                200,
                json={
                    "project_id": 7,
                    "task_id": "build-checkout",
                    "title": "Build Checkout",
                    "description": "UI checkout",
                    "allowed_paths": ["web/src/**", "shared/types.ts"],
                    "role": "frontend",
                    "brain_contract_version": "lore.team/1",
                },
            )
        return httpx.Response(404, json={"detail": "not found"})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client

    def fake_client(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr("lore.team_cmd.httpx.Client", fake_client)

    assert main(["team", "join", "http://192.168.1.42:8000?token=secret-tok"]) == 0
    assert "secret-tok" in seen_headers
    assert seen_emails == ["alice@lore.dev"]

    loaded = yaml.safe_load(
        (tmp_path / ".lore" / "team" / "member_config.yaml").read_text(encoding="utf-8")
    )
    assert loaded["task_id"] == "build-checkout"
    assert loaded["owner"] == "alice@lore.dev"
    assert loaded["project_id"] == 7
    assert loaded["role"] == "frontend"
    assert loaded["allowed_paths"] == ["web/src/**", "shared/types.ts"]
    assert loaded["brain_url"] == "http://192.168.1.42:8000"
    assert loaded["invite_token"] == "secret-tok"

    branch = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert branch == "lore/task-build-checkout-alice"


def test_bob_backend_regression_join_branch_and_enforcer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression test: Bob's backend/** assignment rejects frontend/x.tsx and allows backend/models.py."""
    from team_mcp.enforcer import check_boundary

    _init_git_repo(tmp_path)
    subprocess.run(
        ["git", "config", "user.email", "bob@example.com"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LORE_WORKSPACE", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/me/":
            assert request.url.params.get("email") == "bob@example.com"
            return httpx.Response(
                200,
                json={
                    "project_id": 12,
                    "task_id": "88",
                    "title": "Implement Models",
                    "description": "Backend database models",
                    "allowed_paths": ["backend/**"],
                    "role": "member",
                    "brain_contract_version": "lore.team/1",
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    monkeypatch.setattr(
        "lore.team_cmd.httpx.Client",
        lambda *a, **kw: real_client(*a, transport=transport, **kw),
    )

    assert main(["team", "join", "http://192.168.1.10:8000?token=bob-tok"]) == 0

    loaded = yaml.safe_load(
        (tmp_path / ".lore" / "team" / "member_config.yaml").read_text(encoding="utf-8")
    )
    assert loaded["allowed_paths"] == ["backend/**"]
    assert loaded["owner"] == "bob@example.com"
    assert loaded["task_id"] == "88"

    branch = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert "88" in branch and "bob" in branch

    denied = check_boundary("frontend/x.tsx")
    assert denied["verdict"] == "denied"
    assert denied["directive"] == "stop"

    allowed = check_boundary("backend/models.py")
    assert allowed["verdict"] == "ok"
    assert allowed["directive"] == "proceed"


def test_team_sync_updates_atomically_and_preserves_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LORE_WORKSPACE", raising=False)

    config_path = tmp_path / ".lore" / "team" / "member_config.yaml"
    config_path.parent.mkdir(parents=True)
    initial = {
        "task_id": "10",
        "owner": "bob@example.com",
        "brain_url": "http://192.168.1.10:8000",
        "invite_token": "tok-sync",
        "allowed_paths": ["backend/**"],
        "custom_local_note": "keep-me",
    }
    config_path.write_text(yaml.safe_dump(initial, sort_keys=False), encoding="utf-8")

    # Incomplete server response must NOT overwrite existing valid config.
    bad_transport = httpx.MockTransport(
        lambda _req: httpx.Response(200, json={"task_id": "", "allowed_paths": "bad"})
    )
    real_client = httpx.Client
    monkeypatch.setattr(
        "lore.team_cmd.httpx.Client",
        lambda *a, **kw: real_client(*a, transport=bad_transport, **kw),
    )
    assert main(["team", "sync"]) == 1
    capsys.readouterr()
    assert yaml.safe_load(config_path.read_text(encoding="utf-8")) == initial

    # Valid server response updates assignment while preserving custom_local_note.
    good_transport = httpx.MockTransport(
        lambda _req: httpx.Response(
            200,
            json={
                "project_id": 5,
                "task_id": "99",
                "title": "Refined task",
                "description": "",
                "allowed_paths": ["backend/**", "shared/**"],
                "role": "backend",
                "brain_contract_version": "lore.team/1",
            },
        )
    )
    monkeypatch.setattr(
        "lore.team_cmd.httpx.Client",
        lambda *a, **kw: real_client(*a, transport=good_transport, **kw),
    )
    assert main(["team", "sync"]) == 0
    out = capsys.readouterr().out
    assert "Synced team config" in out
    synced = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert synced["task_id"] == "99"
    assert synced["allowed_paths"] == ["backend/**", "shared/**"]
    assert synced["custom_local_note"] == "keep-me"


def test_pre_commit_hook_allows_solo_and_allowed_and_blocks_violations(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    hook_script = Path(__file__).resolve().parents[2] / "scripts" / "lore_pre_commit_hook.py"
    spec = importlib.util.spec_from_file_location("lore_pre_commit_hook", hook_script)
    assert spec is not None and spec.loader is not None
    hook_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook_mod)
    check_staged_files = hook_mod.check_staged_files

    _init_git_repo(tmp_path)

    # Solo mode (no member_config.yaml): always allowed even for backend files.
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / "api.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "backend/api.py"], cwd=tmp_path, check=True, capture_output=True
    )
    assert check_staged_files(tmp_path) == 0

    # Team mode with allowed_paths: ["frontend/**"] blocks backend/api.py.
    team_dir = tmp_path / ".lore" / "team"
    team_dir.mkdir(parents=True)
    (team_dir / "member_config.yaml").write_text(
        yaml.safe_dump({"task_id": "task-001", "allowed_paths": ["frontend/**"]}),
        encoding="utf-8",
    )
    assert check_staged_files(tmp_path) == 1
    assert "backend/api.py" in capsys.readouterr().err

    # Also verify direct script execution exits 1 on violation.
    proc = subprocess.run(
        [sys.executable, str(hook_script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    assert "backend/api.py" in proc.stderr

    # Unstage backend/api.py and stage frontend/App.tsx: allowed.
    subprocess.run(
        ["git", "reset", "HEAD", "backend/api.py"], cwd=tmp_path, check=True, capture_output=True
    )
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "App.tsx").write_text("export {};\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "frontend/App.tsx"], cwd=tmp_path, check=True, capture_output=True
    )
    assert check_staged_files(tmp_path) == 0


def test_write_team_mcp_config_merges_and_is_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.team_connect import write_team_mcp_config

    cursor_dir = tmp_path / ".cursor"
    cursor_dir.mkdir()
    mcp_file = cursor_dir / "mcp.json"
    mcp_file.write_text(
        json.dumps({"mcpServers": {"other-server": {"command": "node"}}}),
        encoding="utf-8",
    )

    first = write_team_mcp_config(tmp_path, [])
    assert first["written"] == [str(mcp_file)]
    assert first["skipped"] == []

    second = write_team_mcp_config(tmp_path, ["cursor"])
    assert second["written"] == [str(mcp_file)]

    data = json.loads(mcp_file.read_text(encoding="utf-8"))
    assert "other-server" in data["mcpServers"]
    assert data["mcpServers"]["lore-team"] == {
        "command": "python",
        "args": ["-m", "team_mcp.server"],
        "cwd": str(tmp_path),
        "env": {"PYTHONPATH": str(tmp_path)},
    }

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LORE_WORKSPACE", raising=False)
    assert main(["team", "connect", "--editor", "cursor"]) == 0
    out = capsys.readouterr().out
    assert "Wrote MCP config:" in out
    assert "cwd MUST be the project root" in out


def test_team_dev_prints_mock_server_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LORE_WORKSPACE", raising=False)

    assert main(["team", "dev"]) == 1
    assert "No API contract found" in capsys.readouterr().err

    contracts_dir = tmp_path / ".lore" / "team" / "contracts"
    contracts_dir.mkdir(parents=True)
    (contracts_dir / "api_schema.yaml").write_text(
        "openapi: '3.1.0'\npaths:\n  /api/test:\n    get: {}\n",
        encoding="utf-8",
    )

    started_ports: list[int] = []
    monkeypatch.setattr(
        "lore.services.team_mock_server.start_mock_server",
        lambda port=8080: started_ports.append(port),
    )

    assert main(["team", "dev"]) == 0
    out = capsys.readouterr().out
    assert "Starting LORE Team Auto-Mock Server on http://localhost:8080" in out
    assert "Serving mock responses based on .lore/team/contracts/api_schema.yaml" in out
    assert started_ports == [8080]


def test_auto_mock_server_serves_schema_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lore.services.team_mock_server import LoreMockServer

    monkeypatch.chdir(tmp_path)
    contracts_dir = tmp_path / ".lore" / "team" / "contracts"
    contracts_dir.mkdir(parents=True)
    (contracts_dir / "api_schema.yaml").write_text(
        "openapi: '3.1.0'\npaths:\n  /api/test:\n    get: {}\n",
        encoding="utf-8",
    )

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), LoreMockServer)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        ok_res = httpx.get(f"http://127.0.0.1:{port}/api/test", timeout=5.0)
        assert ok_res.status_code == 200
        ok_data = ok_res.json()
        assert ok_data["mock"] is True
        assert ok_data["path"] == "/api/test"

        missing_res = httpx.get(f"http://127.0.0.1:{port}/api/unknown", timeout=5.0)
        assert missing_res.status_code == 404
        assert "not defined" in missing_res.json()["error"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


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
