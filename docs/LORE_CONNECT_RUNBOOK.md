# LORE Connect — Operator Runbook & Rollback Plan

## 1. Local Installation Operation (Zero-Config Modes)

Supported `LORE_REMOTE_MCP_MODE` settings:
- **`lore_connect`** *(default)*: Runs `python -m lore_connect run` alongside `mcp_server.py`. Auto-enrolls installation ID + Ed25519 keypair, opens outbound WSS to `LORE_CONNECT_CLOUD_URL`, exposes `https://<inst-id>.<domain>/mcp`.
- **`cloudflare_tunnel`**: Legacy self-hosted mode using `backend/mcp_tunnel_manager.py` and operator-supplied `CLOUDFLARE_TUNNEL_TOKEN` + `LORE_MCP_PUBLIC_HOSTNAME`.
- **`local_only`**: Runs `127.0.0.1:8001/mcp` strictly on localhost without remote relay or tunnel.

### Common Local CLI Commands
- Check status: `python -m lore_connect status --json`
- Enroll / verify manually: `python -m lore_connect enroll`
- Clean shutdown: `python -m lore_connect stop` (or `Stop_LORE.ps1` / `Stop_LORE.bat`)
- Permanent revocation: `python -m lore_connect revoke`

---

## 2. Cloud Relay Deployment (`deploy/connect-cloud/`)

### Docker Compose + Wildcard TLS (Caddy)
1. Configure DNS wildcard `*.connect.yourdomain.com` -> Load Balancer / Caddy public IP.
2. Set environment:
   ```bash
   export LORE_CONNECT_DOMAIN=connect.yourdomain.com
   export LORE_CONNECT_SIGNING_KEY_PEM="$(cat ed25519.pem)"
   ```
3. Launch:
   ```bash
   docker compose -f deploy/connect-cloud/docker-compose.connect.yml up -d --build
   ```
4. Verify:
   - `GET https://connect.yourdomain.com/healthz` -> HTTP `200` (`"status": "ok"`)
   - `GET https://connect.yourdomain.com/.well-known/jwks.json` -> Ed25519 JWK public key
   - `GET https://connect.yourdomain.com/metrics` -> Prometheus counters (`restrict /metrics internally`)

### Kubernetes Deployment
1. Create secret `lore-connect-signing-keys` containing `ed25519.pem`.
2. Apply `deploy/connect-cloud/k8s-manifest.yaml`.
3. Ensure `cert-manager` DNS-01 `ClusterIssuer` provisions wildcard secret `lore-connect-wildcard-tls` for `*.connect.lore.dev`.

---

## 3. Incident Operations

- **Monitoring Alerts:** Alert when `lore_connect_active_tunnels` drops >30% in 1m, `lore_connect_auth_failures_total` spikes (credential stuffing / expired JWKS), or `lore_connect_proxy_errors_total` exceeds 5% of `lore_connect_requests_total`.
- **Credential Rotation:** Installations automatically refresh 15m JWTs via `POST /api/v1/connect/token/refresh` using Ed25519-signed single-use refresh tokens.
- **Compromised Installation Revocation:** Call `POST /api/v1/connect/revoke` (or Dashboard **Connect LORE -> Revoke Installation**) — terminates WebSocket immediately and blacklists all refresh families.

---

## 4. Rollback Plan

1. **Immediate Feature Toggle Rollback (Zero Data Loss):**
   - Set `LORE_REMOTE_MCP_MODE=local_only` or `LORE_REMOTE_MCP_MODE=cloudflare_tunnel` (in `.env` or Dashboard **Connect LORE** mode switcher) and restart via `.\Stop_LORE.ps1` -> `.\start_lore.ps1`.
   - Local MCP (`127.0.0.1:8001`), RAG, ingestion workers, SQLite/Postgres, and Qdrant remain completely unaffected.
2. **Cloud Relay Rollback:**
   - Roll back Kubernetes `Deployment/lore-connect-cloud` (`kubectl rollout undo deployment/lore-connect-cloud`) or stop Compose stack (`docker compose -f deploy/connect-cloud/docker-compose.connect.yml down`), preserving `/var/lib/lore-connect` volume (`connect_cloud.sqlite3` + signing key).
3. **Full Git Code Rollback:**
   - `git checkout enterprise` (pre-branch baseline) or revert `apps.connect` / `lore_connect` commits cleanly; no Django DB schema migrations were added by `apps.connect`, so database downgrade is not required.
