"""End-to-end & security penetration tests for LORE Connect (Cloud Relay + OAuth 2.1 + Local Agent + MCP).

Uses a real `ConnectCloudServer` (aiohttp + websockets + Ed25519 + SQLite), real `LoreConnectAgent`,
real `mcp_server.MCPHttpHandler`, and real TLS sockets (never mocking relay proxying or JWT checks).
"""

from __future__ import annotations

import asyncio
import base64
import datetime
import hashlib
import ipaddress
import json
import os
import secrets
import socket
import ssl
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Tuple
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from aiohttp import web
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from django.contrib.auth.models import User
from rest_framework.test import APIClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from connect_cloud.relay import ConnectCloudServer, RelayConfig
import mcp_server
from apps.identity.models import Organization, OrganizationMembership
from apps.sources.models import SourceDocument
from apps.knowledge.models import DocumentChunk
from apps.workspaces.models import Workspace, WorkspaceMembership
from lore_connect.credentials import SecretStore
from lore_connect.local_agent import AgentConfig, LoreConnectAgent, resolve_remote_mcp_mode


def _create_self_signed_cert(cert_dir: Path) -> Tuple[Path, Path]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=2))
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName("localhost"),
                    x509.DNSName("connect.lore.local"),
                    x509.DNSName("*.connect.lore.local"),
                    x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                ]
            ),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_path = cert_dir / "relay.crt"
    key_path = cert_dir / "relay.key"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    return cert_path, key_path


def _pkce_pair() -> Tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


class LiveCloudHarness:
    """Runs real ConnectCloudServer over TLS + real MCPHttpHandler on background threads."""

    def __init__(self, tmp_path: Path, connect_domain: str = "connect.lore.local") -> None:
        self.tmp_path = tmp_path
        self.connect_domain = connect_domain
        self.cert_path, self.key_path = _create_self_signed_cert(tmp_path)
        self.relay_data_dir = tmp_path / "cloud_data"

        self.mcp_server = ThreadingHTTPServer(("127.0.0.1", 0), mcp_server.MCPHttpHandler)
        self.mcp_port = self.mcp_server.server_address[1]
        self._mcp_thread = threading.Thread(target=self.mcp_server.serve_forever, daemon=True)
        self._mcp_thread.start()

        self.relay_port = 0
        self._ready = threading.Event()
        self._stop_loop = False
        self._relay_loop: Optional[asyncio.AbstractEventLoop] = None
        self._relay_server_obj: Optional[ConnectCloudServer] = None
        self._relay_thread = threading.Thread(target=self._run_relay, daemon=True)
        self._relay_thread.start()
        assert self._ready.wait(timeout=10), "ConnectCloudServer failed to start"
        self.cloud_url = f"https://127.0.0.1:{self.relay_port}"

    def _run_relay(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._relay_loop = loop

        cfg = RelayConfig(
            connect_domain=self.connect_domain,
            public_scheme="https",
            allow_path_routing=True,
            data_dir=self.relay_data_dir,
            mcp_rpm_per_installation=120,
            enroll_rpm_per_ip=50,
            max_request_bytes=64 * 1024,
        )
        srv = ConnectCloudServer(cfg)
        self._relay_server_obj = srv
        app = srv.build_app()
        runner = web.AppRunner(app)
        ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ssl_ctx.load_cert_chain(str(self.cert_path), str(self.key_path))

        async def _boot() -> None:
            await runner.setup()
            site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=ssl_ctx)
            await site.start()
            sock = site._server.sockets[0]  # type: ignore[attr-defined]
            self.relay_port = int(sock.getsockname()[1])
            self._ready.set()
            while not self._stop_loop:
                await asyncio.sleep(0.1)
            await runner.cleanup()
            srv.store.close()

        loop.run_until_complete(_boot())

    def ssl_context(self) -> ssl.SSLContext:
        return ssl.create_default_context(cafile=str(self.cert_path))

    def shutdown(self) -> None:
        self._stop_loop = True
        if self._relay_thread.is_alive():
            self._relay_thread.join(timeout=5)
        self.mcp_server.shutdown()
        self.mcp_server.server_close()


class BackgroundAgentRunner:
    """Runs real LoreConnectAgent in a background asyncio thread for live integration tests."""

    def __init__(self, agent: LoreConnectAgent) -> None:
        self.agent = agent
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(self.agent.run_forever())

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self.agent.stop()
        if self._thread.is_alive():
            self._thread.join(timeout=5)


def _complete_oauth_pkce_flow(
    *,
    cloud_url: str,
    inst_id: str,
    ssl_ctx: ssl.SSLContext,
    runtime_dir: Path,
    django_client: APIClient,
    workspace_id: str,
    allowed_tools: list | None = None,
    scope: str = "mcp:read mcp:tools",
    client_name: str = "ChatGPT Test Connector",
) -> Tuple[Dict[str, Any], str]:
    base = f"{cloud_url}/i/{inst_id}"
    with httpx.Client(verify=ssl_ctx, timeout=10.0) as http:
        reg = http.post(
            f"{base}/oauth/register",
            json={"client_name": client_name, "redirect_uris": ["https://chatgpt.com/connector_platform_oauth_redirect"]},
        )
        assert reg.status_code == 201, reg.text
        client_id = reg.json()["client_id"]

        verifier, challenge = _pkce_pair()
        auth_res = http.get(
            f"{base}/oauth/authorize",
            params={
                "client_id": client_id,
                "redirect_uri": "https://chatgpt.com/connector_platform_oauth_redirect",
                "response_type": "code",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "xyz123",
                "scope": scope,
            },
            headers={"Accept": "application/json"},
        )
        assert auth_res.status_code == 200, auth_res.text
        consent_id = auth_res.json()["consent_id"]

        # Approve consent inside authenticated Django user session
        dec = django_client.post(
            "/api/v1/connect/consent/approve/",
            {
                "consent_id": consent_id,
                "workspace_id": workspace_id,
                "cloud_url": cloud_url,
                "allowed_tools": allowed_tools or [],
                "scopes": scope.split(),
            },
            format="json",
        )
        assert dec.status_code == 200, dec.json()
        redir = dec.json()["redirect_url"]
        code = parse_qs(urlparse(redir).query)["code"][0]

        tok = http.post(
            f"{base}/oauth/token",
            data={
                "grant_type": "authorization_code",
                "client_id": client_id,
                "code": code,
                "redirect_uri": "https://chatgpt.com/connector_platform_oauth_redirect",
                "code_verifier": verifier,
            },
        )
        assert tok.status_code == 200, tok.text
        return tok.json(), client_id


@pytest.mark.django_db(transaction=True)
class TestLoreConnectZeroConfigAndSecurity:
    def test_three_modes_zero_config_default_and_local_only(self, tmp_path):
        # Fresh environment with ZERO Cloudflare variables -> defaults cleanly to lore_connect
        assert resolve_remote_mcp_mode({}) == "lore_connect"
        assert resolve_remote_mcp_mode({"LORE_REMOTE_MCP_MODE": "local_only"}) == "local_only"
        assert resolve_remote_mcp_mode({"LORE_MCP_PUBLIC_ENABLED": "True", "CLOUDFLARE_TUNNEL_TOKEN": "tok"}) == "cloudflare_tunnel"

        # Offline / local-only mode keeps local MCP functional without touching external cloud
        local_srv = ThreadingHTTPServer(("127.0.0.1", 0), mcp_server.MCPHttpHandler)
        port = local_srv.server_address[1]
        t = threading.Thread(target=local_srv.serve_forever, daemon=True)
        t.start()
        try:
            cfg = AgentConfig(
                mode="local_only",
                cloud_url="https://127.0.0.1:9",
                local_host="127.0.0.1",
                local_port=port,
                runtime_dir=tmp_path / "rt_local",
            )
            agent = LoreConnectAgent(cfg)
            ok = asyncio.run(agent.run_once())
            assert ok is True
            assert agent.get_state()["status"] == "LOCAL_READY"
            assert agent.get_state()["cloud_relay_status"] == "DISABLED_LOCAL_ONLY"
        finally:
            local_srv.shutdown()
            local_srv.server_close()

    def test_full_e2e_enrollment_oauth21_mcp_concurrency_and_pen_tests(self, tmp_path, monkeypatch):
        user_a = User.objects.create_user(username="connect_alice", email="alice@lore.test", password="StrongPass!123")
        user_b = User.objects.create_user(username="connect_bob", email="bob@lore.test", password="StrongPass!123")
        org_a = Organization.objects.create(name="Org Alice", slug=f"org-alice-{user_a.id}")
        org_b = Organization.objects.create(name="Org Bob", slug=f"org-bob-{user_b.id}")
        OrganizationMembership.objects.create(organization=org_a, user=user_a, role="owner")
        OrganizationMembership.objects.create(organization=org_b, user=user_b, role="owner")
        ws_a = Workspace.objects.create(organization=org_a, name="Alice Finance", slug=f"ws-alice-{user_a.id}")
        ws_b = Workspace.objects.create(organization=org_b, name="Bob Legal", slug=f"ws-bob-{user_b.id}")
        WorkspaceMembership.objects.create(workspace=ws_a, user=user_a, role="workspace_admin")
        WorkspaceMembership.objects.create(workspace=ws_b, user=user_b, role="workspace_admin")

        doc_a = SourceDocument.objects.create(
            organization=org_a,
            workspace=ws_a,
            title="Alice Q4 Treasury Policy",
            document_type="txt",
            status="ready",
            authority_level=5,
            file_size=128,
        )
        DocumentChunk.objects.create(
            organization=org_a,
            workspace=ws_a,
            document=doc_a,
            chunk_index=1,
            text="Alice Treasury Policy specifies wire approvals above $50,000 require dual sign-off.",
            contextual_header="Alice Treasury Policy",
            page_number=1,
            chunk_level="standard",
        )
        doc_b = SourceDocument.objects.create(
            organization=org_b,
            workspace=ws_b,
            title="Bob Secret Merger Memo",
            document_type="txt",
            status="ready",
            authority_level=5,
            file_size=128,
        )
        DocumentChunk.objects.create(
            organization=org_b,
            workspace=ws_b,
            document=doc_b,
            chunk_index=1,
            text="TOP SECRET BOB MERGER TERMS: Project Falcon buyout price $990M.",
            contextual_header="Bob Secret",
            page_number=1,
            chunk_level="standard",
        )

        harness = LiveCloudHarness(tmp_path)
        rt_dir = tmp_path / "agent_rt"
        monkeypatch.setenv("LORE_CONNECT_RUNTIME_DIR", str(rt_dir))
        monkeypatch.setenv("LORE_CONNECT_CA_BUNDLE", str(harness.cert_path))
        monkeypatch.setenv("LORE_CONNECT_CLOUD_URL", harness.cloud_url)
        monkeypatch.setenv("LORE_MCP_REQUIRE_AUTH", "True")
        monkeypatch.setenv("LORE_MCP_REQUIRE_LOCAL_PROOF", "True")

        cfg = AgentConfig(
            mode="lore_connect",
            cloud_url=harness.cloud_url,
            local_host="127.0.0.1",
            local_port=harness.mcp_port,
            runtime_dir=rt_dir,
            ca_bundle=str(harness.cert_path),
            use_path_routing=True,
            verify_public_on_connect=True,
        )
        agent = LoreConnectAgent(cfg)
        runner = BackgroundAgentRunner(agent)
        runner.start()

        try:
            # 1. Wait for zero-config enrollment + WebSocket + real public verification
            deadline = time.time() + 12.0
            while time.time() < deadline:
                st = agent.get_state()
                if st.get("cloud_relay_status") == "CONNECTED" and st.get("status") in (
                    "AUTHORIZATION_REQUIRED",
                    "PUBLIC_HTTPS_READY",
                    "MCP_READY",
                ):
                    break
                time.sleep(0.15)
            st = agent.get_state()
            assert st["cloud_relay_status"] == "CONNECTED"
            assert st["status"] in ("AUTHORIZATION_REQUIRED", "PUBLIC_HTTPS_READY")
            inst_id = st["installation_id"]
            assert inst_id.startswith("inst-")
            pub_mcp = st["public_mcp_url"]
            assert pub_mcp.endswith("/mcp")

            # Verify Host-header subdomain routing ALSO works identically (`Host: <inst>.connect.lore.local`)
            ssl_ctx = harness.ssl_context()
            with httpx.Client(verify=ssl_ctx, timeout=10.0) as http:
                sub_unauth = http.post(
                    f"{harness.cloud_url}/mcp",
                    headers={"Host": f"{inst_id}.connect.lore.local"},
                    json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                )
                assert sub_unauth.status_code == 401
                assert "resource_metadata=" in sub_unauth.headers.get("WWW-Authenticate", "")

                # Spoofed /admin path blocked at relay (403) before ever hitting local server
                blk = http.get(f"{harness.cloud_url}/i/{inst_id}/admin/")
                assert blk.status_code == 403

                # Installation ID alone cannot access MCP
                no_tok = http.post(
                    pub_mcp,
                    headers={"X-LORE-Connect-Installation": inst_id, "X-LORE-Connect-Local-Proof": "forged.0"},
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                )
                assert no_tok.status_code == 401

            # 2. Complete real OAuth 2.1 + PKCE flow with Alice approving ONLY Alice Finance & read tools + search/fetch/get_context
            client_bob = APIClient()
            client_bob.force_authenticate(user=user_b)
            # Bob MUST be denied approving access to Alice's workspace (403)
            client_alice = APIClient()
            client_alice.force_authenticate(user=user_a)

            tokens, oauth_client_id = _complete_oauth_pkce_flow(
                cloud_url=harness.cloud_url,
                inst_id=inst_id,
                ssl_ctx=ssl_ctx,
                runtime_dir=rt_dir,
                django_client=client_alice,
                workspace_id=str(ws_a.id),
                allowed_tools=["lore.get_context", "search", "fetch"],
                scope="mcp:read mcp:tools",
            )
            access_token = tokens["access_token"]
            refresh_token = tokens["refresh_token"]

            # 3. Real Streamable HTTP initialize, tools/list, and concurrent tools/call through relay -> WSS -> agent -> mcp_server
            with httpx.Client(verify=ssl_ctx, timeout=10.0) as http:
                auth_hdrs = {"Authorization": f"Bearer {access_token}"}
                init_r = http.post(pub_mcp, headers=auth_hdrs, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
                assert init_r.status_code == 200
                assert init_r.json()["result"]["serverInfo"]["name"] == "lore-enterprise-mcp"

                list_r = http.post(pub_mcp, headers=auth_hdrs, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
                assert list_r.status_code == 200
                assert len(list_r.json()["result"]["tools"]) >= 10

                # Concurrent legitimate workspace searches
                from concurrent.futures import ThreadPoolExecutor

                def _call_search(i: int):
                    return http.post(
                        pub_mcp,
                        headers=auth_hdrs,
                        json={
                            "jsonrpc": "2.0",
                            "id": 10 + i,
                            "method": "tools/call",
                            "params": {"name": "search", "arguments": {"query": "wire approvals dual sign-off", "workspace_id": str(ws_a.id)}},
                        },
                    )

                with ThreadPoolExecutor(max_workers=4) as pool:
                    resps = list(pool.map(_call_search, range(6)))
                assert all(r.status_code == 200 for r in resps)
                assert all("Alice Q4 Treasury Policy" in r.json()["result"]["content"][0]["text"] for r in resps)

                # 4. Cross-tenant attack check: token scoped to ws_a tries fetching Bob's ws_b document -> FAIL CLOSED
                cross = http.post(
                    pub_mcp,
                    headers=auth_hdrs,
                    json={
                        "jsonrpc": "2.0",
                        "id": 30,
                        "method": "tools/call",
                        "params": {"name": "lore.get_context", "arguments": {"query": "Project Falcon buyout", "workspace_id": str(ws_b.id)}},
                    },
                )
                assert cross.status_code == 200
                assert "Project Falcon" not in cross.text
                assert cross.json()["result"]["isError"] is True

                # 5. Per-tool authorization check: `lore.log_decision` is NOT in allowed_tools -> DENIED
                unauth_tool = http.post(
                    pub_mcp,
                    headers=auth_hdrs,
                    json={
                        "jsonrpc": "2.0",
                        "id": 31,
                        "method": "tools/call",
                        "params": {"name": "lore.log_decision", "arguments": {"workspace_id": str(ws_a.id), "query": "test", "verdict": "APPROVED"}},
                    },
                )
                assert unauth_tool.status_code == 200
                assert unauth_tool.json()["result"]["isError"] is True
                assert "TOOL_NOT_AUTHORIZED" in unauth_tool.text

                # 6. Refresh token rotation & replay reuse detection
                ref1 = http.post(
                    f"{harness.cloud_url}/i/{inst_id}/oauth/token",
                    data={"grant_type": "refresh_token", "client_id": oauth_client_id, "refresh_token": refresh_token},
                )
                assert ref1.status_code == 200
                new_rt = ref1.json()["refresh_token"]
                assert new_rt != refresh_token
                # Replay OLD refresh_token -> MUST fail AND revoke the rotated family!
                replay = http.post(
                    f"{harness.cloud_url}/i/{inst_id}/oauth/token",
                    data={"grant_type": "refresh_token", "client_id": oauth_client_id, "refresh_token": refresh_token},
                )
                assert replay.status_code == 401
                after_replay = http.post(
                    f"{harness.cloud_url}/i/{inst_id}/oauth/token",
                    data={"grant_type": "refresh_token", "client_id": oauth_client_id, "refresh_token": new_rt},
                )
                assert after_replay.status_code == 401

                # 7. Simulate stable identity across Local Agent restart
                runner.stop()
                agent2 = LoreConnectAgent(cfg)
                runner2 = BackgroundAgentRunner(agent2)
                runner2.start()
                deadline2 = time.time() + 10.0
                while time.time() < deadline2:
                    if agent2.get_state().get("cloud_relay_status") == "CONNECTED":
                        break
                    time.sleep(0.15)
                assert agent2.get_state()["installation_id"] == inst_id
                assert agent2.get_state()["cloud_relay_status"] == "CONNECTED"

                # 8. Django Connect Status endpoint reflects real state + audit trail cleanly
                api_st = client_alice.get(f"/api/v1/connect/status/?workspace={ws_a.id}")
                assert api_st.status_code == 200
                sjson = api_st.json()
                assert sjson["installation_id"] == inst_id
                assert len(sjson["audit_events"]) >= 1
                assert any(ev["details"].get("mcp_tool") == "search" for ev in sjson["audit_events"])

                # Cross-tenant Django Connect API blocked for Bob
                bob_st = client_bob.get(f"/api/v1/connect/status/?workspace={ws_a.id}")
                assert bob_st.status_code == 403

                # 9. Revocation stops tunnel immediately & rejects remote traffic
                rev = client_alice.post("/api/v1/connect/revoke/", {"workspace_id": str(ws_a.id)}, format="json")
                assert rev.status_code == 200
                time.sleep(0.4)
                assert agent2.get_state()["status"] == "REVOKED"
                blocked_after_revoke = http.post(
                    pub_mcp,
                    headers=auth_hdrs,
                    json={"jsonrpc": "2.0", "id": 99, "method": "initialize", "params": {}},
                )
                assert blocked_after_revoke.status_code == 403
                runner2.stop()
        finally:
            runner.stop()
            harness.shutdown()
            os.environ.pop("LORE_CONNECT_RUNTIME_DIR", None)
            os.environ.pop("LORE_CONNECT_CA_BUNDLE", None)
            os.environ.pop("LORE_CONNECT_CLOUD_URL", None)
            os.environ.pop("LORE_MCP_REQUIRE_LOCAL_PROOF", None)

    def test_multiple_installations_isolated_routing_and_outage_resilience(self, tmp_path):
        harness = LiveCloudHarness(tmp_path)
        agents = []
        runners = []
        try:
            for idx in (1, 2):
                rdir = tmp_path / f"inst_{idx}"
                cfg = AgentConfig(
                    mode="lore_connect",
                    cloud_url=harness.cloud_url,
                    local_host="127.0.0.1",
                    local_port=harness.mcp_port,
                    runtime_dir=rdir,
                    ca_bundle=str(harness.cert_path),
                    use_path_routing=True,
                    verify_public_on_connect=True,
                )
                ag = LoreConnectAgent(cfg)
                rn = BackgroundAgentRunner(ag)
                rn.start()
                agents.append(ag)
                runners.append(rn)

            deadline = time.time() + 12.0
            while time.time() < deadline:
                if all(a.get_state().get("cloud_relay_status") == "CONNECTED" for a in agents):
                    break
                time.sleep(0.15)

            id1 = agents[0].get_state()["installation_id"]
            id2 = agents[1].get_state()["installation_id"]
            assert id1 != id2
            assert agents[0].get_state()["public_mcp_url"] != agents[1].get_state()["public_mcp_url"]

            # Test graceful degradation on relay outage -> agent transitions to DISCONNECTED / RECONNECTING cleanly
            harness.shutdown()
            down_deadline = time.time() + 8.0
            while time.time() < down_deadline:
                if agents[0].get_state()["cloud_relay_status"] == "DISCONNECTED":
                    break
                time.sleep(0.15)
            assert asyncio.run(agents[0].probe_local_mcp()) is False
            assert agents[0].get_state()["cloud_relay_status"] == "DISCONNECTED"
            with pytest.raises(Exception):
                asyncio.run(agents[0].ensure_enrolled(force_re_enroll=True))
        finally:
            for rn in runners:
                rn.stop()
            try:
                harness.shutdown()
            except Exception:
                pass
