#!/usr/bin/env python3
"""Smoke: agent-mediated walkthrough prompt wording + frozen AskUser copy.

Asserts connect agent_prompt / Agent Skill / standing instructions carry the
AskUser + YOLO rules, and that lore.walkthrough.STEP_ASK matches the parity
matrix tokens. Run from a checkout with PYTHONPATH=repo (or installed package):

  python3 scripts/smoke_walkthrough_prompt.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

FAILURES: list[str] = []
EVIDENCE: dict[str, Any] = {"checks": []}

YOLO_AUTHORIZE = (
    "Editor auto-approve / YOLO does not authorize skipping AskUser "
    "for walkthrough choices."
)
YOLO_ANSWER = "Editor auto-approve / YOLO does not answer this question."
YOLO_STANDING = (
    "Editor auto-approve / YOLO does not authorize skipping those questions."
)

FROZEN_OPTIONS = {
    "welcome": ["get_started", "skip_setup"],
    "connect": ["connect_all", "project_only", "skip"],
    "skills": ["local", "search", "featured", "skip"],
    "persona": ["already_have", "create", "ai_draft", "skip"],
    "convention": ["already_have", "create", "capture", "skip"],
    "codebase": ["map", "skip"],
}


def check(name: str, ok: bool, detail: str = "") -> None:
    EVIDENCE["checks"].append({"name": name, "ok": bool(ok), "detail": detail})
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def main() -> int:
    from lore.connect import _agent_skill_body, agent_prompt
    from lore.core.instructions import STANDING_INSTRUCTIONS
    from lore.core.onboarding import STEPS
    from lore.walkthrough import SCHEMA, STEP_ASK, YOLO_NOTE, status_payload
    from lore.core.workspace import init_workspace
    import tempfile

    prompt = agent_prompt("uvx lore-solo connect")
    skill = _agent_skill_body()
    standing = STANDING_INSTRUCTIONS

    check("yolo_note_constant", YOLO_NOTE == YOLO_ANSWER, YOLO_NOTE)
    check("schema_id", SCHEMA == "lore.walkthrough/1", SCHEMA)

    for label, text in (("agent_prompt", prompt), ("skill_body", skill)):
        check(f"{label}_status_json", "walkthrough --status --json" in text)
        check(f"{label}_askuser", "AskUser" in text)
        check(f"{label}_advance", "walkthrough advance" in text)
        check(f"{label}_yolo_authorize", YOLO_AUTHORIZE in text)
        check(f"{label}_yolo_answer", YOLO_ANSWER in text)

    check("skill_first_run_heading", "## First-run / install walkthrough" in skill)
    check("standing_status_json", "walkthrough --status --json" in standing)
    check("standing_yolo", YOLO_STANDING in standing)

    # Frozen primary questions appear in the durable skill body.
    for step, options in FROZEN_OPTIONS.items():
        ask = STEP_ASK.get(step) or {}
        check(f"step_ask_options_{step}", list(ask.get("options") or []) == options)
        question = str(ask.get("question") or "")
        if step != "done":
            check(f"skill_embeds_question_{step}", question in skill, question[:48])

    check("step_ask_covers_steps", tuple(STEP_ASK) == STEPS)

    with tempfile.TemporaryDirectory(prefix="lore-wt-smoke-") as tmp:
        root = Path(tmp)
        init_workspace(root)
        payload = status_payload(root)
        check("status_schema", payload.get("schema") == SCHEMA)
        check("status_welcome", payload.get("step") == "welcome")
        check("status_ask_required", payload.get("ask_user_required") is True)
        check("status_note_yolo", payload.get("note") == YOLO_NOTE)
        check(
            "status_options_welcome",
            payload.get("options") == FROZEN_OPTIONS["welcome"],
        )

    print(json.dumps(EVIDENCE, indent=2))
    if FAILURES:
        print(f"FAILED: {', '.join(FAILURES)}", file=sys.stderr)
        return 1
    print("OK smoke_walkthrough_prompt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
