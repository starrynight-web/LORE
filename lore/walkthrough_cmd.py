"""CLI: lore-solo walkthrough — interactive twin of the setup wizard."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, TextIO

from lore.cli_prompts import ask_line, choose_one, require_tty, stdin_is_tty
from lore.connect import (
    container_refusal,
    register_agents,
    write_project_connect,
)
from lore.container_paths import active as container_active
from lore.core.codebases import add_codebase
from lore.core.inbox import (
    add_from_folder,
    add_from_registry,
    add_text,
    adopt_inbox,
    featured_registry,
    list_inbox,
    search_registry,
)
from lore.core.onboarding import STEPS, save, state
from lore.core.personas import write_persona
from lore.core.workspace import init_workspace
from lore.services import convention_service, map_service
from lore.services.workspace import resolve_project, resolve_start
from lore.walkthrough import (
    SKILLSPECTOR_INSTALL,
    YOLO_NOTE,
    advance,
    after_step_done,
    after_welcome_choice,
    skip_current,
    status_payload,
)


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9-]+", "-", text.strip().lower()).strip("-")
    return cleaned or "untitled"


def _apply_paths(workspace: str | None, library: str | None) -> None:
    if workspace:
        os.environ["LORE_WORKSPACE"] = str(Path(workspace).expanduser().resolve())
    if library:
        os.environ["LORE_LIBRARY"] = str(Path(library).expanduser().resolve())


def _library(workspace: str | None = None) -> Path:
    start = resolve_start(workspace or None)
    project = resolve_project(start, ensure=True)
    init_workspace(project)
    # Conventions and inbox live on the knowledge store; pin LORE_LIBRARY so
    # service helpers that default to library_root() see the same folder.
    os.environ["LORE_LIBRARY"] = str(project)
    return project


def _print_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2))


def _print_status(project: Path, *, as_json: bool) -> int:
    payload = status_payload(project)
    if as_json:
        _print_json(payload)
        return 0
    if payload["completed"]:
        print("Walkthrough complete.")
        return 0
    print(f"step: {payload['step']}")
    print(f"ask_user_required: {payload['ask_user_required']}")
    if payload["question"]:
        print(f"question: {payload['question']}")
    if payload["options"]:
        print("options: " + ", ".join(payload["options"]))
    if payload["note"]:
        print(f"note: {payload['note']}")
    return 0


def _cmd_advance(args: argparse.Namespace) -> int:
    project = _library(args.workspace or None)
    try:
        saved = advance(project, to=args.to, completed=args.completed)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if args.json:
        _print_json({"onboarding": saved, **status_payload(project)})
    else:
        print(f"Advanced to {saved['step']}" + (" (completed)" if saved["completed"] else ""))
    return 0


def _cmd_skip(args: argparse.Namespace) -> int:
    # Agents must AskUser (including Skip) then `advance`. Non-TTY --skip would
    # let YOLO clear the walkthrough without a human answer.
    if not stdin_is_tty():
        print(
            "lore-solo walkthrough --skip needs an interactive terminal. "
            "Ask the user, then `lore-solo walkthrough advance --to <next>|done`, "
            "or use the TTY wizard / GUI Skip control.",
            file=sys.stderr,
        )
        return 1
    project = _library(args.workspace or None)
    before = state(project)
    saved = skip_current(project)
    if args.json:
        _print_json(
            {
                "skipped": before["step"],
                "onboarding": saved,
                **status_payload(project),
            }
        )
    else:
        print(f"Skipped {before['step']} → {saved['step']}")
    return 0


def _skillspector_note(*, out: TextIO) -> None:
    from lore.core.governance import skillspector

    if skillspector.available():
        print("SkillSpector is available (optional).", file=out)
        return
    print(
        "SkillSpector is optional. Install yourself with: " + SKILLSPECTOR_INSTALL,
        file=out,
    )


def _run_connect(
    choice: str,
    *,
    workspace: Path,
    out: TextIO,
) -> None:
    if choice == "skip":
        print("Skipping connect.", file=out)
        return
    if container_active():
        print(container_refusal(), file=out)
        return
    if choice == "connect_all":
        try:
            result = register_agents()
        except SystemExit as exc:
            message = exc.code if isinstance(exc.code, str) else container_refusal()
            print(message, file=out)
            return
        for path in result.get("written") or []:
            print(f"wrote {path}", file=out)
        for skipped in result.get("skipped") or []:
            print(f"skipped {skipped}", file=out)
        return
    if choice == "project_only":
        written = write_project_connect(workspace)
        if not written:
            print("No project connect files written.", file=out)
            return
        for path in written:
            print(f"wrote {path}", file=out)
        return
    raise ValueError(f"Unknown connect choice: {choice}")


def _pick_skill_ids(
    rows: list[dict[str, Any]],
    *,
    inn: TextIO,
    out: TextIO,
) -> list[tuple[str, str]]:
    if not rows:
        print("No skills to show.", file=out)
        return []
    for index, row in enumerate(rows, start=1):
        installs = row.get("installs", "")
        extra = f" ({installs} installs)" if installs != "" else ""
        print(
            f"  {index}) {row.get('name') or row.get('skill_id')} "
            f"[{row.get('source')}/{row.get('skill_id')}]{extra}",
            file=out,
        )
    raw = ask_line(
        "Install which numbers or skill ids (comma-separated), or skip",
        default="skip",
        inn=inn,
        out=out,
    )
    if raw.lower() in {"skip", "s", ""}:
        return []
    by_index = {str(i): row for i, row in enumerate(rows, start=1)}
    by_id = {str(row.get("skill_id")): row for row in rows}
    chosen: list[tuple[str, str]] = []
    seen: set[str] = set()
    for part in re.split(r"[,\s]+", raw):
        token = part.strip()
        if not token:
            continue
        matched = by_index.get(token)
        if matched is None:
            matched = by_id.get(token)
        if matched is None:
            print(f"Unknown skill {token!r}; skipping it.", file=out)
            continue
        key = f"{matched['source']}/{matched['skill_id']}"
        if key in seen:
            continue
        seen.add(key)
        chosen.append((str(matched["source"]), str(matched["skill_id"])))
    return chosen


def _run_skills(
    project: Path,
    choice: str,
    *,
    inn: TextIO,
    out: TextIO,
) -> None:
    if choice == "skip":
        print("Skipping skills.", file=out)
        return
    if choice == "featured":
        try:
            rows = featured_registry()
        except Exception as exc:  # noqa: BLE001 — surface to the human and continue
            print(f"Could not load featured skills: {exc}", file=out)
            return
        picks = _pick_skill_ids(rows, inn=inn, out=out)
        for source, skill_id in picks:
            try:
                saved = add_from_registry(project, source, skill_id)
                print(f"Installed to inbox: {saved['id']} ({saved['title']})", file=out)
            except Exception as exc:  # noqa: BLE001
                print(f"Failed {source}/{skill_id}: {exc}", file=out)
        return
    if choice == "search":
        query = ask_line("Search skills.sh", inn=inn, out=out)
        if len(query.strip()) < 2:
            print("Need at least two characters.", file=out)
            return
        try:
            rows = search_registry(query)
        except Exception as exc:  # noqa: BLE001
            print(f"Search failed: {exc}", file=out)
            return
        picks = _pick_skill_ids(rows, inn=inn, out=out)
        for source, skill_id in picks:
            try:
                saved = add_from_registry(project, source, skill_id)
                print(f"Installed to inbox: {saved['id']} ({saved['title']})", file=out)
            except Exception as exc:  # noqa: BLE001
                print(f"Failed {source}/{skill_id}: {exc}", file=out)
        return
    if choice == "local":
        path_raw = ask_line(
            "Path to a skill markdown file or folder you already have",
            inn=inn,
            out=out,
        )
        path = Path(path_raw).expanduser().resolve()
        try:
            if path.is_dir():
                imported = add_from_folder(project, path)
                print(f"Imported {len(imported)} skill(s) into inbox.", file=out)
            elif path.is_file():
                content = path.read_text(encoding="utf-8")
                item = add_text(project, path.stem, content)
                print(f"Added to inbox: {item['id']} ({item['title']})", file=out)
            else:
                print(f"Not found: {path}", file=out)
        except Exception as exc:  # noqa: BLE001
            print(f"Could not add skill: {exc}", file=out)
        return
    raise ValueError(f"Unknown skills choice: {choice}")


def _run_persona(
    project: Path,
    choice: str,
    *,
    inn: TextIO,
    out: TextIO,
) -> None:
    if choice == "skip":
        print("Skipping role.", file=out)
        return
    if choice == "already_have":
        print(
            "Keeping your existing role(s). "
            "Approve any drafts before agents can use them.",
            file=out,
        )
        return
    if choice == "ai_draft":
        print(
            "Model-draft a role in the browser wizard: `lore-solo setup`.",
            file=out,
        )
        print(
            "Or ask your agent to draft the prompt in chat, then "
            "`lore-solo persona create <name> --summary … --body …`.",
            file=out,
        )
        return
    if choice != "create":
        raise ValueError(f"Unknown persona choice: {choice}")
    name = ask_line("Role name", inn=inn, out=out)
    if not name.strip():
        print("A role needs a name; skipping create.", file=out)
        return
    summary = ask_line("Short summary", default="", inn=inn, out=out)
    print(
        "Role prompt (end with a single '.' on its own line):",
        file=out,
    )
    lines: list[str] = []
    while True:
        require_tty(stream=inn)
        line = (inn or sys.stdin).readline()
        if line == "":
            break
        if line.rstrip("\n") == ".":
            break
        lines.append(line.rstrip("\n"))
    body = "\n".join(lines).strip() + "\n"
    waiting = list_inbox(project)
    skill_ids: list[str] = []
    if waiting:
        print("Waiting inbox skills:", file=out)
        for row in waiting:
            print(f"  - {row['id']}: {row['title']}", file=out)
        raw = ask_line(
            "Attach inbox skill ids (comma-separated), or none",
            default="none",
            inn=inn,
            out=out,
        )
        if raw.lower() not in {"none", "skip", ""}:
            skill_ids = [part.strip() for part in re.split(r"[,\s]+", raw) if part.strip()]
    doc = write_persona(
        project,
        name,
        summary=summary,
        body=body,
        title=name,
        status="draft",
    )
    if skill_ids:
        adopt_inbox(project, doc.get("id"), skill_ids)
    print(
        f"Saved draft persona {doc.get('id')}. "
        "Approve on Personas (or `lore-solo persona approve`) before agents can use it.",
        file=out,
    )
    print(
        "Tip: for model-drafted personas, use `lore-solo setup` in the browser.",
        file=out,
    )


def _run_convention(
    project: Path,
    choice: str,
    *,
    workspace: Path,
    inn: TextIO,
    out: TextIO,
) -> None:
    if choice == "skip":
        print("Skipping conventions.", file=out)
        return
    if choice == "already_have":
        print(
            "Keeping your existing conventions/rules. "
            "Approve/attach any drafts before agents can use them.",
            file=out,
        )
        return
    if choice not in {"create", "capture"}:
        raise ValueError(f"Unknown convention choice: {choice}")
    title = ask_line("Title", inn=inn, out=out)
    if not title.strip():
        print("A convention needs a title; skipping.", file=out)
        return
    summary = ask_line("Summary", default=title, inn=inn, out=out)
    slug = ask_line("Slug", default=_slugify(title), inn=inn, out=out)
    print("Body (end with a single '.' on its own line):", file=out)
    lines: list[str] = []
    while True:
        require_tty(stream=inn)
        line = (inn or sys.stdin).readline()
        if line == "":
            break
        if line.rstrip("\n") == ".":
            break
        lines.append(line.rstrip("\n"))
    body = "\n".join(lines).strip() + "\n"
    tech_raw = ask_line("Technologies (comma-separated, optional)", default="", inn=inn, out=out)
    use_raw = ask_line("Use cases (comma-separated, optional)", default="", inn=inn, out=out)
    technologies = [p.strip() for p in tech_raw.split(",") if p.strip()]
    use_cases = [p.strip() for p in use_raw.split(",") if p.strip()]
    try:
        if choice == "create":
            saved = convention_service.create(
                slug=slug,
                title=title,
                summary=summary,
                body=body,
                technologies=technologies,
                use_cases=use_cases,
                root=project,
            )
        elif choice == "capture":
            saved = convention_service.capture(
                slug=slug,
                title=title,
                summary=summary,
                body=body,
                source_project=workspace,
                technologies=technologies,
                use_cases=use_cases,
            )
        else:
            raise ValueError(f"Unknown convention choice: {choice}")
    except Exception as exc:  # noqa: BLE001
        print(f"Could not save convention: {exc}", file=out)
        return
    print(
        f"Saved draft {saved.get('id')}. "
        "Approve/attach later via Conventions UI or "
        "`lore-solo convention approve|attach`.",
        file=out,
    )


def _run_codebase(
    project: Path,
    choice: str,
    *,
    inn: TextIO,
    out: TextIO,
) -> None:
    if choice == "skip":
        print("Skipping project map.", file=out)
        return
    if choice != "map":
        raise ValueError(f"Unknown codebase choice: {choice}")
    folder_raw = ask_line("Project folder path", inn=inn, out=out)
    folder = Path(folder_raw).expanduser().resolve()
    if not folder.is_dir():
        print(f"Not a folder: {folder}", file=out)
        retry = ask_line("Try another path, or type skip", default="skip", inn=inn, out=out)
        if retry.lower() in {"skip", "s"}:
            return
        folder = Path(retry).expanduser().resolve()
        if not folder.is_dir():
            print(f"Still not a folder: {folder}. Skipping map.", file=out)
            return
    name = ask_line("Display name", default=folder.name, inn=inn, out=out)
    try:
        row = add_codebase(project, name, folder)
        print(f"Registered codebase {row['id']} → {row['path']}", file=out)
    except Exception as exc:  # noqa: BLE001
        print(f"Could not register codebase: {exc}", file=out)
        return
    try:
        status = map_service.refresh(folder, force=True, wait=True)
        state_name = status.get("state") or status.get("status") or "done"
        print(f"Map refresh: {state_name}", file=out)
    except Exception as exc:  # noqa: BLE001
        print(f"Codebase registered, but map refresh failed: {exc}", file=out)


def _step_labels(step: str) -> list[tuple[str, str]]:
    labels: dict[str, list[tuple[str, str]]] = {
        "welcome": [
            ("get_started", "Get started"),
            ("skip_setup", "Skip setup for now"),
        ],
        "connect": [
            ("connect_all", "Connect all detected editors"),
            ("project_only", "Write project-only configs"),
            ("skip", "Skip for now"),
        ],
        "skills": [
            ("local", "Already have skills — import a local file or folder"),
            ("search", "Install from the internet — search skills.sh"),
            ("featured", "Install from the internet — featured skills"),
            ("skip", "Skip for now"),
        ],
        "persona": [
            ("already_have", "Already have a role set up"),
            ("create", "Write a draft role yourself"),
            ("ai_draft", "Draft with AI (browser wizard or agent)"),
            ("skip", "Skip for now"),
        ],
        "convention": [
            ("already_have", "Already have conventions/rules set up"),
            ("create", "Create a new rule"),
            ("capture", "Capture a rule from this project"),
            ("skip", "Skip for now"),
        ],
        "codebase": [
            ("map", "Map a project folder"),
            ("skip", "Skip and finish setup"),
        ],
    }
    return labels[step]


def _run_step(
    project: Path,
    step: str,
    *,
    workspace: Path,
    inn: TextIO,
    out: TextIO,
) -> dict[str, bool | str]:
    from lore.walkthrough import STEP_ASK

    ask = STEP_ASK[step]
    print(file=out)
    print(f"=== {step} ===", file=out)
    if step == "connect":
        from lore.walkthrough import connect_question, scan_editors

        editors = scan_editors()
        print(connect_question(editors), file=out)
        if editors:
            print("Editors found: " + ", ".join(editors), file=out)
        else:
            print("No editor config directories detected yet.", file=out)
    else:
        print(ask["question"], file=out)
    print(f"({YOLO_NOTE})", file=out)
    if step == "connect":
        _skillspector_note(out=out)
        if container_active():
            print(container_refusal(), file=out)
    choice = choose_one("Choose one:", _step_labels(step), inn=inn, out=out)
    if step == "welcome":
        return after_welcome_choice(project, choice)
    if step == "connect":
        _run_connect(choice, workspace=workspace, out=out)
    elif step == "skills":
        _run_skills(project, choice, inn=inn, out=out)
    elif step == "persona":
        _run_persona(project, choice, inn=inn, out=out)
    elif step == "convention":
        _run_convention(project, choice, workspace=workspace, inn=inn, out=out)
    elif step == "codebase":
        _run_codebase(project, choice, inn=inn, out=out)
    else:
        raise ValueError(step)
    return after_step_done(project, step)


def _print_done(out: TextIO) -> None:
    print(file=out)
    print("Setup walkthrough complete.", file=out)
    print("Next steps:", file=out)
    print("  - Approve draft personas/skills/conventions when ready", file=out)
    print('  - lore-solo context "<task>" --json', file=out)
    print("  - lore-solo connect   # if you skipped editor connect", file=out)


def run_wizard(
    project: Path,
    *,
    workspace: Path | None = None,
    resume: bool = True,
    inn: TextIO | None = None,
    out: TextIO | None = None,
) -> int:
    """Interactive walkthrough. Requires a TTY.

    With ``resume`` it continues from the saved step; otherwise a mid-way save
    asks whether to continue there or start over from welcome.
    """
    inn = inn or sys.stdin
    out = out or sys.stdout
    require_tty(stream=inn)
    workspace = workspace or resolve_start(None)
    current = state(project)
    if current["completed"] or current["step"] == "done":
        print("Onboarding is already complete.", file=out)
        return 0
    step = str(current["step"])
    if step not in STEPS:
        step = "welcome"
    print("Lore Solo walkthrough (CLI twin of the setup wizard)", file=out)
    print(f"Library: {project}", file=out)
    if not resume and step != "welcome":
        choice = choose_one(
            f"Setup was left at the {step} step.",
            [("resume", f"Continue at {step}"), ("restart", "Start over from welcome")],
            inn=inn,
            out=out,
        )
        if choice == "restart":
            step = "welcome"
            save(project, completed=False, step=step)
    while step != "done":
        saved = _run_step(project, step, workspace=workspace, inn=inn, out=out)
        if saved["completed"] or saved["step"] == "done":
            _print_done(out)
            return 0
        step = str(saved["step"])
    _print_done(out)
    return 0


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lore-solo walkthrough",
        description=(
            "CLI twin of the setup wizard. Walks welcome → connect → skills → "
            "persona → convention → codebase and writes .lore/onboarding.json."
        ),
    )
    parser.add_argument("--workspace", default="", help="Project/workspace path")
    parser.add_argument("--library", default="", help="Persona library path")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print current onboarding step (use with --json for agents)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Continue from the saved onboarding step without asking to start over",
    )
    parser.add_argument(
        "--skip",
        action="store_true",
        help="Skip the current step without mutations and advance onboarding",
    )
    sub = parser.add_subparsers(dest="action")
    adv = sub.add_parser(
        "advance",
        help="Persist progress after an agent finished a step (non-interactive)",
    )
    adv.add_argument(
        "--to",
        required=True,
        help="Next step id, or done",
        choices=list(STEPS),
    )
    adv.add_argument(
        "--completed",
        action="store_true",
        help="Mark onboarding completed (implies step done)",
    )
    # SUPPRESS keeps values given before `advance` from being reset by these defaults.
    adv.add_argument("--workspace", default=argparse.SUPPRESS, help="Project/workspace path")
    adv.add_argument("--library", default=argparse.SUPPRESS, help="Persona library path")
    adv.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Emit JSON")

    args = parser.parse_args(list(argv or []))
    _apply_paths(args.workspace or None, getattr(args, "library", None) or None)

    if args.action == "advance":
        return _cmd_advance(args)

    project = _library(args.workspace or None)

    if args.status:
        return _print_status(project, as_json=args.json)

    if args.skip:
        return _cmd_skip(args)

    # Interactive wizard
    if not stdin_is_tty():
        print(
            "lore-solo walkthrough needs an interactive terminal. "
            "Use `lore-solo walkthrough --status --json`, "
            "`lore-solo walkthrough --skip`, "
            "or `lore-solo walkthrough advance --to <step>`.",
            file=sys.stderr,
        )
        return 1

    workspace = resolve_start(args.workspace or None)
    return run_wizard(project, workspace=workspace, resume=args.resume)
