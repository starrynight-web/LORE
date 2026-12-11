"""Onboarding state machine + agent dry-run gaps (complements test_walkthrough.py)."""

from __future__ import annotations

import json
from pathlib import Path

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
        "skills": ["search", "featured", "local", "skip"],
        "persona": ["create", "skip"],
        "convention": ["create", "capture", "skip"],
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

    # Skip remaining steps without mutations (user chose skip each time).
    for target in ("skills", "persona", "convention", "codebase"):
        assert run(["--skip", "--library", str(library), "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["onboarding"]["step"] == target

    assert run(["--skip", "--library", str(library), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["onboarding"] == {"completed": True, "step": "done"}
    assert payload["ask_user_required"] is False


def test_resume_status_reflects_mid_walkthrough(library: Path) -> None:
    save(library, completed=False, step="persona")
    payload = status_payload(library)
    assert payload["step"] == "persona"
    assert payload["question"] == STEP_ASK["persona"]["question"]
    assert payload["options"] == ["create", "skip"]
    assert YOLO_NOTE == payload["note"]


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


def test_corrupt_onboarding_json_falls_back_to_welcome(library: Path) -> None:
    path = library / ".lore" / "onboarding.json"
    path.write_text("{not-json", encoding="utf-8")
    assert state(library)["step"] == "welcome"
    path.write_text('{"completed": false, "step": "billing"}\n', encoding="utf-8")
    assert state(library)["step"] == "welcome"
