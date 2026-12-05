"""Shared services + agent CLI surface."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from lore.core.conventions import approve_convention, attach, write_convention
from lore.core.tests.pack import PACK
from lore.services import context_service, decision_service, skill_service
from lore.services.envelope import SCHEMA, ok


def _project(tmp_path: Path) -> Path:
    dest = tmp_path / "app"
    shutil.copytree(PACK, dest)
    return dest


def test_envelope_schema() -> None:
    payload = ok({"hello": 1}, command="context", workspace="/tmp")
    assert payload["schema"] == SCHEMA
    assert payload["ok"] is True
    assert payload["data"]["hello"] == 1


def test_context_and_decision_cli_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _project(tmp_path)
    monkeypatch.chdir(project)
    monkeypatch.setenv("LORE_WORKSPACE", str(project))
    from lore.context_cmd import run as run_context
    from lore.decision_cmd import run as run_decision

    code = run_context(["fix a react button", "--json"])
    assert code == 0
    # printed to stdout — call service directly for assertions
    result = context_service.get_context(project, intent="fix a react button")
    assert result["schema"] == "lore.result/1"
    decision_id = result["decision_id"]
    logged = decision_service.log_decision(
        project, decision_id, "done", rule_ids=[], note="ok", idempotency_key="k1"
    )
    assert logged["status"] == "recorded"
    again = decision_service.log_decision(
        project, decision_id, "done", rule_ids=[], note="ok", idempotency_key="k1"
    )
    assert again["status"] == "already_recorded"
    assert run_decision(["log", decision_id, "ok", "--json"]) == 0


def test_skill_get_service(tmp_path: Path) -> None:
    project = _project(tmp_path)
    page = skill_service.get_skill(project, name="react-practices", persona="frontend-engineer")
    assert "body" in page
    assert page["id"].startswith("skill:")


def test_conventions_attach_into_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    monkeypatch.setenv("LORE_LIBRARY", str(tmp_path / "lib"))
    (tmp_path / "lib" / ".lore").mkdir(parents=True)
    write_convention(
        slug="zod-validation",
        title="Zod validation",
        summary="Use Zod for request validation",
        body="Prefer Zod schemas at boundaries.",
        technologies=["typescript"],
        use_cases=["api-validation"],
        status="draft",
    )
    approve_convention("zod-validation")
    attach(project, "zod-validation")
    result = context_service.get_context(project, intent="validate api input with zod")
    kinds = [item.get("kind") for item in result.get("items") or []]
    assert "convention" in kinds or any(
        str(item.get("id", "")).startswith("convention:") for item in result.get("items") or []
    )
    assert result["data"].get("convention_precedence")


def test_agentskills_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from lore.core.agentskills import export_skill, import_skill_folder
    from lore.core.personas import find_skill

    project = _project(tmp_path)
    monkeypatch.chdir(project)
    doc = find_skill(project, "react-practices", "frontend-engineer")
    assert doc is not None
    exported = export_skill(doc, tmp_path / "out")
    assert exported.name == "SKILL.md"
    imported = import_skill_folder(
        project, exported.parent, persona="frontend-engineer"
    )
    assert imported.get("status") == "draft"
    assert imported.header.get("source", {}).get("format") == "agentskills.io"


def test_map_explain_and_path(tmp_path: Path) -> None:
    from lore.core.graph import explain, path_between, write_status

    project = tmp_path / "repo"
    (project / "graphify-out").mkdir(parents=True)
    (project / ".lore").mkdir()
    graph = {
        "schema_version": 1,
        "nodes": [
            {"id": "a", "label": "Alpha", "source_file": "a.py"},
            {"id": "b", "label": "Beta", "source_file": "b.py"},
        ],
        "links": [{"source": "a", "target": "b", "relation": "calls"}],
        "source_fingerprint": "x",
    }
    (project / "graphify-out" / "graph.json").write_text(
        json.dumps(graph), encoding="utf-8"
    )
    write_status(project, {"state": "ready"})
    (project / "a.py").write_text("a\n", encoding="utf-8")
    (project / "b.py").write_text("b\n", encoding="utf-8")
    explained = explain(project, "a.py")
    assert explained["nodes"]
    path = path_between(project, "a.py", "b.py")
    assert path["path"]
