"use client"

import type {
  AuditEvent,
  ChatMessage,
  Collection,
  ConflictRecordItem,
  ConnectStatusResponse,
  ConversationDetail,
  DocumentPage,
  IngestionJob,
  SourceDocument,
  Workspace,
} from "@/lib/api"

export type DemoJob = Partial<IngestionJob> & {
  id: string
  document: string
  document_title: string
  document_type: string
  status: string
  attempt_count: number
  created_at: string
  updated_at: string
  started_ms?: number
  stage_duration_ms?: number
  workspace?: string
}

export type EnterpriseOnboardingState = {
  completed: boolean
  step: string
}

export type EnterpriseDemoState = {
  workspaces: Workspace[]
  collections: Collection[]
  documents: SourceDocument[]
  pagesByDoc: Record<string, DocumentPage[]>
  jobs: DemoJob[]
  conversations: ConversationDetail[]
  conflicts: ConflictRecordItem[]
  auditEvents: AuditEvent[]
  connect: ConnectStatusResponse
  connectors: Array<{
    id: string
    name: string
    provider: string
    status: string
    synced_documents: number
    last_synced_at: string
  }>
  onboarding: EnterpriseOnboardingState
  demoConfig?: {
    domain: "finance" | "legal" | "vendor"
    governance: "supersede" | "conflict" | "clean"
  }
}

const KEY = "lore-enterprise-demo:v5"

const STAGE_SEQUENCE = ["queued", "extracting", "normalizing", "chunking", "embedding", "indexing", "ready"] as const

export const DEMO_USER = {
  id: 1,
  username: "guest",
  email: "admin@northstar.demo",
  first_name: "Guest",
  last_name: "Admin",
}

export const DEMO_ORG = {
  id: "org-northstar",
  name: "Northstar Org",
  slug: "northstar",
  description: "Governed demo organization",
  role: "admin",
}

export function seedEnterpriseDemo(): EnterpriseDemoState {
  const now = Date.now()
  const nowIso = new Date(now).toISOString()

  const workspaces: Workspace[] = [
    {
      id: "ws-gov",
      organization: DEMO_ORG.id,
      organization_name: DEMO_ORG.name,
      name: "Governance & Security",
      slug: "governance",
      description: "Policies, thresholds, and compliance evidence",
      is_default: true,
      role: "admin",
    },
    {
      id: "ws-legal",
      organization: DEMO_ORG.id,
      organization_name: DEMO_ORG.name,
      name: "Dhaka Legal",
      slug: "legal",
      description: "Bilingual property deeds and regulatory filings",
      is_default: false,
      role: "admin",
    },
  ]

  const collections: Collection[] = [
    {
      id: "col-policy",
      workspace: "ws-gov",
      name: "Policies",
      description: "Board-approved security and finance policies",
      color: "#7c6fd6",
      icon: "shield",
      document_count: 2,
    },
    {
      id: "col-vendor",
      workspace: "ws-gov",
      name: "Vendor Evidence",
      description: "Third-party SLA scans and attestations",
      color: "#5f8f6a",
      icon: "file",
      document_count: 1,
    },
    {
      id: "col-deeds",
      workspace: "ws-legal",
      name: "Bilingual Deeds",
      description: "Bengali/English land and lease instruments",
      color: "#7c6fd6",
      icon: "scale",
      document_count: 1,
    },
  ]

  const documents: SourceDocument[] = [
    {
      id: "doc-fin-04",
      organization: DEMO_ORG.id,
      workspace: "ws-gov",
      workspace_name: "Governance & Security",
      collection: "col-policy",
      collection_name: "Policies",
      owner_username: "guest",
      title: "POL-FIN-04 Cloud Procurement Policy",
      description: "Rank 7 Board-approved cloud procurement thresholds & dual sign-off rules.",
      original_filename: "POL-FIN-04.pdf",
      mime_type: "application/pdf",
      file_size: 184200,
      file_hash: "sha256:9f8a2c10e4a1b7d8",
      file_obj: "",
      document_type: "pdf",
      status: "ready",
      authority_level: 7,
      ocr_confidence: 0.99,
      page_count: 14,
      created_at: "2026-12-01T08:00:00Z",
      updated_at: "2026-12-01T08:00:00Z",
    },
    {
      id: "doc-proc",
      organization: DEMO_ORG.id,
      workspace: "ws-gov",
      workspace_name: "Governance & Security",
      collection: "col-policy",
      collection_name: "Policies",
      owner_username: "guest",
      title: "PROC-2025-11 Legacy Thresholds",
      description: "Rank 5 operational handbook superseded on cloud spend above $25,000.",
      original_filename: "Procurement_Thresholds.xlsx",
      mime_type: "application/vnd.ms-excel",
      file_size: 48600,
      file_hash: "sha256:4d11c8e20f7b3a91",
      file_obj: "",
      document_type: "spreadsheet",
      status: "ready",
      authority_level: 5,
      ocr_confidence: 0.99,
      page_count: 1,
      created_at: "2025-11-02T09:30:00Z",
      updated_at: "2025-11-02T09:30:00Z",
    },
    {
      id: "doc-scan",
      organization: DEMO_ORG.id,
      workspace: "ws-gov",
      workspace_name: "Governance & Security",
      collection: "col-vendor",
      collection_name: "Vendor Evidence",
      owner_username: "guest",
      title: "Vendor SLA 2026 (Scanned)",
      description: "Low-confidence scan held in Governance Review Queue pending human approval.",
      original_filename: "Vendor_SLA_2026_Scanned.pdf",
      mime_type: "application/pdf",
      file_size: 882400,
      file_hash: "sha256:7e34a91bc60d2e14",
      file_obj: "",
      document_type: "pdf",
      status: "needs_review",
      authority_level: 4,
      ocr_confidence: 0.78,
      page_count: 6,
      created_at: "2026-12-12T14:20:00Z",
      updated_at: "2026-12-12T14:20:00Z",
    },
    {
      id: "doc-deed-bd",
      organization: DEMO_ORG.id,
      workspace: "ws-legal",
      workspace_name: "Dhaka Legal",
      collection: "col-deeds",
      collection_name: "Bilingual Deeds",
      owner_username: "guest",
      title: "Dhaka Lease Registry Deed (Bijoy Repaired)",
      description: "Bengali SutonnyMJ / Bijoy deed phonetically reconstructed to Unicode.",
      original_filename: "Dhaka_Lease_Deed_2026.pdf",
      mime_type: "application/pdf",
      file_size: 512000,
      file_hash: "sha256:c20f91aa7b43e812",
      file_obj: "",
      document_type: "pdf",
      status: "ready",
      authority_level: 6,
      ocr_confidence: 0.96,
      page_count: 4,
      created_at: "2026-12-10T06:15:00Z",
      updated_at: "2026-12-10T06:15:00Z",
    },
  ]

  const pagesByDoc: Record<string, DocumentPage[]> = {
    "doc-fin-04": [
      {
        id: "pg-fin-14",
        page_number: 14,
        text: "Section 4.2 — Cloud Procurement Thresholds (Effective 2026-12-01): Any cloud infrastructure or third-party AI vendor commitment exceeding USD $25,000 annually requires dual sign-off from the VP of Finance and the CISO, plus a verified SOC 2 Type II report. This Rank 7 policy explicitly supersedes PROC-2025-11 ($10,000 single-approver limit).",
        confidence: 0.99,
        words_count: 54,
        width: 1200,
        height: 1600,
        extraction_type: "digital_pdf",
        engine: "pdfplumber",
        engine_version: "0.11.4",
        is_repaired: false,
        bounding_boxes: [],
      },
    ],
    "doc-proc": [
      {
        id: "pg-proc-1",
        page_number: 1,
        text: "PROC-2025-11 Procurement Table: Operational software purchases up to $10,000 may be approved by a single engineering manager. Cloud commitments above $10,000 escalate to Finance.",
        confidence: 0.99,
        words_count: 27,
        width: 1000,
        height: 800,
        extraction_type: "spreadsheet",
        engine: "openpyxl",
        engine_version: "3.1",
        is_repaired: false,
        bounding_boxes: [],
      },
    ],
    "doc-scan": [
      {
        id: "pg-scan-1",
        page_number: 1,
        text: "Third-Party Cloud Vendor SLA Addendum (2026): Guaranteed 99.95% monthly uptime. Incident notification within 4 hours for P1 security events. Data residency pinned to ap-southeast-1 / eu-central-1.",
        confidence: 0.78,
        words_count: 31,
        width: 1200,
        height: 1600,
        extraction_type: "ocr_scan",
        engine: "tesseract",
        engine_version: "5.4.1",
        is_repaired: false,
        bounding_boxes: [],
      },
    ],
    "doc-deed-bd": [
      {
        id: "pg-deed-1",
        page_number: 1,
        text: "ঢাকা সাব-রেজিস্ট্রি অফিস — বাণিজ্যিক ইজারা দলিল (২০২৬): সম্পত্তির উপর কোনো দায়বদ্ধতা বা ক্রোকাদেশ নেই। ইজারা মেয়াদ ৫ বছর এবং প্রতি ২ বছরে ১০% ভাড়া পুনর্নির্ধারণ প্রযোজ্য।",
        confidence: 0.96,
        words_count: 28,
        width: 1200,
        height: 1600,
        extraction_type: "bijoy_repaired",
        engine: "tesseract+bijoy-unicode",
        engine_version: "5.4.1",
        is_repaired: true,
        bounding_boxes: [],
      },
    ],
  }

  const jobs: DemoJob[] = [
    {
      id: "job-index",
      document: "doc-fin-04",
      document_title: "SOC2_Access_Matrix_v4.xlsx",
      document_type: "spreadsheet",
      status: "extracting",
      attempt_count: 1,
      trace_id: "trc_demo_idx",
      elapsed_seconds: 8,
      is_stalled: false,
      workspace: "ws-gov",
      created_at: nowIso,
      updated_at: nowIso,
      started_ms: now - 3000,
      stage_duration_ms: 3000,
    },
    {
      id: "job-ready-1",
      document: "doc-fin-04",
      document_title: "POL-FIN-04.pdf",
      document_type: "pdf",
      status: "ready",
      attempt_count: 1,
      trace_id: "trc_demo_fin04",
      elapsed_seconds: 14,
      is_stalled: false,
      workspace: "ws-gov",
      created_at: "2026-12-01T08:00:00Z",
      updated_at: "2026-12-01T08:00:14Z",
    },
  ]

  const seedUserMsg: ChatMessage = {
    id: "msg-seed-1",
    conversation: "conv-seed-1",
    role: "user",
    content: "Who are the designated authorities and what are their approval thresholds for cloud procurement?",
    sequence_number: 1,
    status: "completed",
    created_at: "2026-12-18T08:00:00Z",
  }

  const seedAsstMsg: ChatMessage = {
    id: "msg-seed-2",
    conversation: "conv-seed-1",
    role: "assistant",
    content:
      "Under **POL-FIN-04 (Rank 7, effective Dec 1, 2026)**, any cloud or third-party AI vendor procurement exceeding **$25,000/year** requires dual sign-off from both the **VP of Finance** and the **CISO**, alongside a verified SOC 2 Type II report.\n\nThis authority-ranked rule supersedes the older **PROC-2025-11 (Rank 5)** handbook table that listed a $10,000 single-manager approval threshold.",
    sequence_number: 2,
    status: "completed",
    governance_state: "supported",
    governance_directive: "proceed_and_cite",
    decision_type: "policy_threshold",
    trace_id: "trc_9f8a2c10e4",
    latency_ms: 412,
    citations: [
      {
        document_id: "doc-fin-04",
        document_title: "POL-FIN-04 Cloud Procurement Policy",
        authority_level: 7,
        page_number: 14,
        score: 0.96,
        heading: "Section 4.2 — Cloud Procurement Thresholds",
        snippet: "Any cloud infrastructure commitment exceeding USD $25,000 annually requires dual sign-off from the VP of Finance and the CISO.",
        evidence_type: "direct",
      },
      {
        document_id: "doc-proc",
        document_title: "PROC-2025-11 Legacy Thresholds",
        authority_level: 5,
        page_number: 1,
        score: 0.81,
        heading: "2025 Procurement Table (Superseded)",
        snippet: "Operational software purchases up to $10,000 may be approved by a single engineering manager.",
        evidence_type: "contextual",
      },
    ],
    conflicts_resolved: [
      {
        informal_claim: "$10,000 single-approver threshold (PROC-2025-11)",
        authoritative_source: "POL-FIN-04 (Rank 7)",
        resolution: "Rank 7 Board policy supersedes Rank 5 operational handbook",
        note: "as_of 2026-12-01",
      },
    ],
    layers_breakdown: {
      l7_permission: { status: "passed" },
      l6_authority: { conflicts_count: 1, unresolved_tie: false },
      l5_temporal: { stale_data: false },
      l4_exceptions: { applied_count: 0 },
      l3_sufficiency: { is_sufficient: true, missing_count: 0 },
      l2_answer_state: { final_state: "supported" },
      l1_decision_intelligence: { decision_type: "policy_threshold", risk: "medium" },
    } as ChatMessage["layers_breakdown"],
    created_at: "2026-12-18T08:00:01Z",
  }

  const conversations: ConversationDetail[] = [
    {
      id: "conv-seed-1",
      title: "Cloud procurement approval thresholds",
      document_id: null,
      collection_id: null,
      message_count: 2,
      last_activity_at: "2026-12-18T08:00:01Z",
      created_at: "2026-12-18T08:00:00Z",
      updated_at: "2026-12-18T08:00:01Z",
      is_archived: false,
      messages: [seedUserMsg, seedAsstMsg],
    },
  ]

  const conflicts: ConflictRecordItem[] = [
    {
      id: "conf-01",
      workspace: "ws-gov",
      conflict_type: "authority_tie",
      severity: "high",
      status: "unresolved",
      description: "Equal-rank (Rank 5) discrepancy on incident SLA notification window: 4 hours in Vendor Addendum D vs 24 hours in SEC-OPS-09.",
      source_a_title: "SEC-OPS-09 Incident Handbook",
      source_a_authority: 5,
      source_b_title: "Vendor Addendum D",
      source_b_authority: 5,
      created_at: "2026-12-17T14:00:00Z",
    } as unknown as ConflictRecordItem,
  ]

  const auditEvents: AuditEvent[] = [
    {
      id: "aud-1",
      username: "guest",
      event_type: "rag.query.supported",
      target_type: "conversation",
      target_id: "conv-seed-1",
      details: { trace_id: "trc_9f8a2c10e4", verdict: "supported", directive: "proceed_and_cite", resolved_conflicts: 1 },
      created_at: "2026-12-18T08:00:01Z",
    },
    {
      id: "aud-2",
      username: "system",
      event_type: "governance.quarantine.ocr_low_confidence",
      target_type: "document",
      target_id: "doc-scan",
      details: { filename: "Vendor_SLA_2026_Scanned.pdf", ocr_confidence: 0.78, threshold: 0.85 },
      created_at: "2026-12-12T14:20:15Z",
    },
  ]

  const connect: ConnectStatusResponse = {
    mode: "lore_connect",
    status: "PUBLIC_HTTPS_READY",
    local_mcp_status: "ready",
    cloud_relay_status: "ready",
    installation_id: "inst-northstar-demo-01",
    public_mcp_url: "https://demo.lore.unleft.space/mcp",
    public_base_url: "https://demo.lore.unleft.space",
    cloud_relay_url: "https://connect.lore.unleft.space",
    auth_status: "authorized",
    secret_backend: "demo-vault",
    connected_clients: [
      {
        client_id: "client-cursor-01",
        client_name: "Cursor Desktop (Engineering)",
        username: "guest",
        workspace_id: "ws-gov",
        scopes: ["mcp:query", "sources:read"],
        connected_at: "2026-12-18T07:30:00Z",
        last_seen_at: nowIso,
      },
    ],
    pending_consents: [
      {
        consent_id: "consent-claude-01",
        client_name: "Claude Desktop (Compliance Analyst)",
        scopes: ["mcp:query", "audit:read"],
        requested_tools: ["lore_governed_query", "lore_list_documents"],
        created_at: nowIso,
      },
    ],
    instructions: {
      chatgpt: {
        mcp_url: "https://demo.lore.unleft.space/mcp",
        steps: ["Open ChatGPT Settings → Connectors", "Add custom MCP URL", "Authorize via OAuth 2.1 consent below"],
      },
      gemini: {
        config_snippet: {
          mcpServers: {
            "lore-enterprise": {
              url: "https://demo.lore.unleft.space/mcp",
              transport: "streamable-http",
            },
          },
        },
      },
    },
  } as unknown as ConnectStatusResponse

  const connectors = [
    {
      id: "conn-gdrive",
      name: "Google Drive (Policies)",
      provider: "google_drive",
      status: "connected",
      synced_documents: 18,
      last_synced_at: "2026-12-18T07:45:00Z",
    },
    {
      id: "conn-sharepoint",
      name: "SharePoint Legal Vault",
      provider: "sharepoint",
      status: "connected",
      synced_documents: 9,
      last_synced_at: "2026-12-18T06:20:00Z",
    },
  ]

  return {
    workspaces,
    collections,
    documents,
    pagesByDoc,
    jobs,
    conversations,
    conflicts,
    auditEvents,
    connect,
    connectors,
    onboarding: { completed: false, step: "welcome" },
    demoConfig: { domain: "finance", governance: "supersede" },
  }
}

export function advanceEnterpriseJobs(state: EnterpriseDemoState): boolean {
  let changed = false
  const now = Date.now()
  for (const job of state.jobs) {
    if (!job.started_ms) continue
    if (["ready", "completed", "passed", "failed", "cancelled", "quarantined"].includes(job.status)) continue
    const stepMs = job.stage_duration_ms || 2500
    const elapsed = Math.max(0, now - job.started_ms)
    const idx = Math.min(STAGE_SEQUENCE.length - 1, Math.floor(elapsed / stepMs))
    const nextStatus = STAGE_SEQUENCE[idx]
    const elapsedSec = Math.max(1, Math.round(elapsed / 1000))
    if (job.status !== nextStatus || job.elapsed_seconds !== elapsedSec) {
      job.status = nextStatus
      job.elapsed_seconds = elapsedSec
      job.updated_at = new Date(now).toISOString()
      changed = true
    }
    if (nextStatus === "ready") {
      const doc = state.documents.find((d) => d.id === job.document)
      if (doc && doc.status !== "ready") {
        doc.status = "ready"
        doc.updated_at = new Date(now).toISOString()
        state.auditEvents.unshift({
          id: `aud-${now}-${Math.random().toString(36).slice(2, 6)}`,
          username: "system",
          event_type: "ingestion.completed",
          target_type: "document",
          target_id: doc.id,
          details: { filename: doc.original_filename, trace_id: job.trace_id, status: "ready" },
          created_at: new Date(now).toISOString(),
        })
        changed = true
      }
    }
  }
  return changed
}

export function loadEnterpriseDemo(): EnterpriseDemoState {
  if (typeof window === "undefined") return seedEnterpriseDemo()
  try {
    const raw = window.localStorage.getItem(KEY)
    if (!raw) {
      const seed = seedEnterpriseDemo()
      window.localStorage.setItem(KEY, JSON.stringify(seed))
      return seed
    }
    const parsed = JSON.parse(raw) as EnterpriseDemoState
    if (!parsed.onboarding || typeof parsed.onboarding !== "object") {
      parsed.onboarding = { completed: false, step: "welcome" }
    }
    if (!parsed.demoConfig) {
      parsed.demoConfig = { domain: "finance", governance: "supersede" }
    }
    if (advanceEnterpriseJobs(parsed)) {
      window.localStorage.setItem(KEY, JSON.stringify(parsed))
    }
    return parsed
  } catch {
    return seedEnterpriseDemo()
  }
}

export function saveEnterpriseDemo(state: EnterpriseDemoState) {
  if (typeof window === "undefined") return
  window.localStorage.setItem(KEY, JSON.stringify(state))
}

export function updateEnterpriseDemo(mutate: (draft: EnterpriseDemoState) => void): EnterpriseDemoState {
  const state = loadEnterpriseDemo()
  mutate(state)
  saveEnterpriseDemo(state)
  return state
}

export function resetEnterpriseDemo() {
  if (typeof window === "undefined") return
  window.localStorage.removeItem(KEY)
  saveEnterpriseDemo(seedEnterpriseDemo())
}
