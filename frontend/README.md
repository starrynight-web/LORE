# LORE Enterprise Frontend

Next.js 16 (React 19, Tailwind 4) console and Agent Playground for **LORE Enterprise**.

## Demo vs. Live Mode Environment Matrix

All data fetches flow through the single `api()` client boundary in `src/lib/api.ts`. Flipping `NEXT_PUBLIC_DEMO_MODE` switches seamlessly between the deterministic in-browser sandbox (`src/lib/demo/router.ts`) and a live Django backend without UI or component changes.

| Variable | Demo Sandbox (Vercel) | Live Django Stack |
|---|---|---|
| `NEXT_PUBLIC_DEMO_MODE` | `"true"` | `"false"` or unset |
| `NEXT_PUBLIC_API_URL` | *(ignored)* | `http://127.0.0.1:8000/api/v1` |
| `NEXT_PUBLIC_BASE_PATH` | `/demo/enterprise` | `""` (empty) |

When deploying behind the main site proxy (`main/web/next.config.ts`), set `ENTERPRISE_DEMO_ORIGIN=https://<enterprise-vercel-deployment>` on the main site project so `/demo/enterprise/:path*` rewrites cleanly. Cross-app tier links in the demo chrome bar use absolute `https://lore.unleft.space` paths.

## Endpoint Map (Demo Router ↔ Django URLs)

| `api()` Call | Demo Router (`src/lib/demo/router.ts`) | Live Django URL (`$NEXT_PUBLIC_API_URL`) |
|---|---|---|
| `api.runGovernedPlayground()` | `POST /retrieval/governed-query` → `runEnterpriseContext()` | `POST /api/v1/retrieval/governed-query/` |
| `api.governedQuery()` | `POST /retrieval/query` | `POST /api/v1/retrieval/query/` |
| `api.logAuditEvent()` / `api.getAuditEvents()` | `/audit/events` | `/api/v1/audit/events/` |
| `api.verifyZkAttestation()` | `POST /zk/verify` | `POST /api/v1/zk/verify/` |
| `api.getDocuments()` / `api.getDocumentPages()` | `/sources/documents` | `/api/v1/sources/documents/` |

## Canonical Contract & Demo-Only Extensions

Both the Playground (`/playground`) and Ask (`GovernedRAGView`) validate responses through `validateCanonicalEnvelope()` in `src/lib/contract.ts` (mirroring `validate_canonical_envelope()` from `docs/GOVERNANCE_CONTRACT.md`). Any malformed envelope, invalid verdict↔directive pair, or mandatory-evidence invariant breach fails closed to `(insufficient, ask_user)`.

In `NEXT_PUBLIC_DEMO_MODE="true"`, `runEnterpriseContext()` attaches four **demo-only extension fields** alongside the canonical `lore.result/2` envelope for sandbox telemetry:

- `budget`: `{ limit: number, used: number }` — token budget utilization (`800` standard / `2400` deep context).
- `raw_tokens`: `number` — baseline unpartitioned context cost (`4600`).
- `savings_pct`: `number` — deterministic percentage saved vs. `raw_tokens`.
- `trace`: `TraceStep[]` — 19-step execution trace across Retrieval stages 0–7 and Governance layers L7–L0.

## 8-Step Booth / Judge Walkthrough Script (`/demo/enterprise/playground`)

1. **Cold Launch & Shell**: Open `/demo/enterprise/playground` — verify the dark Antigravity shell (`#121319` canvas, `#111114` shell), demo tier switcher (`← LORE`, Solo / Team / Enterprise), and 10 scenario chips.
2. **Authority Dominance (`POLICY`)**: Click **POLICY** — watch the 19-step trace pass (`supported` / `proceed_and_cite`), R7 ($25k) supersede R5 ($10k), and token savings pack inside 800 tokens.
3. **Fail-Closed Conflict (`CONFLICT`)**: Click **CONFLICT** — observe the trace visibly stop at `L6 · Authority & Conflict Arbitration` (`blocked` in red, downstream steps `skipped`), emitting `conflicting / ask_user`.
4. **Sufficiency & Temporal (`EVIDENCE` & `AS-OF`)**: Click **EVIDENCE** (`insufficient / ask_user` for missing `executed_data_residency_addendum`), then **AS-OF** (`as_of=2025-06-01`, `qualified` under the legacy R5 $10k rule).
5. **RBAC & Policy Violations (`RBAC` & `MUST-NOT`)**: Click **RBAC** (`role=viewer`, blocked at L7 `denied / stop` with evidence withheld) and **MUST-NOT** (blocked at L2 `violation / stop`).
6. **Audit Receipt & Ledger**: Click **Log receipt**, then follow **View in Audit ledger** (`/?tab=audit`) to confirm `rag.query.<verdict>` appears with its `trace_id` and dark-code metadata.
7. **Console Views & Triage**: Inspect **Overview**, **Documents**, **OCR studio** (lavender→sage confidence gauge + Bengali dual-stream), **Knowledge graph** (translucent community hulls + mono relations), and **Review queue**.
8. **Configure & Reset Demo**: Open **Configure demo** from the chrome bar, reseed domain/governance, toggle Dark/Light and EN/বাংলা, then click **Reset demo** to restore defaults cleanly.

## Running Locally & Tests

```bash
npm install
npm run dev
npm run demo-smoke
npm run build
```
