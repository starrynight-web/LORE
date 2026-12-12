"""HTTP routes that only read and write the project's files."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from django.http import HttpRequest, HttpResponse, JsonResponse

from lore.connect import (
    agent_prompt,
    container_refusal,
    install_command,
    register_agents,
    write_project_connect,
)
from lore.container_paths import PathMappingError, active, to_runtime
from lore.core.codebases import (
    add_codebase,
    delete_codebase,
    get_codebase,
    list_codebases,
    remove_map,
    rename_codebase,
)
from lore.core.config import load_config, save_config
from lore.core.decisions import list_decisions
from lore.core.graph import html_current, summarize
from lore.core.inbox import (
    add_from_folder,
    add_from_registry,
    add_text,
    adopt_inbox,
    featured_registry,
    list_inbox,
    remove_inbox,
    search_registry,
)
from lore.core.okf import Doc
from lore.core.onboarding import save as save_onboarding
from lore.core.onboarding import state as onboarding_state
from lore.core.paths import library_root, project_name, workspace_root
from lore.core.personas import (
    delete_persona,
    delete_skill,
    file_slug,
    find_persona,
    list_personas,
    list_skill_files,
    locate_skill,
    skill_belongs,
    update_persona,
    update_skill,
    visible_skills,
    write_persona,
    write_skill,
)
from lore.core.personas import persona_id as make_persona_id
from lore.core.picker import pick_folder
from lore.core.provider import (
    clear_provider,
    draft_persona,
    list_models,
    public_provider,
    save_provider,
    set_model,
)
from lore.core.usage import PERIODS, telemetry_csv, telemetry_report
from lore.core.usage import summary as usage_summary
from lore.core.workspace import copy_persona, init_workspace, ready_personas
from lore.setup.graph_job import start_build

_PROJECT: dict[str, str] = {}


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        self.status = status
        self.message = message
        super().__init__(message)


def _api(fn: Callable[..., JsonResponse]) -> Callable[..., JsonResponse]:
    def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> JsonResponse:
        try:
            return fn(request, *args, **kwargs)
        except ApiError as exc:
            return JsonResponse({"error": exc.message}, status=exc.status)
        except FileNotFoundError as exc:
            return JsonResponse({"error": str(exc)}, status=404)
        except ValueError as exc:
            return JsonResponse({"error": str(exc)}, status=400)
        except Exception:  # noqa: BLE001 - the browser must receive JSON, not an HTML error page
            return JsonResponse({"error": "The setup site could not complete that."}, status=500)

    return wrapper


def _json(request: HttpRequest) -> dict[str, Any]:
    if not request.body:
        return {}
    try:
        loaded = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ApiError(400, "Expected a JSON object.") from exc
    if not isinstance(loaded, dict):
        raise ApiError(400, "Expected a JSON object.")
    return loaded


def _roots() -> list[Path]:
    if active():
        roots = [workspace_root().expanduser().resolve()]
        library = library_root().expanduser().resolve()
        if library not in roots:
            roots.append(library)
        return roots
    roots = [workspace_root().expanduser().resolve(), Path.home().resolve()]
    library = library_root().expanduser().resolve()
    if library not in roots:
        roots.append(library)
    return roots


def _contained(resolved: Path) -> bool:
    return any(resolved == root or root in resolved.parents for root in _roots())


def _allowed(raw: str) -> Path:
    try:
        raw = to_runtime(raw)
    except PathMappingError as exc:
        raise ApiError(400, f"That folder is not reachable here: {exc}") from exc
    try:
        resolved = Path(raw).expanduser().resolve()
    except OSError as exc:
        raise ApiError(400, "That folder cannot be opened.") from exc
    if _contained(resolved):
        return resolved
    raise ApiError(400, "That folder is outside this project.")


def _remember(project: Path) -> None:
    _PROJECT["path"] = str(project)


def _ensure_store() -> dict[str, Any]:
    workspace = workspace_root().expanduser().resolve()
    name = project_name()
    if (workspace / ".lore").is_dir():
        _remember(workspace)
        return {"project": str(workspace), "name": name, "keeps_own": True}
    library = library_root().expanduser().resolve()
    init_workspace(library)
    _remember(library)
    return {"project": str(library), "name": name, "keeps_own": False}


def _project(request: HttpRequest) -> Path:
    raw = request.headers.get("X-Lore-Project") or _PROJECT.get("path")
    if not raw:
        return Path(_ensure_store()["project"])
    project = _allowed(raw)
    if not (project / ".lore").is_dir():
        raise ApiError(400, "That folder has no .lore directory.")
    _remember(project)
    return project


def _skill_payload(doc: Doc) -> dict[str, Any]:
    from lore.core.governance import governance_summary

    def _list(key: str) -> list[str]:
        raw = doc.header.get(key) or []
        return [str(item) for item in raw] if isinstance(raw, list) else []

    return {
        "id": doc.get("id"),
        "title": doc.get("title"),
        "summary": doc.get("summary"),
        "status": doc.get("status"),
        "body": doc.body,
        "persona": doc.get("persona"),
        "tags": _list("tags"),
        "use_cases": _list("use_cases"),
        "technologies": _list("technologies"),
        "governance": governance_summary(doc),
    }


def _persona_payload(doc: Doc) -> dict[str, Any]:
    from lore.core.governance import governance_summary

    skill_ids = doc.header.get("skill_ids")
    return {
        "id": doc.get("id"),
        "title": doc.get("title"),
        "summary": doc.get("summary"),
        "status": doc.get("status"),
        "body": doc.body,
        "skill_ids": skill_ids if isinstance(skill_ids, list) else [],
        "governance": governance_summary(doc),
    }


@_api
def health(_request: HttpRequest) -> JsonResponse:
    return JsonResponse({"ok": True})


@_api
def pick_folder_view(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        raise ApiError(405, "Use POST to choose a folder.")
    payload = _json(request)
    title = "Choose a project folder"
    raw_title = str(payload.get("title") or "").strip()
    if raw_title:
        title = raw_title[:120]
    chosen = pick_folder(title=title)
    name = Path(chosen).name if chosen else ""
    return JsonResponse({"path": chosen, "name": name})


@_api
def browse(request: HttpRequest) -> JsonResponse:
    raw = request.GET.get("path") or str(workspace_root())
    folder = _allowed(raw)
    if not folder.is_dir():
        raise ApiError(400, "That path is not a folder.")
    children = []
    try:
        entries = sorted(folder.iterdir(), key=lambda item: item.name.lower())
    except OSError as exc:
        raise ApiError(400, "That folder cannot be opened.") from exc
    for child in entries:
        if child.is_dir() and not child.name.startswith("."):
            children.append({"name": child.name, "path": str(child)})
    parent = ""
    for root in _roots():
        if folder != root and root in folder.parents:
            parent = str(folder.parent)
            break
    return JsonResponse({"path": str(folder), "parent": parent, "children": children})


@_api
def workspace(request: HttpRequest) -> JsonResponse:
    if request.method == "GET":
        return JsonResponse(_ensure_store())
    if request.method != "POST":
        raise ApiError(405, "Use POST to choose a folder.")
    payload = _json(request)
    folder = _allowed(str(payload.get("path", "")))
    if not folder.exists():
        folder.mkdir(parents=True)
    if not folder.is_dir():
        raise ApiError(400, "That path is not a folder.")
    init_workspace(folder)
    _remember(folder)
    return JsonResponse({"project": str(folder), "name": project_name(), "keeps_own": True})


@_api
def catalog(request: HttpRequest) -> JsonResponse:
    if request.method != "GET":
        raise ApiError(405, "Use GET to list starters.")
    return JsonResponse({"personas": ready_personas()})


@_api
def catalog_add(request: HttpRequest, persona_id: str) -> JsonResponse:
    if request.method != "POST":
        raise ApiError(405, "Use POST to add a starter.")
    project = _project(request)
    try:
        doc_id = copy_persona(project, persona_id)
    except FileNotFoundError as exc:
        raise ApiError(404, "That starter does not exist.") from exc
    return JsonResponse({"id": doc_id, "status": "stable"})


@_api
def personas(request: HttpRequest) -> JsonResponse:
    project = _project(request)
    if request.method == "POST":
        payload = _json(request)
        name = str(payload.get("name", "")).strip()
        if not name:
            raise ApiError(400, "A persona needs a name.")
        doc = write_persona(
            project,
            name,
            summary=str(payload.get("summary", "")),
            body=str(payload.get("steps", "") or payload.get("rules", "")),
            title=str(payload.get("title", "") or name),
            status="draft",
        )
        chosen = payload.get("skill_ids")
        if isinstance(chosen, list):
            adopt_inbox(project, doc.get("id"), [str(item) for item in chosen])
            saved = find_persona(project, doc.get("id"))
            if saved is not None:
                doc = saved
        elif payload.get("adopt"):
            adopt_inbox(project, doc.get("id"))
            saved = find_persona(project, doc.get("id"))
            if saved is not None:
                doc = saved
        return JsonResponse(_persona_payload(doc), status=201)
    if request.method != "GET":
        raise ApiError(405, "Use GET or POST for personas.")
    return JsonResponse({"personas": [_persona_payload(doc) for doc in list_personas(project)]})


@_api
def persona_detail(request: HttpRequest, persona_id: str) -> JsonResponse:
    project = _project(request)
    if request.method == "DELETE":
        delete_persona(project, persona_id)
        return JsonResponse({"removed": persona_id})
    if request.method == "POST":
        payload = _json(request)
        doc = update_persona(
            project,
            persona_id,
            title=str(payload["title"]) if "title" in payload else None,
            summary=str(payload["summary"]) if "summary" in payload else None,
            body=str(payload["body"]) if "body" in payload else None,
            status=str(payload["status"]) if "status" in payload else None,
        )
        return JsonResponse(_persona_with_skills(project, doc))
    if request.method != "GET":
        raise ApiError(405, "Use GET to read a persona.")
    found = find_persona(project, persona_id)
    if found is None:
        raise ApiError(404, f"No persona {persona_id}.")
    return JsonResponse(_persona_with_skills(project, found))


def _persona_with_skills(project: Path, doc: Doc) -> dict[str, Any]:
    skills = []
    for path, skill in list_skill_files(project):
        if skill_belongs(path, skill, doc.get("id")):
            skills.append(_skill_payload(skill))
    payload = _persona_payload(doc)
    payload["skills"] = skills
    return payload


@_api
def persona_skills(request: HttpRequest, persona_id: str) -> JsonResponse:
    if request.method != "POST":
        raise ApiError(405, "Use POST to add a skill.")
    project = _project(request)
    if find_persona(project, persona_id) is None:
        raise ApiError(404, f"No persona {persona_id}.")
    payload = _json(request)
    name = str(payload.get("name", "")).strip()
    if not name:
        raise ApiError(400, "A skill needs a name.")
    filename = file_slug(name)
    doc = write_skill(
        project,
        make_persona_id(persona_id),
        filename,
        title=str(payload.get("title", "") or name),
        summary=str(payload.get("summary", "")),
        body=str(payload.get("steps", "")),
        status="draft",
    )
    return JsonResponse(
        {
            "id": doc.get("id"),
            "title": doc.get("title"),
            "summary": doc.get("summary"),
            "status": doc.get("status"),
        },
        status=201,
    )


@_api
def approve(request: HttpRequest, item_id: str) -> JsonResponse:
    if request.method != "POST":
        raise ApiError(405, "Use POST to approve.")
    from lore.core.governance import GovernanceBlock, approve_item, governance_summary

    project = _project(request)
    accept_risk = False
    accept_note = ""
    if request.body:
        payload = _json(request)
        accept_risk = bool(payload.get("accept_risk"))
        accept_note = str(payload.get("note") or payload.get("accept_note") or "")
    try:
        doc = approve_item(
            project,
            item_id,
            accept_risk=accept_risk,
            accept_note=accept_note,
        )
    except GovernanceBlock as exc:
        return JsonResponse(
            {
                "error": exc.message,
                "blocked": True,
                "governance": exc.governance,
            },
            status=409,
        )
    return JsonResponse(
        {
            "id": doc.get("id"),
            "status": doc.get("status"),
            "governance": governance_summary(doc),
        }
    )


@_api
def provider(request: HttpRequest) -> JsonResponse:
    library = library_root()
    if request.method == "GET":
        return JsonResponse(public_provider(library))
    if request.method == "DELETE":
        clear_provider(library)
        return JsonResponse(public_provider(library))
    if request.method != "POST":
        raise ApiError(405, "Use GET or POST for the provider key.")
    payload = _json(request)
    saved = save_provider(library, str(payload.get("provider", "")), str(payload.get("key", "")))
    return JsonResponse(saved)


@_api
def provider_models(request: HttpRequest) -> JsonResponse:
    library = library_root()
    if request.method == "GET":
        return JsonResponse(list_models(library))
    if request.method != "POST":
        raise ApiError(405, "Use GET or POST for the model list.")
    payload = _json(request)
    return JsonResponse(set_model(library, str(payload.get("model", ""))))


@_api
def provider_draft(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        raise ApiError(405, "Use POST to draft a persona.")
    payload = _json(request)
    skills = list_inbox(_project(request))
    chosen = payload.get("skill_ids")
    if isinstance(chosen, list):
        wanted = {str(item) for item in chosen}
        skills = [row for row in skills if row["id"] in wanted]
    drafted = draft_persona(library_root(), skills, str(payload.get("note", "")))
    return JsonResponse(drafted)


@_api
def inbox(request: HttpRequest) -> JsonResponse:
    project = _project(request)
    if request.method == "GET":
        return JsonResponse({"skills": list_inbox(project)})
    if request.method != "POST":
        raise ApiError(405, "Use GET or POST for skills.")
    payload = _json(request)
    content = str(payload.get("content", ""))
    if not content.strip():
        raise ApiError(400, "Choose a skill file.")
    saved = add_text(project, str(payload.get("name", "")), content)
    return JsonResponse(saved, status=201)


@_api
def inbox_from_folder(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        raise ApiError(405, "Use POST to import skills from a folder.")
    payload = _json(request)
    raw = str(payload.get("path") or "").strip()
    if not raw:
        raise ApiError(400, "Choose a folder that contains skills.")
    folder = _allowed(raw)
    if not folder.is_dir():
        raise ApiError(400, "That path is not a folder.")
    try:
        saved = add_from_folder(_project(request), folder)
    except ValueError as exc:
        raise ApiError(400, str(exc)) from exc
    return JsonResponse({"skills": saved, "count": len(saved)}, status=201)


@_api
def inbox_remove(request: HttpRequest, skill_id: str) -> JsonResponse:
    if request.method != "DELETE":
        raise ApiError(405, "Use DELETE to remove a waiting skill.")
    remove_inbox(_project(request), skill_id)
    return JsonResponse({"removed": skill_id})


@_api
def skill_featured(request: HttpRequest) -> JsonResponse:
    if request.method != "GET":
        raise ApiError(405, "Use GET to list skills from skills.sh.")
    return JsonResponse({"skills": featured_registry()})


@_api
def skill_search(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        raise ApiError(405, "Use POST to search skills.")
    payload = _json(request)
    return JsonResponse({"skills": search_registry(str(payload.get("query", "")), limit=200)})


@_api
def skill_add(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        raise ApiError(405, "Use POST to add a skill.")
    payload = _json(request)
    saved = add_from_registry(
        _project(request),
        str(payload.get("source", "")),
        str(payload.get("skill_id", "")),
    )
    return JsonResponse(saved, status=201)


@_api
def decisions(request: HttpRequest) -> JsonResponse:
    if request.method != "GET":
        raise ApiError(405, "Use GET to list decisions.")
    project = _project(request)
    rows = []
    for doc in list_decisions(project):
        included = doc.header.get("included")
        rows.append(
            {
                "id": doc.get("id"),
                "time": doc.get("time"),
                "persona": doc.get("persona"),
                "verdict": doc.get("verdict"),
                "included": included if isinstance(included, list) else [],
                "summary": doc.body.strip(),
            }
        )
    return JsonResponse({"decisions": rows})


_HOST_CONNECT = "lore-solo connect"


@_api
def connect(request: HttpRequest) -> JsonResponse:
    if request.method == "GET":
        if active():
            return JsonResponse(
                {
                    "command": _HOST_CONNECT,
                    "prompt": (
                        "Lore is running inside its container. Connect the "
                        "editors from the host instead; on the host run:\n\n"
                        f"{_HOST_CONNECT}\n"
                    ),
                    "agent_skill": False,
                }
            )
        # Project configs live in the opened workspace, not the persona library.
        workspace = workspace_root()
        skill_path = workspace / ".agents" / "skills" / "lore-solo" / "SKILL.md"
        command = install_command()
        return JsonResponse(
            {
                "command": command,
                "prompt": agent_prompt(command),
                "agent_skill": skill_path.is_file(),
            }
        )
    if request.method != "POST":
        raise ApiError(405, "Use POST to write the editor connection files.")
    if active():
        raise ApiError(400, container_refusal())
    # Same as CLI `connect --project-only`: write into the workspace, even when
    # the knowledge store (personas/skills) lives in the shared library.
    written = write_project_connect(workspace_root())
    return JsonResponse({"written": written})


@_api
def connect_agents(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        raise ApiError(405, "Use POST to register Lore with installed agents.")
    if active():
        raise ApiError(400, container_refusal())
    return JsonResponse(register_agents())


@_api
def settings_view(request: HttpRequest) -> JsonResponse:
    project = _project(request)
    lore = project / ".lore"
    if request.method == "GET":
        return JsonResponse(load_config(lore))
    if request.method != "POST":
        raise ApiError(405, "Use POST to save settings.")
    payload = _json(request)
    try:
        budget = int(payload["token_budget"])
        items = int(payload["max_items"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ApiError(400, "token_budget and max_items must be whole numbers.") from exc
    saved = save_config(lore, budget, items)
    return JsonResponse(saved)


@_api
def skillspector_status(request: HttpRequest) -> JsonResponse:
    if request.method != "GET":
        raise ApiError(405, "Use GET to check SkillSpector.")
    from lore.core.governance import skillspector

    path = skillspector.skillspector_path()
    return JsonResponse(
        {
            "available": path is not None,
            "path": path or "",
            "install": "uv tool install git+https://github.com/NVIDIA/skillspector.git",
        }
    )


@_api
def onboarding(request: HttpRequest) -> JsonResponse:
    project = _project(request)
    if request.method == "GET":
        return JsonResponse(onboarding_state(project))
    if request.method != "POST":
        raise ApiError(405, "Use GET or POST for setup progress.")
    payload = _json(request)
    saved = save_onboarding(
        project,
        completed=bool(payload.get("completed")),
        step=str(payload.get("step", "welcome")),
    )
    return JsonResponse(saved)


@_api
def stats(request: HttpRequest) -> JsonResponse:
    if request.method != "GET":
        raise ApiError(405, "Use GET to read call counts.")
    return JsonResponse(usage_summary(_project(request)))


@_api
def stats_export(request: HttpRequest) -> HttpResponse:
    """Download daily/weekly telemetry as JSON or CSV (`?period=&format=&days=`)."""
    if request.method != "GET":
        raise ApiError(405, "Use GET to export telemetry.")
    period = request.GET.get("period", "daily")
    fmt = request.GET.get("format", "json")
    if period not in PERIODS:
        raise ApiError(400, f"period must be one of: {', '.join(PERIODS)}.")
    if fmt not in {"json", "csv"}:
        raise ApiError(400, "format must be json or csv.")
    raw_days = request.GET.get("days", "")
    days: int | None = None
    if raw_days:
        try:
            days = int(raw_days)
        except ValueError as exc:
            raise ApiError(400, "days must be a whole number.") from exc
    try:
        report = telemetry_report(_project(request), period, days=days)
    except ValueError as exc:
        raise ApiError(400, str(exc)) from exc
    filename = f"lore-telemetry-{period}-{report['to']}.{fmt}"
    if fmt == "csv":
        response = HttpResponse(telemetry_csv(report), content_type="text/csv; charset=utf-8")
    else:
        response = HttpResponse(
            json.dumps(report, indent=2) + "\n", content_type="application/json"
        )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "no-store"
    return response


@_api
def skills(request: HttpRequest) -> JsonResponse:
    project = _project(request)
    if request.method == "POST":
        payload = _json(request)
        persona = str(payload.get("persona", "")).strip()
        name = str(payload.get("name", "")).strip()
        if find_persona(project, persona) is None:
            raise ApiError(400, "Choose a persona for this skill.")
        if not name:
            raise ApiError(400, "A skill needs a name.")
        doc = write_skill(
            project,
            make_persona_id(persona),
            file_slug(name),
            title=str(payload.get("title", "") or name),
            summary=str(payload.get("summary", "")),
            body=str(payload.get("steps", "") or payload.get("body", "")),
            status="draft",
        )
        return JsonResponse(_skill_payload(doc), status=201)
    if request.method != "GET":
        raise ApiError(405, "Use GET or POST for skills.")
    rows = [_skill_payload(doc) for _path, doc in visible_skills(project)]
    return JsonResponse({"skills": rows, "waiting": list_inbox(project)})


@_api
def skill_detail(request: HttpRequest, skill_id: str) -> JsonResponse:
    project = _project(request)
    if request.method == "DELETE":
        delete_skill(project, skill_id)
        return JsonResponse({"removed": skill_id})
    if request.method == "POST":
        payload = _json(request)

        def _csv(key: str) -> list[str] | None:
            if key not in payload:
                return None
            raw = payload.get(key)
            if isinstance(raw, list):
                return [str(item).strip() for item in raw if str(item).strip()]
            return [part.strip() for part in str(raw or "").split(",") if part.strip()]

        doc = update_skill(
            project,
            skill_id,
            title=str(payload["title"]) if "title" in payload else None,
            summary=str(payload["summary"]) if "summary" in payload else None,
            body=str(payload["body"]) if "body" in payload else None,
            status=str(payload["status"]) if "status" in payload else None,
            tags=_csv("tags"),
            use_cases=_csv("use_cases"),
            technologies=_csv("technologies"),
        )
        return JsonResponse(_skill_payload(doc))
    if request.method != "GET":
        raise ApiError(405, "Use GET to read a skill.")
    found = locate_skill(project, skill_id)
    if found is None:
        raise ApiError(404, f"No skill {skill_id}.")
    return JsonResponse(_skill_payload(found[1]))


@_api
def skill_agentskills_export(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        raise ApiError(405, "Use POST to export a skill.")
    from lore.core.agentskills import export_skill

    project = _project(request)
    payload = _json(request)
    skill_id = str(payload.get("skill_id") or "").strip()
    dest = _allowed(str(payload.get("path") or ""))
    found = locate_skill(project, skill_id)
    if found is None:
        raise ApiError(404, f"No skill {skill_id}.")
    if not dest.is_dir():
        raise ApiError(400, "Choose an existing export folder.")
    path = export_skill(found[1], dest)
    return JsonResponse({"path": str(path), "folder": str(path.parent)})


@_api
def skill_agentskills_import(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        raise ApiError(405, "Use POST to import a skill.")
    from lore.core.agentskills import import_skill_folder

    project = _project(request)
    payload = _json(request)
    persona = str(payload.get("persona") or "").strip()
    folder = _allowed(str(payload.get("path") or ""))
    if find_persona(project, persona) is None:
        raise ApiError(400, "Choose a persona for this skill.")
    if not folder.is_dir():
        raise ApiError(400, "Choose a folder that contains SKILL.md.")
    try:
        doc = import_skill_folder(project, folder, persona=make_persona_id(persona))
    except (FileNotFoundError, ValueError) as exc:
        raise ApiError(400, str(exc)) from exc
    return JsonResponse(_skill_payload(doc), status=201)


@_api
def inbox_adopt(request: HttpRequest, skill_id: str) -> JsonResponse:
    if request.method != "POST":
        raise ApiError(405, "Use POST to file a waiting skill.")
    payload = _json(request)
    persona = str(payload.get("persona", "")).strip()
    project = _project(request)
    if find_persona(project, persona) is None:
        raise ApiError(400, "Choose a persona for this skill.")
    saved = adopt_inbox(project, make_persona_id(persona), [skill_id])
    if not saved:
        raise ApiError(404, f"No waiting skill {skill_id}.")
    return JsonResponse({"id": saved[0], "status": "draft"})


def _row_folder(row: dict[str, str]) -> tuple[Path | None, str]:
    """Resolve a registry row path, translated for the container mounts."""
    try:
        translated = to_runtime(row["path"])
    except PathMappingError:
        return None, "the folder is not mounted in this container"
    try:
        folder = Path(translated).resolve()
    except OSError:
        return None, "the folder cannot be opened"
    if not _contained(folder):
        note = (
            "the folder is not mounted in this container"
            if active()
            else "the folder is outside this project"
        )
        return None, note
    return folder, ""


def _codebase_folder(row: dict[str, str]) -> Path:
    folder, note = _row_folder(row)
    if folder is None:
        raise ApiError(400, note or "That codebase folder cannot be used.")
    return folder


def _codebase_payload(project: Path, row: dict[str, str]) -> dict[str, Any]:
    folder, note = _row_folder(row)
    if folder is None or not folder.is_dir():
        mapped = {"state": "missing", "links": []}
        payload = {**row, "map": mapped}
        if note:
            payload["note"] = note
        return payload
    legacy = project / ".lore" / "maps" / f"{row['id']}.json"
    mapped = summarize(folder, legacy=legacy)
    return {**row, "map": mapped}


@_api
def codebases(request: HttpRequest) -> JsonResponse:
    project = _project(request)
    if request.method == "POST":
        payload = _json(request)
        folder = _allowed(str(payload.get("path", "")))
        if not folder.is_dir():
            raise ApiError(400, "That path is not a folder.")
        row = add_codebase(project, str(payload.get("name", "")), folder)
        return JsonResponse(_codebase_payload(project, row), status=201)
    if request.method != "GET":
        raise ApiError(405, "Use GET or POST for codebases.")
    rows = [_codebase_payload(project, row) for row in list_codebases(project)]
    return JsonResponse({"codebases": rows})


@_api
def codebase_detail(request: HttpRequest, codebase_id: str) -> JsonResponse:
    project = _project(request)
    if request.method == "DELETE":
        row = get_codebase(project, codebase_id)
        folder = _codebase_folder(row)
        delete_codebase(project, codebase_id)
        remove_map(folder)
        status_path = project / ".lore" / "maps" / f"{codebase_id}.json"
        if status_path.is_file():
            status_path.unlink()
        return JsonResponse({"removed": codebase_id})
    if request.method == "POST":
        payload = _json(request)
        if payload.get("build"):
            row = get_codebase(project, codebase_id)
            folder = _codebase_folder(row)
            if not folder.is_dir():
                raise ApiError(400, "That codebase folder is gone.")
            status = start_build(folder, force=True)
            return JsonResponse({**row, "map": status})
        if payload.get("install_hook") or payload.get("uninstall_hook"):
            from lore.map_cmd import _install_hooks, _uninstall_hooks

            row = get_codebase(project, codebase_id)
            folder = _codebase_folder(row)
            try:
                if payload.get("install_hook"):
                    data = _install_hooks(folder)
                else:
                    data = _uninstall_hooks(folder)
            except FileNotFoundError as exc:
                raise ApiError(400, str(exc)) from exc
            return JsonResponse({**_codebase_payload(project, row), "hooks": data})
        row = rename_codebase(project, codebase_id, str(payload.get("name", "")))
        return JsonResponse(_codebase_payload(project, row))
    if request.method != "GET":
        raise ApiError(405, "Use GET to read a codebase.")
    return JsonResponse(_codebase_payload(project, get_codebase(project, codebase_id)))


def codebase_graph(request: HttpRequest, codebase_id: str) -> HttpResponse:
    try:
        project = _project(request)
        row = get_codebase(project, codebase_id)
    except ApiError as exc:
        return JsonResponse({"error": exc.message}, status=exc.status)
    except FileNotFoundError:
        return JsonResponse({"error": "That codebase is not in Lore."}, status=404)
    try:
        folder = _codebase_folder(row)
    except ApiError as exc:
        return JsonResponse({"error": exc.message}, status=exc.status)
    html = folder / "graphify-out" / "graph.html"
    if not html.is_file() or not html_current(folder):
        return HttpResponse("Map this project.", status=404)
    return HttpResponse(html.read_text(encoding="utf-8"), content_type="text/html")


@_api
def conventions(request: HttpRequest) -> JsonResponse:
    from lore.core import conventions as store
    from lore.services import convention_service

    project = _project(request)
    if request.method == "POST":
        payload = _json(request)
        action = str(payload.get("action") or "create")
        if action == "attach":
            data = convention_service.attach(project, str(payload.get("name") or ""))
            return JsonResponse(data)
        if action == "detach":
            data = convention_service.detach(project, str(payload.get("name") or ""))
            return JsonResponse(data)
        if action == "approve":
            data = convention_service.approve(str(payload.get("name") or ""))
            return JsonResponse(data)
        if action == "capture":
            data = convention_service.capture(
                slug=str(payload.get("slug") or payload.get("name") or "convention"),
                title=str(payload.get("title") or ""),
                summary=str(payload.get("summary") or ""),
                body=str(payload.get("body") or ""),
                source_project=project,
                tags=list(payload.get("tags") or []),
                use_cases=list(payload.get("use_cases") or []),
                technologies=list(payload.get("technologies") or []),
            )
            return JsonResponse(data, status=201)
        doc = convention_service.create(
            slug=str(payload.get("slug") or payload.get("name") or "convention"),
            title=str(payload.get("title") or ""),
            summary=str(payload.get("summary") or ""),
            body=str(payload.get("body") or ""),
            tags=list(payload.get("tags") or []),
            use_cases=list(payload.get("use_cases") or []),
            technologies=list(payload.get("technologies") or []),
            applies_to=list(payload.get("applies_to") or []),
        )
        return JsonResponse(doc, status=201)
    if request.method != "GET":
        raise ApiError(405, "Use GET or POST for conventions.")
    library = convention_service.list_all()
    attached = store.load_attachments(project)
    return JsonResponse({**library, "attached": attached.get("attached") or []})


@_api
def convention_detail(request: HttpRequest, convention_id: str) -> JsonResponse:
    from lore.services import convention_service

    if request.method != "GET":
        raise ApiError(405, "Use GET for a convention.")
    try:
        return JsonResponse(convention_service.get(convention_id))
    except FileNotFoundError as exc:
        raise ApiError(404, f"No convention {convention_id!r}.") from exc

