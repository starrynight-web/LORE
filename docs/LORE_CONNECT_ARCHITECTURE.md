# LORE Connect — Architecture Specification

## 1. Purpose & Design Principles

LORE Connect enables zero-configuration remote HTTPS MCP connectivity for LORE Enterprise installations without requiring users to create Cloudflare accounts, purchase domains, configure DNS records, create Cloudflare Tunnels, copy tunnel tokens, configure firewall port-forwarding, or manage TLS certificates manually.

Core invariants:
- **Zero shared installer secrets:** No downloadable LORE package contains a static shared credential. Every installation generates its own Ed25519 keypair and DNS-safe installation ID (`inst-<12 hex>`).
- **Zero cloud document storage:** LORE Connect Cloud never stores, caches, indexes, or chunks user documents, embeddings, or database backups; it acts strictly as an authenticated reverse WebSocket/OAuth relay and metadata audit store.
- **Zero-trust end-to-end enforcement:** External AI client requests carry EdDSA-signed OAuth 2.1 JWTs bound to a specific user, workspace, organization, role, `allowed_tools`, and `installation_id`. Local `mcp_server.py` cryptographically verifies the JWT locally against pinned Ed25519 JWKS keys and enforces Django `WorkspaceMembership` / `OrganizationMembership` before executing any tool.
- **Zero-config three-mode support:**
  1. `lore_connect` (default): Outbound managed relay + OAuth 2.1.
  2. `cloudflare_tunnel` (advanced self-hosted): Named Cloudflare Tunnel via `backend/mcp_tunnel_manager.py`.
  3. `local_only`: Private `127.0.0.1:8001/mcp` only.

---

## 2. System Topology

```text
ChatGPT / Gemini MCP Client
   │  1) Unauthenticated /mcp -> 401 + WWW-Authenticate (RFC 9728)
   │  2) OAuth 2.1 + PKCE S256 -> EdDSA Access Token (15m) + Rotating Refresh Token
   │  3) HTTPS Streamable HTTP -> https://<installation-id>.<connect-domain>/mcp
   ▼
LORE Connect Cloud (`connect_cloud/relay.py`)
   │  • Validates Host subdomain -> installation_id
   │  • Validates EdDSA JWT + non-revoked jti + installation status + rate/size limits
   │  • Strips spoofable X-LORE-* headers; forwards over persistent WebSocket
   ▼
Persistent Outbound WSS Tunnel (`/relay/ws`)   <-- Outbound only, 0 inbound ports
   ▲
LORE Local Agent (`backend/lore_connect/local_agent.py`)
   │  • Stores Ed25519 keypair + relay tokens + local_proof_secret in OS SecretStore
   │  • Enforces path allowlist (/mcp, /sse, /health, /healthz, /) -> blocks /admin & DB
   │  • Injects X-LORE-Connect-Local-Proof HMAC + preserves OAuth Bearer JWT
   ▼
Local MCP Streamable HTTP Server (`backend/mcp_server.py` on 127.0.0.1:8001)
   • Verifies EdDSA OAuth JWT signature against pinned JWKS + local proof HMAC
   • Resolves Django User, workspace_id, role ceiling, allowed_tools, scopes
   • Executes governed RAG/retrieval/compliance tools + logs AuditEvent
```

---

## 3. WebSocket Relay Protocol & Lifecycle

- **Connection:** Local Agent connects outbound via WSS (`wss://<cloud-host>/relay/ws`) using short-lived relay EdDSA JWT + `X-Installation-ID`.
- **Handshake:** Relay replies `hello_ack` (`installation_id`, `pod_id`, `max_inflight`, `public_mcp_url`).
- **Multiplexing & Backpressure:** Each inbound HTTPS request receives a UUID `request_id`, bounded by per-installation `asyncio.Semaphore(max_inflight)` (`32` default). Exceeding capacity returns HTTP `503` + `Retry-After: 2`.
- **Heartbeats & Reconnect:** WebSocket ping every `20s` (`ping_timeout=15s`). Network drops trigger jittered exponential backoff (`1s` -> `30s` max). State transitions: `CONNECTING` -> `RELAY_CONNECTED` -> `PUBLIC_HTTPS_READY` -> `AUTHORIZATION_REQUIRED` / `MCP_READY` (or `RECONNECTING` / `OFFLINE` / `REVOKED`).
- **Offline Behavior:** If cloud relay is unreachable or revoked, local REST API (`127.0.0.1:8000`), local MCP (`127.0.0.1:8001`), ingestion workers, and retrieval stay 100% functional.
- **Consent Push Channel:** Cloud pushes `oauth_consent_request` frames to Local Agent -> visible in Dashboard **Connect LORE** -> approved/denied locally inside authenticated Django session (`POST /api/v1/connect/consent/approve/`).

---

## 4. Client Compatibility Differences

| Client Surface | Transport & Discovery | Auth Flow | Operational Differences & Limitations |
| --- | --- | --- | --- |
| **ChatGPT Custom MCP / Developer Mode** | Streamable HTTP (`POST /mcp`, optional SSE `GET /mcp`) | RFC 9728 / RFC 8414 OAuth 2.1 + RFC 7591 Dynamic Client Registration + PKCE `S256` | Requires ChatGPT plan/workspace supporting custom remote MCP servers and publicly trusted wildcard TLS cert. |
| **OpenAI Secure MCP Tunnel / Enterprise Connectors** | Streamable HTTP | OAuth 2.1 or scoped Bearer enterprise connector auth | Enterprise org admin policies may restrict custom external URLs or scopes (`mcp:read` vs `mcp:tools`). |
| **Gemini CLI (`~/.gemini/settings.json`)** | Streamable HTTP (`httpUrl`) | Loopback OAuth 2.1 (`127.0.0.1`) or Bearer token header | Supports local/public Streamable HTTP endpoints directly via `httpUrl`; loopbacks allowed explicitly in `/oauth/register`. |
| **Gemini Web / Google AI Studio / Agent SDKs** | Streamable HTTP | Platform-dependent OAuth 2.1 / API header auth | Consumer `gemini.google.com` remote third-party MCP support depends on Google account rollout; AI Studio & Agent SDKs require verified public HTTPS TLS. |

*(Client compatibility cannot be certified as connected until tested against live deployed DNS + TLS + external AI clients.)*
