# LORE Connect Cloud — Cost & Capacity Model

## 1. Per-Installation Resource Footprint (Steady-State Estimates)

Because LORE Connect Cloud does **not** store, parse, embed, or index documents, resource consumption scales solely with active WebSocket connections and MCP JSON-RPC request throughput:

| Resource Dimension | Cost / Consumption per Connected Installation | Peak Active Burst Allowance |
| --- | --- | --- |
| **WebSocket File Descriptor + Buffers** | `1` TCP socket (`~32 KB` kernel buffers) + Python `aiohttp` session (`~18 KB`) ≈ **`50 KB` RAM** | `<= 32` concurrent inflight tasks (`~2 MB` transient peak) |
| **Relay Metadata Storage (SQLite / Postgres)** | `~2 KB` (installation row + 1–2 refresh families) + `~400 bytes` per audited MCP request | Bounded 30–90 day audit log retention |
| **Heartbeat Bandwidth** | 20s ping/pong (`~128 bytes` every 20s) ≈ **`~16.6 MB / month`** idle per installation | Negligible |
| **Active MCP Payload Bandwidth** | Avg `4 KB` query + `12 KB` evidence JSON per `tools/call` | `2 MB` max body hard cap (`HTTP 413`) |
| **CPU Usage** | Idle heartbeat: `< 0.05 ms/sec`; Active proxying + EdDSA JWT verify: `~0.4 ms` per MCP request | 1 vCPU sustains **~1,500–2,000 proxied MCP req/sec** (`aiohttp` + `PyJWT` Ed25519) |

---

## 2. Scaling Tiers & Estimated Monthly Cloud Infrastructure Cost

*Assumptions:* Cloud VM / managed container pricing comparable to AWS Fargate / Fly.io / GCP Cloud Run / Hetzner+Managed LB (`~300` MCP calls/day/active installation, `30%` concurrent WebSocket online ratio, `100:1` ratio of lightweight metadata writes to reads).

| Tier | Registered Installations | Concurrent Online Tunnels (30%) | Compute (Relay Pods) | DB + Cache + Wildcard TLS LB | Estimated Monthly Total | Est. Cost / Active Installation / Month |
| --- | --- | --- | --- | --- | --- | --- |
| **Starter / Launch** | `1,000` | `300` | `2 x (0.5 vCPU, 512 MB)` (~$18) | Small Postgres (`$15`) + Caddy/LB (`$10`) | **`~$43 / mo`** | **`$0.043`** (`$0.14` per online seat) |
| **Growth** | `10,000` | `3,000` | `3 x (1 vCPU, 1 GB)` (~$60) | Postgres (`$45`) + Redis Pub/Sub (`$20`) + LB/Egress (`$25`) | **`~$150 / mo`** | **`$0.015`** |
| **Enterprise Scale** | `100,000` | `30,000` | `10 x (2 vCPU, 2 GB)` (~$420) | HA Postgres (`$180`) + Redis Cluster (`$90`) + LB/Egress (`$160`) | **`~$850 / mo`** | **`$0.0085`** |

---

## 3. Bottlenecks & Capacity Guardrails

1. **File Descriptors (`nofile`):** Configure container `ulimit -n >= 65535` to hold `10k+` idle WebSockets safely per pod.
2. **Wildcard TLS Termination:** Use Cloudflare Proxy / ALB / Caddy DNS-01 ACME (`*.connect.lore.dev`) at the edge so backend Python relay pods terminate plain HTTP inside the VPC cluster.
3. **Graceful Degradation Under Spike:** `MAX_INFLIGHT` semaphore (`32` default per installation) + `LORE_CONNECT_MCP_RPM` (`240` RPM) prevent a noisy client from exhausting relay memory; excess traffic receives `HTTP 429` / `503` with `Retry-After`.
4. **Multi-Pod Routing Note:** Single-region multi-pod scaling shares persistent state via PostgreSQL and routes cross-pod WebSocket hits cleanly when Redis pub/sub routing is attached in cluster ingress/relay middleware; single-node HA pairs cleanly with `deploy/connect-cloud/docker-compose.connect.yml` up to ~5,000 concurrent tunnels before horizontal sharding.
