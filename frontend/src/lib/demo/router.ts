const user = {
  id: 1,
  username: "guest",
  email: "admin@northstar.demo",
  first_name: "Guest",
  last_name: "Admin",
}

const org = {
  id: "org-northstar",
  name: "Northstar Org",
  slug: "northstar",
  description: "Demo organization",
  role: "admin",
}

const workspaces = [
  {
    id: "ws-gov",
    organization: org.id,
    organization_name: org.name,
    name: "Governance & Security",
    slug: "governance",
    description: "Policies and evidence",
    is_default: true,
    role: "admin",
  },
  {
    id: "ws-legal",
    organization: org.id,
    organization_name: org.name,
    name: "Dhaka Legal",
    slug: "legal",
    description: "Bilingual records",
    is_default: false,
    role: "admin",
  },
]

const documents = [
  {
    id: "doc-fin-04",
    organization: org.id,
    workspace: "ws-gov",
    workspace_name: "Governance & Security",
    collection: "col-policy",
    collection_name: "Policies",
    owner_username: "guest",
    title: "POL-FIN-04 Cloud procurement",
    description: "Rank 7 finance policy",
    original_filename: "POL-FIN-04.pdf",
    mime_type: "application/pdf",
    file_size: 120000,
    file_hash: "abc",
    file_obj: "",
    document_type: "pdf",
    status: "ready",
    authority_level: 7,
    ocr_confidence: 0.98,
    page_count: 14,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
  },
  {
    id: "doc-proc",
    organization: org.id,
    workspace: "ws-gov",
    workspace_name: "Governance & Security",
    collection: "col-policy",
    collection_name: "Policies",
    owner_username: "guest",
    title: "PROC-2025-11 Thresholds",
    description: "Rank 5 procurement table",
    original_filename: "Procurement_Thresholds.xlsx",
    mime_type: "application/vnd.ms-excel",
    file_size: 48000,
    file_hash: "def",
    file_obj: "",
    document_type: "spreadsheet",
    status: "ready",
    authority_level: 5,
    ocr_confidence: 0.99,
    page_count: 1,
    created_at: "2025-11-02T00:00:00Z",
    updated_at: "2025-11-02T00:00:00Z",
  },
  {
    id: "doc-scan",
    organization: org.id,
    workspace: "ws-gov",
    workspace_name: "Governance & Security",
    collection: null,
    collection_name: null,
    owner_username: "guest",
    title: "Vendor SLA scan",
    description: "Low OCR confidence",
    original_filename: "Vendor_SLA_2026_Scanned.pdf",
    mime_type: "application/pdf",
    file_size: 880000,
    file_hash: "ghi",
    file_obj: "",
    document_type: "pdf",
    status: "needs_review",
    authority_level: 4,
    ocr_confidence: 0.78,
    page_count: 6,
    created_at: "2026-12-12T00:00:00Z",
    updated_at: "2026-12-12T00:00:00Z",
  },
]

const jobs = [
  {
    id: "job-ocr",
    document_title: "Vendor_SLA_2026_Scanned.pdf",
    document_type: "pdf",
    status: "extracting",
    attempt_count: 1,
    trace_id: "trc_demo_ocr",
    elapsed_seconds: 42,
    is_stalled: false,
    workspace: "ws-gov",
  },
  {
    id: "job-index",
    document_title: "SOC2_Access_Matrix_v4.xlsx",
    document_type: "spreadsheet",
    status: "indexing",
    attempt_count: 1,
    trace_id: "trc_demo_idx",
    elapsed_seconds: 18,
    is_stalled: false,
    workspace: "ws-gov",
  },
]

function governed(query: string) {
  const conflict = /conflict|disagree|threshold/i.test(query)
  if (conflict && /equal|same rank/i.test(query)) {
    return {
      schema: "lore.result/2",
      state: "conflicting",
      directive: "ask_user",
      answer: "Two equal-rank sources disagree. Lore will not guess.",
      decision_type: "policy",
      evidence_found: [],
      evidence_missing: [],
      conflicts_resolved: [],
      conversation_id: "conv-demo",
    }
  }
  return {
    schema: "lore.result/2",
    state: "supported",
    directive: "proceed_and_cite",
    answer: "Cloud procurement above $25,000 requires Finance VP and CISO sign-off under Rank 7 POL-FIN-04, which supersedes the 2025 $10,000 threshold.",
    decision_type: "policy",
    evidence_found: [
      { document_id: "doc-fin-04", document_title: "POL-FIN-04", authority_level: 7, page_number: 14, score: 0.94, heading: "Thresholds", snippet: "Above $25,000 requires dual sign-off." },
      { document_id: "doc-proc", document_title: "PROC-2025-11", authority_level: 5, page_number: 1, score: 0.81, heading: "2025 table", snippet: "$10,000 single approver." },
    ],
    evidence_missing: [],
    conflicts_resolved: [
      { informal_claim: "$10,000 threshold", authoritative_source: "POL-FIN-04", resolution: "Rank 7 supersedes Rank 5", note: "as_of 2026-12-01" },
    ],
    conversation_id: "conv-demo",
  }
}

export async function demoEnterpriseRequest<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const path = endpoint.split("?")[0]
  const method = (options.method || "GET").toUpperCase()
  let payload: Record<string, unknown> = {}
  if (typeof options.body === "string") {
    try {
      payload = JSON.parse(options.body) as Record<string, unknown>
    } catch {
      payload = {}
    }
  }

  if (path.includes("/identity/login")) {
    return { token: "demo-token", user, organizations: [org] } as T
  }
  if (path.includes("/identity/me")) return { user, organizations: [org] } as T
  if (path.includes("/workspaces/workspaces") && method === "GET") return workspaces as T
  if (path.includes("/workspaces/collections")) {
    return [{ id: "col-policy", workspace: "ws-gov", name: "Policies", description: "", color: "#7c6fd6", icon: "shield", document_count: 2 }] as T
  }
  if (path.includes("/sources/documents") && method === "GET") return documents as T
  if (path.includes("/ingestion/jobs") && method === "GET") return jobs as T
  if (path.includes("/governance/review")) return documents.filter((doc) => doc.status === "needs_review") as T
  if (path.includes("/audit/events")) {
    return [{ id: "aud-1", action: "rag.query", trace_id: "trc_9f8a2c10e4", created_at: "2026-12-18T08:00:00Z", verdict: "supported" }] as T
  }
  if (path.includes("/governance/layers")) {
    return {
      status: "ok",
      total_layers: 9,
      layers_built: 9,
      compliance: "pass",
      specification: "v3",
      timestamp: new Date().toISOString(),
      layers: ["L7", "L6", "L5", "L4", "L3", "L2", "L1", "L0"].map((layer) => ({ layer, status: "active", name: layer })),
    } as T
  }
  if (path.includes("/retrieval/query")) {
    return governed(String(payload.query || "")) as T
  }
  if (path.includes("/connect/status")) {
    return {
      mode: "lore_connect",
      status: "PUBLIC_HTTPS_READY",
      local_mcp_status: "ready",
      cloud_relay_status: "ready",
      installation_id: "inst-demo",
      public_mcp_url: "https://demo.lore.unleft.space/mcp",
      public_base_url: "https://demo.lore.unleft.space",
      cloud_relay_url: "https://connect.lore.unleft.space",
      auth_status: "authorized",
      secret_backend: "demo",
      connected_clients: [],
      pending_consents: [],
    } as T
  }
  if (path.includes("/graph")) {
    return { total_nodes: 12, total_edges: 18, canonical_entities_count: 12, edge_types: { cites: 8, supersedes: 2 } } as T
  }
  if (method === "GET") return [] as T
  return { status: "ok", message: "Simulated in the browser demo." } as T
}
