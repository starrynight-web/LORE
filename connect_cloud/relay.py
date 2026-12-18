"""LORE Connect Cloud Relay & OAuth 2.1 Authorization Server."""

from __future__ import annotations

import asyncio
import base64
import hmac
import html
import json
import logging
import os
import re
import secrets
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode, urlparse

import aiohttp
from aiohttp import WSMsgType, web
import jwt

from .crypto import (
    RelayKeyManager,
    SlidingWindowLimiter,
    b64url_encode,
    sha256_hex,
    verify_installation_signature,
    verify_pkce_s256,
)
from .storage import RelayStore


logger = logging.getLogger("lore_connect_cloud")

INSTALLATION_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{7,62}$")
DEFAULT_CONNECT_DOMAIN = "connect.lore.local"
DEFAULT_ALLOWED_ORIGINS = [
    "https://chatgpt.com",
    "https://chat.openai.com",
    "https://gemini.google.com",
    "https://aistudio.google.com",
]
ALLOWED_MCP_PROXY_PATHS = {"/mcp", "/sse", "/health", "/healthz", "/"}


def _now() -> float:
    return time.time()


def _is_loopback_host(host: Optional[str]) -> bool:
    if not host:
        return False
    h = host.lower().split(":")[0]
    return h in ("localhost", "127.0.0.1", "::1")


def _validate_redirect_uri(uri: str) -> bool:
    try:
        parsed = urlparse(uri)
    except Exception:
        return False
    if parsed.scheme == "https" and bool(parsed.netloc):
        return True
    if parsed.scheme == "http" and _is_loopback_host(parsed.hostname):
        return True
    return False


@dataclass
class RelayConfig:
    connect_domain: str = DEFAULT_CONNECT_DOMAIN
    public_scheme: str = "https"
    allow_path_routing: bool = True
    data_dir: Path = field(default_factory=lambda: Path("connect_cloud_data"))
    pod_id: str = field(default_factory=lambda: f"pod-{uuid.uuid4().hex[:8]}")
    max_request_bytes: int = 2 * 1024 * 1024
    proxy_timeout_seconds: float = 60.0
    max_inflight_per_installation: int = 32
    enroll_rpm_per_ip: int = 30
    mcp_rpm_per_installation: int = 240
    oauth_access_ttl_seconds: int = 900
    relay_access_ttl_seconds: int = 900
    refresh_ttl_seconds: int = 86400 * 30
    allowed_origins: List[str] = field(default_factory=lambda: list(DEFAULT_ALLOWED_ORIGINS))
    headless_consent_hook_url: str = ""

    @classmethod
    def from_env(cls) -> "RelayConfig":
        raw_origins = os.environ.get("LORE_CONNECT_ALLOWED_ORIGINS", "").strip()
        origins = (
            [o.strip().rstrip("/") for o in raw_origins.split(",") if o.strip()]
            if raw_origins
            else list(DEFAULT_ALLOWED_ORIGINS)
        )
        return cls(
            connect_domain=(os.environ.get("LORE_CONNECT_DOMAIN", DEFAULT_CONNECT_DOMAIN).strip().lower() or DEFAULT_CONNECT_DOMAIN),
            public_scheme=(os.environ.get("LORE_CONNECT_PUBLIC_SCHEME", "https").strip().lower() or "https"),
            allow_path_routing=os.environ.get("LORE_CONNECT_ALLOW_PATH_ROUTING", "True").lower() in ("1", "true", "yes"),
            data_dir=Path(os.environ.get("LORE_CONNECT_DATA_DIR", "connect_cloud_data")),
            max_request_bytes=max(4096, int(os.environ.get("LORE_CONNECT_MAX_REQUEST_BYTES", str(2 * 1024 * 1024)))),
            proxy_timeout_seconds=max(5.0, float(os.environ.get("LORE_CONNECT_PROXY_TIMEOUT_SECONDS", "60.0"))),
            max_inflight_per_installation=max(1, int(os.environ.get("LORE_CONNECT_MAX_INFLIGHT", "32"))),
            enroll_rpm_per_ip=max(1, int(os.environ.get("LORE_CONNECT_ENROLL_RPM", "30"))),
            mcp_rpm_per_installation=max(1, int(os.environ.get("LORE_CONNECT_MCP_RPM", "240"))),
            oauth_access_ttl_seconds=max(60, int(os.environ.get("LORE_CONNECT_OAUTH_ACCESS_TTL", "900"))),
            relay_access_ttl_seconds=max(60, int(os.environ.get("LORE_CONNECT_RELAY_ACCESS_TTL", "900"))),
            allowed_origins=origins,
        )


@dataclass
class ActiveTunnelSession:
    installation_id: str
    ws: web.WebSocketResponse
    connected_at: float
    last_heartbeat_at: float
    semaphore: asyncio.Semaphore
    pending: Dict[str, asyncio.Future] = field(default_factory=dict)
    pending_consents: Dict[str, asyncio.Future] = field(default_factory=dict)


class RelayMetrics:
    def __init__(self) -> None:
        self.requests_total = 0
        self.auth_failures_total = 0
        self.rate_limited_total = 0
        self.enrollments_total = 0
        self.proxy_errors_total = 0
        self.latency_sum_seconds = 0.0
        self.latency_count = 0

    def render_prometheus(self, active_tunnels: int) -> str:
        lines = [
            "# HELP lore_connect_active_tunnels Active authenticated local agent WebSocket tunnels",
            "# TYPE lore_connect_active_tunnels gauge",
            f"lore_connect_active_tunnels {active_tunnels}",
            "# HELP lore_connect_requests_total Total proxied MCP requests",
            "# TYPE lore_connect_requests_total counter",
            f"lore_connect_requests_total {self.requests_total}",
            "# HELP lore_connect_auth_failures_total Failed authentication attempts",
            "# TYPE lore_connect_auth_failures_total counter",
            f"lore_connect_auth_failures_total {self.auth_failures_total}",
            "# HELP lore_connect_rate_limited_total Requests rejected by rate limiter",
            "# TYPE lore_connect_rate_limited_total counter",
            f"lore_connect_rate_limited_total {self.rate_limited_total}",
            "# HELP lore_connect_enrollments_total Completed installation enrollments",
            "# TYPE lore_connect_enrollments_total counter",
            f"lore_connect_enrollments_total {self.enrollments_total}",
            "# HELP lore_connect_proxy_errors_total Proxy transport failures or timeouts",
            "# TYPE lore_connect_proxy_errors_total counter",
            f"lore_connect_proxy_errors_total {self.proxy_errors_total}",
            "# HELP lore_connect_proxy_latency_seconds_sum Cumulative proxy request latency",
            "# TYPE lore_connect_proxy_latency_seconds_sum counter",
            f"lore_connect_proxy_latency_seconds_sum {self.latency_sum_seconds:.6f}",
            f"lore_connect_proxy_latency_seconds_count {self.latency_count}",
        ]
        return "\n".join(lines) + "\n"


class ConnectCloudServer:
    """Async multi-tenant LORE Connect Cloud relay and OAuth 2.1 authorization server."""

    def __init__(self, config: Optional[RelayConfig] = None) -> None:
        self.config = config or RelayConfig.from_env()
        self.config.data_dir.mkdir(parents=True, exist_ok=True)
        self.store = RelayStore(self.config.data_dir / "connect_cloud.sqlite3")
        self.keys = RelayKeyManager(self.config.data_dir / "relay_ed25519.pem")
        self.limiter = SlidingWindowLimiter()
        self.metrics = RelayMetrics()
        self.tunnels: Dict[str, ActiveTunnelSession] = {}
        self._tunnels_lock = asyncio.Lock()
        self._pending_browser_redirects: Dict[str, Tuple[str, float]] = {}

        domain_esc = re.escape(self.config.connect_domain)
        self._subdomain_re = re.compile(rf"^([a-z0-9][a-z0-9-]{{7,62}})\.{domain_esc}(?::\d+)?$", re.IGNORECASE)

    def installation_base_url(self, installation_id: str, request: Optional[web.Request] = None) -> str:
        # Preserve local test scheme/port only when running non-TLS test/dev HTTP locally
        if request is not None:
            raw_host = (request.headers.get("X-Forwarded-Host") or request.host or "").strip()
            proto = (request.headers.get("X-Forwarded-Proto") or request.scheme or self.config.public_scheme).split(",")[0].strip().lower()
            m = self._subdomain_re.match(raw_host)
            if m and m.group(1).lower() == installation_id.lower():
                return f"{proto}://{raw_host}"
            if self.config.allow_path_routing and request.path.startswith(f"/i/{installation_id}"):
                return f"{proto}://{raw_host}/i/{installation_id}"
        return f"{self.config.public_scheme}://{installation_id}.{self.config.connect_domain}"

    def installation_mcp_url(self, installation_id: str, request: Optional[web.Request] = None) -> str:
        if request is not None:
            return f"{self.installation_base_url(installation_id, request)}/mcp"
        return f"{self.config.public_scheme}://{installation_id}.{self.config.connect_domain}/mcp"

    def _client_ip(self, request: web.Request) -> str:
        fwd = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
        return fwd or (request.remote or "unknown")

    def _extract_routed_installation(self, request: web.Request) -> Tuple[Optional[str], str]:
        """Resolves (installation_id, inner_path) strictly from Host subdomain or explicit /i/<id>/ route."""
        host = (request.headers.get("X-Forwarded-Host") or request.host or "").strip()
        m = self._subdomain_re.match(host)
        if m:
            inst_id = m.group(1).lower()
            if INSTALLATION_ID_RE.match(inst_id):
                return inst_id, request.path or "/"

        if self.config.allow_path_routing and request.path.startswith("/i/"):
            rest = request.path[3:]
            if "/" in rest:
                inst_id, tail = rest.split("/", 1)
                inner_path = "/" + tail
            else:
                inst_id, inner_path = rest, "/"
            inst_id = inst_id.lower()
            if INSTALLATION_ID_RE.match(inst_id):
                return inst_id, inner_path
        return None, request.path

    def _cors_origin(self, request: web.Request, inst_id: Optional[str] = None) -> Tuple[Optional[str], bool]:
        origin = (request.headers.get("Origin") or "").strip().rstrip("/")
        if not origin:
            return None, False
        allowed = set(self.config.allowed_origins)
        if inst_id:
            allowed.add(f"{self.config.public_scheme}://{inst_id}.{self.config.connect_domain}")
        if origin in allowed or _is_loopback_host(urlparse(origin).hostname):
            return origin, False
        return None, True

    def _apply_cors(self, resp: web.StreamResponse, acao: Optional[str]) -> web.StreamResponse:
        if acao:
            resp.headers["Access-Control-Allow-Origin"] = acao
            resp.headers["Vary"] = "Origin"
        return resp

    def _json_error(
        self,
        status: int,
        code: str,
        message: str,
        *,
        headers: Optional[Dict[str, str]] = None,
        acao: Optional[str] = None,
    ) -> web.Response:
        resp = web.json_response(
            {"error": code, "error_description": message, "is_error": True},
            status=status,
            headers=headers or {},
        )
        self._apply_cors(resp, acao)
        return resp

    def _verify_installation_bearer(self, request: web.Request, expected_inst_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        auth_hdr = (request.headers.get("Authorization") or "").strip()
        if not auth_hdr.lower().startswith("bearer "):
            return None
        token = auth_hdr.split(None, 1)[1].strip()
        try:
            claims = self.keys.verify_jwt(token)
        except Exception:
            return None
        if claims.get("token_use") != "relay":
            return None
        if self.store.is_jti_revoked(str(claims.get("jti", ""))):
            return None
        inst_id = str(claims.get("installation_id") or "")
        if not inst_id or (expected_inst_id and inst_id != expected_inst_id):
            return None
        inst = self.store.get_installation(inst_id)
        if not inst or inst["status"] == "revoked":
            return None
        return claims

    # ------------------------------------------------------------------
    # Health, Metrics & JWKS
    # ------------------------------------------------------------------
    async def handle_healthz(self, request: web.Request) -> web.Response:
        inst_id, inner_path = self._extract_routed_installation(request)
        if inst_id and inner_path in ("/health", "/healthz"):
            return await self._proxy_http_to_installation(request, inst_id, inner_path, require_oauth=False)
        return web.json_response(
            {
                "status": "ok",
                "service": "lore-connect-cloud",
                "pod_id": self.config.pod_id,
                "active_tunnels": len(self.tunnels),
                "connect_domain": self.config.connect_domain,
            }
        )

    async def handle_readyz(self, request: web.Request) -> web.Response:
        return web.json_response({"status": "ready", "pod_id": self.config.pod_id})

    async def handle_metrics(self, _request: web.Request) -> web.Response:
        return web.Response(
            text=self.metrics.render_prometheus(len(self.tunnels)),
            content_type="text/plain; version=0.0.4",
        )

    async def handle_jwks(self, _request: web.Request) -> web.Response:
        return web.json_response(self.keys.jwks_payload())

    # ------------------------------------------------------------------
    # Zero-Config Enrollment & Credential Lifecycle
    # ------------------------------------------------------------------
    async def handle_challenge(self, request: web.Request) -> web.Response:
        ip = self._client_ip(request)
        ok, retry_after = self.limiter.allow(f"enroll_ip:{ip}", self.config.enroll_rpm_per_ip)
        if not ok:
            self.metrics.rate_limited_total += 1
            return self._json_error(429, "rate_limited", "Too many enrollment requests", headers={"Retry-After": str(retry_after)})
        challenge_id = f"chg-{uuid.uuid4().hex}"
        challenge = secrets.token_urlsafe(32)
        self.store.create_challenge(challenge_id, challenge, ip, ttl_seconds=180)
        return web.json_response({"challenge_id": challenge_id, "challenge": challenge, "expires_in": 180})

    def _issue_relay_credentials(self, installation_id: str) -> Dict[str, Any]:
        access_token = self.keys.sign_jwt(
            {
                "sub": installation_id,
                "installation_id": installation_id,
                "token_use": "relay",
                "iss": f"{self.config.public_scheme}://{self.config.connect_domain}",
            },
            ttl_seconds=self.config.relay_access_ttl_seconds,
        )
        refresh_token = f"lcr_{secrets.token_urlsafe(36)}"
        self.store.store_refresh_token(
            token_hash=sha256_hex(refresh_token),
            family_id=f"fam-relay-{uuid.uuid4().hex}",
            token_kind="relay",
            installation_id=installation_id,
            ttl_seconds=self.config.refresh_ttl_seconds,
        )
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "Bearer",
            "expires_in": self.config.relay_access_ttl_seconds,
        }

    async def handle_enroll(self, request: web.Request) -> web.Response:
        ip = self._client_ip(request)
        ok, retry_after = self.limiter.allow(f"enroll_ip:{ip}", self.config.enroll_rpm_per_ip)
        if not ok:
            self.metrics.rate_limited_total += 1
            return self._json_error(429, "rate_limited", "Too many enrollment attempts", headers={"Retry-After": str(retry_after)})

        try:
            body = await request.json()
        except Exception:
            return self._json_error(400, "invalid_request", "Invalid JSON payload")

        inst_id = str(body.get("installation_id") or "").strip().lower()
        pub_b64 = str(body.get("public_key_b64") or "").strip()
        challenge_id = str(body.get("challenge_id") or "").strip()
        challenge = str(body.get("challenge") or "").strip()
        signature_b64 = str(body.get("signature_b64") or "").strip()

        if not INSTALLATION_ID_RE.match(inst_id):
            return self._json_error(400, "invalid_installation_id", "Installation ID must be DNS-safe lowercase [a-z0-9-] (8-63 chars)")
        if not pub_b64 or not challenge_id or not challenge or not signature_b64:
            return self._json_error(400, "invalid_request", "Missing required enrollment signature fields")

        if not self.store.consume_challenge(challenge_id, challenge):
            self.metrics.auth_failures_total += 1
            return self._json_error(401, "invalid_challenge", "Enrollment challenge missing, expired, or already used")

        proof_msg = f"{inst_id}:{challenge_id}:{challenge}".encode("utf-8")
        if not verify_installation_signature(pub_b64, proof_msg, signature_b64):
            self.metrics.auth_failures_total += 1
            return self._json_error(401, "invalid_signature", "Ed25519 proof-of-possession signature verification failed")

        try:
            self.store.register_installation(
                installation_id=inst_id,
                public_key_b64=pub_b64,
                device_name=str(body.get("device_name") or "")[:120],
                os_platform=str(body.get("os_platform") or "")[:64],
                lore_version=str(body.get("lore_version") or "")[:32],
            )
        except PermissionError as exc:
            self.metrics.auth_failures_total += 1
            return self._json_error(403, "enrollment_rejected", str(exc))

        self.metrics.enrollments_total += 1
        creds = self._issue_relay_credentials(inst_id)
        self.store.log_audit(
            event_type="installation_enrolled",
            installation_id=inst_id,
            ip_address=ip,
            status_code=200,
            details={"os_platform": body.get("os_platform", "")},
        )
        return web.json_response(
            {
                "installation_id": inst_id,
                "status": "active",
                "public_base_url": self.installation_base_url(inst_id),
                "public_mcp_url": self.installation_mcp_url(inst_id),
                "jwks": self.keys.jwks_payload(),
                "issuer": f"{self.config.public_scheme}://{self.config.connect_domain}",
                **creds,
            }
        )

    async def handle_relay_refresh(self, request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception:
            return self._json_error(400, "invalid_request", "Invalid JSON payload")

        inst_id = str(body.get("installation_id") or "").strip().lower()
        refresh_token = str(body.get("refresh_token") or "").strip()
        sig_b64 = str(body.get("signature_b64") or "").strip()
        if not inst_id or not refresh_token or not sig_b64:
            return self._json_error(400, "invalid_request", "Missing refresh parameters")

        inst = self.store.get_installation(inst_id)
        if not inst or inst["status"] == "revoked":
            self.metrics.auth_failures_total += 1
            return self._json_error(403, "installation_revoked", "Installation is revoked or unknown")

        if not verify_installation_signature(inst["public_key_b64"], refresh_token.encode("utf-8"), sig_b64):
            self.metrics.auth_failures_total += 1
            return self._json_error(401, "invalid_signature", "Invalid key signature on relay refresh")

        new_refresh = f"lcr_{secrets.token_urlsafe(36)}"
        rotated = self.store.rotate_refresh_token(
            old_token_hash=sha256_hex(refresh_token),
            new_token_hash=sha256_hex(new_refresh),
            expected_kind="relay",
            ttl_seconds=self.config.refresh_ttl_seconds,
        )
        if not rotated or rotated["installation_id"] != inst_id:
            self.metrics.auth_failures_total += 1
            return self._json_error(401, "invalid_refresh_token", "Relay refresh token expired, reused, or revoked")

        access_token = self.keys.sign_jwt(
            {
                "sub": inst_id,
                "installation_id": inst_id,
                "token_use": "relay",
                "iss": f"{self.config.public_scheme}://{self.config.connect_domain}",
            },
            ttl_seconds=self.config.relay_access_ttl_seconds,
        )
        return web.json_response(
            {
                "access_token": access_token,
                "refresh_token": new_refresh,
                "token_type": "Bearer",
                "expires_in": self.config.relay_access_ttl_seconds,
                "jwks": self.keys.jwks_payload(),
            }
        )

    async def handle_revoke_installation(self, request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception:
            body = {}

        inst_id = str(body.get("installation_id") or "").strip().lower()
        claims = self._verify_installation_bearer(request, expected_inst_id=inst_id or None)
        if not inst_id and claims:
            inst_id = str(claims["installation_id"])
        if not inst_id:
            return self._json_error(401, "unauthorized", "Authentication required to revoke installation")

        inst = self.store.get_installation(inst_id)
        if not inst:
            return self._json_error(404, "not_found", "Installation not found")

        authorized = bool(claims and claims.get("installation_id") == inst_id)
        sig_b64 = str(body.get("signature_b64") or "").strip()
        if not authorized and sig_b64:
            authorized = verify_installation_signature(inst["public_key_b64"], f"revoke:{inst_id}".encode("utf-8"), sig_b64)
        if not authorized:
            self.metrics.auth_failures_total += 1
            return self._json_error(401, "unauthorized", "Missing valid installation authorization for revocation")

        self.store.revoke_installation(inst_id)
        async with self._tunnels_lock:
            sess = self.tunnels.pop(inst_id, None)
        if sess is not None:
            try:
                await sess.ws.send_json({"type": "revoke", "reason": "installation_revoked"})
                await sess.ws.close(code=4003, message=b"Installation revoked")
            except Exception:
                pass
            for fut in list(sess.pending.values()):
                if not fut.done():
                    fut.set_exception(ConnectionError("Installation revoked"))

        self.store.log_audit(
            event_type="installation_revoked",
            installation_id=inst_id,
            ip_address=self._client_ip(request),
            status_code=200,
        )
        return web.json_response({"installation_id": inst_id, "status": "revoked"})

    async def handle_installation_clients(self, request: web.Request) -> web.Response:
        claims = self._verify_installation_bearer(request)
        if not claims:
            return self._json_error(401, "unauthorized", "Relay installation token required")
        inst_id = str(claims["installation_id"])
        clients = self.store.list_connected_clients(inst_id)
        audit = self.store.get_audit_logs(inst_id, limit=50)
        return web.json_response({"installation_id": inst_id, "connected_clients": clients, "audit_logs": audit})

    # ------------------------------------------------------------------
    # Persistent Bidirectional WebSocket Relay (/relay/ws)
    # ------------------------------------------------------------------
    async def handle_relay_ws(self, request: web.Request) -> web.WebSocketResponse:
        claims = self._verify_installation_bearer(request)
        if not claims:
            self.metrics.auth_failures_total += 1
            raise web.HTTPUnauthorized(
                text=json.dumps({"error": "unauthorized", "error_description": "Valid relay access token required"}),
                content_type="application/json",
            )
        inst_id = str(claims["installation_id"])
        inst = self.store.get_installation(inst_id)
        if not inst or inst["status"] == "revoked":
            self.metrics.auth_failures_total += 1
            raise web.HTTPForbidden(
                text=json.dumps({"error": "revoked", "error_description": "Installation revoked"}),
                content_type="application/json",
            )

        ws = web.WebSocketResponse(heartbeat=25.0, max_msg_size=self.config.max_request_bytes + 65536)
        await ws.prepare(request)

        sess = ActiveTunnelSession(
            installation_id=inst_id,
            ws=ws,
            connected_at=_now(),
            last_heartbeat_at=_now(),
            semaphore=asyncio.Semaphore(self.config.max_inflight_per_installation),
        )
        async with self._tunnels_lock:
            previous = self.tunnels.get(inst_id)
            self.tunnels[inst_id] = sess
        if previous is not None and previous is not sess:
            try:
                await previous.ws.close(code=4001, message=b"Superseded by newer session")
            except Exception:
                pass
            for fut in list(previous.pending.values()):
                if not fut.done():
                    fut.set_exception(ConnectionResetError("Tunnel session replaced"))

        self.store.mark_installation_seen(inst_id, relay_pod_id=self.config.pod_id)
        self.store.log_audit(
            event_type="relay_connected",
            installation_id=inst_id,
            ip_address=self._client_ip(request),
            status_code=200,
            details={"pod_id": self.config.pod_id},
        )
        await ws.send_json(
            {
                "type": "hello_ack",
                "installation_id": inst_id,
                "pod_id": self.config.pod_id,
                "max_inflight": self.config.max_inflight_per_installation,
                "public_mcp_url": self.installation_mcp_url(inst_id),
            }
        )

        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    sess.last_heartbeat_at = _now()
                    try:
                        frame = json.loads(msg.data)
                    except Exception:
                        continue
                    ftype = frame.get("type")
                    if ftype == "ping":
                        await ws.send_json({"type": "pong", "ts": frame.get("ts", _now())})
                    elif ftype == "http_response":
                        req_id = str(frame.get("request_id") or "")
                        fut = sess.pending.pop(req_id, None)
                        if fut and not fut.done():
                            fut.set_result(frame)
                    elif ftype == "oauth_consent_decision":
                        await self._apply_consent_decision(inst_id, frame)
                elif msg.type in (WSMsgType.ERROR, WSMsgType.CLOSE):
                    break
        finally:
            async with self._tunnels_lock:
                if self.tunnels.get(inst_id) is sess:
                    self.tunnels.pop(inst_id, None)
            for fut in list(sess.pending.values()):
                if not fut.done():
                    fut.set_exception(ConnectionResetError("Local agent disconnected"))
            self.store.mark_installation_seen(inst_id, relay_pod_id="")
            self.store.log_audit(
                event_type="relay_disconnected",
                installation_id=inst_id,
                ip_address=self._client_ip(request),
                status_code=200,
            )
        return ws

    # ------------------------------------------------------------------
    # OAuth 2.1 Discovery, Dynamic Registration, Consent & Tokens
    # ------------------------------------------------------------------
    def _resolve_oauth_base(self, request: web.Request, inst_id: Optional[str]) -> str:
        if inst_id:
            return self.installation_base_url(inst_id, request)
        proto = (request.headers.get("X-Forwarded-Proto") or request.scheme or self.config.public_scheme).split(",")[0].strip().lower()
        return f"{proto}://{request.host}"

    async def handle_oauth_protected_resource(self, request: web.Request) -> web.Response:
        inst_id, _ = self._extract_routed_installation(request)
        base = self._resolve_oauth_base(request, inst_id)
        return web.json_response(
            {
                "resource": f"{base}/mcp",
                "authorization_servers": [base],
                "bearer_methods_supported": ["header"],
                "scopes_supported": ["mcp:read", "mcp:tools", "mcp:admin"],
            }
        )

    async def handle_oauth_auth_server(self, request: web.Request) -> web.Response:
        inst_id, _ = self._extract_routed_installation(request)
        base = self._resolve_oauth_base(request, inst_id)
        return web.json_response(
            {
                "issuer": base,
                "authorization_endpoint": f"{base}/oauth/authorize",
                "token_endpoint": f"{base}/oauth/token",
                "registration_endpoint": f"{base}/oauth/register",
                "revocation_endpoint": f"{base}/oauth/revoke",
                "jwks_uri": f"{base}/.well-known/jwks.json",
                "response_types_supported": ["code"],
                "grant_types_supported": ["authorization_code", "refresh_token"],
                "code_challenge_methods_supported": ["S256"],
                "token_endpoint_auth_methods_supported": ["none", "client_secret_post"],
                "scopes_supported": ["mcp:read", "mcp:tools", "mcp:admin"],
            }
        )

    async def handle_oauth_register(self, request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception:
            return self._json_error(400, "invalid_client_metadata", "Invalid JSON registration payload")

        client_name = str(body.get("client_name") or "MCP Client")[:120]
        raw_redirects = body.get("redirect_uris")
        if not isinstance(raw_redirects, list) or not raw_redirects:
            return self._json_error(400, "invalid_redirect_uri", "redirect_uris must be a non-empty list")

        redirect_uris = [str(u).strip() for u in raw_redirects]
        if not all(_validate_redirect_uri(u) for u in redirect_uris):
            return self._json_error(
                400,
                "invalid_redirect_uri",
                "Only HTTPS redirect_uris or http://localhost|127.0.0.1 loopback URIs are permitted",
            )

        auth_method = str(body.get("token_endpoint_auth_method") or "none").strip()
        if auth_method not in ("none", "client_secret_post"):
            return self._json_error(400, "invalid_client_metadata", "Unsupported token_endpoint_auth_method")

        client_id = f"lc_client_{secrets.token_urlsafe(12)}"
        client_secret = f"lc_sec_{secrets.token_urlsafe(24)}" if auth_method == "client_secret_post" else ""
        rec = self.store.register_oauth_client(
            client_id=client_id,
            client_name=client_name,
            redirect_uris=redirect_uris,
            auth_method=auth_method,
            client_secret_hash=sha256_hex(client_secret) if client_secret else "",
        )
        if client_secret:
            rec["client_secret"] = client_secret
        return web.json_response(rec, status=201)

    async def handle_oauth_authorize(self, request: web.Request) -> web.Response:
        inst_id, _ = self._extract_routed_installation(request)
        if not inst_id:
            inst_id = (request.query.get("installation_id") or "").strip().lower()
        if not inst_id or not INSTALLATION_ID_RE.match(inst_id):
            return self._json_error(400, "invalid_request", "Valid installation context required")

        inst = self.store.get_installation(inst_id)
        if not inst or inst["status"] == "revoked":
            return self._json_error(403, "installation_revoked", "Installation is inactive or revoked")

        client_id = (request.query.get("client_id") or "").strip()
        redirect_uri = (request.query.get("redirect_uri") or "").strip()
        response_type = (request.query.get("response_type") or "").strip()
        code_challenge = (request.query.get("code_challenge") or "").strip()
        code_challenge_method = (request.query.get("code_challenge_method") or "S256").strip()
        state = (request.query.get("state") or "").strip()
        raw_scope = (request.query.get("scope") or "mcp:read mcp:tools").strip()
        scopes = [s for s in raw_scope.split() if s in ("mcp:read", "mcp:tools", "mcp:admin")] or ["mcp:read"]

        client = self.store.get_oauth_client(client_id)
        if not client or redirect_uri not in client["redirect_uris"]:
            return self._json_error(400, "invalid_client", "Unknown client_id or unregistered redirect_uri")
        if response_type != "code":
            return self._json_error(400, "unsupported_response_type", "Only response_type=code is supported")
        if code_challenge_method != "S256" or not code_challenge:
            return self._json_error(400, "invalid_request", "PKCE S256 code_challenge is mandatory")

        consent_id = f"cns-{uuid.uuid4().hex[:16]}"
        consent = self.store.create_consent(
            consent_id=consent_id,
            installation_id=inst_id,
            client_id=client_id,
            redirect_uri=redirect_uri,
            state=state,
            code_challenge=code_challenge,
            scopes=scopes,
            ttl_seconds=600,
        )

        # Notify the local LORE agent over the live tunnel so the local dashboard shows the consent prompt
        async with self._tunnels_lock:
            sess = self.tunnels.get(inst_id)
        if sess is not None:
            try:
                await sess.ws.send_json(
                    {
                        "type": "oauth_consent_request",
                        "consent_id": consent_id,
                        "client_id": client_id,
                        "client_name": client["client_name"],
                        "scopes": scopes,
                        "redirect_uri": redirect_uri,
                        "expires_at": consent["expires_at"],
                    }
                )
            except Exception:
                pass

        if "application/json" in (request.headers.get("Accept") or ""):
            return web.json_response(
                {
                    "consent_id": consent_id,
                    "installation_id": inst_id,
                    "client_id": client_id,
                    "client_name": client["client_name"],
                    "scopes": scopes,
                    "status": "pending",
                    "status_url": f"{self._resolve_oauth_base(request, inst_id)}/oauth/authorize/status/{consent_id}",
                }
            )

        safe_client = html.escape(client["client_name"])
        safe_inst = html.escape(inst_id)
        safe_cid = html.escape(consent_id)
        status_url = html.escape(f"{self._resolve_oauth_base(request, inst_id)}/oauth/authorize/status/{consent_id}")
        page = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Authorize {safe_client} — LORE Connect</title></head>
<body style="font-family:system-ui,sans-serif;max-width:560px;margin:48px auto;padding:24px;border:1px solid #ddd;border-radius:12px;">
<h2>Authorize Remote AI Client</h2>
<p><strong>{safe_client}</strong> is requesting MCP access to LORE installation <code>{safe_inst}</code>.</p>
<p>Requested scopes: <code>{html.escape(" ".join(scopes))}</code></p>
<p>Open your local <strong>LORE Dashboard &rarr; Connect LORE</strong> and approve request <code>{safe_cid}</code> to continue.</p>
<p id="status">Waiting for local user approval...</p>
<script>
setInterval(async () => {{
  const res = await fetch("{status_url}");
  const data = await res.json();
  if (data.redirect_url) window.location.href = data.redirect_url;
  else if (data.status === "denied") document.getElementById("status").textContent = "Authorization denied by user.";
}}, 1500);
</script>
</body></html>"""
        return web.Response(text=page, content_type="text/html")

    async def handle_oauth_authorize_status(
        self,
        request: web.Request,
        consent_id: Optional[str] = None,
    ) -> web.Response:
        cid = consent_id or request.match_info.get("consent_id", "")
        consent = self.store.get_consent(cid)
        if not consent:
            return self._json_error(404, "not_found", "Consent request not found")
        if consent["status"] == "approved":
            entry = self._pending_browser_redirects.pop(cid, None)
            payload: Dict[str, Any] = {"consent_id": cid, "status": "approved"}
            if entry and entry[1] >= _now():
                payload["redirect_url"] = entry[0]
            return web.json_response(payload)
        return web.json_response({"consent_id": cid, "status": consent["status"]})

    async def _apply_consent_decision(self, inst_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        consent_id = str(payload.get("consent_id") or "").strip()
        decision = str(payload.get("decision") or "").strip().lower()
        consent = self.store.get_consent(consent_id)
        if not consent or consent["installation_id"] != inst_id:
            return {"ok": False, "error": "Consent request not found for installation"}

        if decision == "deny":
            self.store.deny_consent(consent_id)
            self.store.log_audit(
                event_type="oauth_consent_denied",
                installation_id=inst_id,
                client_id=consent["client_id"],
                status_code=200,
            )
            return {"ok": True, "status": "denied", "consent_id": consent_id}

        if decision != "approve":
            return {"ok": False, "error": "Invalid consent decision"}

        user_id = str(payload.get("user_id") or "").strip()
        username = str(payload.get("username") or "").strip()
        org_id = str(payload.get("organization_id") or "").strip()
        ws_id = str(payload.get("workspace_id") or "").strip()
        user_role = str(payload.get("user_role") or "member").strip()
        allowed_tools = payload.get("allowed_tools") or []
        scopes = payload.get("scopes")

        if not user_id or not ws_id:
            return {"ok": False, "error": "Authenticated local user_id and workspace_id are required"}

        raw_code = f"lc_code_{secrets.token_urlsafe(32)}"
        updated = self.store.approve_consent(
            consent_id=consent_id,
            user_id=user_id,
            username=username,
            organization_id=org_id,
            workspace_id=ws_id,
            user_role=user_role,
            allowed_tools=[str(t) for t in allowed_tools],
            scopes=[str(s) for s in scopes] if isinstance(scopes, list) else None,
            auth_code_hash=sha256_hex(raw_code),
        )
        if not updated:
            return {"ok": False, "error": "Consent expired or already finalized"}

        params = {"code": raw_code}
        if updated.get("state"):
            params["state"] = updated["state"]
        sep = "&" if "?" in updated["redirect_uri"] else "?"
        redirect_url = f"{updated['redirect_uri']}{sep}{urlencode(params)}"
        self._pending_browser_redirects[consent_id] = (redirect_url, _now() + 120.0)
        self.store.log_audit(
            event_type="oauth_consent_approved",
            installation_id=inst_id,
            client_id=updated["client_id"],
            user_id=user_id,
            workspace_id=ws_id,
            status_code=200,
            details={"scopes": updated["scopes"]},
        )
        return {
            "ok": True,
            "status": "approved",
            "consent_id": consent_id,
            "code": raw_code,
            "redirect_url": redirect_url,
        }

    async def handle_consent_decision_http(self, request: web.Request) -> web.Response:
        claims = self._verify_installation_bearer(request)
        if not claims:
            self.metrics.auth_failures_total += 1
            return self._json_error(401, "unauthorized", "Authenticated installation relay token required")
        inst_id = str(claims["installation_id"])
        try:
            body = await request.json()
        except Exception:
            return self._json_error(400, "invalid_request", "Invalid JSON body")
        result = await self._apply_consent_decision(inst_id, body)
        if not result.get("ok"):
            return self._json_error(400, "consent_error", str(result.get("error") or "Consent decision failed"))
        return web.json_response(result)

    def _issue_oauth_tokens(
        self,
        *,
        installation_id: str,
        client_id: str,
        user_id: str,
        username: str,
        organization_id: str,
        workspace_id: str,
        user_role: str,
        allowed_tools: List[str],
        scopes: List[str],
        family_id: Optional[str] = None,
        request: Optional[web.Request] = None,
    ) -> Dict[str, Any]:
        mcp_aud = self.installation_mcp_url(installation_id, request)
        access_token = self.keys.sign_jwt(
            {
                "iss": f"{self.config.public_scheme}://{self.config.connect_domain}",
                "sub": user_id,
                "username": username,
                "aud": mcp_aud,
                "token_use": "oauth",
                "installation_id": installation_id,
                "client_id": client_id,
                "organization_id": organization_id,
                "workspace_id": workspace_id,
                "user_role": user_role,
                "allowed_tools": allowed_tools,
                "scope": " ".join(scopes),
            },
            ttl_seconds=self.config.oauth_access_ttl_seconds,
        )
        raw_refresh = f"lc_rt_{secrets.token_urlsafe(36)}"
        self.store.store_refresh_token(
            token_hash=sha256_hex(raw_refresh),
            family_id=family_id or f"fam-oauth-{uuid.uuid4().hex}",
            token_kind="oauth",
            installation_id=installation_id,
            client_id=client_id,
            user_id=user_id,
            username=username,
            organization_id=organization_id,
            workspace_id=workspace_id,
            user_role=user_role,
            allowed_tools=allowed_tools,
            scopes=scopes,
            ttl_seconds=self.config.refresh_ttl_seconds,
        )
        return {
            "access_token": access_token,
            "refresh_token": raw_refresh,
            "token_type": "Bearer",
            "expires_in": self.config.oauth_access_ttl_seconds,
            "scope": " ".join(scopes),
        }

    async def handle_oauth_token(self, request: web.Request) -> web.Response:
        inst_id_ctx, _ = self._extract_routed_installation(request)
        if request.content_type == "application/json":
            form = await request.json()
        else:
            form = await request.post()

        grant_type = str(form.get("grant_type") or "").strip()
        client_id = str(form.get("client_id") or "").strip()
        client = self.store.get_oauth_client(client_id) if client_id else None
        if not client:
            self.metrics.auth_failures_total += 1
            return self._json_error(401, "invalid_client", "Unknown OAuth client_id")

        if client["token_endpoint_auth_method"] == "client_secret_post":
            secret = str(form.get("client_secret") or "").strip()
            if not secret or not hmac.compare_digest(sha256_hex(secret), client["client_secret_hash"]):
                self.metrics.auth_failures_total += 1
                return self._json_error(401, "invalid_client", "Invalid client_secret")

        if grant_type == "authorization_code":
            code = str(form.get("code") or "").strip()
            redirect_uri = str(form.get("redirect_uri") or "").strip()
            code_verifier = str(form.get("code_verifier") or "").strip()
            if not code or not redirect_uri or not code_verifier:
                return self._json_error(400, "invalid_request", "Missing code, redirect_uri, or code_verifier")

            consent = self.store.consume_auth_code(sha256_hex(code), client_id, redirect_uri)
            if not consent:
                self.metrics.auth_failures_total += 1
                return self._json_error(400, "invalid_grant", "Authorization code invalid, expired, or already used")
            if inst_id_ctx and consent["installation_id"] != inst_id_ctx:
                self.metrics.auth_failures_total += 1
                return self._json_error(400, "invalid_grant", "Authorization code installation mismatch")
            if not verify_pkce_s256(code_verifier, consent["code_challenge"]):
                self.metrics.auth_failures_total += 1
                return self._json_error(400, "invalid_grant", "PKCE code_verifier check failed")

            inst = self.store.get_installation(consent["installation_id"])
            if not inst or inst["status"] == "revoked":
                return self._json_error(403, "installation_revoked", "Target installation is revoked")

            tokens = self._issue_oauth_tokens(
                installation_id=consent["installation_id"],
                client_id=client_id,
                user_id=consent["user_id"],
                username=consent["username"],
                organization_id=consent["organization_id"],
                workspace_id=consent["workspace_id"],
                user_role=consent["user_role"],
                allowed_tools=consent["allowed_tools"],
                scopes=consent["scopes"],
                request=request,
            )
            self.store.log_audit(
                event_type="oauth_token_issued",
                installation_id=consent["installation_id"],
                client_id=client_id,
                user_id=consent["user_id"],
                workspace_id=consent["workspace_id"],
                ip_address=self._client_ip(request),
                status_code=200,
            )
            return web.json_response(tokens, headers={"Cache-Control": "no-store", "Pragma": "no-cache"})

        if grant_type == "refresh_token":
            raw_rt = str(form.get("refresh_token") or "").strip()
            if not raw_rt:
                return self._json_error(400, "invalid_request", "Missing refresh_token")
            new_rt = f"lc_rt_{secrets.token_urlsafe(36)}"
            rotated = self.store.rotate_refresh_token(
                old_token_hash=sha256_hex(raw_rt),
                new_token_hash=sha256_hex(new_rt),
                expected_kind="oauth",
                ttl_seconds=self.config.refresh_ttl_seconds,
            )
            if not rotated or rotated["client_id"] != client_id:
                self.metrics.auth_failures_total += 1
                return self._json_error(401, "invalid_grant", "Refresh token expired, revoked, or reused")

            inst_id = rotated["installation_id"]
            mcp_aud = self.installation_mcp_url(inst_id, request)
            access_token = self.keys.sign_jwt(
                {
                    "iss": f"{self.config.public_scheme}://{self.config.connect_domain}",
                    "sub": rotated["user_id"],
                    "username": rotated["username"],
                    "aud": mcp_aud,
                    "token_use": "oauth",
                    "installation_id": inst_id,
                    "client_id": client_id,
                    "organization_id": rotated["organization_id"],
                    "workspace_id": rotated["workspace_id"],
                    "user_role": rotated["user_role"],
                    "allowed_tools": rotated["allowed_tools"],
                    "scope": " ".join(rotated["scopes"]),
                },
                ttl_seconds=self.config.oauth_access_ttl_seconds,
            )
            self.store.log_audit(
                event_type="oauth_token_refreshed",
                installation_id=inst_id,
                client_id=client_id,
                user_id=rotated["user_id"],
                workspace_id=rotated["workspace_id"],
                ip_address=self._client_ip(request),
                status_code=200,
            )
            return web.json_response(
                {
                    "access_token": access_token,
                    "refresh_token": new_rt,
                    "token_type": "Bearer",
                    "expires_in": self.config.oauth_access_ttl_seconds,
                    "scope": " ".join(rotated["scopes"]),
                },
                headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
            )

        return self._json_error(400, "unsupported_grant_type", "Supported grants: authorization_code, refresh_token")

    async def handle_oauth_revoke(self, request: web.Request) -> web.Response:
        if request.content_type == "application/json":
            form = await request.json()
        else:
            form = await request.post()
        token = str(form.get("token") or "").strip()
        if token:
            self.store.revoke_token_hash(sha256_hex(token))
            try:
                claims = self.keys.verify_jwt(token)
                if claims.get("jti"):
                    self.store.revoke_jti(str(claims["jti"]), float(claims.get("exp") or _now() + 3600))
            except Exception:
                pass
        return web.json_response({"revoked": True})

    # ------------------------------------------------------------------
    # Authenticated MCP Subdomain Routing & WebSocket Proxying
    # ------------------------------------------------------------------
    async def handle_routed_mcp(self, request: web.Request) -> web.Response:
        inst_id, inner_path = self._extract_routed_installation(request)
        if not inst_id:
            return self._json_error(404, "not_found", "Unknown installation route")

        if inner_path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp"):
            return await self.handle_oauth_protected_resource(request)
        if inner_path == "/.well-known/oauth-authorization-server":
            return await self.handle_oauth_auth_server(request)
        if inner_path == "/.well-known/jwks.json":
            return await self.handle_jwks(request)
        if inner_path == "/oauth/register" and request.method == "POST":
            return await self.handle_oauth_register(request)
        if inner_path == "/oauth/authorize" and request.method == "GET":
            return await self.handle_oauth_authorize(request)
        if inner_path.startswith("/oauth/authorize/status/") and request.method == "GET":
            consent_id = inner_path.rsplit("/", 1)[-1]
            return await self.handle_oauth_authorize_status(request, consent_id=consent_id)
        if inner_path == "/oauth/token" and request.method == "POST":
            return await self.handle_oauth_token(request)
        if inner_path == "/oauth/revoke" and request.method == "POST":
            return await self.handle_oauth_revoke(request)

        # Strict allowlist: never forward Django admin, DB, REST admin API, etc.
        if inner_path not in ALLOWED_MCP_PROXY_PATHS:
            return self._json_error(403, "forbidden_path", "Only MCP protocol and health paths are exposed via LORE Connect")

        require_oauth = inner_path not in ("/health", "/healthz")
        return await self._proxy_http_to_installation(request, inst_id, inner_path, require_oauth=require_oauth)

    async def _proxy_http_to_installation(
        self,
        request: web.Request,
        inst_id: str,
        inner_path: str,
        *,
        require_oauth: bool,
    ) -> web.Response:
        acao, origin_rejected = self._cors_origin(request, inst_id)
        if origin_rejected:
            self.metrics.auth_failures_total += 1
            return self._json_error(403, "origin_not_allowed", "CORS Origin denied")

        if request.method == "OPTIONS":
            resp = web.Response(status=204)
            self._apply_cors(resp, acao)
            resp.headers["Access-Control-Allow-Methods"] = "POST, GET, OPTIONS"
            resp.headers["Access-Control-Allow-Headers"] = (
                "Content-Type, Authorization, Accept, Mcp-Session-Id, Mcp-Protocol-Version"
            )
            resp.headers["Access-Control-Max-Age"] = "86400"
            return resp

        inst = self.store.get_installation(inst_id)
        if not inst or inst["status"] == "revoked":
            self.metrics.auth_failures_total += 1
            return self._json_error(403, "installation_revoked", "Installation has been revoked", acao=acao)

        ip = self._client_ip(request)
        ok, retry_after = self.limiter.allow(f"mcp:{inst_id}:{ip}", self.config.mcp_rpm_per_installation)
        if not ok:
            self.metrics.rate_limited_total += 1
            return self._json_error(
                429,
                "rate_limit_exceeded",
                "Rate limit exceeded for installation",
                headers={"Retry-After": str(retry_after)},
                acao=acao,
            )

        bearer_token = ""
        claims: Dict[str, Any] = {}
        if require_oauth:
            auth_hdr = (request.headers.get("Authorization") or "").strip()
            resource_meta = f"{self.installation_base_url(inst_id, request)}/.well-known/oauth-protected-resource"
            www_auth = f'Bearer realm="lore-connect", resource_metadata="{resource_meta}"'
            if not auth_hdr.lower().startswith("bearer "):
                self.metrics.auth_failures_total += 1
                return self._json_error(
                    401,
                    "unauthorized",
                    "Bearer OAuth access token required",
                    headers={"WWW-Authenticate": www_auth},
                    acao=acao,
                )
            bearer_token = auth_hdr.split(None, 1)[1].strip()
            try:
                claims = self.keys.verify_jwt(bearer_token)
            except Exception as exc:
                self.metrics.auth_failures_total += 1
                return self._json_error(
                    401,
                    "invalid_token",
                    f"Access token invalid or expired: {exc}",
                    headers={"WWW-Authenticate": www_auth},
                    acao=acao,
                )

            if claims.get("token_use") != "oauth" or claims.get("installation_id") != inst_id:
                self.metrics.auth_failures_total += 1
                return self._json_error(
                    403,
                    "installation_mismatch",
                    "Token is not authorized for this LORE installation",
                    acao=acao,
                )
            if self.store.is_jti_revoked(str(claims.get("jti") or "")):
                self.metrics.auth_failures_total += 1
                return self._json_error(401, "token_revoked", "Token has been revoked", headers={"WWW-Authenticate": www_auth}, acao=acao)

        if request.content_length and request.content_length > self.config.max_request_bytes:
            return self._json_error(413, "payload_too_large", "Request exceeds maximum allowed size", acao=acao)

        raw_body = await request.read()
        if len(raw_body) > self.config.max_request_bytes:
            return self._json_error(413, "payload_too_large", "Request exceeds maximum allowed size", acao=acao)

        async with self._tunnels_lock:
            sess = self.tunnels.get(inst_id)
        if sess is None or sess.ws.closed:
            self.metrics.proxy_errors_total += 1
            return self._json_error(503, "installation_offline", "Local LORE agent is offline or disconnected", acao=acao)

        # Backpressure check on concurrent in-flight requests per installation
        if sess.semaphore.locked():
            self.metrics.proxy_errors_total += 1
            return self._json_error(
                503,
                "backpressure_limit",
                "Local installation concurrency limit reached; retry shortly",
                headers={"Retry-After": "2"},
                acao=acao,
            )

        # Strip spoofable internal headers before forwarding; preserve verified OAuth Bearer JWT
        forwarded_headers: Dict[str, str] = {}
        for k, v in request.headers.items():
            kl = k.lower()
            if kl in ("content-type", "accept", "mcp-session-id", "mcp-protocol-version", "origin"):
                forwarded_headers[k] = v
        if bearer_token:
            forwarded_headers["Authorization"] = f"Bearer {bearer_token}"

        request_id = f"req-{uuid.uuid4().hex}"
        trace_id = f"lc-{uuid.uuid4().hex[:12]}"
        t0 = time.monotonic()
        self.metrics.requests_total += 1

        async with sess.semaphore:
            loop = asyncio.get_running_loop()
            fut: asyncio.Future = loop.create_future()
            sess.pending[request_id] = fut
            try:
                await sess.ws.send_json(
                    {
                        "type": "http_request",
                        "request_id": request_id,
                        "trace_id": trace_id,
                        "method": request.method,
                        "path": inner_path,
                        "headers": forwarded_headers,
                        "body_b64": base64.b64encode(raw_body).decode("ascii") if raw_body else "",
                    }
                )
                frame = await asyncio.wait_for(fut, timeout=self.config.proxy_timeout_seconds)
            except asyncio.TimeoutError:
                self.metrics.proxy_errors_total += 1
                self.store.log_audit(
                    event_type="mcp_proxy_timeout",
                    installation_id=inst_id,
                    client_id=str(claims.get("client_id") or ""),
                    user_id=str(claims.get("sub") or ""),
                    workspace_id=str(claims.get("workspace_id") or ""),
                    ip_address=ip,
                    status_code=504,
                    trace_id=trace_id,
                )
                return self._json_error(504, "gateway_timeout", "Local LORE MCP server timed out", acao=acao)
            except Exception as exc:
                self.metrics.proxy_errors_total += 1
                return self._json_error(502, "bad_gateway", f"Relay transport error: {exc}", acao=acao)
            finally:
                sess.pending.pop(request_id, None)
                dt = time.monotonic() - t0
                self.metrics.latency_sum_seconds += dt
                self.metrics.latency_count += 1

        status_code = int(frame.get("status") or 200)
        resp_body = base64.b64decode(frame.get("body_b64") or "") if frame.get("body_b64") else b""
        resp_headers = {}
        for hk, hv in (frame.get("headers") or {}).items():
            hkl = str(hk).lower()
            if hkl in ("content-type", "mcp-session-id", "cache-control", "www-authenticate"):
                resp_headers[str(hk)] = str(hv)

        self.store.log_audit(
            event_type="mcp_request_proxied",
            installation_id=inst_id,
            client_id=str(claims.get("client_id") or ""),
            user_id=str(claims.get("sub") or ""),
            workspace_id=str(claims.get("workspace_id") or ""),
            ip_address=ip,
            status_code=status_code,
            trace_id=trace_id,
            details={"path": inner_path, "method": request.method},
        )
        out = web.Response(status=status_code, body=resp_body, headers=resp_headers)
        self._apply_cors(out, acao)
        return out

    async def _on_shutdown(self, _app: web.Application) -> None:
        async with self._tunnels_lock:
            sessions = list(self.tunnels.values())
            self.tunnels.clear()
        for sess in sessions:
            try:
                await sess.ws.close(code=1001, message=b"Relay shutting down")
            except Exception:
                pass
            for fut in list(sess.pending.values()):
                if not fut.done():
                    fut.set_exception(ConnectionResetError("Relay shutting down"))

    def build_app(self) -> web.Application:
        app = web.Application(client_max_size=self.config.max_request_bytes + 65536)
        app.on_shutdown.append(self._on_shutdown)
        # Control plane routes (domain-root or path-routed)
        app.router.add_get("/healthz", self.handle_healthz)
        app.router.add_get("/readyz", self.handle_readyz)
        app.router.add_get("/metrics", self.handle_metrics)
        app.router.add_get("/.well-known/jwks.json", self.handle_jwks)
        app.router.add_get("/.well-known/oauth-protected-resource", self.handle_oauth_protected_resource)
        app.router.add_get("/.well-known/oauth-protected-resource/mcp", self.handle_oauth_protected_resource)
        app.router.add_get("/.well-known/oauth-authorization-server", self.handle_oauth_auth_server)

        app.router.add_post("/api/v1/connect/challenge", self.handle_challenge)
        app.router.add_post("/api/v1/connect/enroll", self.handle_enroll)
        app.router.add_post("/api/v1/connect/token/refresh", self.handle_relay_refresh)
        app.router.add_post("/api/v1/connect/revoke", self.handle_revoke_installation)
        app.router.add_get("/api/v1/connect/clients", self.handle_installation_clients)
        app.router.add_post("/oauth/consent/decision", self.handle_consent_decision_http)

        app.router.add_post("/oauth/register", self.handle_oauth_register)
        app.router.add_get("/oauth/authorize", self.handle_oauth_authorize)
        app.router.add_get("/oauth/authorize/status/{consent_id}", self.handle_oauth_authorize_status)
        app.router.add_post("/oauth/token", self.handle_oauth_token)
        app.router.add_post("/oauth/revoke", self.handle_oauth_revoke)

        app.router.add_get("/relay/ws", self.handle_relay_ws)

        # Subdomain /i/<installation-id>/... and Host-routed MCP traffic
        app.router.add_route("*", "/i/{inst_id}{tail:.*}", self.handle_routed_mcp)
        app.router.add_route("*", "/{tail:.*}", self.handle_routed_mcp)
        return app


def run_server(host: str = "0.0.0.0", port: int = 8443) -> None:
    logging.basicConfig(level=logging.INFO, format="[LORE-CONNECT-CLOUD] %(levelname)s: %(message)s")
    server = ConnectCloudServer(RelayConfig.from_env())
    app = server.build_app()
    web.run_app(app, host=host, port=port, print=None)
