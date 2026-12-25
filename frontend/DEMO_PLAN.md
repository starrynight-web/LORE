# LORE Enterprise → Live Demo Implementation Map (`DEMO_PLAN.md`)

> **Note:** `../LORE-solo` was not present in the workspace during this scan, so this map documents the verified `frontend/` codebase and `docs/GOVERNANCE_CONTRACT.md` as the baseline.

---

## (a) Theme Token Consumption (`--ag-*` / `--lavender` / `--sage`)

`--ag-*`, `--lavender`, and `--sage` tokens are defined in `frontend/src/app/globals.css` (108 matches) and consumed across 25 component/page files in `frontend/src/`:

- **App & Layout:**
  - `frontend/src/app/globals.css` (108 matches)
  - `frontend/src/app/page.tsx` (10 matches)
  - `frontend/src/components/Header.tsx` (23 matches)
  - `frontend/src/components/Sidebar.tsx` (33 matches)
  - `frontend/src/components/SidebarWorkspaceSwitcher.tsx` (22 matches)
  - `frontend/src/components/StatusBar.tsx` (1 match)
  - `frontend/src/components/DestinationTabs.tsx` (6 matches)
  - `frontend/src/components/DemoSetup.tsx` (12 matches)
  - `frontend/src/components/EnterpriseWalkthrough.tsx` (35 matches)
- **Chat / Governed RAG:**
  - `frontend/src/components/GovernedRAGView.tsx` (29 matches)
  - `frontend/src/components/chat/GovernedMessageCard.tsx` (23 matches)
  - `frontend/src/components/chat/ConversationHistoryPanel.tsx` (17 matches)
  - `frontend/src/components/chat/SourcesPanel.tsx` (15 matches)
  - `frontend/src/components/chat/RichText.tsx` (6 matches)
  - `frontend/src/components/chat/GovernanceVisuals.tsx` (3 matches)
- **Views & Settings:**
  - `frontend/src/components/OverviewView.tsx` (33 matches)
  - `frontend/src/components/overview/OverviewCharts.tsx` (8 matches)
  - `frontend/src/components/KnowledgeGridView.tsx` (12 matches)
  - `frontend/src/components/IngestionActivityView.tsx` (65 matches)
  - `frontend/src/components/TrackedIngestionList.tsx` (20 matches)
  - `frontend/src/components/EnterpriseConnectorsView.tsx` (5 matches)
  - `frontend/src/components/AuditView.tsx` (1 match)
  - `frontend/src/components/ConnectLoreView.tsx` (59 matches)
  - `frontend/src/components/OrganizationSettingsView.tsx` (51 matches)
  - `frontend/src/components/settings/SettingsPrimitives.tsx` (24 matches)
  - `frontend/src/components/docs/DocsHeader.tsx` (6 matches)

---

## (b) Shell Extraction Points in `frontend/src/app/page.tsx`

- **Header:** `<Header ... />` at `frontend/src/app/page.tsx#L299`
- **Sidebar:** `<Sidebar ... />` at `frontend/src/app/page.tsx#L325`
- **Main Content (Tab Switcher):** `frontend/src/app/page.tsx#L389-L505`
- **StatusBar:** `<StatusBar ... />` at `frontend/src/app/page.tsx#L512` (desktop-only quiet status strip)
- **Global Overlays:**
  - `<CommandPalette ... />` at `frontend/src/app/page.tsx#L523`
  - `<DemoSetup ... />` at `frontend/src/app/page.tsx#L572`

---

## (c) Tab Views & Components (`frontend/src/app/page.tsx` & `frontend/src/lib/navigation.ts`)

| Destination | Tab ID (`activeTab`) | Component | `page.tsx` Lines |
|---|---|---|---|
| `overview` | `overview` | `OverviewView` | L389–L399 |
| `ask` | `rag` | `GovernedRAGView` | L458–L465 |
| `library` | `documents` | `DocumentList` | L420–L431 |
| `library` | `knowledge_grid` | `KnowledgeGridView` | L401–L406 |
| `library` | `ocr` | `RealtimeOCRStudio` | L408–L418 |
| `sources` | `connectors` | `EnterpriseConnectorsView` | L433–L438 |
| `sources` | `email_connect` | `EmailConnectorView` | L440–L448 |
| `sources` | `activity` | `IngestionActivityView` | L450–L456 |
| `governance` | `review` | `ReviewQueueView` | L467–L474 |
| `governance` | `audit` | `AuditView` | L476–L481 |
| `governance` | `governance_layers` | `OrganizationSettingsView` (`mode="layers"`) | L497–L505 |
| *(Settings)* | `connect_lore` | `ConnectLoreView` | L483–L485 |
| *(Settings)* | `settings` / `api_connect` / `mcp_server` | `OrganizationSettingsView` (`initialSection`) | L487–L495 |

---

## (d) Demo-Router Endpoints (`frontend/src/lib/demo/router.ts`)

- **Reuse for Playground:**
  - `POST /retrieval/query` (L757) — existing governed RAG query handler.
  - `/decisions/conversations` (L906) — conversation history & persistence.
  - `/sources/documents` (L654) — seeded documents & citations.
  - `/governance/conflicts` (L1010), `/governance/review` (L1014), `/governance/layers` (L1019) — governance state & layer inspection.
  - `/audit/events` (L1041) — audit ledger events.
  - `/zk/attest` (L926), `/zk/verify` (L945) — ZK attestation & verification.
- **Add / Alias for Playground:**
  - `POST /retrieval/governed-query/` — canonical live-mode endpoint from `docs/GOVERNANCE_CONTRACT.md` (can alias or wrap the `/retrieval/query` handler in `router.ts` so `NEXT_PUBLIC_DEMO_MODE=true` returns deterministic `lore.result/2` envelopes).

---

## Governance Contract Confirmation (`docs/GOVERNANCE_CONTRACT.md`)

Confirmed understanding of the **`lore.result/2`** canonical envelope and the **9-verdict / 5-directive precedence matrix**:
1. `denied` → `stop` (L7 Permission)
2. `violation` → `stop` (Statutory/org rule breach)
3. `conflicting` → `ask_user` (L6 Authority: equal-authority contradiction)
4. `insufficient` → `ask_user` (L3 Sufficiency: missing/pending/unverified mandatory evidence)
5. `abstain` → `ask_user` (Uncertainty band 0.45–0.55)
6. `human_review` → `escalate` (L1 Intelligence: critical decision sign-off)
7. `qualified` → `proceed_and_cite` (Consistent evidence with active L4 exception, L5 stale rule, or superseded claim)
8. `supported` → `proceed_and_cite` (All mandatory evidence satisfied)
9. `no_knowledge` → `proceed` (No governed documents/rules in active authorized workspace)
