"""First-run walkthrough: shared step protocol + onboarding persistence.

CLI twin of the setup wizard. Step ids come from ``lore.core.onboarding.STEPS``.
Agent-facing AskUser copy is frozen here for ``--status --json`` and install docs.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from lore.core.onboarding import STEPS, save, state

SCHEMA = "lore.walkthrough/1"
YOLO_NOTE = "Editor auto-approve / YOLO does not answer this question."
SKILLSPECTOR_INSTALL = "uv tool install git+https://github.com/NVIDIA/skillspector.git"

# Placeholder embedded in the Agent Skill; live status replaces it with a scan.
CONNECT_EDITORS_PLACEHOLDER = "<detected editors from status JSON>"

# Frozen AskUser prompts (parity matrix). Options are machine tokens.
# Connect's question is a template — ``status_payload`` fills the live editor list.
STEP_ASK: dict[str, dict[str, Any]] = {
    "welcome": {
        "question": (
            "Welcome — start the Lore Solo setup walkthrough now, or skip for now?"
        ),
        "options": ["get_started", "skip_setup"],
    },
    "connect": {
        "question": (
            f"Connect step — detected editors: {CONNECT_EDITORS_PLACEHOLDER}. "
            "Write Lore standing rules and the Agent Skill for all of them, "
            "for this project only, or skip?"
        ),
        "options": ["connect_all", "project_only", "skip"],
    },
    "skills": {
        "question": (
            "Skills step — import skills you already have, install from the internet "
            "(search or featured), or skip?"
        ),
        # Device-first, then internet sources, then skip.
        "options": ["local", "search", "featured", "skip"],
    },
    "persona": {
        "question": (
            "Role (persona) step — keep a role you already have, write a draft yourself, "
            "draft with AI, or skip?"
        ),
        "options": ["already_have", "create", "ai_draft", "skip"],
    },
    "convention": {
        "question": (
            "Conventions step — keep conventions you already have, create a new rule, "
            "capture one from this project, or skip?"
        ),
        "options": ["already_have", "create", "capture", "skip"],
    },
    "codebase": {
        "question": (
            "Project step — map a project folder now, or skip and finish setup?"
        ),
        "options": ["map", "skip"],
    },
    "done": {
        "question": "",
        "options": [],
    },
}


def connect_question(editors: list[str]) -> str:
    """AskUser copy for connect, with the scanned editor list filled in."""
    if editors:
        found = ", ".join(editors)
        return (
            f"Connect step — detected editors: {found}. "
            "Write Lore standing rules and the Agent Skill for all of them, "
            "for this project only, or skip?"
        )
    return (
        "Connect step — no editor configs detected yet. "
        "Write Lore standing rules and the Agent Skill for editors when available, "
        "for this project only, or skip?"
    )


def scan_editors() -> list[str]:
    """Editors whose config dirs exist on this machine (for connect AskUser)."""
    from lore.connect import detected_editors, host_system

    home = Path(os.environ.get("LORE_HOST_HOME") or Path.home())
    return detected_editors(home, host_system())

# Where skip / success advances. Welcome skip completes; codebase always completes.
_NEXT: dict[str, str] = {
    "welcome": "connect",
    "connect": "skills",
    "skills": "persona",
    "persona": "convention",
    "convention": "codebase",
    "codebase": "done",
}


def next_step(step: str) -> str:
    if step not in STEPS:
        raise ValueError(f"Unknown setup step: {step}")
    if step == "done":
        return "done"
    return _NEXT[step]


def status_payload(project: Path) -> dict[str, Any]:
    """Machine-readable walkthrough progress for agents."""
    current = state(project)
    step = str(current["step"])
    completed = bool(current["completed"])
    ask = STEP_ASK.get(step, STEP_ASK["done"])
    ask_user = not completed and step != "done"
    question = ""
    editors: list[str] = []
    if ask_user:
        if step == "connect":
            editors = scan_editors()
            question = connect_question(editors)
        else:
            question = str(ask["question"])
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "completed": completed,
        "step": step,
        "ask_user_required": ask_user,
        "question": question,
        "options": list(ask["options"]) if ask_user else [],
        "note": YOLO_NOTE if ask_user else "",
        "next_prompt_hint": question if ask_user else "Walkthrough complete.",
    }
    if ask_user and step == "connect":
        payload["detected_editors"] = editors
    return payload


def allowed_targets(step: str) -> tuple[str, ...]:
    """Steps ``advance`` may move to from ``step`` (re-saving ``step`` is a no-op)."""
    if step == "done":
        return ("done",)
    # Welcome "skip_setup" finishes onboarding without visiting the other steps.
    if step == "welcome":
        return (step, next_step(step), "done")
    return (step, next_step(step))


def advance(
    project: Path,
    *,
    to: str,
    completed: bool | None = None,
) -> dict[str, bool | str]:
    """Persist onboarding progress after the user confirmed a step outcome.

    Agents call this only after AskUser for the step they just finished, so
    only the next step (or ``done`` from welcome/codebase) is accepted.
    """
    target = to.strip()
    if target not in STEPS:
        raise ValueError(f"Unknown setup step: {target}")
    if completed:
        target = "done"
    current = state(project)
    step = "done" if current["completed"] else str(current["step"])
    allowed = allowed_targets(step)
    if target not in allowed:
        raise ValueError(
            f"Cannot advance from {step} to {target}; "
            f"allowed: {', '.join(allowed)}. Ask the user about {step} first."
        )
    if target == step and step != "done":
        return {"completed": False, "step": step}
    return save(project, completed=target == "done", step=target)


def skill_question_lines() -> str:
    """Markdown list of frozen AskUser questions, generated from ``STEP_ASK``."""
    lines = []
    for step in STEPS:
        ask = STEP_ASK[step]
        if not ask["options"]:
            continue
        options = " | ".join(f"`{token}`" for token in ask["options"])
        lines.append(f"- {step}: `{ask['question']}` → {options}\n")
    return "".join(lines)


def skip_current(project: Path) -> dict[str, bool | str]:
    """Advance past the current step without mutations (GUI Skip for now)."""
    current = state(project)
    if current["completed"] or current["step"] == "done":
        return {"completed": True, "step": "done"}
    step = str(current["step"])
    if step == "welcome":
        return save(project, completed=True, step="done")
    if step == "codebase":
        return save(project, completed=True, step="done")
    return save(project, completed=False, step=next_step(step))


def after_welcome_choice(project: Path, choice: str) -> dict[str, bool | str]:
    if choice == "skip_setup":
        return save(project, completed=True, step="done")
    if choice == "get_started":
        return save(project, completed=False, step="connect")
    raise ValueError(f"Unknown welcome choice: {choice}")


def after_step_done(project: Path, step: str) -> dict[str, bool | str]:
    """Mark a middle/end step finished and move forward."""
    if step not in STEPS or step == "done":
        raise ValueError(f"Cannot finish step {step!r}")
    if step == "welcome":
        return save(project, completed=False, step="connect")
    if step == "codebase":
        return save(project, completed=True, step="done")
    return save(project, completed=False, step=next_step(step))
