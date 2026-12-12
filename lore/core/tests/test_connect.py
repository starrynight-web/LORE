"""Register Lore CLI standing rules and Agent Skills without touching the real home directory."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from lore.connect import (
    _agent_skill_body,
    agent_prompt,
    detected_editors,
    install_command,
    register_agents,
    windows_command,
    write_project_connect,
)


def test_agent_prompt_and_skill_require_walkthrough_askuser() -> None:
    prompt = agent_prompt("uvx lore-solo connect")
    skill = _agent_skill_body()
    for text in (prompt, skill):
        assert "walkthrough --status --json" in text
        assert "AskUser" in text
        assert (
            "Editor auto-approve / YOLO does not authorize skipping AskUser "
            "for walkthrough choices."
        ) in text
        assert "Editor auto-approve / YOLO does not answer this question." in text
        assert "walkthrough advance" in text
    assert "## First-run / install walkthrough" in skill


def test_install_and_windows_command_formats(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LORE_LAUNCHER", raising=False)
    monkeypatch.chdir(tmp_path)
    assert install_command() == "uvx lore-solo connect"
    assert windows_command("uvx lore-solo connect") == "uvx lore-solo connect"
    assert windows_command("scripts/lore-solo connect") == "scripts/lore-solo.ps1 connect"


def test_register_writes_cli_standing_rules_and_leaves_mcp_json_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LORE_WORKSPACE", str(tmp_path))
    monkeypatch.setattr("lore.connect.Path.home", lambda: tmp_path)
    cursor = tmp_path / ".cursor"
    cursor.mkdir()
    before = {"mcpServers": {"other": {"command": "other"}}}
    (cursor / "mcp.json").write_text(json.dumps(before) + "\n", encoding="utf-8")
    (tmp_path / ".codex").mkdir()
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".gemini" / "config").mkdir(parents=True)
    (tmp_path / ".vscode").mkdir()

    result = register_agents(tmp_path, system="linux")

    saved = json.loads((cursor / "mcp.json").read_text(encoding="utf-8"))
    assert saved == before
    assert str(cursor / "mcp.json") not in result["written"]
    assert not (tmp_path / ".config" / "Claude").exists()

    rule = (tmp_path / ".cursor" / "rules" / "lore.mdc").read_text(encoding="utf-8")
    assert "alwaysApply: true" in rule
    assert "lore-solo context" in rule
    assert "Edit only those files" not in rule

    agents = (tmp_path / ".codex" / "AGENTS.md").read_text(encoding="utf-8")
    claude = (tmp_path / ".claude" / "CLAUDE.md").read_text(encoding="utf-8")
    assert "lore-solo context" in agents
    assert "lore-solo context" in claude

    project_agents = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert "lore-solo context" in project_agents
    assert "lore-solo decision log" in project_agents
    anti = (tmp_path / ".agents" / "rules" / "lore.md").read_text(encoding="utf-8")
    assert "trigger: always_on" in anti
    copilot = (tmp_path / ".github" / "copilot-instructions.md").read_text(encoding="utf-8")
    assert "lore-solo context" in copilot
    assert (tmp_path / ".agents" / "skills" / "lore-solo" / "SKILL.md").is_file()


def test_detected_editors_and_project_connect(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("lore.connect.Path.home", lambda: tmp_path)
    (tmp_path / ".cursor").mkdir()
    (tmp_path / ".codex").mkdir()
    assert detected_editors(tmp_path, "linux") == ["Cursor", "Codex"]
    project = tmp_path / "proj"
    project.mkdir()
    written = write_project_connect(project)
    assert str(project / "AGENTS.md") in written
    assert (project / ".agents" / "skills" / "lore-solo" / "SKILL.md").is_file()
    assert not (tmp_path / ".agents" / "skills" / "lore-solo" / "SKILL.md").exists()
    assert not (tmp_path / ".cursor" / "skills" / "lore-solo" / "SKILL.md").exists()
    assert all(path.startswith(str(project)) for path in written)


def test_upsert_rule_refreshes_the_managed_block_and_keeps_user_text(tmp_path: Path) -> None:
    from lore.connect import _upsert_rule
    from lore.core.instructions import RULE_BEGIN, RULE_END, STANDING_INSTRUCTIONS

    path = tmp_path / "AGENTS.md"
    path.write_text(
        "Team notes stay.\n\n"
        f"{RULE_BEGIN}\nold lore text\n{RULE_END}\n\n"
        "Trailing user notes.\n",
        encoding="utf-8",
    )
    _upsert_rule(path)
    text = path.read_text(encoding="utf-8")
    assert "Team notes stay." in text
    assert "Trailing user notes." in text
    assert "old lore text" not in text
    assert STANDING_INSTRUCTIONS in text
    assert text.count(RULE_BEGIN) == 1
    _upsert_rule(path)
    again = path.read_text(encoding="utf-8")
    assert again.count(RULE_BEGIN) == 1
    assert "Trailing user notes." in again
