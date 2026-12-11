"""First-run walkthrough: shared step protocol + onboarding persistence.

CLI twin of the setup wizard. Step ids come from ``lore.core.onboarding.STEPS``.
Agent-facing AskUser copy is frozen here for ``--status --json`` and install docs.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lore.core.onboarding import STEPS, save, state

SCHEMA = "lore.walkthrough/1"
YOLO_NOTE = "Editor auto-approve / YOLO does not answer this question."
SKILLSPECTOR_INSTALL = "uv tool install git+https://github.com/NVIDIA/skillspector.git"

# Frozen AskUser prompts (parity matrix). Options are machine tokens.
STEP_ASK: dict[str, dict[str, Any]] = {
    "welcome": {
        "question": (
            "Welcome — run the Lore Solo setup walkthrough now, or skip setup for now?"
        ),
        "options": ["get_started", "skip_setup"],
    },
    "connect": {
        "question": (
            "Connect step — I can write Lore standing rules and the Agent Skill for "
            "detected editors. Connect all detected editors, write project-only "
            "configs, or skip?"
        ),
        "options": ["connect_all", "project_only", "skip"],
    },
    "skills": {
        "question": (
            "Skills step — search skills.sh, install from featured suggestions, "
            "add a local file/folder, or skip?"
        ),
        "options": ["search", "featured", "local", "skip"],
    },
    "persona": {
        "question": (
            "Role (persona) step — create a draft role now (write the prompt yourself), "
            "or skip?"
        ),
        "options": ["create", "skip"],
    },
    "convention": {
        "question": (
            "Conventions step — create a new rule, capture a rule from this project, "
            "or skip?"
        ),
        "options": ["create", "capture", "skip"],
    },
    "codebase": {
        "question": "Project step — map a project folder now, or skip and finish setup?",
        "options": ["map", "skip"],
    },
    "done": {
        "question": "",
        "options": [],
    },
}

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
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "completed": completed,
        "step": step,
        "ask_user_required": ask_user,
        "question": ask["question"] if ask_user else "",
        "options": list(ask["options"]) if ask_user else [],
        "note": YOLO_NOTE if ask_user else "",
        "next_prompt_hint": ask["question"] if ask_user else "Walkthrough complete.",
    }
    return payload


def advance(
    project: Path,
    *,
    to: str,
    completed: bool | None = None,
) -> dict[str, bool | str]:
    """Persist onboarding progress after the user confirmed a step outcome.

    Agents call this only after AskUser for the step they just finished.
    """
    target = to.strip()
    if target not in STEPS:
        raise ValueError(f"Unknown setup step: {target}")
    done = bool(completed) if completed is not None else target == "done"
    if done:
        target = "done"
    return save(project, completed=done, step=target)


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
