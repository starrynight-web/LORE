"""LORE Connect Local Agent — Zero-Configuration Outbound MCP Relay Client.

Runs alongside local LORE Enterprise, maintains installation identity and OS-protected
credentials, establishes an outbound authenticated WebSocket connection to LORE Connect Cloud,
verifies local MCP and public HTTPS readiness truthfully, and forwards only allowlisted
MCP protocol paths to localhost without opening any inbound firewall ports.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
import platform
import random
import secrets
import signal
import ssl
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
import websockets
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .credentials import SecretStore, default_connect_runtime_dir, generate_installation_identity


logger = logging.getLogger("lore_connect_agent")

ALLOWED_LOCAL_PATHS = {"/mcp", "/sse", "/health", "/healthz", "/"}
DEFAULT_CLOUD_URL = "https://connect.lore.dev"


def _utc_iso(ts: Optional[float] = None) -> str:
    return datetime.fromtimestamp(ts or time.time(), tz=timezone.utc).isoformat()


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _generate_ed25519() -> Tuple[str, str]:
    priv = Ed25519PrivateKey.generate()
    pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    pub_raw = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return pem, _b64u(pub_raw)


def _sign_ed25519(priv_pem: str, payload: bytes) -> str:
    priv = serialization.load_pem_private_key(priv_pem.encode("utf-8"), password=None)
    if not isinstance(priv, Ed25519PrivateKey):
        raise ValueError("Expected Ed25519 private key")
    return _b64u(priv.sign(payload))


def resolve_remote_mcp_mode(environ: Optional[Dict[str, str]] = None) -> str:
    env = os.environ if environ is None else environ
    explicit = (env.get("LORE_REMOTE_MCP_MODE") or "").strip().lower()
    if explicit in ("lore_connect", "cloudflare_tunnel", "local_only"):
        return explicit
    cf_enabled = (env.get("LORE_MCP_PUBLIC_ENABLED") or "").strip().lower() in ("1", "true", "yes")
    cf_token = (env.get("CLOUDFLARE_TUNNEL_TOKEN") or "").strip()
    if cf_enabled and cf_token:
        return "cloudflare_tunnel"
    connect_enabled = (env.get("LORE_CONNECT_ENABLED") or "True").strip().lower() in ("1", "true", "yes")
    if connect_enabled:
        return "lore_connect"
    return "local_only"


@dataclass
class AgentConfig:
    mode: str
    cloud_url: str
    local_host: str
    local_port: int
    runtime_dir: Path
    ca_bundle: str = ""
    use_path_routing: bool = False
    verify_public_on_connect: bool = True
    max_inflight: int = 32
    request_timeout: float = 55.0

    @classmethod
    def from_env(
        cls,
        environ: Optional[Dict[str, str]] = None,
        runtime_dir: Optional[Path] = None,
    ) -> "AgentConfig":
        env = os.environ if environ is None else environ
        rdir = Path(runtime_dir) if runtime_dir else default_connect_runtime_dir()
        cloud_url = (env.get("LORE_CONNECT_CLOUD_URL") or DEFAULT_CLOUD_URL).strip().rstrip("/")
        local_host = (env.get("LORE_MCP_LOCAL_HOST") or "127.0.0.1").strip() or "127.0.0.1"
        if local_host in ("0.0.0.0", "::"):
            local_host = "127.0.0.1"
        try:
            local_port = max(1, int(env.get("LORE_MCP_LOCAL_PORT", env.get("MCP_PORT", "8001"))))
        except ValueError:
            local_port = 8001
        return cls(
            mode=resolve_remote_mcp_mode(env),
            cloud_url=cloud_url,
            local_host=local_host,
            local_port=local_port,
            runtime_dir=rdir,
            ca_bundle=(env.get("LORE_CONNECT_CA_BUNDLE") or "").strip(),
            use_path_routing=(env.get("LORE_CONNECT_USE_PATH_ROUTING") or "").strip().lower() in ("1", "true", "yes"),
            verify_public_on_connect=(env.get("LORE_CONNECT_VERIFY_PUBLIC") or "True").strip().lower() in ("1", "true", "yes"),
        )

    @property
    def local_base_url(self) -> str:
        return f"http://{self.local_host}:{self.local_port}"

    @property
    def state_file(self) -> Path:
        return self.runtime_dir / "state.json"

    @property
    def pid_file(self) -> Path:
        return self.runtime_dir / "agent.pid"

    @property
    def stop_file(self) -> Path:
        return self.runtime_dir / "stop.requested"


class LoreConnectAgent:
    """Persistent outbound WebSocket relay client with zero-config enrollment & recovery."""

    def __init__(self, config: Optional[AgentConfig] = None) -> None:
        self.config = config or AgentConfig.from_env()
        self.config.runtime_dir.mkdir(parents=True, exist_ok=True)
        self.secrets = SecretStore(self.config.runtime_dir)
        self._stop_event = asyncio.Event()
        self._ws: Any = None
        self._state: Dict[str, Any] = self._load_initial_state()
        self._ssl_ctx: Optional[ssl.SSLContext] = self._build_ssl_context()

    def _build_ssl_context(self) -> Optional[ssl.SSLContext]:
        if self.config.ca_bundle and os.path.isfile(self.config.ca_bundle):
            return ssl.create_default_context(cafile=self.config.ca_bundle)
        return None

    def _httpx_verify(self) -> Any:
        return self._ssl_ctx if self._ssl_ctx is not None else True

    def _load_initial_state(self) -> Dict[str, Any]:
        creds = self.secrets.load()
        state: Dict[str, Any] = {
            "mode": self.config.mode,
            "status": "REVOKED" if creds.get("revoked") else ("LOCAL_READY" if self.config.mode == "local_only" else "ENROLLMENT_REQUIRED"),
            "local_mcp_status": "UNKNOWN",
            "cloud_relay_status": "DISCONNECTED",
            "installation_id": creds.get("installation_id") or "",
            "public_mcp_url": creds.get("public_mcp_url") or "",
            "public_base_url": creds.get("public_base_url") or "",
            "cloud_relay_url": self.config.cloud_url,
            "auth_status": "REVOKED" if creds.get("revoked") else ("ENROLLED" if creds.get("relay_refresh_token") else "UNENROLLED"),
            "secret_backend": self.secrets.backend_name,
            "last_connected_at": None,
            "last_probe_at": None,
            "last_error": "",
            "reconnect_attempts": 0,
            "connected_clients": [],
            "pending_consents": {},
            "updated_at": _utc_iso(),
        }
        if self.config.state_file.exists():
            try:
                disk = json.loads(self.config.state_file.read_text(encoding="utf-8"))
                if isinstance(disk, dict):
                    state.update({k: v for k, v in disk.items() if k in state})
            except Exception:
                pass
        state["mode"] = self.config.mode
        state["cloud_relay_url"] = self.config.cloud_url
        if creds.get("installation_id"):
            state["installation_id"] = creds["installation_id"]
        if creds.get("revoked"):
            state["status"] = "REVOKED"
            state["auth_status"] = "REVOKED"
        self._persist_state(state)
        return state

    def _persist_state(self, state: Optional[Dict[str, Any]] = None) -> None:
        target = state if state is not None else self._state
        target["updated_at"] = _utc_iso()
        tmp = self.config.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(target, indent=2), encoding="utf-8")
        tmp.replace(self.config.state_file)

    def get_state(self) -> Dict[str, Any]:
        return dict(self._state)

    def _ensure_identity(self) -> Dict[str, Any]:
        creds = self.secrets.load()
        changed = False
        if not creds.get("installation_id"):
            creds["installation_id"] = generate_installation_identity()
            changed = True
        if not creds.get("private_key_pem") or not creds.get("public_key_b64"):
            pem, pub_b64 = _generate_ed25519()
            creds["private_key_pem"] = pem
            creds["public_key_b64"] = pub_b64
            changed = True
        if not creds.get("local_proof_secret"):
            creds["local_proof_secret"] = secrets.token_urlsafe(32)
            changed = True
        if changed:
            self.secrets.save(creds)
            self._state["installation_id"] = creds["installation_id"]
            self._persist_state()
        return creds

    async def probe_local_mcp(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                r = await client.get(f"{self.config.local_base_url}/health")
                if r.status_code == 200 and (r.json() or {}).get("status") in ("ready", "ok", "healthy"):
                    self._state["local_mcp_status"] = "READY"
                    self._state["last_probe_at"] = _utc_iso()
                    self._persist_state()
                    return True
        except Exception as exc:
            self._state["local_mcp_status"] = "DOWN"
            self._state["last_error"] = f"Local MCP check failed: {exc}"
            self._persist_state()
            return False
        self._state["local_mcp_status"] = "DOWN"
        self._persist_state()
        return False

    async def ensure_enrolled(self, force_re_enroll: bool = False) -> Dict[str, Any]:
        creds = self._ensure_identity()
        if creds.get("revoked") and not force_re_enroll:
            self._state["status"] = "REVOKED"
            self._state["auth_status"] = "REVOKED"
            self._persist_state()
            raise PermissionError("Installation has been revoked locally")

        if force_re_enroll and creds.get("revoked"):
            creds["installation_id"] = generate_installation_identity()
            pem, pub_b64 = _generate_ed25519()
            creds["private_key_pem"] = pem
            creds["public_key_b64"] = pub_b64
            creds.pop("revoked", None)
            creds.pop("relay_access_token", None)
            creds.pop("relay_refresh_token", None)
            self.secrets.save(creds)

        inst_id = creds["installation_id"]
        now = time.time()
        if (
            not force_re_enroll
            and creds.get("relay_access_token")
            and float(creds.get("relay_token_expires_at") or 0) > now + 60
        ):
            return creds

        async with httpx.AsyncClient(timeout=10.0, verify=self._httpx_verify()) as client:
            if not force_re_enroll and creds.get("relay_refresh_token"):
                rt = creds["relay_refresh_token"]
                sig = _sign_ed25519(creds["private_key_pem"], rt.encode("utf-8"))
                rr = await client.post(
                    f"{self.config.cloud_url}/api/v1/connect/token/refresh",
                    json={"installation_id": inst_id, "refresh_token": rt, "signature_b64": sig},
                )
                if rr.status_code == 200:
                    data = rr.json()
                    creds["relay_access_token"] = data["access_token"]
                    creds["relay_refresh_token"] = data["refresh_token"]
                    creds["relay_token_expires_at"] = now + float(data.get("expires_in") or 900)
                    if data.get("jwks"):
                        creds["jwks"] = data["jwks"]
                    self.secrets.save(creds)
                    self._state["auth_status"] = "ENROLLED"
                    self._persist_state()
                    return creds
                if rr.status_code == 403:
                    creds["revoked"] = True
                    self.secrets.save(creds)
                    self._state["status"] = "REVOKED"
                    self._state["auth_status"] = "REVOKED"
                    self._persist_state()
                    raise PermissionError("Installation was revoked on LORE Connect Cloud")

            # Challenge-response zero-config enrollment with Ed25519 proof-of-possession
            self._state["status"] = "CONNECTING"
            self._persist_state()
            cr = await client.post(f"{self.config.cloud_url}/api/v1/connect/challenge")
            cr.raise_for_status()
            chg = cr.json()
            proof = f"{inst_id}:{chg['challenge_id']}:{chg['challenge']}".encode("utf-8")
            sig = _sign_ed25519(creds["private_key_pem"], proof)

            er = await client.post(
                f"{self.config.cloud_url}/api/v1/connect/enroll",
                json={
                    "installation_id": inst_id,
                    "public_key_b64": creds["public_key_b64"],
                    "challenge_id": chg["challenge_id"],
                    "challenge": chg["challenge"],
                    "signature_b64": sig,
                    "device_name": platform.node()[:100],
                    "os_platform": f"{platform.system()}-{platform.release()}"[:60],
                    "lore_version": "2.1.0",
                },
            )
            if er.status_code == 403:
                creds["revoked"] = True
                self.secrets.save(creds)
                self._state["status"] = "REVOKED"
                self._state["auth_status"] = "REVOKED"
                self._persist_state()
                raise PermissionError(er.text)
            er.raise_for_status()
            edata = er.json()

            public_base = edata["public_base_url"]
            public_mcp = edata["public_mcp_url"]
            if self.config.use_path_routing:
                public_base = f"{self.config.cloud_url}/i/{inst_id}"
                public_mcp = f"{public_base}/mcp"

            creds.update(
                {
                    "relay_access_token": edata["access_token"],
                    "relay_refresh_token": edata["refresh_token"],
                    "relay_token_expires_at": now + float(edata.get("expires_in") or 900),
                    "public_base_url": public_base,
                    "public_mcp_url": public_mcp,
                    "issuer": edata.get("issuer") or self.config.cloud_url,
                    "jwks": edata.get("jwks") or {},
                }
            )
            self.secrets.save(creds)
            self._state["installation_id"] = inst_id
            self._state["public_base_url"] = public_base
            self._state["public_mcp_url"] = public_mcp
            self._state["auth_status"] = "ENROLLED"
            self._state["last_error"] = ""
            self._persist_state()
            return creds

    async def verify_public_readiness(self, creds: Dict[str, Any]) -> None:
        inst_id = creds["installation_id"]
        pub_base = creds.get("public_base_url") or ""
        if not self.config.verify_public_on_connect or not pub_base:
            return
        try:
            async with httpx.AsyncClient(timeout=8.0, verify=self._httpx_verify()) as client:
                # 1. Verify external HTTPS endpoint routes through relay -> local MCP /health
                hr = await client.get(f"{pub_base}/health")
                if hr.status_code != 200 or (hr.json() or {}).get("status") not in ("ready", "ok", "healthy"):
                    self._state["last_error"] = f"Public health probe returned HTTP {hr.status_code}"
                    self._persist_state()
                    return
                self._state["status"] = "PUBLIC_HTTPS_READY"

                # 2. Verify connected clients state & OAuth metadata on relay
                cl_resp = await client.get(
                    f"{self.config.cloud_url}/api/v1/connect/clients",
                    headers={"Authorization": f"Bearer {creds['relay_access_token']}"},
                )
                clients = []
                if cl_resp.status_code == 200:
                    cjson = cl_resp.json()
                    clients = cjson.get("connected_clients") or []
                    self._state["connected_clients"] = clients

                # 3. Verify /mcp enforces fail-closed OAuth 2.1 challenge (401)
                mr = await client.post(
                    f"{pub_base}/mcp",
                    json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                )
                if mr.status_code == 401 and "resource_metadata=" in (mr.headers.get("WWW-Authenticate") or ""):
                    if clients:
                        self._state["status"] = "MCP_READY"
                        self._state["auth_status"] = "AUTHORIZED"
                    else:
                        self._state["status"] = "AUTHORIZATION_REQUIRED"
                        self._state["auth_status"] = "AWAITING_CLIENT_CONSENT"
                self._state["last_probe_at"] = _utc_iso()
                self._state["last_error"] = ""
                self._persist_state()
        except Exception as exc:
            self._state["last_error"] = f"Public verification check pending/failed: {exc}"
            self._persist_state()

    def _build_local_proof(self, secret: str, request_id: str, auth_header: str) -> str:
        ts = str(int(time.time()))
        msg = f"{ts}:{request_id}:{auth_header}".encode("utf-8")
        digest = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
        return f"{ts}.{digest}"

    async def _forward_to_local_mcp(self, frame: Dict[str, Any], creds: Dict[str, Any]) -> Dict[str, Any]:
        req_id = str(frame.get("request_id") or "")
        path = str(frame.get("path") or "/mcp").split("?")[0]
        method = str(frame.get("method") or "POST").upper()

        if path not in ALLOWED_LOCAL_PATHS:
            return {
                "type": "http_response",
                "request_id": req_id,
                "status": 403,
                "headers": {"Content-Type": "application/json"},
                "body_b64": base64.b64encode(
                    json.dumps({"error": "forbidden_path", "error_description": "Path not allowed over LORE Connect"}).encode("utf-8")
                ).decode("ascii"),
            }

        in_headers = frame.get("headers") or {}
        fwd_headers: Dict[str, str] = {}
        for k, v in in_headers.items():
            kl = str(k).lower()
            if kl in ("content-type", "accept", "authorization", "mcp-session-id", "mcp-protocol-version", "origin"):
                fwd_headers[str(k)] = str(v)

        auth_hdr = fwd_headers.get("Authorization", "")
        fwd_headers["X-LORE-Connect-Request-ID"] = req_id
        fwd_headers["X-LORE-Connect-Local-Proof"] = self._build_local_proof(creds["local_proof_secret"], req_id, auth_hdr)
        fwd_headers["X-LORE-Connect-Installation"] = creds["installation_id"]

        body_raw = base64.b64decode(frame.get("body_b64") or "") if frame.get("body_b64") else b""

        try:
            async with httpx.AsyncClient(timeout=self.config.request_timeout) as client:
                r = await client.request(
                    method=method,
                    url=f"{self.config.local_base_url}{path}",
                    headers=fwd_headers,
                    content=body_raw if body_raw else None,
                )
            out_headers = {}
            for hk in ("Content-Type", "Mcp-Session-Id", "Cache-Control", "WWW-Authenticate"):
                if hk in r.headers:
                    out_headers[hk] = r.headers[hk]
            return {
                "type": "http_response",
                "request_id": req_id,
                "status": r.status_code,
                "headers": out_headers,
                "body_b64": base64.b64encode(r.content).decode("ascii") if r.content else "",
            }
        except Exception as exc:
            err_bytes = json.dumps({"error": "local_mcp_unavailable", "error_description": str(exc)}).encode("utf-8")
            return {
                "type": "http_response",
                "request_id": req_id,
                "status": 502,
                "headers": {"Content-Type": "application/json"},
                "body_b64": base64.b64encode(err_bytes).decode("ascii"),
            }

    async def _poll_local_consent_actions(self, ws: Any, creds: Dict[str, Any]) -> None:
        """Consumes locally approved/denied consent actions queued by the Django Dashboard."""
        actions_dir = self.config.runtime_dir / "consent_actions"
        actions_dir.mkdir(parents=True, exist_ok=True)
        for p in sorted(actions_dir.glob("*.json")):
            try:
                payload = json.loads(p.read_text(encoding="utf-8"))
                cid = payload.get("consent_id")
                async with httpx.AsyncClient(timeout=8.0, verify=self._httpx_verify()) as client:
                    res = await client.post(
                        f"{self.config.cloud_url}/oauth/consent/decision",
                        headers={"Authorization": f"Bearer {creds['relay_access_token']}"},
                        json=payload,
                    )
                    if res.status_code in (200, 400):
                        result = res.json()
                        # Write non-secret result alongside consent metadata for UI feedback
                        pending = self._state.get("pending_consents") or {}
                        if cid in pending:
                            pending.pop(cid, None)
                            self._state["pending_consents"] = pending
                        if res.status_code == 200 and payload.get("decision") == "approve":
                            self._state["status"] = "MCP_READY"
                            self._state["auth_status"] = "AUTHORIZED"
                        self._persist_state()
                        p.unlink(missing_ok=True)
            except Exception as exc:
                logger.warning("Failed delivering local consent decision %s: %s", p.name, exc)

    async def run_once(self) -> bool:
        """Connects, authenticates, verifies public HTTPS, and processes frames until disconnect/stop."""
        local_ok = await self.probe_local_mcp()
        if not local_ok:
            self._state["status"] = "OFFLINE"
            self._state["cloud_relay_status"] = "DISCONNECTED"
            self._persist_state()
            return False

        if self.config.mode == "local_only":
            self._state["status"] = "LOCAL_READY"
            self._state["cloud_relay_status"] = "DISABLED_LOCAL_ONLY"
            self._persist_state()
            return True

        creds = await self.ensure_enrolled()
        parsed = urlparse(self.config.cloud_url)
        ws_scheme = "wss" if parsed.scheme == "https" else "ws"
        ws_url = f"{ws_scheme}://{parsed.netloc}/relay/ws"

        self._state["status"] = "CONNECTING"
        self._persist_state()

        sem = asyncio.Semaphore(self.config.max_inflight)
        tasks: set = set()

        ws_kwargs: Dict[str, Any] = {
            "additional_headers": {
                "Authorization": f"Bearer {creds['relay_access_token']}",
                "X-Installation-ID": creds["installation_id"],
            },
            "ping_interval": 20.0,
            "ping_timeout": 15.0,
            "max_size": 3 * 1024 * 1024,
        }
        if ws_scheme == "wss" and self._ssl_ctx is not None:
            ws_kwargs["ssl"] = self._ssl_ctx

        async with websockets.connect(ws_url, **ws_kwargs) as ws:
            self._ws = ws
            self._state["cloud_relay_status"] = "CONNECTED"
            self._state["status"] = "RELAY_CONNECTED"
            self._state["last_connected_at"] = _utc_iso()
            self._state["reconnect_attempts"] = 0
            self._state["last_error"] = ""
            self._persist_state()

            async def _handle_request(fr: Dict[str, Any]) -> None:
                async with sem:
                    resp_frame = await self._forward_to_local_mcp(fr, creds)
                    try:
                        await ws.send(json.dumps(resp_frame))
                    except Exception:
                        pass

            async def _background_maintenance() -> None:
                # Wait briefly so hello_ack clears, then verify end-to-end public HTTPS
                await asyncio.sleep(0.15)
                await self.verify_public_readiness(creds)
                while not self._stop_event.is_set():
                    if self.config.stop_file.exists():
                        self._stop_event.set()
                        break
                    await self._poll_local_consent_actions(ws, creds)
                    await asyncio.sleep(0.5)

            maint_task = asyncio.create_task(_background_maintenance())
            try:
                while not self._stop_event.is_set():
                    try:
                        raw_msg = await asyncio.wait_for(ws.recv(), timeout=1.0)
                    except asyncio.TimeoutError:
                        continue
                    frame = json.loads(raw_msg)
                    ftype = frame.get("type")
                    if ftype == "http_request":
                        t = asyncio.create_task(_handle_request(frame))
                        tasks.add(t)
                        t.add_done_callback(tasks.discard)
                    elif ftype == "oauth_consent_request":
                        pending = dict(self._state.get("pending_consents") or {})
                        pending[str(frame["consent_id"])] = {
                            "consent_id": frame["consent_id"],
                            "client_id": frame.get("client_id", ""),
                            "client_name": frame.get("client_name", "AI Client"),
                            "scopes": frame.get("scopes") or [],
                            "redirect_uri": frame.get("redirect_uri", ""),
                            "expires_at": frame.get("expires_at"),
                            "received_at": _utc_iso(),
                        }
                        self._state["pending_consents"] = pending
                        if self._state.get("status") in ("RELAY_CONNECTED", "PUBLIC_HTTPS_READY", "MCP_READY"):
                            self._state["status"] = "AUTHORIZATION_REQUIRED"
                        self._persist_state()
                    elif ftype == "revoke":
                        creds["revoked"] = True
                        self.secrets.save(creds)
                        self._state["status"] = "REVOKED"
                        self._state["auth_status"] = "REVOKED"
                        self._state["cloud_relay_status"] = "REVOKED"
                        self._persist_state()
                        self._stop_event.set()
                        break
            finally:
                maint_task.cancel()
                for t in list(tasks):
                    t.cancel()
                self._ws = None
        return True

    async def run_forever(self) -> None:
        self.config.stop_file.unlink(missing_ok=True)
        self.config.pid_file.write_text(str(os.getpid()), encoding="utf-8")
        backoff = 1.0
        try:
            while not self._stop_event.is_set():
                if self.config.stop_file.exists():
                    break
                try:
                    await self.run_once()
                    if self.config.mode == "local_only":
                        await asyncio.sleep(2.0)
                        continue
                except PermissionError as exc:
                    self._state["status"] = "REVOKED"
                    self._state["last_error"] = str(exc)
                    self._persist_state()
                    break
                except Exception as exc:
                    if self._state.get("status") != "REVOKED":
                        self._state["cloud_relay_status"] = "DISCONNECTED"
                        self._state["reconnect_attempts"] = int(self._state.get("reconnect_attempts") or 0) + 1
                        self._state["status"] = "RECONNECTING" if self._state["reconnect_attempts"] <= 3 else "OFFLINE"
                        self._state["last_error"] = str(exc)
                        self._persist_state()
                if self._stop_event.is_set() or self.config.stop_file.exists():
                    break
                jitter = random.uniform(0.0, 0.5)
                await asyncio.sleep(min(30.0, backoff + jitter))
                backoff = min(30.0, backoff * 2.0)
        finally:
            self._state["cloud_relay_status"] = "DISCONNECTED"
            if self._state.get("status") not in ("REVOKED", "LOCAL_READY"):
                self._state["status"] = "OFFLINE"
            self._persist_state()
            self.config.pid_file.unlink(missing_ok=True)

    def stop(self) -> None:
        self._stop_event.set()
        self.config.stop_file.write_text("stop", encoding="utf-8")

    async def revoke_remote(self) -> Dict[str, Any]:
        creds = self.secrets.load()
        inst_id = creds.get("installation_id")
        if not inst_id:
            return {"status": "not_enrolled"}
        sig = _sign_ed25519(creds["private_key_pem"], f"revoke:{inst_id}".encode("utf-8"))
        try:
            async with httpx.AsyncClient(timeout=8.0, verify=self._httpx_verify()) as client:
                r = await client.post(
                    f"{self.config.cloud_url}/api/v1/connect/revoke",
                    json={"installation_id": inst_id, "signature_b64": sig},
                )
                resp_data = r.json() if r.content else {}
        except Exception as exc:
            resp_data = {"error": str(exc)}
        creds["revoked"] = True
        self.secrets.save(creds)
        self._state["status"] = "REVOKED"
        self._state["auth_status"] = "REVOKED"
        self._state["cloud_relay_status"] = "REVOKED"
        self._state["connected_clients"] = []
        self._state["pending_consents"] = {}
        self._persist_state()
        self.stop()
        return {"installation_id": inst_id, "status": "revoked", "remote": resp_data}


def approve_or_deny_consent_via_cloud(
    *,
    runtime_dir: Optional[Path] = None,
    cloud_url: Optional[str] = None,
    consent_id: str,
    decision: str,
    user_id: str = "",
    username: str = "",
    organization_id: str = "",
    workspace_id: str = "",
    user_role: str = "member",
    allowed_tools: Optional[List[str]] = None,
    scopes: Optional[List[str]] = None,
    ca_bundle: str = "",
) -> Dict[str, Any]:
    """Submits signed OAuth consent decision using local installation's relay credential."""
    cfg = AgentConfig.from_env(runtime_dir=runtime_dir)
    if cloud_url:
        cfg.cloud_url = cloud_url.rstrip("/")
    if ca_bundle:
        cfg.ca_bundle = ca_bundle
    secrets_store = SecretStore(cfg.runtime_dir)
    creds = secrets_store.load()
    token = creds.get("relay_access_token")
    if not token:
        raise PermissionError("Local installation is not enrolled with LORE Connect Cloud")

    payload = {
        "consent_id": consent_id,
        "decision": decision,
        "user_id": user_id,
        "username": username,
        "organization_id": organization_id,
        "workspace_id": workspace_id,
        "user_role": user_role,
        "allowed_tools": allowed_tools or [],
        "scopes": scopes,
    }
    ssl_ctx = ssl.create_default_context(cafile=cfg.ca_bundle) if (cfg.ca_bundle and os.path.isfile(cfg.ca_bundle)) else True
    with httpx.Client(timeout=8.0, verify=ssl_ctx) as client:
        r = client.post(
            f"{cfg.cloud_url}/oauth/consent/decision",
            headers={"Authorization": f"Bearer {token}"},
            json=payload,
        )
        r.raise_for_status()
        out = r.json()

    # Update local non-secret status state
    if cfg.state_file.exists():
        try:
            st = json.loads(cfg.state_file.read_text(encoding="utf-8"))
            pending = st.get("pending_consents") or {}
            pending.pop(consent_id, None)
            st["pending_consents"] = pending
            if decision == "approve":
                st["status"] = "MCP_READY"
                st["auth_status"] = "AUTHORIZED"
            cfg.state_file.write_text(json.dumps(st, indent=2), encoding="utf-8")
        except Exception:
            pass
    return out


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="LORE Connect Local Agent")
    parser.add_argument("action", choices=["run", "status", "stop", "revoke", "enroll"])
    parser.add_argument("--runtime-dir", default="")
    parser.add_argument("--cloud-url", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="[LORE-CONNECT-AGENT] %(levelname)s: %(message)s")
    cfg = AgentConfig.from_env(runtime_dir=Path(args.runtime_dir) if args.runtime_dir else None)
    if args.cloud_url:
        cfg.cloud_url = args.cloud_url.rstrip("/")

    agent = LoreConnectAgent(cfg)

    if args.action == "status":
        asyncio.run(agent.probe_local_mcp())
        st = agent.get_state()
        if args.json:
            print(json.dumps(st, indent=2))
        else:
            print(f"LORE CONNECT STATUS: {st['status']} (Mode: {st['mode']})")
            if st.get("public_mcp_url"):
                print(f"PUBLIC MCP URL: {st['public_mcp_url']}")
        return 0

    if args.action == "stop":
        agent.stop()
        if cfg.pid_file.exists():
            try:
                pid = int(cfg.pid_file.read_text(encoding="utf-8").strip())
                deadline = time.time() + 1.5
                while time.time() < deadline:
                    try:
                        os.kill(pid, 0)
                        time.sleep(0.1)
                    except OSError:
                        break
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass
                cfg.pid_file.unlink(missing_ok=True)
            except Exception:
                pass
        print("LORE Connect stop requested.")
        return 0

    if args.action == "revoke":
        res = asyncio.run(agent.revoke_remote())
        print(json.dumps(res, indent=2))
        return 0

    if args.action == "enroll":
        asyncio.run(agent.ensure_enrolled(force_re_enroll=False))
        print(json.dumps(agent.get_state(), indent=2))
        return 0

    # action == "run"
    def _on_sig(*_a: Any) -> None:
        agent.stop()

    try:
        signal.signal(signal.SIGINT, _on_sig)
        signal.signal(signal.SIGTERM, _on_sig)
    except Exception:
        pass
    asyncio.run(agent.run_forever())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
