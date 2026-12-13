"""CLI: lore-solo team join|dev|status|serve — local team execution plane."""

from __future__ import annotations

import argparse
import os
import re
import secrets
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse, urlunparse

import httpx
import yaml

from lore.cli_common import common_parent, start_for
from lore.services.envelope import ExitCode, fail, ok, print_json
from lore.team_connect import write_team_mcp_config

TEAM_DIR_NAME = ".lore/team"
MEMBER_CONFIG_REL = Path(".lore") / "team" / "member_config.yaml"
API_SCHEMA_REL = Path(".lore") / "team" / "contracts" / "api_schema.yaml"
DEFAULT_TASK_ID = "task-001"
DEFAULT_OWNER = "member"
DEFAULT_ALLOWED_PATHS = ["frontend/**"]
MOCK_SERVER_URL = "localhost:8080"
DEFAULT_SERVE_PORT = 8000


def _member_config_path(root: Path) -> Path:
    return root / MEMBER_CONFIG_REL


def _load_member_config(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise TypeError(f"Invalid member config at {path}: expected a YAML mapping.")
    return {str(key): value for key, value in raw.items()}


def _safe_print(text: str) -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        encoding = sys.stdout.encoding or "utf-8"
        print(text.encode(encoding, errors="replace").decode(encoding))


def _detect_local_ip() -> str:
    """Detect the host machine's LAN IPv4 address using built-in ``socket``."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            ip = str(sock.getsockname()[0])
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        hostname_ip = socket.gethostbyname(socket.gethostname())
        if hostname_ip and not hostname_ip.startswith("127."):
            return hostname_ip
    except OSError:
        pass
    return "127.0.0.1"


def _parse_join_target(raw_target: str) -> tuple[str | None, str]:
    """Parse ``lore-solo team join <url-or-token>`` into ``(brain_url, invite_token)``."""
    target = raw_target.strip()
    parsed = urlparse(target)
    if parsed.scheme in {"http", "https"}:
        if not parsed.netloc:
            raise ValueError(f"Invalid team URL: {raw_target!r}")
        normalized_path = parsed.path.rstrip("/")
        brain_url = urlunparse((parsed.scheme, parsed.netloc, normalized_path, "", "", ""))
        query_token = parse_qs(parsed.query).get("token", [""])[0].strip()
        invite_token = query_token or "local-brain"
        return brain_url, invite_token
    if "://" in target:
        raise ValueError(f"Unsupported URL scheme in {raw_target!r}. Expected http:// or https://.")
    return None, target


def _resolve_backend_manage_py(root: Path) -> Path | None:
    candidates = (
        root / "team_web" / "backend" / "manage.py",
        Path(__file__).resolve().parents[1] / "team_web" / "backend" / "manage.py",
    )
    return next((candidate for candidate in candidates if candidate.is_file()), None)


def _resolve_backend_python(manage_py: Path) -> str:
    backend_dir = manage_py.parent
    venv_candidates = (
        backend_dir / ".venv" / "Scripts" / "python.exe",
        backend_dir / ".venv" / "bin" / "python",
    )
    for candidate in venv_candidates:
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def _resolve_git_dir(root: Path) -> Path | None:
    """Return the Git directory for ``root``, or ``None`` if not in a Git repo."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--git-dir"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    raw_dir = proc.stdout.strip()
    if not raw_dir:
        return None
    git_dir = Path(raw_dir)
    if not git_dir.is_absolute():
        git_dir = (root / git_dir).resolve()
    return git_dir


def _resolve_pre_commit_hook_source(root: Path) -> Path | None:
    candidates = (
        root / "scripts" / "lore_pre_commit_hook.py",
        Path(__file__).resolve().parents[1] / "scripts" / "lore_pre_commit_hook.py",
    )
    return next((candidate for candidate in candidates if candidate.is_file()), None)


def _slugify(value: str, *, fallback: str = "member") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip().lower()).strip("-")
    return cleaned or fallback


def _email_local_slug(owner: str) -> str:
    local_part = owner.split("@", 1)[0]
    return _slugify(local_part, fallback="member")


def _resolve_git_email(root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "config", "user.email"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return ""
    if proc.returncode != 0:
        return ""
    return proc.stdout.strip()


def _resolve_member_email(root: Path, explicit_email: str) -> str:
    if explicit_email.strip():
        return explicit_email.strip()
    git_email = _resolve_git_email(root)
    if git_email:
        return git_email
    if sys.stdin.isatty():
        try:
            entered = input("Your team email: ").strip()
            if entered:
                return entered
        except EOFError:
            pass
    return DEFAULT_OWNER


def _write_config_atomic(config_path: Path, config: dict[str, Any]) -> None:
    """Atomically write ``member_config.yaml`` using a temp file + os.replace."""
    config_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = config_path.with_name(f".{config_path.name}.tmp-{os.getpid()}")
    tmp_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    os.replace(tmp_path, config_path)


def _fetch_server_join_config(
    brain_url: str,
    email: str,
    invite_token: str,
) -> dict[str, Any]:
    """Fetch and validate member assignment from ``GET /api/v1/me/``."""
    base_api = f"{brain_url.rstrip('/')}/api/v1"
    headers: dict[str, str] = {}
    params: dict[str, str] = {"email": email}
    if invite_token and invite_token != "local-brain":
        headers["X-LORE-TOKEN"] = invite_token
        params["token"] = invite_token

    with httpx.Client(timeout=5.0, headers=headers) as client:
        response = client.get(f"{base_api}/me/", params=params)
        if response.status_code == 404:
            detail = ""
            try:
                body = response.json()
                if isinstance(body, dict):
                    detail = str(body.get("detail") or "")
            except ValueError:
                pass
            raise LookupError(
                detail
                or f"No member or task assignment found for {email!r}. "
                "Ask your administrator to register you and assign a task."
            )
        response.raise_for_status()
        payload = response.json()

    if not isinstance(payload, dict):
        raise TypeError("Invalid /api/v1/me/ response: expected a JSON object.")

    raw_task_id = str(payload.get("task_id") or "").strip()
    raw_allowed = payload.get("allowed_paths")
    raw_project_id = payload.get("project_id")
    if not raw_task_id or not isinstance(raw_allowed, list) or not all(
        isinstance(item, str) for item in raw_allowed
    ):
        raise ValueError(
            "Incomplete /api/v1/me/ response: missing required 'task_id' or 'allowed_paths'."
        )
    if not isinstance(raw_project_id, int) or isinstance(raw_project_id, bool):
        raise TypeError("Incomplete /api/v1/me/ response: missing integer 'project_id'.")

    return {
        "task_id": raw_task_id,
        "title": str(payload.get("title") or ""),
        "description": str(payload.get("description") or ""),
        "owner": email,
        "project_id": raw_project_id,
        "allowed_paths": list(raw_allowed),
        "role": str(payload.get("role") or "member"),
        "brain_contract_version": str(payload.get("brain_contract_version") or "lore.team/1"),
    }


def _setup_git_isolation(root: Path, config: dict[str, Any]) -> dict[str, Any]:
    """Create/switch to the task branch and install the pre-commit boundary hook."""
    git_dir = _resolve_git_dir(root)
    if git_dir is None:
        return {
            "git_available": False,
            "branch": None,
            "branch_switched": False,
            "hook_installed": False,
            "warning": "Not inside a Git repository; skipped branch checkout and pre-commit hook.",
        }

    task_slug = _slugify(str(config["task_id"]), fallback=DEFAULT_TASK_ID)
    email_slug = _email_local_slug(str(config["owner"]))
    branch_name = f"lore/task-{task_slug}-{email_slug}"
    branch_switched = False
    warning: str | None = None

    try:
        proc = subprocess.run(
            ["git", "checkout", "-b", branch_name],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            branch_switched = True
        else:
            existing_proc = subprocess.run(
                ["git", "checkout", branch_name],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            if existing_proc.returncode == 0:
                branch_switched = True
            else:
                detail = (existing_proc.stderr or proc.stderr or "").strip()
                warning = f"Could not switch to branch {branch_name}: {detail or 'git checkout failed'}"
    except OSError as exc:
        warning = f"Could not run git checkout: {exc}"

    hook_installed = False
    hook_path = git_dir / "hooks" / "pre-commit"
    hook_source = _resolve_pre_commit_hook_source(root)
    if hook_source is not None:
        try:
            hook_path.parent.mkdir(parents=True, exist_ok=True)
            hook_text = hook_source.read_text(encoding="utf-8").replace("\r\n", "\n")
            hook_path.write_text(hook_text, encoding="utf-8", newline="\n")
            os.chmod(hook_path, 0o755)
            hook_installed = True
        except OSError as exc:
            hook_err = f"Could not install pre-commit hook: {exc}"
            warning = f"{warning}; {hook_err}" if warning else hook_err

    return {
        "git_available": True,
        "branch": branch_name if branch_switched else None,
        "branch_switched": branch_switched,
        "hook_installed": hook_installed,
        "hook_path": str(hook_path) if hook_installed else None,
        "warning": warning,
    }


def _run_join(args: argparse.Namespace) -> int:
    root = start_for(args)
    try:
        brain_url, invite_token = _parse_join_target(str(args.target))
    except ValueError as exc:
        payload = fail(
            str(exc),
            code="invalid_target",
            command="team join",
            workspace=str(root),
        )
        if getattr(args, "json", False):
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    member_email = _resolve_member_email(root, str(getattr(args, "email", "")))
    offline = bool(getattr(args, "offline", False))
    unmanaged_warning: str | None = None

    config: dict[str, Any] = {
        "task_id": DEFAULT_TASK_ID,
        "owner": member_email,
        "role": "member",
        "invite_token": invite_token,
        "allowed_paths": list(DEFAULT_ALLOWED_PATHS),
    }
    if brain_url is not None:
        config["brain_url"] = brain_url
        if offline:
            unmanaged_warning = (
                "⚠️ --offline specified; using local defaults (unmanaged mode)."
            )
        else:
            try:
                server_data = _fetch_server_join_config(brain_url, member_email, invite_token)
                config["task_id"] = server_data["task_id"]
                config["owner"] = server_data["owner"]
                config["project_id"] = server_data["project_id"]
                config["allowed_paths"] = server_data["allowed_paths"]
                config["role"] = server_data["role"]
                config["brain_contract_version"] = server_data["brain_contract_version"]
            except (httpx.HTTPError, LookupError, ValueError, TypeError) as exc:
                payload = fail(
                    "Could not fetch your assignment from the Control Plane "
                    f"({brain_url}/api/v1/me/). An administrator must register {member_email!r} "
                    "and assign a task first (or pass --offline for local defaults). "
                    f"Detail: {exc}",
                    code="assignment_unavailable",
                    command="team join",
                    workspace=str(root),
                )
                if getattr(args, "json", False):
                    print_json(payload)
                else:
                    print(payload["error"]["message"], file=sys.stderr)
                return ExitCode.FAILURE
    elif offline:
        unmanaged_warning = "⚠️ --offline specified; using local defaults (unmanaged mode)."

    config_path = _member_config_path(root)
    _write_config_atomic(config_path, config)

    git_result = _setup_git_isolation(root, config)
    mcp_result = write_team_mcp_config(root, [])

    payload_data: dict[str, Any] = {
        **config,
        "config_path": str(config_path),
        "git": git_result,
        "mcp": mcp_result,
        "unmanaged": unmanaged_warning is not None,
    }
    if getattr(args, "json", False):
        print_json(ok(payload_data, command="team join", workspace=str(root)))
        return ExitCode.OK

    if unmanaged_warning is not None:
        _safe_print(unmanaged_warning)
    print(f"Joined team workspace: {config_path}")
    print(f"task_id: {config['task_id']}")
    if brain_url is not None:
        print(f"brain_url: {brain_url}")
    print("allowed_paths:")
    if config["allowed_paths"]:
        for pattern in config["allowed_paths"]:
            print(f"- {pattern}")
    else:
        print("- (none)")
    if git_result["branch_switched"]:
        _safe_print(f"✅ Automatically created and switched to branch: {git_result['branch']}")
    if git_result["hook_installed"]:
        _safe_print("🔒 Installed LORE Git pre-commit hook to enforce team boundaries.")
    for mcp_path in mcp_result["written"]:
        _safe_print(f"🔌 Wired IDE MCP config: {mcp_path}")
    if git_result["warning"]:
        _safe_print(f"⚠️ {git_result['warning']}")
    return ExitCode.OK


def _run_dev(args: argparse.Namespace) -> int:
    from lore.services.team_mock_server import start_mock_server

    root = start_for(args)
    schema_path = root / API_SCHEMA_REL
    if not schema_path.is_file():
        payload = fail(
            f"No API contract found at {schema_path}.",
            code="not_found",
            command="team dev",
            workspace=str(root),
        )
        if getattr(args, "json", False):
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    _safe_print("🚀 Starting LORE Team Auto-Mock Server on http://localhost:8080")
    _safe_print("📖 Serving mock responses based on .lore/team/contracts/api_schema.yaml")
    start_mock_server(8080)
    return ExitCode.OK


def _run_status(args: argparse.Namespace) -> int:
    root = start_for(args)
    config_path = _member_config_path(root)
    if not config_path.is_file():
        payload = fail(
            f"No team config found at {config_path}. Run `lore-solo team join <url>` first.",
            code="not_found",
            command="team status",
            workspace=str(root),
        )
        if getattr(args, "json", False):
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    try:
        config = _load_member_config(config_path)
    except (OSError, yaml.YAMLError, TypeError, ValueError) as exc:
        payload = fail(
            str(exc),
            code="invalid_config",
            command="team status",
            workspace=str(root),
        )
        if getattr(args, "json", False):
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    task_id = str(config.get("task_id", ""))
    owner = str(config.get("owner", ""))
    brain_url = str(config.get("brain_url", ""))
    raw_paths = config.get("allowed_paths")
    allowed_paths = [str(item) for item in raw_paths] if isinstance(raw_paths, list) else []

    data: dict[str, Any] = {
        "task_id": task_id,
        "owner": owner,
        "brain_url": brain_url,
        "allowed_paths": allowed_paths,
        "config_path": str(config_path),
    }
    if getattr(args, "json", False):
        print_json(ok(data, command="team status", workspace=str(root)))
        return ExitCode.OK

    print(f"task_id: {task_id or '(unset)'}")
    if owner:
        print(f"owner: {owner}")
    if brain_url:
        print(f"brain_url: {brain_url}")
    print("allowed_paths:")
    if allowed_paths:
        for pattern in allowed_paths:
            print(f"- {pattern}")
    else:
        print("- (none)")
    return ExitCode.OK


def _is_port_in_use(host: str, port: int) -> bool:
    """Return True if a TCP listener is already bound on ``host:port``."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def _run_serve(args: argparse.Namespace) -> int:
    root = start_for(args)
    port = int(getattr(args, "port", DEFAULT_SERVE_PORT))
    manage_py = _resolve_backend_manage_py(root)
    if manage_py is None:
        payload = fail(
            "Could not locate team_web/backend/manage.py.",
            code="not_found",
            command="team serve",
            workspace=str(root),
        )
        if getattr(args, "json", False):
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    if _is_port_in_use("127.0.0.1", port):
        payload = fail(
            f"Port {port} is already in use. Another server (possibly the Enterprise backend) "
            f"is listening. Stop it or pass --port <free_port>.",
            code="port_in_use",
            command="team serve",
            workspace=str(root),
        )
        if getattr(args, "json", False):
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    local_ip = _detect_local_ip()
    brain_url = f"http://{local_ip}:{port}"
    python_exe = _resolve_backend_python(manage_py)
    cmd = [python_exe, str(manage_py), "runserver", f"0.0.0.0:{port}"]

    token = os.environ.get("LORE_TEAM_TOKEN", "").strip() or secrets.token_urlsafe(16)

    env = os.environ.copy()
    env["DJANGO_SETTINGS_MODULE"] = "control_plane.settings"
    env["PYTHONUNBUFFERED"] = "1"
    env["LORE_TEAM_TOKEN"] = token

    _safe_print("🧠 LORE Team Control Plane starting")
    _safe_print("   settings module : control_plane.settings")
    _safe_print("   expected routes : /api/v1/projects/, /members/, /tasks/, /amendments/")
    _safe_print(f"   base URL        : {brain_url}/api/v1")
    _safe_print(f"   frontend .env   : NEXT_PUBLIC_API_URL={brain_url}/api/v1")
    _safe_print(f"   team token      : {token}")
    _safe_print(f"🌐 Your team can connect using this URL: {brain_url}")
    _safe_print(
        f"📋 Copy this invite link and send it to your team: "
        f"lore-solo team join {brain_url}?token={token}"
    )

    try:
        proc = subprocess.run(cmd, check=False, env=env)
    except KeyboardInterrupt:
        return ExitCode.OK
    except OSError as exc:
        print(f"Failed to start Local Brain server: {exc}", file=sys.stderr)
        return ExitCode.FAILURE
    return int(proc.returncode)


def run(argv: list[str] | None = None) -> int:
    """Entry point for `lore-solo team`."""
    parser = argparse.ArgumentParser(
        prog="lore-solo team",
        description=(
            "Local team execution plane: join a team, serve Local Brain, "
            "run mock dev server, or view boundaries."
        ),
    )
    parser.add_argument(
        "--workspace",
        default="",
        help="Project/workspace path (default: LORE_WORKSPACE or current directory)",
    )
    parser.add_argument("--json", action="store_true", help="Emit lore.agent/1 JSON")
    sub = parser.add_subparsers(dest="action", required=True)
    common = [common_parent()]

    join_p = sub.add_parser(
        "join",
        parents=common,
        help="Join a team workspace via Local Brain URL or invite token",
    )
    join_p.add_argument(
        "target",
        metavar="url-or-token",
        help="Admin Local Brain URL (e.g. http://192.168.1.10:8000) or invite token",
    )
    join_p.add_argument(
        "--email",
        default="",
        help="Developer email for Control Plane lookup (defaults to git config user.email)",
    )
    join_p.add_argument(
        "--offline",
        action="store_true",
        help="Intentionally bypass Control Plane lookup and write local defaults",
    )
    join_p.set_defaults(func=_run_join)

    serve_p = sub.add_parser(
        "serve",
        parents=common,
        help="Start the Local Brain Django Control Plane server on 0.0.0.0",
    )
    serve_p.add_argument(
        "--port",
        type=int,
        default=DEFAULT_SERVE_PORT,
        help=f"Port to bind (default: {DEFAULT_SERVE_PORT})",
    )
    serve_p.set_defaults(func=_run_serve)

    dev_p = sub.add_parser(
        "dev",
        parents=common,
        help="Start the local mock API server from .lore/team/contracts/api_schema.yaml",
    )
    dev_p.set_defaults(func=_run_dev)

    status_p = sub.add_parser(
        "status",
        parents=common,
        help="Show current team task and allowed_paths from .lore/team/member_config.yaml",
    )
    status_p.set_defaults(func=_run_status)

    connect_p = sub.add_parser(
        "connect",
        parents=common,
        help="Write lore-team MCP config into editor mcp.json files",
    )
    connect_p.add_argument(
        "--editor",
        choices=["cursor", "vscode", "claude", "codex", "all"],
        default="all",
        help="Target editor config to write (default: all)",
    )
    connect_p.set_defaults(func=_run_connect)

    sync_p = sub.add_parser(
        "sync",
        parents=common,
        help="Refresh .lore/team/member_config.yaml from Control Plane /api/v1/me/",
    )
    sync_p.add_argument(
        "--email",
        default="",
        help="Optional email override (defaults to config owner or git config user.email)",
    )
    sync_p.set_defaults(func=_run_sync)

    args = parser.parse_args(argv)
    return int(args.func(args))


def _run_sync(args: argparse.Namespace) -> int:
    root = start_for(args)
    config_path = _member_config_path(root)
    if not config_path.is_file():
        payload = fail(
            f"No team config found at {config_path}. Run `lore-solo team join <url>` first.",
            code="not_found",
            command="team sync",
            workspace=str(root),
        )
        if getattr(args, "json", False):
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    try:
        existing = _load_member_config(config_path)
    except (OSError, yaml.YAMLError, TypeError, ValueError) as exc:
        payload = fail(
            str(exc),
            code="invalid_config",
            command="team sync",
            workspace=str(root),
        )
        if getattr(args, "json", False):
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    brain_url = str(existing.get("brain_url") or "").strip().rstrip("/")
    if not brain_url:
        payload = fail(
            "No brain_url configured in member_config.yaml. Run `lore-solo team join <url>`.",
            code="missing_brain_url",
            command="team sync",
            workspace=str(root),
        )
        if getattr(args, "json", False):
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    explicit_email = str(getattr(args, "email", "") or "").strip()
    owner_email = explicit_email or str(existing.get("owner") or "").strip()
    if not owner_email or owner_email == DEFAULT_OWNER:
        owner_email = _resolve_member_email(root, explicit_email)
    invite_token = str(existing.get("invite_token") or "")

    try:
        server_data = _fetch_server_join_config(brain_url, owner_email, invite_token)
    except (httpx.HTTPError, LookupError, ValueError, TypeError) as exc:
        payload = fail(
            f"Failed to sync from {brain_url}/api/v1/me/: {exc}",
            code="sync_failed",
            command="team sync",
            workspace=str(root),
        )
        if getattr(args, "json", False):
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    updated: dict[str, Any] = {
        **existing,
        "task_id": server_data["task_id"],
        "owner": server_data["owner"],
        "project_id": server_data["project_id"],
        "allowed_paths": server_data["allowed_paths"],
        "role": server_data["role"],
        "brain_contract_version": server_data["brain_contract_version"],
    }
    _write_config_atomic(config_path, updated)

    if getattr(args, "json", False):
        print_json(
            ok(
                {**updated, "config_path": str(config_path)},
                command="team sync",
                workspace=str(root),
            )
        )
        return ExitCode.OK

    print(f"Synced team config: {config_path}")
    print(f"task_id: {updated['task_id']}")
    print("allowed_paths:")
    if updated["allowed_paths"]:
        for pattern in updated["allowed_paths"]:
            print(f"- {pattern}")
    else:
        print("- (none)")
    return ExitCode.OK


def _run_connect(args: argparse.Namespace) -> int:
    root = start_for(args)
    editor = str(getattr(args, "editor", "all"))
    result = write_team_mcp_config(root, [editor])
    if getattr(args, "json", False):
        print_json(ok(result, command="team connect", workspace=str(root)))
        return ExitCode.OK

    for path in result["written"]:
        _safe_print(f"🔌 Wrote MCP config: {path}")
    for skipped in result["skipped"]:
        print(f"skipped {skipped}", file=sys.stderr)
    print(f"Note: cwd MUST be the project root ({root}) for boundary checks to locate .lore/team/member_config.yaml.")
    return ExitCode.OK
