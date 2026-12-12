"""CLI walkthrough: status/advance/skip + onboarding transitions."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import TextIO, cast

import pytest
from lore.core.codebases import list_codebases
from lore.core.onboarding import state
from lore.core.personas import list_personas
from lore.core.workspace import init_workspace
from lore.walkthrough import (
    SCHEMA,
    YOLO_NOTE,
    after_welcome_choice,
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


def test_status_json_schema_and_ask_user(library: Path) -> None:
    payload = status_payload(library)
    assert payload["schema"] == SCHEMA
    assert payload["completed"] is False
    assert payload["step"] == "welcome"
    assert payload["ask_user_required"] is True
    assert payload["options"] == ["get_started", "skip_setup"]
    assert YOLO_NOTE in payload["note"]
    assert "Welcome" in payload["question"]


def test_welcome_skip_completes(library: Path) -> None:
    saved = after_welcome_choice(library, "skip_setup")
    assert saved == {"completed": True, "step": "done"}
    assert status_payload(library)["ask_user_required"] is False


def test_skip_current_advances_middle_steps(library: Path) -> None:
    after_welcome_choice(library, "get_started")
    assert state(library)["step"] == "connect"
    skip_current(library)
    assert state(library)["step"] == "skills"
    skip_current(library)
    assert state(library)["step"] == "persona"
    skip_current(library)
    assert state(library)["step"] == "convention"
    skip_current(library)
    assert state(library)["step"] == "codebase"
    skip_current(library)
    assert state(library) == {"completed": True, "step": "done"}


def test_cli_status_json(library: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from lore.walkthrough_cmd import run

    code = run(["--status", "--json", "--library", str(library)])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == SCHEMA
    assert payload["step"] == "welcome"


def test_cli_advance_and_skip(
    library: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from lore.walkthrough_cmd import run

    assert run(["advance", "--to", "connect", "--library", str(library), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["onboarding"]["step"] == "connect"
    # TTY humans may --skip; agents must AskUser then advance.
    monkeypatch.setattr("lore.walkthrough_cmd.stdin_is_tty", lambda: True)
    assert run(["--skip", "--library", str(library), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["skipped"] == "connect"
    assert payload["onboarding"]["step"] == "skills"


def test_cli_refuses_non_tty_wizard(
    library: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.walkthrough_cmd import run

    monkeypatch.setattr("lore.walkthrough_cmd.stdin_is_tty", lambda: False)
    code = run(["--library", str(library)])
    assert code == 1
    err = capsys.readouterr().err
    assert "interactive terminal" in err


def test_cli_refuses_non_tty_skip(
    library: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.walkthrough_cmd import run

    monkeypatch.setattr("lore.walkthrough_cmd.stdin_is_tty", lambda: False)
    assert run(["advance", "--to", "connect", "--library", str(library)]) == 0
    capsys.readouterr()
    code = run(["--skip", "--library", str(library)])
    assert code == 1
    err = capsys.readouterr().err
    assert "interactive terminal" in err
    assert "advance" in err
    assert state(library)["step"] == "connect"


def test_cli_help_lists_walkthrough(capsys: pytest.CaptureFixture[str]) -> None:
    from lore.help_cmd import run as run_help

    assert run_help([]) == 0
    assert "walkthrough" in capsys.readouterr().err


def test_scripted_wizard_creates_artifacts(
    library: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lore.core.inbox import add_text
    from lore.walkthrough_cmd import run_wizard

    add_text(
        library,
        "round-widgets",
        "---\nname: Round widgets\ndescription: Prefer round.\n---\nKeep them round.\n",
    )
    app = tmp_path / "app"
    app.mkdir()
    (app / "main.py").write_text("print('hi')\n", encoding="utf-8")

    answers = iter(
        [
            "1",  # welcome get_started
            "3",  # connect skip
            "4",  # skills skip
            "2",  # persona create
            "Widget maker",
            "Makes widgets.",
            "You make widgets.",
            ".",
            "round-widgets",
            "2",  # convention create
            "Prefer round edges",
            "Use round edges on widgets",
            "round-edges",
            "Prefer round edges.",
            ".",
            "widgets",
            "ui",
            "1",  # codebase map
            str(app),
            "Demo app",
        ]
    )

    class FakeStdin:
        def isatty(self) -> bool:
            return True

        def readline(self, _size: int = -1) -> str:
            try:
                return next(answers) + "\n"
            except StopIteration:
                return ""

    inn = cast(TextIO, FakeStdin())
    out = io.StringIO()

    monkeypatch.setattr(
        "lore.walkthrough_cmd.map_service.refresh",
        lambda maps, force=True, wait=True: {"state": "ready"},
    )
    monkeypatch.setattr("lore.walkthrough_cmd.container_active", lambda: False)
    monkeypatch.setattr(
        "lore.walkthrough.scan_editors",
        lambda: ["Cursor"],
    )

    code = run_wizard(library, workspace=tmp_path / "ws", inn=inn, out=out)
    assert code == 0
    assert state(library) == {"completed": True, "step": "done"}
    personas = list_personas(library)
    assert any(doc.get("title") == "Widget maker" for doc in personas)
    assert list_codebases(library)
    text = out.getvalue()
    assert "Walkthrough complete" in text or "Setup walkthrough complete" in text


def test_already_have_and_ai_draft_choices_are_no_ops(library: Path) -> None:
    from lore.walkthrough_cmd import _run_convention, _run_persona

    out = io.StringIO()
    _run_persona(library, "already_have", inn=io.StringIO(), out=out)
    assert "Keeping your existing role" in out.getvalue()

    out2 = io.StringIO()
    _run_persona(library, "ai_draft", inn=io.StringIO(), out=out2)
    text = out2.getvalue()
    assert "lore-solo setup" in text
    assert "persona create" in text

    out3 = io.StringIO()
    _run_convention(
        library,
        "already_have",
        workspace=library,
        inn=io.StringIO(),
        out=out3,
    )
    assert "Keeping your existing conventions" in out3.getvalue()


def test_connect_project_only_and_container_message(
    library: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lore.connect import container_refusal
    from lore.walkthrough_cmd import _run_connect

    ws = tmp_path / "ws"
    ws.mkdir(exist_ok=True)
    out = io.StringIO()
    written_paths = [str(ws / "AGENTS.md")]

    monkeypatch.setattr("lore.walkthrough_cmd.container_active", lambda: False)
    monkeypatch.setattr(
        "lore.walkthrough_cmd.write_project_connect",
        lambda workspace: written_paths,
    )
    _run_connect("project_only", workspace=ws, out=out)
    assert "AGENTS.md" in out.getvalue()

    out2 = io.StringIO()
    monkeypatch.setattr("lore.walkthrough_cmd.container_active", lambda: True)
    _run_connect("connect_all", workspace=ws, out=out2)
    assert container_refusal() in out2.getvalue()


def test_main_routes_walkthrough(library: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from lore import __main__

    monkeypatch.setattr(
        "lore.walkthrough_cmd.run",
        lambda argv=None: 0,
    )
    assert __main__.main(["walkthrough", "--status", "--json"]) == 0
