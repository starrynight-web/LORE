# LORE Connect — Threat Model (STRIDE & Zero-Trust Boundaries)

## 1. Trust Boundaries

1. **TB-1: Untrusted Public Internet <-> LORE Connect Cloud Relay**
2. **TB-2: LORE Connect Cloud Relay <-> LORE Local Agent (`WSS /relay/ws`)**
3. **TB-3: LORE Local Agent <-> Local LORE Host (`127.0.0.1:8001` MCP Server vs Admin/DB/Redis/Qdrant)**

LORE Connect assumes **TB-2 (the Cloud Relay itself) is untrusted with local authorization decisions or local credentials**.

---

## 2. STRIDE Threat Matrix & Mitigations

| Threat | Vector | Implemented Defense |
| --- | --- | --- |
| **Spoofing (User / Workspace)** | Forged `X-User` or `X-Workspace-ID` headers sent to Cloud Relay or forged `X-LORE-*` headers from external attacker | Cloud strips all inbound `X-LORE-*` headers before proxying (`relay.py`). Local `mcp_server.py` authenticates solely via cryptographically verified EdDSA JWT (`iss`, `aud`, `exp`, `installation_id`) + local DB user/membership lookup (`_authorize_workspace_for_context`). |
| **Spoofing (Installation Hijack)** | Attacker attempts to enroll under another installation's `installation_id` | First enrollment pins `public_key_b64` (Ed25519) in `installations` table. Subsequent enrollments or refreshes for an existing `installation_id` fail closed (`403` / `401`) unless signed by the matching private key over a single-use cryptographic server challenge. |
| **Tampering / Confused Deputy** | Compromised relay or malicious HTTP request attempts to invoke `django admin`, `/api/v1/`, Redis, Qdrant, or unauthorized workspace tools | Local Agent enforces strict `ALLOWED_LOCAL_PATHS` (`{/mcp, /sse, /health, /healthz, /}`), blocking `/admin`, `/api/`, `/media/`. `mcp_server.py` enforces per-tool authorization (`allowed_tools`, `scopes`: read vs `mcp:tools`), workspace/org isolation, and role ceilings (`_resolve_effective_role`). |
| **Replay / Token Theft** | Replay of intercepted OAuth authorization codes, refresh tokens, or local capability proofs | OAuth authorization codes are single-use (`code_used=1`) + bound to PKCE `S256` (`code_challenge`), `client_id`, and `redirect_uri`. Refresh tokens use single-use rotation (`rotate_refresh_token`); **reusing any rotated refresh token immediately revokes the entire `family_id`**. Local Agent HMAC proof includes a ±120s timestamp window. |
| **Elevation of Privilege** | AI client requests `user_role="owner"` or cross-workspace document `fetch` | `mcp_server.py` caps role via `_resolve_effective_role` to the user's real `WorkspaceMembership` / `OrganizationMembership`, forces `allowed_workspace_id` / `allowed_organization_id` from the OAuth JWT, and blocks unauthorized OCR local filesystem reads outside `MEDIA_ROOT`. |
| **Repudiation** | Remote AI tool execution without trace | Cloud records metadata-only `relay_audit_logs` (`event_type`, `installation_id`, `client_id`, `user_id`, `workspace_id`, `trace_id`, `status_code`); Local `mcp_server.py` records Django `AuditEvent` per tool execution (`mcp_tool`, `client_id`, `installation_id`, `token_id`, `via_lore_connect`, `allowed`). |
| **Information Disclosure** | Leakage of local DB passwords, Redis/Qdrant tokens, installation keys, or document text to cloud | Local Agent stores keys in OS DPAPI (`windows_dpapi`), Keychain (`macos_keychain`), `secret-tool` (`linux_secret_service`), or `0600` PBKDF2-Fernet vault; `local_proof_secret` never leaves localhost; Cloud DB stores zero document text/chunks. |
| **Denial of Service** | Enrollment flooding, large JSON bodies, slow local client holding WebSocket slots | Per-IP enrollment rate limiting (`LORE_CONNECT_ENROLL_RPM`), per-installation MCP RPM (`LORE_CONNECT_MCP_RPM`), `MAX_REQUEST_BYTES` (`2 MB`, HTTP `413`), concurrency semaphore (`MAX_INFLIGHT=32`, HTTP `503`), and `PROXY_TIMEOUT_SECONDS` (`60s`, HTTP `504`). |

---

## 3. Revocation Guarantees

Calling `POST /api/v1/connect/revoke` (signed with installation private key or valid relay JWT):
1. Marks installation `revoked` in Cloud `installations` table.
2. Revokes all active OAuth and relay refresh token families (`revoked=1`).
3. Pushes immediate `{"type": "revoke"}` frame down active WebSocket and closes socket (`4003`).
4. Local Agent persists `revoked=True` in `SecretStore`, transitions permanently to `REVOKED`, and Local `mcp_server.py` immediately rejects any in-flight cached OAuth JWT (`403`).
