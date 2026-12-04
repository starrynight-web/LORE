"""Targeted security, supervision, & remote HTTPS tests for Part B (MCP + Cloudflare Tunnel).

Covers:
1. Local MCP HTTP startup & /health + /healthz probes
2. `mcp_tunnel_manager` start, status, duplicate-start prevention, and clean stop
3. Missing cloudflared executable handling while keeping local MCP READY
4. Missing tunnel token / unconfigured state (`MCP PUBLIC HTTPS: NOT CONFIGURED`) + quick tunnel rejection
5. Fail-closed invalid/missing credential rejection (401)
6. DNS failure / public health-check failure detection (`DEGRADED`)
7. Tunnel process crash and bounded supervisor restarts
8. Zero secret leakage in logs, argv, CLI state, /health, and errors
9. Tenant/workspace isolation & cross-workspace fetch regression fix
10. Rate limit (429), payload size limit (413), and safe CORS origin handling
11. End-to-end TLS reverse-proxy simulation for ChatGPT/Gemini MCP initialize, tools/list,
    read-only tools/call, disconnect, and reconnection
"""

from __future__ import annotations

import json
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User

import mcp_server
import mcp_tunnel_manager as tm
from apps.identity.models import Organization, OrganizationMembership
from apps.knowledge.models import DocumentChunk
from apps.sources.models import SourceDocument
from apps.workspaces.models import Workspace, WorkspaceMembership


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _post_json(url: str, payload: dict, headers: dict | None = None, context=None):
    hdrs = {"Content-Type": "application/json", "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=hdrs,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, context=context, timeout=10) as resp:
            return resp.status, dict(resp.headers), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            data = json.loads(raw)
        except Exception:
            data = {"raw": raw}
        return exc.code, dict(exc.headers), data


@pytest.mark.django_db(transaction=True)
class TestMCPTunnelManagerLifecycle:
    def test_unconfigured_state_preserves_local_mcp_and_reports_not_configured(self, tmp_path):
        server = ThreadingHTTPServer(("127.0.0.1", 0), mcp_server.MCPHttpHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            cfg = tm.load_tunnel_config(
                environ={
                    "LORE_MCP_LOCAL_HOST": "127.0.0.1",
                    "LORE_MCP_LOCAL_PORT": str(port),
                    "LORE_MCP_PUBLIC_ENABLED": "False",
                },
                runtime_dir=tmp_path,
            )
            res = tm.start_tunnel(cfg, wait_seconds=2.0, supervise=False)
            assert res["mcp_local"] == "READY"
            assert res["mcp_public_https"] == "NOT CONFIGURED"
            assert res["public_mcp_url"] == ""
        finally:
            server.shutdown()
            server.server_close()

    def test_missing_cloudflared_binary_keeps_local_ready(self, tmp_path):
        server = ThreadingHTTPServer(("127.0.0.1", 0), mcp_server.MCPHttpHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            cfg = tm.load_tunnel_config(
                environ={
                    "LORE_MCP_LOCAL_HOST": "127.0.0.1",
                    "LORE_MCP_LOCAL_PORT": str(port),
                    "LORE_MCP_PUBLIC_ENABLED": "True",
                    "LORE_MCP_PUBLIC_HOSTNAME": "mcp.example.com",
                    "CLOUDFLARE_TUNNEL_TOKEN": "super-secret-cf-token-value",
                    "CLOUDFLARED_PATH": str(tmp_path / "missing_cloudflared.exe"),
                },
                runtime_dir=tmp_path,
            )
            with patch.object(tm, "resolve_cloudflared_binary", return_value=""):
                cfg = tm.load_tunnel_config(
                    environ={
                        "LORE_MCP_LOCAL_HOST": "127.0.0.1",
                        "LORE_MCP_LOCAL_PORT": str(port),
                        "LORE_MCP_PUBLIC_ENABLED": "True",
                        "LORE_MCP_PUBLIC_HOSTNAME": "mcp.example.com",
                        "CLOUDFLARE_TUNNEL_TOKEN": "super-secret-cf-token-value",
                    },
                    runtime_dir=tmp_path,
                )
            ok, reason, _ = tm.validate_public_configuration(cfg)
            assert ok is False
            assert reason == "cloudflared_missing"
            res = tm.start_tunnel(cfg, wait_seconds=1.0, supervise=False)
            assert res["mcp_local"] == "READY"
            assert res["mcp_public_https"] == "UNAVAILABLE"
            state_txt = cfg.state_file.read_text(encoding="utf-8")
            assert "super-secret-cf-token-value" not in state_txt
        finally:
            server.shutdown()
            server.server_close()

    def test_quick_tunnel_rejected_and_secrets_kept_out_of_argv_and_logs(self, tmp_path):
        fake_cf = tmp_path / "cloudflared.exe"
        fake_cf.write_text("stub", encoding="utf-8")

        bad_cfg = tm.load_tunnel_config(
            environ={
                "LORE_MCP_PUBLIC_ENABLED": "True",
                "LORE_MCP_PUBLIC_HOSTNAME": "random-slug.trycloudflare.com",
                "CLOUDFLARE_TUNNEL_TOKEN": "cf-secret-token-99999",
                "CLOUDFLARED_PATH": str(fake_cf),
            },
            runtime_dir=tmp_path,
        )
        ok, reason, _ = tm.validate_public_configuration(bad_cfg)
        assert ok is False
        assert reason == "quick_tunnel_rejected"

        good_cfg = tm.load_tunnel_config(
            environ={
                "LORE_MCP_PUBLIC_ENABLED": "True",
                "LORE_MCP_PUBLIC_HOSTNAME": "mcp.corp-lore.example",
                "CLOUDFLARE_TUNNEL_TOKEN": "cf-secret-token-99999",
                "CLOUDFLARED_PATH": str(fake_cf),
                "LORE_MCP_API_TOKEN": "mcp-bearer-secret-88888",
            },
            runtime_dir=tmp_path,
        )
        cmd, child_env = tm._build_cloudflared_command(good_cfg)
        assert "cf-secret-token-99999" not in " ".join(cmd)
        assert child_env["TUNNEL_TOKEN"] == "cf-secret-token-99999"

        redacted = tm.redact_secrets(
            "TUNNEL_TOKEN=cf-secret-token-99999 Bearer mcp-bearer-secret-88888 eyJhbGciOi.payload.sig",
            [good_cfg.tunnel_token, good_cfg.mcp_api_token],
        )
        assert "cf-secret-token-99999" not in redacted
        assert "mcp-bearer-secret-88888" not in redacted
        assert "payload.sig" not in redacted

    def test_duplicate_prevention_bounded_restart_and_clean_stop(self, tmp_path):
        fake_cf = tmp_path / "cloudflared.exe"
        fake_cf.write_text("stub", encoding="utf-8")

        server = ThreadingHTTPServer(("127.0.0.1", 0), mcp_server.MCPHttpHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            cfg = tm.load_tunnel_config(
                environ={
                    "LORE_MCP_LOCAL_HOST": "127.0.0.1",
                    "LORE_MCP_LOCAL_PORT": str(port),
                    "LORE_MCP_PUBLIC_ENABLED": "True",
                    "LORE_MCP_PUBLIC_HOSTNAME": "mcp.example.com",
                    "CLOUDFLARE_TUNNEL_TOKEN": "secret-tok-123456",
                    "CLOUDFLARED_PATH": str(fake_cf),
                    "LORE_MCP_MAX_RESTARTS": "2",
                    "LORE_MCP_RESTART_BACKOFF_SECONDS": "0.2",
                },
                runtime_dir=tmp_path,
            )

            # 1. Duplicate start prevention when PID is already running
            cfg.pid_file.write_text("424242", encoding="utf-8")
            with patch.object(tm, "is_pid_running", side_effect=lambda pid: pid == 424242), \
                 patch.object(tm, "find_existing_cloudflared_pids", return_value=[424242]), \
                 patch.object(tm, "verify_public_mcp_endpoint", return_value={"ok": False, "stage": "dns", "error": "DNS lookup failed"}):
                dup_res = tm.start_tunnel(cfg, wait_seconds=1.0, supervise=False)
                assert dup_res["already_running"] is True
                assert dup_res["mcp_public_https"] == "DEGRADED"
                assert dup_res["public_check"]["stage"] == "dns"

            # 2. Bounded restart on repeated crashes + zero secret leak in log
            spawn_count = 0

            class _DeadProc:
                def __init__(self, pid):
                    self.pid = pid
                    self.stdout = iter(["ERR tunnel crash with token secret-tok-123456\n"])

                def wait(self):
                    return 1

            def fake_spawn(_cfg, detach=False):
                nonlocal spawn_count
                spawn_count += 1
                _cfg.pid_file.write_text(str(5000 + spawn_count), encoding="utf-8")
                return _DeadProc(5000 + spawn_count)

            with patch.object(tm, "spawn_cloudflared_once", side_effect=fake_spawn):
                rc = tm.supervise_tunnel_loop(cfg)
            assert rc == 1
            assert spawn_count == 3  # initial + max_restarts=2
            log_text = cfg.log_file.read_text(encoding="utf-8")
            assert "secret-tok-123456" not in log_text
            assert "[REDACTED]" in log_text

            # 3. Clean stop clears PID files and terminates stray PIDs
            killed = []
            cfg.pid_file.write_text("91001", encoding="utf-8")
            with patch.object(tm, "is_pid_running", side_effect=lambda pid: pid in (91001, 91002)), \
                 patch.object(tm, "find_existing_cloudflared_pids", return_value=[91002]), \
                 patch.object(tm, "terminate_pid", side_effect=lambda pid: killed.append(pid) or True):
                stop_res = tm.stop_tunnel(cfg)
            assert 91001 in stop_res["stopped_pids"]
            assert 91002 in stop_res["stopped_pids"]
            assert not cfg.pid_file.exists()
        finally:
            server.shutdown()
            server.server_close()


@pytest.mark.django_db(transaction=True)
class TestMCPSecurityAuthRateLimitCorsAndTenantIsolation:
    def test_fail_closed_auth_cors_rate_limit_and_size_limit(self, monkeypatch):
        monkeypatch.setenv("LORE_MCP_REQUIRE_AUTH", "True")
        monkeypatch.setenv("LORE_MCP_PUBLIC_ENABLED", "True")
        monkeypatch.setenv("LORE_MCP_PUBLIC_HOSTNAME", "mcp.lore-test.example")
        monkeypatch.setenv("LORE_MCP_API_TOKEN", "lore-strong-secret-token-2026")
        monkeypatch.setenv("LORE_MCP_MAX_REQUEST_BYTES", "512")
        monkeypatch.setenv("LORE_MCP_RATE_LIMIT_PER_MINUTE", "3")

        server = ThreadingHTTPServer(("127.0.0.1", 0), mcp_server.MCPHttpHandler)
        port = server.server_address[1]
        base = f"http://127.0.0.1:{port}"
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            # 1. /health works without exposing secret
            with urllib.request.urlopen(f"{base}/health", timeout=5) as resp:
                assert resp.status == 200
                health_txt = resp.read().decode("utf-8")
                assert "lore-strong-secret-token-2026" not in health_txt
                assert json.loads(health_txt)["auth_required"] is True

            # 2. Unauthenticated & bad token fail closed (401)
            st_noauth, _, _ = _post_json(f"{base}/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
            assert st_noauth == 401
            st_bad, _, _ = _post_json(
                f"{base}/mcp",
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                headers={"Authorization": "Bearer wrong-token"},
            )
            assert st_bad == 401

            # 3. CORS allows ChatGPT origin, never '*', and blocks untrusted preflight (403)
            opt_ok = urllib.request.Request(f"{base}/mcp", method="OPTIONS", headers={"Origin": "https://chatgpt.com"})
            with urllib.request.urlopen(opt_ok, timeout=5) as r:
                assert r.status == 204
                assert r.headers.get("Access-Control-Allow-Origin") == "https://chatgpt.com"

            opt_bad = urllib.request.Request(f"{base}/mcp", method="OPTIONS", headers={"Origin": "https://evil.attacker.example"})
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                urllib.request.urlopen(opt_bad, timeout=5)
            assert exc_info.value.code == 403

            # 4. Payload size limit (413)
            big_payload = {"jsonrpc": "2.0", "id": 3, "method": "initialize", "params": {"pad": "A" * 800}}
            st_big, _, _ = _post_json(
                f"{base}/mcp",
                big_payload,
                headers={"Authorization": "Bearer lore-strong-secret-token-2026"},
            )
            assert st_big == 413

            # 5. Rate limit (429 + Retry-After) after 3 authenticated calls
            mcp_server._MCP_RATE_LIMITER._buckets.clear()
            auth_h = {"Authorization": "Bearer lore-strong-secret-token-2026"}
            for idx in range(3):
                st, _, data = _post_json(f"{base}/mcp", {"jsonrpc": "2.0", "id": 10 + idx, "method": "ping", "params": {}}, headers=auth_h)
                assert st == 200
            st_429, hdr_429, _ = _post_json(f"{base}/mcp", {"jsonrpc": "2.0", "id": 14, "method": "ping", "params": {}}, headers=auth_h)
            assert st_429 == 429
            assert hdr_429.get("Retry-After") == "60"
        finally:
            mcp_server._MCP_RATE_LIMITER._buckets.clear()
            server.shutdown()
            server.server_close()

    def test_cross_workspace_fetch_isolation_and_https_e2e_reconnect(self, monkeypatch, tmp_path):
        # Set up two isolated tenants
        user_a = User.objects.create_user(username="mcp_a", email="a@test", password="Pass123!Strong")
        org_a = Organization.objects.create(name="Org A", slug="mcp-org-a")
        OrganizationMembership.objects.create(organization=org_a, user=user_a, role="owner")
        ws_a = Workspace.objects.create(organization=org_a, name="WS A", slug="mcp-ws-a")
        WorkspaceMembership.objects.create(workspace=ws_a, user=user_a, role="member")

        org_b = Organization.objects.create(name="Org B", slug="mcp-org-b")
        ws_b = Workspace.objects.create(organization=org_b, name="WS B", slug="mcp-ws-b")
        doc_b = SourceDocument.objects.create(
            organization=org_b,
            workspace=ws_b,
            title="Secret B",
            original_filename="secret_b.txt",
            mime_type="text/plain",
            file_size=64,
            file_hash="b" * 64,
            document_type="txt",
            status="ready",
        )
        chunk_b = DocumentChunk.objects.create(
            organization=org_b,
            workspace=ws_b,
            document=doc_b,
            chunk_index=0,
            text="Confidential Workspace B payload.",
            page_number=1,
            page_end=1,
        )

        from rest_framework.authtoken.models import Token
        drf_tok = Token.objects.create(user=user_a)

        monkeypatch.setenv("LORE_MCP_REQUIRE_AUTH", "True")
        monkeypatch.setenv("LORE_MCP_RATE_LIMIT_PER_MINUTE", "200")
        mcp_server._MCP_RATE_LIMITER._buckets.clear()

        # Start MCP HTTP backend
        mcp_srv = ThreadingHTTPServer(("127.0.0.1", 0), mcp_server.MCPHttpHandler)
        mcp_port = mcp_srv.server_address[1]
        threading.Thread(target=mcp_srv.serve_forever, daemon=True).start()

        # Start local TLS proxy simulating Cloudflare edge HTTPS -> http://127.0.0.1:mcp_port/mcp
        cert_file = tmp_path / "cert.pem"
        key_file = tmp_path / "key.pem"
        openssl = Path(r"C:\Program Files\Git\usr\bin\openssl.exe")
        if openssl.is_file():
            subprocess.run(
                [
                    str(openssl),
                    "req",
                    "-x509",
                    "-newkey",
                    "rsa:2048",
                    "-nodes",
                    "-keyout",
                    str(key_file),
                    "-out",
                    str(cert_file),
                    "-days",
                    "1",
                    "-subj",
                    "/CN=127.0.0.1",
                ],
                check=True,
                capture_output=True,
            )

        tls_srv = None
        try:
            class _ProxyHandler(BaseHTTPRequestHandler):
                def _forward(self, method: str):
                    length = int(self.headers.get("Content-Length") or 0)
                    body = self.rfile.read(length) if length > 0 else None
                    fwd_headers = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length")}
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{mcp_port}{self.path}",
                        data=body,
                        headers=fwd_headers,
                        method=method,
                    )
                    try:
                        with urllib.request.urlopen(req, timeout=10) as resp:
                            raw = resp.read()
                            self.send_response(resp.status)
                            for hk, hv in resp.headers.items():
                                if hk.lower() != "transfer-encoding":
                                    self.send_header(hk, hv)
                            self.end_headers()
                            self.wfile.write(raw)
                    except urllib.error.HTTPError as exc:
                        raw = exc.read()
                        self.send_response(exc.code)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        self.wfile.write(raw)

                def do_GET(self):
                    self._forward("GET")

                def do_POST(self):
                    self._forward("POST")

                def log_message(self, format, *args):
                    return

            if cert_file.is_file() and key_file.is_file():
                tls_srv = ThreadingHTTPServer(("127.0.0.1", 0), _ProxyHandler)
                ctx_server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx_server.load_cert_chain(certfile=str(cert_file), keyfile=str(key_file))
                tls_srv.socket = ctx_server.wrap_socket(tls_srv.socket, server_side=True)
                threading.Thread(target=tls_srv.serve_forever, daemon=True).start()
                ctx_client = ssl._create_unverified_context()
                endpoint_base = f"https://127.0.0.1:{tls_srv.server_address[1]}"
            else:
                ctx_client = None
                endpoint_base = f"http://127.0.0.1:{mcp_port}"

            auth_h = {"Authorization": f"Bearer {drf_tok.key}"}

            # Initialize + protocol negotiation + tools/list
            st, _, init_res = _post_json(
                f"{endpoint_base}/mcp",
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": "2024-11-05", "clientInfo": {"name": "chatgpt-e2e", "version": "1.0"}},
                },
                headers=auth_h,
                context=ctx_client,
            )
            assert st == 200
            assert init_res["result"]["protocolVersion"] == "2024-11-05"

            st, _, list_res = _post_json(
                f"{endpoint_base}/mcp",
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                headers=auth_h,
                context=ctx_client,
            )
            assert st == 200
            assert len(list_res["result"]["tools"]) >= 10

            # Safe read-only tool call on authorized workspace
            st, _, ws_res = _post_json(
                f"{endpoint_base}/mcp",
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "lore.stats", "arguments": {"workspace_id": str(ws_a.id)}}},
                headers=auth_h,
                context=ctx_client,
            )
            assert st == 200
            assert not ws_res["result"].get("isError"), ws_res
            assert "lore.stats" in json.dumps(ws_res) or str(ws_a.id) in json.dumps(ws_res) or "documents" in json.dumps(ws_res)

            # Unauthorized cross-workspace fetch MUST be blocked
            st, _, unauth_fetch = _post_json(
                f"{endpoint_base}/mcp",
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "fetch", "arguments": {"id": str(chunk_b.id)}},
                },
                headers=auth_h,
                context=ctx_client,
            )
            assert st == 200
            assert "Confidential Workspace B payload" not in json.dumps(unauth_fetch)
            assert "error" in json.dumps(unauth_fetch).lower()

            # Simulate restart/reconnection on a new backend instance bound to the same port
            mcp_srv.shutdown()
            mcp_srv.server_close()
            mcp_srv = ThreadingHTTPServer(("127.0.0.1", mcp_port), mcp_server.MCPHttpHandler)
            threading.Thread(target=mcp_srv.serve_forever, daemon=True).start()

            st_rec, _, rec_res = _post_json(
                f"{endpoint_base}/mcp",
                {"jsonrpc": "2.0", "id": 5, "method": "tools/list", "params": {}},
                headers=auth_h,
                context=ctx_client,
            )
            assert st_rec == 200
            assert len(rec_res["result"]["tools"]) >= 10
        finally:
            if tls_srv is not None:
                tls_srv.shutdown()
                tls_srv.server_close()
            mcp_srv.shutdown()
            mcp_srv.server_close()
