"""Onboarding state machine + agent dry-run gaps (complements test_walkthrough.py)."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
from typing import Any

import pytest
from lore.core.conventions import list_conventions, write_convention
from lore.core.onboarding import STEPS, save, state
from lore.core.personas import write_persona
from lore.core.workspace import init_workspace
from lore.walkthrough import (
    SCHEMA,
    STEP_ASK,
    YOLO_NOTE,
    advance,
    after_step_done,
    after_welcome_choice,
    next_step,
    skip_current,
    status_payload,
)


@pytest.fixture
def library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "library"
    init_workspace(root)
    monkeypatch.setenv("LORE_LIBRARY", str(root))
    monkeypatch.setenv("LORE_WORKSPACE", str(tmp_path / "ws"))
    (tmp_path / "ws").mkdir()
    return root


def test_step_ask_covers_every_onboarding_step() -> None:
    assert tuple(STEP_ASK) == STEPS
    for step in STEPS:
        ask = STEP_ASK[step]
        assert "question" in ask and "options" in ask
        if step == "done":
            assert ask["options"] == []
        else:
            assert ask["options"], step
            assert ask["question"], step


def test_frozen_option_tokens_match_parity_matrix() -> None:
    expected = {
        "welcome": ["get_started", "skip_setup"],
        "connect": ["connect_all", "project_only", "skip"],
        "skills": ["local", "search", "featured", "skip"],
        "persona": ["already_have", "create", "ai_draft", "skip"],
        "convention": ["already_have", "create", "capture", "skip"],
        "codebase": ["map", "skip"],
        "done": [],
    }
    for step, options in expected.items():
        assert STEP_ASK[step]["options"] == options


def test_after_step_done_advances_full_chain(library: Path) -> None:
    after_welcome_choice(library, "get_started")
    assert state(library)["step"] == "connect"
    for current, nxt in (
        ("connect", "skills"),
        ("skills", "persona"),
        ("persona", "convention"),
        ("convention", "codebase"),
    ):
        assert next_step(current) == nxt
        saved = after_step_done(library, current)
        assert saved == {"completed": False, "step": nxt}
    saved = after_step_done(library, "codebase")
    assert saved == {"completed": True, "step": "done"}
    assert status_payload(library)["ask_user_required"] is False


def test_advance_rejects_unknown_and_completes_explicitly(library: Path) -> None:
    with pytest.raises(ValueError, match="Unknown setup step"):
        advance(library, to="billing")
    saved = advance(library, to="done", completed=True)
    assert saved == {"completed": True, "step": "done"}
    # --to done without completed still completes (CLI contract: done implies completed).
    save(library, completed=False, step="codebase")
    saved = advance(library, to="done")
    assert saved == {"completed": True, "step": "done"}


def test_agent_dry_run_status_then_advance_loop(
    library: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Non-TTY agent path: status JSON → AskUser (external) → advance; no wizard."""
    from lore.walkthrough_cmd import run

    assert run(["--status", "--json", "--library", str(library)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == SCHEMA
    assert payload["step"] == "welcome"
    assert payload["ask_user_required"] is True
    assert YOLO_NOTE in payload["note"]
    assert payload["options"] == ["get_started", "skip_setup"]

    # User answered get_started in chat; agent only persists.
    assert run(["advance", "--to", "connect", "--library", str(library), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["step"] == "connect"
    assert payload["options"] == ["connect_all", "project_only", "skip"]

    # User chose skip each time in chat; agent only persists with advance.
    for target in ("skills", "persona", "convention", "codebase"):
        assert run(["advance", "--to", target, "--library", str(library), "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["onboarding"]["step"] == target

    assert run(["advance", "--to", "done", "--completed", "--library", str(library), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["onboarding"] == {"completed": True, "step": "done"}
    assert payload["ask_user_required"] is False


def test_resume_status_reflects_mid_walkthrough(library: Path) -> None:
    save(library, completed=False, step="persona")
    payload = status_payload(library)
    assert payload["step"] == "persona"
    assert payload["question"] == STEP_ASK["persona"]["question"]
    assert payload["options"] == ["already_have", "create", "ai_draft", "skip"]
    assert YOLO_NOTE == payload["note"]


def test_connect_status_lists_detected_editors(
    library: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lore.walkthrough import connect_question

    save(library, completed=False, step="connect")
    monkeypatch.setattr(
        "lore.walkthrough.scan_editors",
        lambda: ["Cursor", "Codex"],
    )
    payload = status_payload(library)
    assert payload["detected_editors"] == ["Cursor", "Codex"]
    assert payload["question"] == connect_question(["Cursor", "Codex"])
    assert "Cursor, Codex" in payload["question"]
    assert payload["options"] == ["connect_all", "project_only", "skip"]


def test_existing_library_treated_completed_without_onboarding_file(
    tmp_path: Path,
) -> None:
    init_workspace(tmp_path)
    write_persona(tmp_path, "Existing", "Already set up.", "You help.\n")
    assert state(tmp_path) == {"completed": True, "step": "done"}
    payload = status_payload(tmp_path)
    assert payload["ask_user_required"] is False
    assert payload["question"] == ""
    assert payload["options"] == []


def test_agent_dry_run_records_convention_then_advances(library: Path) -> None:
    save(library, completed=False, step="convention")
    write_convention(
        slug="round-edges",
        title="Prefer round edges",
        summary="Use round edges on widgets",
        body="Prefer round edges.",
        status="draft",
        root=library,
    )
    docs = list_conventions(library)
    assert any(doc.get("title") == "Prefer round edges" for doc in docs)
    saved = after_step_done(library, "convention")
    assert saved == {"completed": False, "step": "codebase"}
    # Draft must remain draft (approve-later policy).
    assert all(doc.get("status") == "draft" for doc in list_conventions(library))


def test_skip_current_is_idempotent_when_done(library: Path) -> None:
    after_welcome_choice(library, "skip_setup")
    assert skip_current(library) == {"completed": True, "step": "done"}
    assert skip_current(library) == {"completed": True, "step": "done"}


def test_advance_refuses_to_jump_past_steps(library: Path) -> None:
    after_welcome_choice(library, "get_started")
    with pytest.raises(ValueError, match="Cannot advance from connect to codebase"):
        advance(library, to="codebase")
    with pytest.raises(ValueError, match="Cannot advance from connect to done"):
        advance(library, to="skills", completed=True)
    assert state(library)["step"] == "connect"
    assert advance(library, to="skills") == {"completed": False, "step": "skills"}
    # Retrying the same advance is a no-op, not an error.
    assert advance(library, to="skills") == {"completed": False, "step": "skills"}
    assert state(library)["step"] == "skills"


def test_advance_after_completion_only_accepts_done(library: Path) -> None:
    advance(library, to="done", completed=True)
    assert advance(library, to="done") == {"completed": True, "step": "done"}
    with pytest.raises(ValueError, match="Cannot advance from done to connect"):
        advance(library, to="connect")


def test_cli_advance_keeps_parent_workspace_and_json(
    library: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.walkthrough_cmd import run

    other = tmp_path / "other-ws"
    other.mkdir()
    argv = ["--workspace", str(other), "--library", str(library), "--json"]
    code = run([*argv, "advance", "--to", "connect"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["onboarding"]["step"] == "connect"
    assert os.environ["LORE_WORKSPACE"] == str(other.resolve())


def test_cli_advance_rejects_jump(library: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from lore.walkthrough_cmd import run

    assert run(["advance", "--to", "persona", "--library", str(library)]) == 2
    assert "Cannot advance from welcome to persona" in capsys.readouterr().err
    assert state(library)["step"] == "welcome"


def _scripted(answers: list[str]) -> Any:
    feed = iter(answers)

    class FakeStdin:
        def isatty(self) -> bool:
            return True

        def readline(self, _size: int = -1) -> str:
            try:
                return next(feed) + "\n"
            except StopIteration:
                return ""

    return FakeStdin()


def test_wizard_without_resume_offers_restart(library: Path) -> None:
    from lore.walkthrough_cmd import run_wizard

    save(library, completed=False, step="persona")
    out = io.StringIO()
    # restart → welcome: skip_setup finishes.
    code = run_wizard(library, resume=False, inn=_scripted(["2", "2"]), out=out)
    assert code == 0
    assert "left at the persona step" in out.getvalue()
    assert "=== welcome ===" in out.getvalue()
    assert state(library) == {"completed": True, "step": "done"}


def test_wizard_with_resume_skips_restart_question(library: Path) -> None:
    from lore.walkthrough_cmd import run_wizard

    save(library, completed=False, step="codebase")
    out = io.StringIO()
    code = run_wizard(library, resume=True, inn=_scripted(["2"]), out=out)
    assert code == 0
    assert "left at the" not in out.getvalue()
    assert "=== codebase ===" in out.getvalue()
    assert state(library) == {"completed": True, "step": "done"}


def test_skill_body_questions_come_from_step_ask() -> None:
    from lore.connect import _agent_skill_body

    skill = _agent_skill_body()
    for step in STEPS:
        ask = STEP_ASK[step]
        if not ask["options"]:
            continue
        options = " | ".join(f"`{token}`" for token in ask["options"])
        assert f"- {step}: `{ask['question']}` → {options}" in skill
    assert "lore-solo connect --project-only" in skill
    assert "map register" in skill
    assert "walkthrough helper" not in skill
    assert "non-TTY `--skip` is refused" in skill


def test_step_labels_match_step_ask_option_order() -> None:
    from lore.walkthrough_cmd import _step_labels

    for step in STEPS:
        if step == "done":
            continue
        assert [token for token, _label in _step_labels(step)] == STEP_ASK[step]["options"]


def test_map_hooks_write_lf_scripts(tmp_path: Path) -> None:
    """Git hooks must stay LF so Windows Git can spawn sh (CRLF shebangs break)."""
    import subprocess

    from lore.map_cmd import _install_hooks, _uninstall_hooks

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    # Pretend a prior CRLF hook exists so install normalizes it.
    hooks = repo / ".git" / "hooks"
    prior = hooks / "post-commit"
    prior.write_bytes(b"#!/bin/sh\r\necho prior\r\n")

    installed = _install_hooks(repo)
    assert installed["status"] == "installed"
    raw = prior.read_bytes()
    assert b"\r" not in raw
    assert raw.startswith(b"#!/bin/sh\n")
    assert b"# lore-solo-map" in raw

    removed = _uninstall_hooks(repo)
    assert removed["status"] == "uninstalled"
    assert prior.is_file()  # prior non-lore body remains
    assert b"# lore-solo-map" not in prior.read_bytes()
    assert b"\r" not in prior.read_bytes()


def test_map_register_records_codebase(
    library: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.core.codebases import list_codebases
    from lore.map_cmd import run as run_map

    app = tmp_path / "demo-app"
    app.mkdir()
    (app / "main.py").write_text("print(1)\n", encoding="utf-8")
    monkeypatch.setenv("LORE_LIBRARY", str(library))
    monkeypatch.setenv("LORE_WORKSPACE", str(tmp_path / "ws"))
    (tmp_path / "ws").mkdir(exist_ok=True)
    monkeypatch.setattr(
        "lore.map_cmd.map_service.refresh",
        lambda maps, force=True, wait=True: {"state": "ready"},
    )
    assert run_map(["register", str(app), "--name", "Demo app", "--refresh", "--json"]) == 0
    rows = list_codebases(library)
    assert any(row["id"] == "demo-app" and row["path"] == str(app.resolve()) for row in rows)
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["data"]["codebase"]["id"] == "demo-app"
    assert payload["data"]["map"]["state"] == "ready"


def test_connect_project_only_writes_only_project_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lore.connect import run_connect

    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    (home / ".cursor").mkdir(parents=True)
    (home / ".claude").mkdir(parents=True)
    ws = tmp_path / "proj"
    ws.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("LORE_HOST_HOME", str(home))
    monkeypatch.setattr("lore.container_paths.active", lambda: False)
    result = run_connect(["--workspace", str(ws), "--project-only"])
    assert str(ws / "AGENTS.md") in result["written"]
    assert str(ws / ".agents" / "skills" / "lore-solo" / "SKILL.md") in result["written"]
    assert not (home / ".codex" / "AGENTS.md").exists()
    # Project-only must not install Agent Skills under the editor homes.
    assert not (home / ".agents" / "skills" / "lore-solo" / "SKILL.md").exists()
    assert not (home / ".claude" / "skills" / "lore-solo" / "SKILL.md").exists()
    assert not (home / ".cursor" / "skills" / "lore-solo" / "SKILL.md").exists()
    for path in result["written"]:
        assert path.startswith(str(ws)), path


def test_connect_project_only_refuses_in_container(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lore.connect import container_refusal, run_connect

    monkeypatch.setattr("lore.container_paths.active", lambda: True)
    with pytest.raises(SystemExit, match="container"):
        run_connect(["--workspace", str(tmp_path), "--project-only"])
    assert "container" in container_refusal()


def test_corrupt_onboarding_json_falls_back_to_welcome(library: Path) -> None:
    path = library / ".lore" / "onboarding.json"
    path.write_text("{not-json", encoding="utf-8")
    assert state(library)["step"] == "welcome"
    path.write_text('{"completed": false, "step": "billing"}\n', encoding="utf-8")
    assert state(library)["step"] == "welcome"
