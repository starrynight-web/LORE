"""Supervised Cloudflare Named Tunnel manager for LORE's MCP HTTPS endpoint.

Design goals:
- Manage `cloudflared` for a named, authenticated Cloudflare Tunnel (never an
  unauthenticated quick tunnel in production).
- Keep all tokens and secrets strictly out of CLI arguments, logs, health responses,
  and diagnostic files (`TUNNEL_TOKEN` is passed via process environment only).
- Prevent duplicate processes using PID files + OS-level process inspection.
- Redact any token/credential patterns before writing `cloudflared` output to logs.
- Support bounded automatic supervision/restart on unexpected termination, DNS /
  TLS / internet-loss / public HTTPS health checks, and clean shutdown.
- Always preserve the local MCP HTTP endpoint when public HTTPS is not configured
  or temporarily unavailable.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_RUNTIME_DIR = BACKEND_DIR / "logs" / "mcp_tunnel"

_TRUE_VALUES = {"1", "true", "yes", "on"}
_FALSE_VALUES = {"0", "false", "no", "off"}

_SECRET_PATTERNS = [
    re.compile(r"(eyJ[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]*)"),
    re.compile(r"(--token(?:=|\s+))([^\s]+)", re.IGNORECASE),
    re.compile(r"(TUNNEL_TOKEN=)([^\s]+)", re.IGNORECASE),
    re.compile(r"(Bearer\s+)([^\s]+)", re.IGNORECASE),
    re.compile(r"(X-API-Key:\s*)([^\s]+)", re.IGNORECASE),
]

COMMON_CLOUDFLARED_PATHS = [
    r"C:\Program Files (x86)\cloudflared\cloudflared.exe",
    r"C:\Program Files\cloudflared\cloudflared.exe",
    "/usr/local/bin/cloudflared",
    "/usr/bin/cloudflared",
]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_bool(value: Optional[str], default: bool = False) -> bool:
    if value is None:
        return default
    norm = str(value).strip().lower()
    if norm in _TRUE_VALUES:
        return True
    if norm in _FALSE_VALUES:
        return False
    return default


def _parse_int(value: Optional[str], default: int, minimum: int = 0) -> int:
    if value is None or not str(value).strip():
        return default
    try:
        return max(minimum, int(str(value).strip()))
    except ValueError:
        return default


def redact_secrets(text: str, extra_secrets: Optional[List[str]] = None) -> str:
    """Redact tunnel tokens, JWTs, bearer headers, and explicit secret values."""
    if not text:
        return ""
    cleaned = text
    for secret in extra_secrets or []:
        if secret and len(secret) >= 6:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    for pattern in _SECRET_PATTERNS:
        if pattern.groups >= 2:
            cleaned = pattern.sub(r"\1[REDACTED]", cleaned)
        else:
            cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned


@dataclass
class TunnelConfig:
    public_enabled: bool
    public_hostname: str
    cloudflared_path: str
    tunnel_token: str
    tunnel_name: str
    config_path: str
    local_host: str
    local_port: int
    max_restarts: int
    restart_backoff_seconds: float
    health_timeout_seconds: float
    mcp_api_token: str
    runtime_dir: Path

    @property
    def local_base_url(self) -> str:
        host = self.local_host
        if host in ("0.0.0.0", "::", ""):
            host = "127.0.0.1"
        return f"http://{host}:{self.local_port}"

    @property
    def local_health_url(self) -> str:
        return f"{self.local_base_url}/health"

    @property
    def public_base_url(self) -> str:
        hostname = self.public_hostname.strip()
        if not hostname:
            return ""
        if hostname.startswith("https://"):
            return hostname.rstrip("/")
        if hostname.startswith("http://"):
            return "https://" + hostname[len("http://") :].rstrip("/")
        return f"https://{hostname.strip('/')}"

    @property
    def public_mcp_url(self) -> str:
        base = self.public_base_url
        return f"{base}/mcp" if base else ""

    @property
    def public_health_url(self) -> str:
        base = self.public_base_url
        return f"{base}/health" if base else ""

    @property
    def pid_file(self) -> Path:
        return self.runtime_dir / "cloudflared.pid"

    @property
    def supervisor_pid_file(self) -> Path:
        return self.runtime_dir / "supervisor.pid"

    @property
    def state_file(self) -> Path:
        return self.runtime_dir / "tunnel_state.json"

    @property
    def log_file(self) -> Path:
        return self.runtime_dir / "cloudflared.log"

    @property
    def stop_flag_file(self) -> Path:
        return self.runtime_dir / "stop.requested"


def resolve_cloudflared_binary(configured_path: str = "") -> str:
    """Resolve `cloudflared` executable path from env override, PATH, or standard install dirs."""
    candidates: List[str] = []
    if configured_path:
        candidates.append(configured_path.strip().strip('"'))
    which_hit = shutil.which("cloudflared")
    if which_hit:
        candidates.append(which_hit)
    candidates.extend(COMMON_CLOUDFLARED_PATHS)
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return ""


def load_tunnel_config(environ: Optional[Dict[str, str]] = None, runtime_dir: Optional[Path] = None) -> TunnelConfig:
    env = os.environ if environ is None else environ
    configured_cf = env.get("CLOUDFLARED_PATH", "").strip()
    resolved_cf = resolve_cloudflared_binary(configured_cf)
    hostname = env.get("LORE_MCP_PUBLIC_HOSTNAME", "").strip()
    token = env.get("CLOUDFLARE_TUNNEL_TOKEN", "").strip()
    tunnel_name = env.get("CLOUDFLARE_TUNNEL_NAME", "").strip()
    config_path = env.get("CLOUDFLARE_CONFIG_PATH", "").strip()

    # If hostname + credential exist and LORE_MCP_PUBLIC_ENABLED wasn't explicitly disabled,
    # treat public mode as requested only when LORE_MCP_PUBLIC_ENABLED is explicitly true
    # OR both hostname and credentials were explicitly provided.
    raw_enabled = env.get("LORE_MCP_PUBLIC_ENABLED")
    if raw_enabled is not None and raw_enabled.strip() != "":
        public_enabled = _parse_bool(raw_enabled, default=False)
    else:
        public_enabled = bool(hostname and (token or (tunnel_name and config_path)))

    local_host = env.get("LORE_MCP_LOCAL_HOST", "127.0.0.1").strip() or "127.0.0.1"
    local_port = _parse_int(env.get("LORE_MCP_LOCAL_PORT", env.get("MCP_PORT")), default=8001, minimum=1)
    max_restarts = _parse_int(env.get("LORE_MCP_MAX_RESTARTS"), default=5, minimum=0)
    try:
        backoff = max(0.2, float(env.get("LORE_MCP_RESTART_BACKOFF_SECONDS", "2.0")))
    except ValueError:
        backoff = 2.0
    try:
        health_timeout = max(1.0, float(env.get("LORE_MCP_HEALTH_TIMEOUT_SECONDS", "5.0")))
    except ValueError:
        health_timeout = 5.0

    # Support primary or comma-separated tokens for verification probes without printing them.
    api_token = env.get("LORE_MCP_API_TOKEN", "").strip()
    if not api_token:
        multi = env.get("LORE_MCP_API_TOKENS", "").strip()
        if multi:
            api_token = multi.split(",")[0].strip()

    rdir = Path(runtime_dir or env.get("LORE_MCP_RUNTIME_DIR") or DEFAULT_RUNTIME_DIR)
    return TunnelConfig(
        public_enabled=public_enabled,
        public_hostname=hostname,
        cloudflared_path=resolved_cf,
        tunnel_token=token,
        tunnel_name=tunnel_name,
        config_path=config_path,
        local_host=local_host,
        local_port=local_port,
        max_restarts=max_restarts,
        restart_backoff_seconds=backoff,
        health_timeout_seconds=health_timeout,
        mcp_api_token=api_token,
        runtime_dir=rdir,
    )


def validate_public_configuration(cfg: TunnelConfig) -> Tuple[bool, str, str]:
    """Check whether named Cloudflare Tunnel configuration is valid and complete.

    Returns (is_configured, reason_code, detail).
    Rejects quick tunnels (`trycloudflare.com`) and incomplete credentials.
    """
    if not cfg.public_enabled:
        return False, "not_configured", "Public MCP tunnel disabled (LORE_MCP_PUBLIC_ENABLED=false)."

    if not cfg.public_hostname:
        return False, "missing_hostname", "LORE_MCP_PUBLIC_HOSTNAME is not configured."

    if "trycloudflare.com" in cfg.public_hostname.lower():
        return (
            False,
            "quick_tunnel_rejected",
            "Quick tunnels (trycloudflare.com) are disallowed; configure a named Cloudflare Tunnel hostname.",
        )

    has_token = bool(cfg.tunnel_token)
    has_named_config = bool(cfg.tunnel_name and cfg.config_path and os.path.isfile(cfg.config_path))
    if not has_token and not has_named_config:
        return (
            False,
            "missing_credentials",
            "CLOUDFLARE_TUNNEL_TOKEN (or CLOUDFLARE_TUNNEL_NAME + CLOUDFLARE_CONFIG_PATH) is not configured.",
        )

    if not cfg.cloudflared_path:
        return (
            False,
            "cloudflared_missing",
            "cloudflared executable not found on PATH or standard install paths; set CLOUDFLARED_PATH.",
        )

    return True, "configured", f"Named tunnel configured for {cfg.public_hostname}"


def is_pid_running(pid: Optional[int]) -> bool:
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        try:
            proc = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            out = (proc.stdout or "").strip()
            return bool(out and "No tasks are running" not in out and f'"{pid}"' in out)
        except Exception:
            pass
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _read_pid_file(path: Path) -> Optional[int]:
    try:
        raw = path.read_text(encoding="utf-8").strip()
        return int(raw) if raw else None
    except Exception:
        return None


def _write_pid_file(path: Path, pid: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(pid), encoding="utf-8")


def _remove_file_quiet(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError:
        pass


def terminate_pid(pid: int, timeout: float = 5.0) -> bool:
    """Terminate a process tree cleanly, escalating to force kill if needed."""
    if not is_pid_running(pid):
        return True
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not is_pid_running(pid):
                return True
            time.sleep(0.2)
        subprocess.run(
            ["taskkill", "/F", "/PID", str(pid), "/T"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return not is_pid_running(pid)

    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return True
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not is_pid_running(pid):
            return True
        time.sleep(0.2)
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        return True
    return not is_pid_running(pid)


def find_existing_cloudflared_pids(hostname: str = "") -> List[int]:
    """Detect already-running cloudflared tunnel processes on this host."""
    pids: List[int] = []
    if os.name == "nt":
        ps_cmd = (
            "Get-CimInstance Win32_Process -Filter \"Name = 'cloudflared.exe'\" "
            "| Select-Object ProcessId, CommandLine | ConvertTo-Json -Compress"
        )
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            raw = (proc.stdout or "").strip()
            if not raw:
                return []
            parsed = json.loads(raw)
            rows = parsed if isinstance(parsed, list) else [parsed]
            for row in rows:
                if not isinstance(row, dict):
                    continue
                pid = row.get("ProcessId")
                cmd = str(row.get("CommandLine") or "")
                if pid and ("tunnel" in cmd.lower() or not cmd):
                    if not hostname or hostname.lower() in cmd.lower() or "run" in cmd.lower():
                        pids.append(int(pid))
            return pids
        except Exception:
            return []
    try:
        proc = subprocess.run(["pgrep", "-f", "cloudflared"], capture_output=True, text=True, timeout=5, check=False)
        for line in (proc.stdout or "").splitlines():
            line = line.strip()
            if line.isdigit():
                pids.append(int(line))
    except Exception:
        pass
    return pids


def _http_json_request(
    url: str,
    *,
    method: str = "GET",
    payload: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 5.0,
) -> Tuple[int, Dict[str, Any], str]:
    body_bytes = json.dumps(payload).encode("utf-8") if payload is not None else None
    req_headers = {"Accept": "application/json", "User-Agent": "LORE-Tunnel-Check/1.0"}
    if payload is not None:
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body_bytes, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return status, json.loads(raw), raw
            except json.JSONDecodeError:
                return status, {}, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        try:
            return exc.code, json.loads(raw), raw
        except Exception:
            return exc.code, {}, raw
    except Exception as exc:
        return 0, {}, str(exc)


def check_local_mcp_health(cfg: TunnelConfig) -> Dict[str, Any]:
    status, data, raw = _http_json_request(cfg.local_health_url, timeout=cfg.health_timeout_seconds)
    ok = status == 200 and data.get("status") in ("ok", "healthy", "ready", None)
    return {
        "ok": ok,
        "http_status": status,
        "url": cfg.local_health_url,
        "payload": data if ok else None,
        "error": "" if ok else redact_secrets(raw or f"HTTP {status}", [cfg.tunnel_token, cfg.mcp_api_token]),
    }


def check_dns_resolution(hostname: str) -> Dict[str, Any]:
    clean_host = hostname.replace("https://", "").replace("http://", "").split("/")[0].split(":")[0].strip()
    if not clean_host:
        return {"ok": False, "hostname": clean_host, "addresses": [], "error": "Empty hostname"}
    try:
        infos = socket.getaddrinfo(clean_host, 443, type=socket.SOCK_STREAM)
        addrs = sorted({info[4][0] for info in infos if info and info[4]})
        return {"ok": bool(addrs), "hostname": clean_host, "addresses": addrs, "error": ""}
    except OSError as exc:
        return {"ok": False, "hostname": clean_host, "addresses": [], "error": str(exc)}


def verify_public_mcp_endpoint(cfg: TunnelConfig) -> Dict[str, Any]:
    """Verify DNS resolution, public `/health` TLS reachability, and MCP initialize/tools/list."""
    if not cfg.public_hostname:
        return {"ok": False, "stage": "config", "error": "Public hostname not configured"}

    dns = check_dns_resolution(cfg.public_hostname)
    if not dns["ok"]:
        return {
            "ok": False,
            "stage": "dns",
            "dns": dns,
            "error": f"DNS resolution failed for {dns['hostname']}: {dns['error']}",
        }

    health_status, health_data, health_raw = _http_json_request(
        cfg.public_health_url,
        timeout=cfg.health_timeout_seconds,
    )
    if health_status != 200:
        return {
            "ok": False,
            "stage": "health",
            "dns": dns,
            "health_http_status": health_status,
            "error": redact_secrets(
                health_raw or f"Public health returned HTTP {health_status}",
                [cfg.tunnel_token, cfg.mcp_api_token],
            ),
        }

    mcp_headers: Dict[str, str] = {}
    if cfg.mcp_api_token:
        mcp_headers["Authorization"] = f"Bearer {cfg.mcp_api_token}"

    init_status, init_data, init_raw = _http_json_request(
        cfg.public_mcp_url,
        method="POST",
        payload={
            "jsonrpc": "2.0",
            "id": "lore-tunnel-init",
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "clientInfo": {"name": "lore-tunnel-verifier", "version": "1.0"},
                "capabilities": {},
            },
        },
        headers=mcp_headers,
        timeout=cfg.health_timeout_seconds,
    )
    if init_status != 200 or "error" in init_data or not init_data.get("result"):
        return {
            "ok": False,
            "stage": "mcp_initialize",
            "dns": dns,
            "health": health_data,
            "mcp_http_status": init_status,
            "error": redact_secrets(
                init_raw or f"MCP initialize returned HTTP {init_status}",
                [cfg.tunnel_token, cfg.mcp_api_token],
            ),
        }

    tools_status, tools_data, tools_raw = _http_json_request(
        cfg.public_mcp_url,
        method="POST",
        payload={"jsonrpc": "2.0", "id": "lore-tunnel-tools", "method": "tools/list", "params": {}},
        headers=mcp_headers,
        timeout=cfg.health_timeout_seconds,
    )
    tools = (tools_data.get("result") or {}).get("tools") or []
    if tools_status != 200 or "error" in tools_data or not tools:
        return {
            "ok": False,
            "stage": "mcp_tools_list",
            "dns": dns,
            "health": health_data,
            "mcp_http_status": tools_status,
            "error": redact_secrets(
                tools_raw or f"MCP tools/list returned HTTP {tools_status}",
                [cfg.tunnel_token, cfg.mcp_api_token],
            ),
        }

    return {
        "ok": True,
        "stage": "ready",
        "dns": dns,
        "health_http_status": health_status,
        "health": health_data,
        "protocol_version": (init_data.get("result") or {}).get("protocolVersion"),
        "tools_count": len(tools),
        "public_mcp_url": cfg.public_mcp_url,
        "error": "",
    }


def _build_cloudflared_command(cfg: TunnelConfig) -> Tuple[List[str], Dict[str, str]]:
    """Build `cloudflared` command line and child environment without placing tokens in argv."""
    child_env = os.environ.copy()
    cmd = [cfg.cloudflared_path, "tunnel", "--no-autoupdate"]
    if cfg.tunnel_token:
        # TUNNEL_TOKEN is read natively by `cloudflared tunnel run` so secrets stay out of argv.
        child_env["TUNNEL_TOKEN"] = cfg.tunnel_token
        cmd.extend(["run"])
    else:
        cmd.extend(["--config", cfg.config_path, "run", cfg.tunnel_name])
    return cmd, child_env


def _append_redacted_log(log_file: Path, line: str, secrets_to_mask: List[str]) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    safe = redact_secrets(line.rstrip("\r\n"), secrets_to_mask)
    with open(log_file, "a", encoding="utf-8") as fh:
        fh.write(f"[{_utc_now_iso()}] {safe}\n")


def _save_state(cfg: TunnelConfig, state: Dict[str, Any]) -> None:
    cfg.runtime_dir.mkdir(parents=True, exist_ok=True)
    sanitized = json.loads(
        redact_secrets(json.dumps(state), [cfg.tunnel_token, cfg.mcp_api_token])
    )
    cfg.state_file.write_text(json.dumps(sanitized, indent=2), encoding="utf-8")


def _load_state(cfg: TunnelConfig) -> Dict[str, Any]:
    try:
        return json.loads(cfg.state_file.read_text(encoding="utf-8"))
    except Exception:
        return {}


def spawn_cloudflared_once(cfg: TunnelConfig, *, detach: bool = True) -> subprocess.Popen:
    """Spawn a single `cloudflared` process and stream redacted logs."""
    cmd, child_env = _build_cloudflared_command(cfg)
    cfg.runtime_dir.mkdir(parents=True, exist_ok=True)

    creationflags = 0
    if os.name == "nt" and detach:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    proc = subprocess.Popen(
        cmd,
        env=child_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        creationflags=creationflags,
    )
    _write_pid_file(cfg.pid_file, proc.pid)
    return proc


def supervise_tunnel_loop(cfg: TunnelConfig) -> int:
    """Foreground supervisor loop that monitors `cloudflared` and restarts on failure."""
    configured, reason_code, detail = validate_public_configuration(cfg)
    if not configured:
        _save_state(
            cfg,
            {
                "mcp_local": "READY" if check_local_mcp_health(cfg)["ok"] else "DOWN",
                "mcp_public_https": "NOT_CONFIGURED" if reason_code in ("not_configured", "missing_hostname", "missing_credentials") else "ERROR",
                "reason_code": reason_code,
                "detail": detail,
                "updated_at": _utc_now_iso(),
            },
        )
        return 0 if reason_code in ("not_configured", "missing_hostname", "missing_credentials") else 1

    _remove_file_quiet(cfg.stop_flag_file)
    _write_pid_file(cfg.supervisor_pid_file, os.getpid())
    restarts = 0
    secrets = [cfg.tunnel_token, cfg.mcp_api_token]

    try:
        while not cfg.stop_flag_file.exists():
            proc = spawn_cloudflared_once(cfg, detach=False)
            _append_redacted_log(cfg.log_file, f"Started cloudflared pid={proc.pid} hostname={cfg.public_hostname}", secrets)
            _save_state(
                cfg,
                {
                    "mcp_local": "READY" if check_local_mcp_health(cfg)["ok"] else "UNKNOWN",
                    "mcp_public_https": "STARTING",
                    "public_mcp_url": cfg.public_mcp_url,
                    "cloudflared_pid": proc.pid,
                    "supervisor_pid": os.getpid(),
                    "restart_count": restarts,
                    "updated_at": _utc_now_iso(),
                },
            )

            # Drain output line by line while masking any sensitive tokens.
            if proc.stdout is not None:
                for line in proc.stdout:
                    _append_redacted_log(cfg.log_file, line, secrets)
                    if cfg.stop_flag_file.exists():
                        terminate_pid(proc.pid)
                        break

            exit_code = proc.wait()
            _remove_file_quiet(cfg.pid_file)
            if cfg.stop_flag_file.exists():
                _append_redacted_log(cfg.log_file, "cloudflared stopped cleanly via stop request.", secrets)
                break

            restarts += 1
            _append_redacted_log(
                cfg.log_file,
                f"cloudflared exited unexpectedly with code={exit_code} (restart {restarts}/{cfg.max_restarts})",
                secrets,
            )
            if restarts > cfg.max_restarts:
                _save_state(
                    cfg,
                    {
                        "mcp_local": "READY" if check_local_mcp_health(cfg)["ok"] else "DOWN",
                        "mcp_public_https": "FAILED",
                        "reason_code": "max_restarts_exceeded",
                        "detail": f"cloudflared exited {restarts} times; giving up.",
                        "last_exit_code": exit_code,
                        "restart_count": restarts,
                        "updated_at": _utc_now_iso(),
                    },
                )
                return 1

            time.sleep(min(cfg.restart_backoff_seconds * restarts, 15.0))
    finally:
        _remove_file_quiet(cfg.supervisor_pid_file)
    return 0


def start_tunnel(cfg: TunnelConfig, *, wait_seconds: float = 12.0, supervise: bool = True) -> Dict[str, Any]:
    """Start local health verification + supervised named Cloudflare Tunnel if configured."""
    local_health = check_local_mcp_health(cfg)
    local_status = "READY" if local_health["ok"] else "DOWN"

    configured, reason_code, detail = validate_public_configuration(cfg)
    if not configured:
        state = {
            "mcp_local": local_status,
            "mcp_public_https": "NOT CONFIGURED" if reason_code in ("not_configured", "missing_hostname", "missing_credentials") else "UNAVAILABLE",
            "reason_code": reason_code,
            "detail": detail,
            "local_health": local_health,
            "public_mcp_url": "",
            "updated_at": _utc_now_iso(),
        }
        _save_state(cfg, state)
        return state

    if not local_health["ok"]:
        state = {
            "mcp_local": "DOWN",
            "mcp_public_https": "BLOCKED_LOCAL_MCP_DOWN",
            "reason_code": "local_mcp_unhealthy",
            "detail": f"Local MCP server health check failed at {cfg.local_health_url}: {local_health['error']}",
            "local_health": local_health,
            "public_mcp_url": "",
            "updated_at": _utc_now_iso(),
        }
        _save_state(cfg, state)
        return state

    # Prevent duplicate cloudflared instances.
    recorded_pid = _read_pid_file(cfg.pid_file)
    existing_pids = find_existing_cloudflared_pids(cfg.public_hostname)
    if is_pid_running(recorded_pid) or existing_pids:
        active_pid = recorded_pid if is_pid_running(recorded_pid) else existing_pids[0]
        _write_pid_file(cfg.pid_file, active_pid)
        pub = verify_public_mcp_endpoint(cfg)
        state = {
            "mcp_local": local_status,
            "mcp_public_https": "READY" if pub["ok"] else "DEGRADED",
            "already_running": True,
            "cloudflared_pid": active_pid,
            "public_mcp_url": cfg.public_mcp_url if pub["ok"] else "",
            "public_check": pub,
            "local_health": local_health,
            "updated_at": _utc_now_iso(),
        }
        _save_state(cfg, state)
        return state

    _remove_file_quiet(cfg.stop_flag_file)
    if supervise:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        sup_proc = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "supervise", "--runtime-dir", str(cfg.runtime_dir)],
            env=os.environ.copy(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
        _write_pid_file(cfg.supervisor_pid_file, sup_proc.pid)
    else:
        proc = spawn_cloudflared_once(cfg, detach=True)
        _write_pid_file(cfg.pid_file, proc.pid)

    # Wait briefly for cloudflared + DNS/TLS/MCP health check.
    deadline = time.monotonic() + max(2.0, wait_seconds)
    last_check: Dict[str, Any] = {"ok": False, "stage": "starting", "error": "Tunnel starting"}
    while time.monotonic() < deadline:
        last_check = verify_public_mcp_endpoint(cfg)
        if last_check["ok"]:
            break
        time.sleep(1.0)

    active_pid = _read_pid_file(cfg.pid_file)
    state = {
        "mcp_local": local_status,
        "mcp_public_https": "READY" if last_check["ok"] else "DEGRADED",
        "already_running": False,
        "cloudflared_pid": active_pid,
        "supervisor_pid": _read_pid_file(cfg.supervisor_pid_file),
        "public_mcp_url": cfg.public_mcp_url if last_check["ok"] else "",
        "public_check": last_check,
        "local_health": local_health,
        "updated_at": _utc_now_iso(),
    }
    _save_state(cfg, state)
    return state


def stop_tunnel(cfg: TunnelConfig) -> Dict[str, Any]:
    """Stop supervisor and cloudflared cleanly without leaving orphaned processes."""
    cfg.runtime_dir.mkdir(parents=True, exist_ok=True)
    cfg.stop_flag_file.write_text(_utc_now_iso(), encoding="utf-8")

    stopped_pids: List[int] = []
    for pfile in (cfg.supervisor_pid_file, cfg.pid_file):
        pid = _read_pid_file(pfile)
        if pid and is_pid_running(pid):
            terminate_pid(pid)
            stopped_pids.append(pid)
        _remove_file_quiet(pfile)

    for stray_pid in find_existing_cloudflared_pids(cfg.public_hostname):
        if stray_pid not in stopped_pids:
            terminate_pid(stray_pid)
            stopped_pids.append(stray_pid)

    state = {
        "mcp_local": "READY" if check_local_mcp_health(cfg)["ok"] else "STOPPED",
        "mcp_public_https": "STOPPED",
        "stopped_pids": stopped_pids,
        "updated_at": _utc_now_iso(),
    }
    _save_state(cfg, state)
    return state


def get_status(cfg: TunnelConfig, *, check_public: bool = True) -> Dict[str, Any]:
    local_health = check_local_mcp_health(cfg)
    local_status = "READY" if local_health["ok"] else "DOWN"
    configured, reason_code, detail = validate_public_configuration(cfg)
    saved = _load_state(cfg)
    cf_pid = _read_pid_file(cfg.pid_file)
    sup_pid = _read_pid_file(cfg.supervisor_pid_file)
    running = is_pid_running(cf_pid) or bool(find_existing_cloudflared_pids(cfg.public_hostname))

    if not configured:
        return {
            "mcp_local": local_status,
            "mcp_public_https": "NOT CONFIGURED",
            "reason_code": reason_code,
            "detail": detail,
            "local_health": local_health,
            "cloudflared_running": running,
            "public_mcp_url": "",
        }

    pub = verify_public_mcp_endpoint(cfg) if (check_public and running) else {"ok": False, "stage": "stopped"}
    return {
        "mcp_local": local_status,
        "mcp_public_https": "READY" if pub.get("ok") else ("DEGRADED" if running else "STOPPED"),
        "cloudflared_running": running,
        "cloudflared_pid": cf_pid,
        "supervisor_pid": sup_pid,
        "public_mcp_url": cfg.public_mcp_url if pub.get("ok") else "",
        "public_check": pub,
        "local_health": local_health,
        "last_saved_state": saved,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="LORE Supervised Cloudflare Tunnel Manager")
    parser.add_argument("action", choices=["start", "stop", "status", "healthcheck", "supervise"])
    parser.add_argument("--runtime-dir", default="")
    parser.add_argument("--wait-seconds", type=float, default=12.0)
    parser.add_argument("--no-supervise", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    cfg = load_tunnel_config(runtime_dir=Path(args.runtime_dir) if args.runtime_dir else None)

    if args.action == "supervise":
        return supervise_tunnel_loop(cfg)
    if args.action == "start":
        result = start_tunnel(cfg, wait_seconds=args.wait_seconds, supervise=not args.no_supervise)
    elif args.action == "stop":
        result = stop_tunnel(cfg)
    elif args.action == "healthcheck":
        local = check_local_mcp_health(cfg)
        configured, reason_code, detail = validate_public_configuration(cfg)
        pub = verify_public_mcp_endpoint(cfg) if configured else {"ok": False, "reason_code": reason_code, "detail": detail}
        result = {
            "mcp_local": "READY" if local["ok"] else "DOWN",
            "mcp_public_https": "READY" if pub.get("ok") else ("NOT CONFIGURED" if not configured else "DEGRADED"),
            "local_health": local,
            "public_check": pub,
        }
    else:
        result = get_status(cfg, check_public=True)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"MCP LOCAL: {result.get('mcp_local', 'UNKNOWN')}")
        pub_status = result.get("mcp_public_https", "UNKNOWN")
        pub_url = result.get("public_mcp_url", "")
        if pub_url:
            print(f"MCP PUBLIC HTTPS: {pub_status} ({pub_url})")
        else:
            detail = result.get("detail") or (result.get("public_check") or {}).get("error") or ""
            print(f"MCP PUBLIC HTTPS: {pub_status}" + (f" - {detail}" if detail else ""))

    if args.action in ("start", "healthcheck") and result.get("mcp_local") != "READY":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
