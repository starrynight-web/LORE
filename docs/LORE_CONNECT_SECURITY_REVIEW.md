# LORE Connect — Security Review & Acceptance Certification Report

**Branch:** `fix/prompt-8-12-ingestion-mcp`  
**Date:** 2026-12-04  

---

## 1. Honest Acceptance Status

| Acceptance Gate | Status | Evidence & Scope |
| --- | --- | --- |
| **Zero-Config Local Agent, Enrollment, OAuth 2.1 + PKCE, Relay Server & Dashboard UX** | **IMPLEMENTED & VERIFIED LOCALLY (Real TLS/WSS Processes)** | Real `ConnectCloudServer` (`aiohttp` + `websockets` + Ed25519 + SQLite), real `LoreConnectAgent`, real `MCPHttpHandler`, real `Django` `/api/v1/connect/*` API, and Next.js `ConnectLoreView` tested together over TLS sockets and WebSockets (**86 passed, 0 failed** across `test_lore_connect_e2e_and_security.py`, `test_mcp_tunnel_and_security_p812.py`, `test_mcp_interface.py`, `test_multi_format_and_mcp_fixes.py`, `test_retrieval_loopholes_and_mcp.py`, `test_ingestion_reliability_p812.py`, and `test_visual_settlement_integration.py` in `74.64s`). |
| **Three Connectivity Modes Retained (`lore_connect`, `cloudflare_tunnel`, `local_only`)** | **VERIFIED** | Zero Cloudflare env vars resolves cleanly to `lore_connect`; `cloudflare_tunnel` (named `cloudflared`) retained intact; `local_only` keeps localhost MCP working cleanly (`start_lore.ps1`, `Stop_LORE.ps1` `0` PowerShell syntax errors). |
| **Deployed Public Cloud Service (`https://<id>.<domain>/mcp` on Real Public DNS + CA TLS)** | **NOT DEPLOYED / BLOCKED ON EXTERNAL INFRA** | No cloud hosting provider credentials (`flyctl`/`railway`/Kubernetes cluster), `docker` daemon, or public wildcard domain (`*.<domain>`) exist on this Windows workstation. Deployment manifests are ready under `deploy/connect-cloud/`. |
| **Live ChatGPT & Gemini Real-Client Connections** | **NOT TESTED AGAINST LIVE EXTERNAL CLIENTS** | `gemini` CLI is not installed on this host, and no public internet domain is active to point OpenAI ChatGPT Custom MCP / Google Gemini to. Per specification, client compatibility is **not claimed as live-connected** until verified against the deployed public service with actual clients. |

---

## 2. Security Controls Audited & Verified

1. **Zero Embedded Global Installer Secrets:**
   - Every installation generates a unique Ed25519 keypair and DNS-safe `installation_id` (`inst-<12 hex>`) inside OS-protected storage (`backend/lore_connect/credentials.py`: Windows DPAPI `CryptProtectData`, macOS Keychain `security`, Linux `secret-tool`, or `0600` PBKDF2-Fernet fallback).
   - Enrollment requires a single-use cryptographic challenge (`/api/v1/connect/challenge`) signed with the installation's Ed25519 private key. Re-enrolling a different key under an existing `installation_id` fails with HTTP `403`.
2. **Relay Is Not an Authorization Bypass:**
   - Cloud Relay (`connect_cloud/relay.py`) strips inbound `X-LORE-*` headers before proxying over WSS (`/relay/ws`).
   - Local Agent (`backend/lore_connect/local_agent.py`) enforces strict `ALLOWED_LOCAL_PATHS` (`{/mcp, /sse, /health, /healthz, /}` — verified `/admin/` returns `403`), injects short-lived `X-LORE-Connect-Local-Proof` HMAC (never leaving localhost), and preserves the external OAuth Bearer JWT verbatim.
   - Local `backend/mcp_server.py` (`_authenticate_lore_connect_oauth_jwt`) independently verifies the EdDSA JWT signature against pinned Ed25519 JWKS public keys, enforces `installation_id` match, rejects revoked installations (`403`), resolves the real active Django `User`, bounds roles via `_resolve_effective_role`, enforces workspace/organization isolation (`_authorize_workspace_for_context`), enforces per-tool allowlists + OAuth scopes (`_authorize_mcp_tool_for_context`), and writes Django `AuditEvent` records (`mcp_tool`, `client_id`, `installation_id`, `via_lore_connect`, `allowed`).
3. **OAuth 2.1 + PKCE + Refresh Rotation Reuse Detection:**
   - Dynamic client registration (`/oauth/register`) restricts redirect URIs to `https://` or `http://localhost|127.0.0.1` loopback.
   - PKCE `S256` is mandatory; mismatched `code_verifier` fails (`400`).
   - Refresh tokens rotate on every use (`rotate_refresh_token`); replaying any already-rotated refresh token triggers automatic family-wide revocation (`401` on both old and newly rotated tokens).
4. **Cross-Tenant, Unauthorized Tool & Revocation Penetration Tests Verified Live:**
   - Installation ID alone without valid JWT (`401`).
   - Cross-workspace `lore.get_context` attempt by Alice's token against Bob's workspace (`PERMISSION_DENIED` / `TENANT_ISOLATION_VIOLATION`, zero secret leak).
   - Disallowed tool `lore.log_decision` under narrowed `allowed_tools` (`PERMISSION_DENIED` / `TOOL_NOT_AUTHORIZED`).
   - Non-admin / cross-tenant Django `/api/v1/connect/status/?workspace=<other>` (`403`).
   - Instant revocation (`POST /api/v1/connect/revoke/`) pushes `revoke` frame over WebSocket, marks local state `REVOKED`, and rejects subsequent `/mcp` calls (`403`).
5. **Rate Limits, Body Caps, Backpressure & Graceful Shutdown:**
   - Enrollment RPM (`429` + `Retry-After`), per-installation MCP RPM (`429`), `MAX_REQUEST_BYTES` (`413`), `MAX_INFLIGHT` concurrency semaphore (`503`), and `_on_shutdown` WebSocket close (`1001`) all enforced.

---

## 3. Code & Infrastructure Quality Notes

- During live outage testing, `aiohttp` graceful cleanup initially held open WebSocket connections for the default 60s server shutdown wait; resolved by adding `ConnectCloudServer._on_shutdown` to close active `tunnels` immediately on server shutdown.
- Notice `docker-compose.yml` was also audited and cleaned to include a single `lore_connect_agent` sidecar (`profiles: ["connect"]`) sharing `connect_state:/var/lib/lore/connect` with `backend` and `mcp_server`.
- Frontend `ConnectLoreView.tsx` compiles and passes `tsc --noEmit` (`0` errors), `next build`, and ESLint (`0` errors, `0` warnings).
