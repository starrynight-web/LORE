"use client"

import type { ChatMessage, ConnectStatusResponse, DocumentPage, SourceDocument } from "@/lib/api"
import {
  DEMO_ORG,
  DEMO_USER,
  loadEnterpriseDemo,
  updateEnterpriseDemo,
  type DemoJob,
  type EnterpriseDemoState,
} from "@/lib/demo/store"
import { runEnterpriseContext } from "@/lib/demo/playground-engine"

function wait(ms: number) {
  return new Promise<void>((resolve) => {
    window.setTimeout(resolve, ms)
  })
}

function parseBody(body: BodyInit | null | undefined): {
  json: Record<string, unknown>
  files: File[]
  formFields: Record<string, string>
} {
  if (!body) return { json: {}, files: [], formFields: {} }
  if (typeof body === "string") {
    try {
      return { json: JSON.parse(body) as Record<string, unknown>, files: [], formFields: {} }
    } catch {
      return { json: {}, files: [], formFields: {} }
    }
  }
  if (typeof FormData !== "undefined" && body instanceof FormData) {
    const files: File[] = []
    const formFields: Record<string, string> = {}
    body.forEach((value, key) => {
      if (typeof File !== "undefined" && value instanceof File) {
        files.push(value)
      } else {
        formFields[key] = String(value)
      }
    })
    return { json: formFields, files, formFields }
  }
  return { json: {}, files: [], formFields: {} }
}

function buildGovernedTurn(
  state: EnterpriseDemoState,
  query: string,
  workspaceId: string,
  attachedFile?: File
) {
  const traceId = `trc_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`
  const decisionId = `dec_${Date.now().toString(36).slice(-6)}`
  const isBengali = /[\u0980-\u09FF]/.test(query)
  const configuredConflict = state.demoConfig?.governance === "conflict"
  const isConflict = configuredConflict || /conflict|disagree|equal|same rank|caveat|encumbrance|বিরোধী|ছাড়/i.test(query)
  const isVendor = state.demoConfig?.domain === "vendor" || /vendor|third-party|sla|cloud storage|ক্লাউড স্টোরেজ/i.test(query)
  const isDeed = state.demoConfig?.domain === "legal" || workspaceId === "ws-legal" || /deed|lease|dhaka|ইজারা|দলিল/i.test(query)

  const reviewDoc = state.documents.find((d) => d.id === "doc-scan")
  const scanApproved = reviewDoc?.status === "ready"

  if (attachedFile) {
    return {
      trace_id: traceId,
      decision_id: decisionId,
      state: "qualified",
      directive: "proceed_and_cite",
      decision_type: "ephemeral_proposal_review",
      latency_ms: 468,
      answer: `Reviewed uploaded proposal **${attachedFile.name}** against active workspace governance:\n\n1. **Authority check (L6):** Any cloud spend above **$25,000** triggers dual sign-off (Finance VP + CISO) per **POL-FIN-04 (Rank 7)**.\n2. **Vendor evidence (L3):** ${scanApproved ? "Vendor SLA scan is approved and verified." : "Vendor_SLA_2026_Scanned.pdf is currently in the Governance Review Queue — approve it before final execution."}`,
      citations: [
        {
          document_id: "doc-fin-04",
          document_title: "POL-FIN-04 Cloud Procurement Policy",
          authority_level: 7,
          page_number: 14,
          score: 0.95,
          heading: "Section 4.2 — Cloud Procurement Thresholds",
          snippet: "Any cloud infrastructure commitment exceeding USD $25,000 annually requires dual sign-off.",
          evidence_type: "direct" as const,
        },
      ],
      evidence_missing: scanApproved
        ? []
        : [{ requirement: "Approved Vendor SLA Addendum", mandatory: false, status: "pending_review", explanation: "Held in Governance Review Queue (OCR confidence 78%)." }],
      conflicts_resolved: [],
      layers_breakdown: {
        l7_permission: { status: "passed" },
        l6_authority: { conflicts_count: 0, unresolved_tie: false },
        l5_temporal: { stale_data: false },
        l4_exceptions: { applied_count: 0 },
        l3_sufficiency: { is_sufficient: scanApproved, missing_count: scanApproved ? 0 : 1 },
        l2_answer_state: { final_state: "qualified" },
        l1_decision_intelligence: { decision_type: "ephemeral_proposal_review", risk: "medium" },
      },
    }
  }

  if (isConflict) {
    return {
      trace_id: traceId,
      decision_id: decisionId,
      state: "conflicting",
      directive: "ask_user",
      decision_type: "policy_conflict",
      latency_ms: 389,
      answer: isBengali
        ? "দুটি সমান-মর্যাদার (Rank 5) উৎস পরস্পরবিরোধী নির্দেশনা দিচ্ছে: **SEC-OPS-09** ২৪ ঘণ্টার মধ্যে ঘটনা জানানোর কথা বলে, আর **Vendor Addendum D** ৪ ঘণ্টার কথা বলে। LORE নিজে অনুমান করে সিদ্ধান্ত নেয় না — মানব পর্যালোচনার জন্য Governance Review Queue-তে পাঠানো হয়েছে।"
        : "Two **equal-rank (Rank 5)** sources disagree on P1 incident notification windows: **SEC-OPS-09** specifies **24 hours**, while **Vendor Addendum D** specifies **4 hours**.\n\nPer L6 fail-closed governance, LORE will not guess between equal-rank authorities. Escalated to `ask_user` and tracked in **Governance → Review Queue**.",
      citations: [
        {
          document_id: "doc-proc",
          document_title: "SEC-OPS-09 Incident Handbook",
          authority_level: 5,
          page_number: 1,
          score: 0.89,
          heading: "P1 Notification SLA",
          snippet: "Notify affected stakeholders within 24 hours of P1 confirmation.",
          evidence_type: "direct" as const,
        },
        {
          document_id: "doc-scan",
          document_title: "Vendor Addendum D",
          authority_level: 5,
          page_number: 1,
          score: 0.88,
          heading: "Security Escalation",
          snippet: "Incident notification required within 4 hours for P1 security events.",
          evidence_type: "direct" as const,
        },
      ],
      evidence_missing: [],
      conflicts_resolved: [],
      layers_breakdown: {
        l7_permission: { status: "passed" },
        l6_authority: { conflicts_count: 1, unresolved_tie: true },
        l5_temporal: { stale_data: false },
        l4_exceptions: { applied_count: 0 },
        l3_sufficiency: { is_sufficient: true, missing_count: 0 },
        l2_answer_state: { final_state: "conflicting" },
        l1_decision_intelligence: { decision_type: "policy_conflict", risk: "high" },
      },
    }
  }

  if (isVendor) {
    return {
      trace_id: traceId,
      decision_id: decisionId,
      state: scanApproved ? "supported" : "qualified",
      directive: "proceed_and_cite",
      decision_type: "vendor_compliance",
      latency_ms: 445,
      answer: scanApproved
        ? "Third-party cloud vendors must provide a **SOC 2 Type II report**, **99.95% monthly uptime**, **4-hour P1 security notification**, and regional data residency (**ap-southeast-1 / eu-central-1**), with Finance VP + CISO sign-off above **$25,000**."
        : "Third-party cloud vendors require a **SOC 2 Type II report** and dual sign-off above **$25,000** under **POL-FIN-04 (Rank 7)**.\n\n*Note:* **Vendor_SLA_2026_Scanned.pdf** (99.95% uptime & 4-hour P1 notice) is still flagged `needs_review` (78% OCR confidence). Approve it in **Governance → Review Queue** to promote this answer from `qualified` to `supported`.",
      citations: [
        {
          document_id: "doc-fin-04",
          document_title: "POL-FIN-04 Cloud Procurement Policy",
          authority_level: 7,
          page_number: 14,
          score: 0.94,
          heading: "Section 4.2 — Third-Party Cloud Vendors",
          snippet: "Third-party AI/cloud vendor commitments require a verified SOC 2 Type II report and dual sign-off above $25,000.",
          evidence_type: "direct" as const,
        },
        ...(scanApproved
          ? [
              {
                document_id: "doc-scan",
                document_title: "Vendor SLA 2026 (Scanned)",
                authority_level: 4,
                page_number: 1,
                score: 0.87,
                heading: "Uptime & Residency",
                snippet: "Guaranteed 99.95% monthly uptime. Data residency pinned to ap-southeast-1 / eu-central-1.",
                evidence_type: "direct" as const,
              },
            ]
          : []),
      ],
      evidence_missing: scanApproved
        ? []
        : [{ requirement: "Human OCR sign-off on Vendor_SLA_2026_Scanned.pdf", mandatory: false, status: "needs_review", explanation: "OCR confidence 0.78 < 0.85 auto-approve floor." }],
      conflicts_resolved: [],
      layers_breakdown: {
        l7_permission: { status: "passed" },
        l6_authority: { conflicts_count: 0, unresolved_tie: false },
        l5_temporal: { stale_data: false },
        l4_exceptions: { applied_count: 0 },
        l3_sufficiency: { is_sufficient: scanApproved, missing_count: scanApproved ? 0 : 1 },
        l2_answer_state: { final_state: scanApproved ? "supported" : "qualified" },
        l1_decision_intelligence: { decision_type: "vendor_compliance", risk: "medium" },
      },
    }
  }

  if (isDeed) {
    return {
      trace_id: traceId,
      decision_id: decisionId,
      state: "supported",
      directive: "proceed_and_cite",
      decision_type: "legal_registry",
      latency_ms: 398,
      answer: isBengali
        ? "**ঢাকা সাব-রেজিস্ট্রি বাণিজ্যিক ইজারা দলিল (Rank 6, বিজয়-থেকে-ইউনিকোড পুনরুদ্ধারকৃত)** অনুযায়ী সম্পত্তির উপর কোনো দায়বদ্ধতা বা ক্রোকাদেশ নেই। ইজারা মেয়াদ **৫ বছর** এবং প্রতি **২ বছরে ১০%** ভাড়া পুনর্নির্ধারণ প্রযোজ্য।"
        : "Per the **Dhaka Lease Registry Deed (Rank 6, Bijoy/SutonnyMJ repaired to Unicode)**, there are **no registered encumbrances or attachment orders**. The commercial lease term is **5 years** with a **10% rent adjustment every 2 years**.",
      citations: [
        {
          document_id: "doc-deed-bd",
          document_title: "Dhaka Lease Registry Deed (Bijoy Repaired)",
          authority_level: 6,
          page_number: 1,
          score: 0.95,
          heading: "Clause 1 — Encumbrances & Term",
          snippet: "সম্পত্তির উপর কোনো দায়বদ্ধতা বা ক্রোকাদেশ নেই। ইজারা মেয়াদ ৫ বছর।",
          evidence_type: "direct" as const,
        },
      ],
      evidence_missing: [],
      conflicts_resolved: [],
      layers_breakdown: {
        l7_permission: { status: "passed" },
        l6_authority: { conflicts_count: 0, unresolved_tie: false },
        l5_temporal: { stale_data: false },
        l4_exceptions: { applied_count: 0 },
        l3_sufficiency: { is_sufficient: true, missing_count: 0 },
        l2_answer_state: { final_state: "supported" },
        l1_decision_intelligence: { decision_type: "legal_registry", risk: "low" },
      },
    }
  }

  return {
    trace_id: traceId,
    decision_id: decisionId,
    state: "supported",
    directive: "proceed_and_cite",
    decision_type: "policy_threshold",
    latency_ms: 421,
    answer: isBengali
      ? "**POL-FIN-04 (Rank 7, কার্যকর ২০২৬-১২-০১)** অনুযায়ী **$25,000**-এর বেশি ক্লাউড বা এআই ভেন্ডর ক্রয়ের জন্য **VP of Finance** এবং **CISO**-এর দ্বৈত অনুমোদন বাধ্যতামূলক। এটি পুরোনো **PROC-2025-11 (Rank 5, $10,000 সীমা)** নীতিকে প্রতিস্থাপন করে।"
      : "Cloud procurement above **$25,000** requires dual sign-off from the **VP of Finance** and **CISO** under **POL-FIN-04 (Rank 7)**, which supersedes the 2025 **$10,000** single-approver threshold in **PROC-2025-11 (Rank 5)**.",
    citations: [
      {
        document_id: "doc-fin-04",
        document_title: "POL-FIN-04 Cloud Procurement Policy",
        authority_level: 7,
        page_number: 14,
        score: 0.96,
        heading: "Section 4.2 — Cloud Procurement Thresholds",
        snippet: "Above $25,000 requires dual sign-off from the VP of Finance and the CISO.",
        evidence_type: "direct" as const,
      },
      {
        document_id: "doc-proc",
        document_title: "PROC-2025-11 Legacy Thresholds",
        authority_level: 5,
        page_number: 1,
        score: 0.81,
        heading: "2025 Procurement Table",
        snippet: "Operational software purchases up to $10,000 may be approved by a single manager.",
        evidence_type: "contextual" as const,
      },
    ],
    evidence_missing: [],
    conflicts_resolved: [
      {
        informal_claim: "$10,000 single-approver threshold",
        authoritative_source: "POL-FIN-04 (Rank 7)",
        resolution: "Rank 7 supersedes Rank 5",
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
    },
  }
}

function makeMessages(
  conversationId: string,
  seqStart: number,
  query: string,
  governed: ReturnType<typeof buildGovernedTurn>,
  attachedFile?: File
): { userMsg: ChatMessage; asstMsg: ChatMessage } {
  const nowIso = new Date().toISOString()
  const userMsg: ChatMessage = {
    id: `msg_u_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
    conversation: conversationId,
    role: "user",
    content: query,
    sequence_number: seqStart,
    status: "completed",
    retrieval_config: attachedFile
      ? {
          attached_document: {
            filename: attachedFile.name,
            file_size: attachedFile.size,
            doc_type: attachedFile.name.split(".").pop() || "pdf",
            pages_count: 1,
            word_count: 180,
            summary: "Ephemeral compliance check attachment",
          },
        }
      : undefined,
    created_at: nowIso,
  }
  const asstMsg: ChatMessage = {
    id: `msg_a_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
    conversation: conversationId,
    role: "assistant",
    content: governed.answer,
    sequence_number: seqStart + 1,
    status: "completed",
    governance_state: governed.state,
    governance_directive: governed.directive,
    decision_type: governed.decision_type,
    trace_id: governed.trace_id,
    citations: governed.citations,
    evidence_missing: governed.evidence_missing,
    conflicts_resolved: governed.conflicts_resolved,
    layers_breakdown: governed.layers_breakdown as ChatMessage["layers_breakdown"],
    latency_ms: governed.latency_ms,
    created_at: nowIso,
  }
  return { userMsg, asstMsg }
}

function createIngestedRecords(
  state: EnterpriseDemoState,
  files: File[],
  workspaceId: string,
  authorityLevel: number,
  collectionId: string | null,
  description: string
) {
  const now = Date.now()
  const nowIso = new Date(now).toISOString()
  const ws = state.workspaces.find((w) => w.id === workspaceId) || state.workspaces[0]
  const col = state.collections.find((c) => c.id === collectionId) || null
  const createdDocs: SourceDocument[] = []
  const createdJobs: DemoJob[] = []

  const effectiveFiles =
    files.length > 0
      ? files
      : [new File(["Demo uploaded content"], "Uploaded_Policy_2026.pdf", { type: "application/pdf" })]

  effectiveFiles.forEach((file, idx) => {
    const docId = `doc_${now}_${idx}_${Math.random().toString(36).slice(2, 5)}`
    const jobId = `job_${now}_${idx}_${Math.random().toString(36).slice(2, 5)}`
    const traceId = `trc_ing_${now.toString(36)}_${idx}`
    const ext = file.name.split(".").pop()?.toLowerCase() || "pdf"
    const docType = ext === "xlsx" || ext === "xls" || ext === "csv" ? "spreadsheet" : ext === "png" || ext === "jpg" || ext === "jpeg" ? "image" : "pdf"
    const doc: SourceDocument = {
      id: docId,
      organization: DEMO_ORG.id,
      workspace: ws.id,
      workspace_name: ws.name,
      collection: col?.id || null,
      collection_name: col?.name || null,
      owner_username: DEMO_USER.username,
      title: file.name.replace(/\.[^/.]+$/, "").replace(/[_-]+/g, " "),
      description: description || "Uploaded in browser demo sandbox",
      original_filename: file.name,
      mime_type: file.type || "application/pdf",
      file_size: file.size || 24500,
      file_hash: `sha256:${now.toString(16)}${idx}`,
      file_obj: "",
      document_type: docType,
      status: "processing",
      authority_level: authorityLevel || 4,
      ocr_confidence: 0.97,
      page_count: Math.max(1, Math.min(12, Math.ceil((file.size || 24000) / 18000))),
      created_at: nowIso,
      updated_at: nowIso,
    }
    const job: DemoJob = {
      id: jobId,
      document: docId,
      document_title: file.name,
      document_type: docType,
      status: "queued",
      attempt_count: 1,
      trace_id: traceId,
      elapsed_seconds: 1,
      is_stalled: false,
      workspace: ws.id,
      created_at: nowIso,
      updated_at: nowIso,
      started_ms: now,
      stage_duration_ms: 2200,
    }
    state.documents.unshift(doc)
    state.jobs.unshift(job)
    state.pagesByDoc[docId] = [
      {
        id: `pg_${docId}_1`,
        page_number: 1,
        text: `Extracted governed text for ${file.name}. Authority Rank ${doc.authority_level}. Indexed into workspace ${ws.name} with SHA-256 provenance.`,
        confidence: 0.97,
        words_count: 24,
        width: 1200,
        height: 1600,
        extraction_type: "digital_pdf",
        engine: "pdfplumber",
        engine_version: "0.11.4",
        is_repaired: false,
        bounding_boxes: [],
      },
    ]
    state.auditEvents.unshift({
      id: `aud_up_${now}_${idx}`,
      username: DEMO_USER.username,
      event_type: "ingestion.queued",
      target_type: "document",
      target_id: docId,
      details: { filename: file.name, authority_level: doc.authority_level, trace_id: traceId },
      created_at: nowIso,
    })
    createdDocs.push(doc)
    createdJobs.push(job)
  })

  return { createdDocs, createdJobs }
}

export async function demoEnterpriseRequest<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const url = new URL(endpoint, "http://enterprise.local")
  const path = url.pathname
  const method = (options.method || "GET").toUpperCase()
  const { json: payload, files } = parseBody(options.body)
  const state = loadEnterpriseDemo()

  if (path.includes("/onboarding")) {
    if (method === "POST") {
      await wait(180)
      const completed = Boolean(payload.completed)
      const step = completed ? "done" : String(payload.step || "welcome")
      const next = updateEnterpriseDemo((draft) => {
        draft.onboarding = { completed, step }
      })
      return next.onboarding as T
    }
    return (state.onboarding || { completed: false, step: "welcome" }) as T
  }

  if (path.includes("/health/ready")) {
    await wait(320)
    return {
      status: "ready",
      enterprise_ready: true,
      index_ready_reason: "demo_index_ready",
      service: "lore-enterprise-demo",
      dependencies: {
        postgresql_database: "connected",
        qdrant_vector_store: "connected",
        embedding_service: "connected",
        tesseract_ocr: "available",
      },
    } as T
  }

  // Identity
  if (path.includes("/identity/login") || path.includes("/identity/register")) {
    await wait(240)
    return { token: "demo-token", user: DEMO_USER, organizations: [DEMO_ORG] } as T
  }
  if (path.includes("/identity/me")) return { user: DEMO_USER, organizations: [DEMO_ORG] } as T
  if (path.includes("/identity/logout")) return { status: "ok" } as T

  // Workspaces & Collections
  if (path.includes("/workspaces/workspaces")) {
    if (method === "POST") {
      await wait(380)
      const name = String(payload.name || "New Workspace")
      const slug = String(payload.slug || name.toLowerCase().replace(/[^a-z0-9]+/g, "-"))
      const created = {
        id: `ws-${Date.now().toString(36)}`,
        organization: DEMO_ORG.id,
        organization_name: DEMO_ORG.name,
        name,
        slug,
        description: String(payload.description || ""),
        is_default: false,
        role: "admin",
      }
      updateEnterpriseDemo((draft) => {
        draft.workspaces.push(created)
      })
      return created as T
    }
    return state.workspaces as T
  }
  if (path.includes("/workspaces/collections")) {
    const wsId = url.searchParams.get("workspace") || url.searchParams.get("workspace_id")
    return state.collections.filter((c) => !wsId || c.workspace === wsId) as T
  }

  // Live OCR Studio
  if (path.includes("/sources/documents/live-ocr") && method === "POST") {
    await wait(950)
    const file = files[0]
    const filename = file?.name || "sample_deed.png"
    const repair = String(payload.bengali_repair ?? "true") !== "false"
    const isBengaliSample = /deed|bengali|bangla|dhaka/i.test(filename)
    const pageText = isBengaliSample
      ? repair
        ? "ঢাকা সাব-রেজিস্ট্রি অফিস — বাণিজ্যিক ইজারা দলিল (২০২৬)। সম্পত্তির উপর কোনো দায়বদ্ধতা নেই। বার্ষিক ভাড়া অনুমোদন সীমা: $25,000।"
        : "XvKv mve-iwRw÷ª Awdm — evwYwR¨K BivRv `wjj (2026)| (Enable Bijoy/SutonnyMJ repair to reconstruct Unicode)"
      : `LORE Dual-Stream OCR Result for ${filename}\n\nAuthority Rank: 6 · Verified Policy Extract\nSection 4.2: Cloud commitments above $25,000 require Finance VP and CISO dual sign-off. Incident reporting SLA is 4 hours for P1 security events.`

    const words = pageText.split(/\s+/).filter(Boolean)
    const boxes = words.slice(0, 18).map((word, idx) => {
      const col = idx % 6
      const row = Math.floor(idx / 6)
      const x = 60 + col * 175
      const y = 120 + row * 95
      return {
        word,
        confidence: repair ? 0.96 : 0.74,
        x,
        y,
        w: Math.min(160, 28 + word.length * 10),
        h: 34,
        normalized_box: [y, x, y + 34, x + Math.min(160, 28 + word.length * 10)] as [number, number, number, number],
      }
    })

    const pages: DocumentPage[] = [
      {
        id: `ocr_${Date.now()}`,
        page_number: 1,
        text: pageText,
        confidence: repair ? 0.96 : 0.74,
        words_count: words.length,
        width: 1200,
        height: 1600,
        extraction_type: isBengaliSample && repair ? "bijoy_repaired" : "ocr_scan",
        engine: isBengaliSample && repair ? "tesseract+bijoy-unicode" : "tesseract",
        engine_version: "5.4.1",
        is_repaired: Boolean(isBengaliSample && repair),
        bounding_boxes: boxes,
      },
    ]
    return {
      status: "completed",
      filename,
      file_hash: `sha256:ocr_${Date.now().toString(16)}`,
      document_type: file?.type?.startsWith("image/") ? "image" : "pdf",
      pages,
      page_count: 1,
      ocr_confidence: repair ? 0.96 : 0.74,
      total_words: words.length,
      timings_ms: 842,
      document_id: null,
    } as T
  }

  // Document bulk upload & single upload
  if (path.includes("/sources/documents/bulk-upload") && method === "POST") {
    await wait(520)
    const wsId = String(payload.workspace || payload.workspace_id || "ws-gov")
    const auth = Number(payload.authority_level || 4)
    const colId = payload.collection ? String(payload.collection) : null
    const desc = String(payload.description || "")
    let result: { createdDocs: SourceDocument[]; createdJobs: DemoJob[] } = { createdDocs: [], createdJobs: [] }
    updateEnterpriseDemo((draft) => {
      result = createIngestedRecords(draft, files, wsId, auth, colId, desc)
    })
    return {
      status: "accepted",
      batch_id: `batch_${Date.now().toString(36)}`,
      batch_status: "dispatched",
      dispatch_status: "queued",
      total_count: result.createdDocs.length,
      success_count: result.createdDocs.length,
      failed_count: 0,
      successful: result.createdDocs.map((doc, idx) => ({
        document: doc,
        job_id: result.createdJobs[idx].id,
        status: "accepted",
        job_status: "queued",
        current_stage: "queued",
        trace_id: result.createdJobs[idx].trace_id,
        dispatch_status: "queued",
      })),
      failed: [],
      documents: result.createdDocs,
      job_ids: result.createdJobs.map((j) => j.id),
      document: result.createdDocs[0],
      job_id: result.createdJobs[0]?.id,
      doc_status: "processing",
      trace_id: result.createdJobs[0]?.trace_id,
    } as T
  }

  const docPagesMatch = path.match(/\/sources\/documents\/([^/]+)\/pages\/?$/)
  if (docPagesMatch && method === "GET") {
    const docId = decodeURIComponent(docPagesMatch[1])
    return (state.pagesByDoc[docId] || []) as T
  }

  const docReprocessMatch = path.match(/\/sources\/documents\/([^/]+)\/reprocess\/?$/)
  if (docReprocessMatch && method === "POST") {
    await wait(420)
    const docId = decodeURIComponent(docReprocessMatch[1])
    let jobId = ""
    updateEnterpriseDemo((draft) => {
      const doc = draft.documents.find((d) => d.id === docId)
      if (!doc) return
      doc.status = "processing"
      const now = Date.now()
      jobId = `job_re_${now.toString(36)}`
      draft.jobs.unshift({
        id: jobId,
        document: doc.id,
        document_title: doc.original_filename,
        document_type: doc.document_type,
        status: "queued",
        attempt_count: 2,
        trace_id: `trc_re_${now.toString(36)}`,
        elapsed_seconds: 1,
        is_stalled: false,
        workspace: doc.workspace,
        created_at: new Date(now).toISOString(),
        updated_at: new Date(now).toISOString(),
        started_ms: now,
        stage_duration_ms: 2000,
      })
    })
    return { status: "reprocessing", job_id: jobId } as T
  }

  const docDetailMatch = path.match(/\/sources\/documents\/([^/]+)\/?$/)
  if (docDetailMatch && method === "GET") {
    const docId = decodeURIComponent(docDetailMatch[1])
    const found = state.documents.find((d) => d.id === docId)
    if (found) return { ...found, pages: state.pagesByDoc[docId] || [] } as T
  }

  if (path.includes("/sources/documents")) {
    if (method === "POST") {
      await wait(480)
      const wsId = String(payload.workspace || payload.workspace_id || "ws-gov")
      const auth = Number(payload.authority_level || 4)
      const colId = payload.collection ? String(payload.collection) : null
      const desc = String(payload.description || "")
      let result: { createdDocs: SourceDocument[]; createdJobs: DemoJob[] } = { createdDocs: [], createdJobs: [] }
      updateEnterpriseDemo((draft) => {
        result = createIngestedRecords(draft, files, wsId, auth, colId, desc)
      })
      return {
        document: result.createdDocs[0],
        job_id: result.createdJobs[0]?.id,
        status: "accepted",
        documents: result.createdDocs,
        job_ids: result.createdJobs.map((j) => j.id),
      } as T
    }
    const wsId = url.searchParams.get("workspace") || url.searchParams.get("workspace_id")
    const status = url.searchParams.get("status")
    const colId = url.searchParams.get("collection")
    return state.documents.filter(
      (doc) => (!wsId || doc.workspace === wsId) && (!status || doc.status === status) && (!colId || doc.collection === colId)
    ) as T
  }

  // Web scraper intake
  if (path.includes("/sources/scraper") && method === "POST") {
    await wait(650)
    const targetUrl = String(payload.url || "https://docs.example.com/policy")
    const fakeName = `${targetUrl.replace(/^https?:\/\//, "").replace(/[^a-z0-9]+/gi, "_").slice(0, 32)}.html`
    let docId = ""
    let jobId = ""
    updateEnterpriseDemo((draft) => {
      const res = createIngestedRecords(
        draft,
        [new File([`Crawled ${targetUrl}`], fakeName, { type: "text/html" })],
        String(payload.workspace || payload.workspace_id || "ws-gov"),
        Number(payload.authority_level || 3),
        null,
        `Crawled from ${targetUrl}`
      )
      docId = res.createdDocs[0].id
      jobId = res.createdJobs[0].id
    })
    return { status: "queued", document_id: docId, job_id: jobId, pages_discovered: 3, message: `Queued crawl for ${targetUrl}` } as T
  }

  // Ingestion jobs
  const jobRetryMatch = path.match(/\/ingestion\/jobs\/([^/]+)\/retry\/?$/)
  if (jobRetryMatch && method === "POST") {
    await wait(380)
    const id = decodeURIComponent(jobRetryMatch[1])
    let updated: DemoJob | undefined
    updateEnterpriseDemo((draft) => {
      const job = draft.jobs.find((j) => j.id === id)
      if (job) {
        job.status = "queued"
        job.attempt_count += 1
        job.started_ms = Date.now()
        job.stage_duration_ms = 2000
        job.elapsed_seconds = 1
        updated = job
      }
    })
    return (updated || { id, status: "queued" }) as T
  }

  const jobCancelMatch = path.match(/\/ingestion\/jobs\/([^/]+)\/cancel\/?$/)
  if (jobCancelMatch && method === "POST") {
    await wait(320)
    const id = decodeURIComponent(jobCancelMatch[1])
    let updated: DemoJob | undefined
    updateEnterpriseDemo((draft) => {
      const job = draft.jobs.find((j) => j.id === id)
      if (job) {
        job.status = "cancelled"
        job.started_ms = undefined
        updated = job
      }
    })
    return { job: updated, cancelled: true, status: "cancelled" } as T
  }

  if (path.includes("/ingestion/jobs/recover-stalled") && method === "POST") {
    await wait(450)
    return { recovered_count: 1, recovered_job_ids: state.jobs.slice(0, 1).map((j) => j.id), cancelled_count: 0, exhausted_count: 0 } as T
  }

  const jobDetailMatch = path.match(/\/ingestion\/jobs\/([^/]+)\/?$/)
  if (jobDetailMatch && method === "GET") {
    const id = decodeURIComponent(jobDetailMatch[1])
    const job = state.jobs.find((j) => j.id === id)
    if (job) return job as T
  }

  if (path.includes("/ingestion/jobs") && method === "GET") {
    const wsId = url.searchParams.get("workspace_id") || url.searchParams.get("workspace")
    return state.jobs.filter((j) => !wsId || !j.workspace || j.workspace === wsId) as T
  }

  // Canonical Playground Governed Query (lore.result/2 + 19-step trace)
  if (path.includes("/retrieval/governed-query") && method === "POST") {
    await wait(350)
    const query = String(payload.query || "Summarize workspace policy.")
    const wsId = String(payload.workspace || "ws-gov")
    const asOf = payload.as_of ? String(payload.as_of) : payload.asOf ? String(payload.asOf) : null
    const deepContext = Boolean(payload.deep_context ?? payload.deepContext)
    const role = (payload.role as "admin" | "reviewer" | "viewer") || "admin"

    const result = runEnterpriseContext(state, {
      query,
      workspace: wsId,
      asOf,
      deepContext,
      role,
    })

    const latencyMs =
      typeof (result.envelope as { latency_ms?: unknown }).latency_ms === "number"
        ? Number((result.envelope as { latency_ms?: number }).latency_ms)
        : Math.round((deepContext ? 290 : 165) + (result.envelope.trace?.length || 10) * 6)

    updateEnterpriseDemo((draft) => {
      draft.auditEvents.unshift({
        id: `aud_rag_${Date.now().toString(36)}`,
        username: DEMO_USER.username,
        event_type: `rag.query.${result.envelope.state}`,
        target_type: "playground",
        target_id: result.envelope.decision_id,
        details: {
          trace_id: result.envelope.trace_id,
          verdict: result.envelope.state,
          directive: result.envelope.directive,
          latency_ms: latencyMs,
          tokens_used: result.envelope.budget?.used ?? result.envelope.token_count ?? 0,
          query: query.slice(0, 80),
        },
        created_at: new Date().toISOString(),
      })
    })

    return result.envelope as unknown as T
  }

  // Conversations & Governed RAG
  if (path.includes("/retrieval/query") && method === "POST") {
    await wait(1250)
    const query = String(payload.query || "Summarize workspace policy.")
    const wsId = String(payload.workspace || "ws-gov")
    const governed = buildGovernedTurn(state, query, wsId, files[0])
    const convId = String(payload.conversation_id || `conv_${Date.now().toString(36)}`)
    const title = query.slice(0, 52) + (query.length > 52 ? "…" : "")

    updateEnterpriseDemo((draft) => {
      let conv = draft.conversations.find((c) => c.id === convId)
      const seq = (conv?.messages.length || 0) + 1
      const { userMsg, asstMsg } = makeMessages(convId, seq, query, governed, files[0])
      if (!conv) {
        conv = {
          id: convId,
          title,
          document_id: payload.document_id ? String(payload.document_id) : null,
          collection_id: payload.collection ? String(payload.collection) : null,
          message_count: 2,
          last_activity_at: asstMsg.created_at,
          created_at: userMsg.created_at,
          updated_at: asstMsg.created_at,
          is_archived: false,
          messages: [userMsg, asstMsg],
        }
        draft.conversations.unshift(conv)
      } else {
        conv.messages.push(userMsg, asstMsg)
        conv.message_count = conv.messages.length
        conv.last_activity_at = asstMsg.created_at
        conv.updated_at = asstMsg.created_at
      }
      draft.auditEvents.unshift({
        id: `aud_rag_${Date.now().toString(36)}`,
        username: DEMO_USER.username,
        event_type: `rag.query.${governed.state}`,
        target_type: "conversation",
        target_id: convId,
        details: { trace_id: governed.trace_id, verdict: governed.state, directive: governed.directive, query: query.slice(0, 80) },
        created_at: asstMsg.created_at,
      })
    })

    return {
      schema: "lore.result/2",
      state: governed.state,
      directive: governed.directive,
      answer: governed.answer,
      decision_type: governed.decision_type,
      evidence_found: governed.citations,
      evidence_missing: governed.evidence_missing,
      conflicts_resolved: governed.conflicts_resolved,
      citations: governed.citations,
      notes: [],
      decision_id: governed.decision_id,
      trace_id: governed.trace_id,
      token_count: 340,
      layers_breakdown: governed.layers_breakdown,
      conversation_id: convId,
      conversation_title: title,
    } as T
  }

  const convExportMatch = path.match(/\/decisions\/conversations\/([^/]+)\/export\/?$/)
  if (convExportMatch && method === "GET") {
    await wait(280)
    const id = decodeURIComponent(convExportMatch[1])
    const conv = state.conversations.find((c) => c.id === id)
    const fmt = url.searchParams.get("export_format") || "json"
    if (fmt === "markdown") {
      const md = [
        `# ${conv?.title || "LORE Governed Audit"}`,
        "",
        ...(conv?.messages || []).map((m) => `### ${m.role.toUpperCase()} (${m.governance_state || "prompt"})\n\n${m.content}\n`),
      ].join("\n")
      return { markdown: md } as T
    }
    return (conv || { id, messages: [] }) as T
  }

  const convMsgMatch = path.match(/\/decisions\/conversations\/([^/]+)\/messages\/?$/)
  if (convMsgMatch && method === "POST") {
    await wait(1200)
    const id = decodeURIComponent(convMsgMatch[1])
    const query = String(payload.query || "")
    const governed = buildGovernedTurn(state, query, "ws-gov", files[0])
    let resultPair: { userMsg: ChatMessage; asstMsg: ChatMessage; title: string } | null = null
    updateEnterpriseDemo((draft) => {
      const conv = draft.conversations.find((c) => c.id === id)
      const seq = (conv?.messages.length || 0) + 1
      const pair = makeMessages(id, seq, query, governed, files[0])
      if (conv) {
        conv.messages.push(pair.userMsg, pair.asstMsg)
        conv.message_count = conv.messages.length
        conv.last_activity_at = pair.asstMsg.created_at
        conv.updated_at = pair.asstMsg.created_at
      }
      draft.auditEvents.unshift({
        id: `aud_msg_${Date.now().toString(36)}`,
        username: DEMO_USER.username,
        event_type: `rag.query.${governed.state}`,
        target_type: "conversation",
        target_id: id,
        details: { trace_id: governed.trace_id, verdict: governed.state, directive: governed.directive },
        created_at: pair.asstMsg.created_at,
      })
      resultPair = { ...pair, title: conv?.title || "Governed conversation" }
    })
    return {
      conversation_id: id,
      conversation_title: resultPair!.title,
      user_message: resultPair!.userMsg,
      assistant_message: resultPair!.asstMsg,
      result: {
        state: governed.state,
        directive: governed.directive,
        answer: governed.answer,
        citations: governed.citations,
        trace_id: governed.trace_id,
        decision_id: governed.decision_id,
        layers_breakdown: governed.layers_breakdown,
      },
    } as T
  }

  const convDetailMatch = path.match(/\/decisions\/conversations\/([^/]+)\/?$/)
  if (convDetailMatch) {
    const id = decodeURIComponent(convDetailMatch[1])
    if (method === "PATCH") {
      await wait(240)
      const nextTitle = String(payload.title || "Conversation")
      updateEnterpriseDemo((draft) => {
        const conv = draft.conversations.find((c) => c.id === id)
        if (conv) conv.title = nextTitle
      })
      return { id, title: nextTitle } as T
    }
    if (method === "DELETE") {
      await wait(260)
      updateEnterpriseDemo((draft) => {
        draft.conversations = draft.conversations.filter((c) => c.id !== id)
      })
      return { status: "deleted", id } as T
    }
    const found = state.conversations.find((c) => c.id === id)
    if (found) return found as T
    return { id, title: "New conversation", message_count: 0, last_activity_at: new Date().toISOString(), created_at: new Date().toISOString(), updated_at: new Date().toISOString(), is_archived: false, messages: [] } as T
  }

  if (path.includes("/decisions/conversations")) {
    const search = (url.searchParams.get("search") || "").toLowerCase()
    const summaries = state.conversations
      .filter((c) => !search || c.title.toLowerCase().includes(search))
      .map((c) => ({
        id: c.id,
        title: c.title,
        document_id: c.document_id,
        collection_id: c.collection_id,
        message_count: c.messages.length,
        last_query_snippet: c.messages.find((m) => m.role === "user")?.content?.slice(0, 72) || "",
        last_activity_at: c.last_activity_at,
        created_at: c.created_at,
        updated_at: c.updated_at,
        is_archived: c.is_archived,
      }))
    return summaries as T
  }

  // ZK Attestation generate & verify
  if (path.includes("/zk/attest") || path.includes("/attest")) {
    await wait(620)
    const nowIso = new Date().toISOString()
    return {
      proof_system: "groth16-bn254-lore-v1",
      workspace_state_root: "0x8a4c9f12e7710ab3451c209e4f8d22b19a03ef11",
      policy_commitment: "0x3f1b77c90e2144aa8810bc4d7e1120987c54f002",
      decision_type: String(payload.decision_type || "policy_threshold"),
      evidence_status: String(payload.evidence_status || "satisfied"),
      authority_floor: Number(payload.required_authority_floor || 4),
      verified: true,
      issued_at: nowIso,
      proof: {
        pi_a: ["0x1a94e0c2...", "0x2b81f3d4..."],
        pi_b: [["0x0f12...", "0x4c90..."]],
        pi_c: ["0x77ab...", "0x91de..."],
      },
    } as T
  }
  if (path.includes("/zk/verify") || path.includes("/verify")) {
    await wait(520)
    return {
      valid: true,
      verified: true,
      proof_system: String(payload.proof_system || "groth16-bn254-lore-v1"),
      workspace_state_root: String(payload.workspace_state_root || ""),
      message: "Cryptographic attestation verified against workspace Merkle state root.",
    } as T
  }

  // Governance review & conflicts
  const approveDocMatch = path.match(/\/(?:governance\/review|governance\/documents|sources\/documents)\/([^/]+)\/(approve|reject)\/?$/)
  if (approveDocMatch && method === "POST") {
    await wait(480)
    const docId = decodeURIComponent(approveDocMatch[1])
    const action = approveDocMatch[2]
    updateEnterpriseDemo((draft) => {
      const doc = draft.documents.find((d) => d.id === docId)
      if (doc) {
        doc.status = action === "approve" ? "ready" : "rejected"
        doc.updated_at = new Date().toISOString()
      }
      draft.auditEvents.unshift({
        id: `aud_gov_${Date.now().toString(36)}`,
        username: DEMO_USER.username,
        event_type: action === "approve" ? "governance.document.approved" : "governance.document.rejected",
        target_type: "document",
        target_id: docId,
        details: { action, reviewer: DEMO_USER.email },
        created_at: new Date().toISOString(),
      })
    })
    return { status: "ok", id: docId, action } as T
  }

  if (path.includes("/governance/review/batch") && method === "POST") {
    await wait(540)
    const action = String(payload.action || "approve")
    const docIds = Array.isArray(payload.document_ids) ? payload.document_ids.map(String) : []
    const confIds = Array.isArray(payload.conflict_ids) ? payload.conflict_ids.map(String) : []
    updateEnterpriseDemo((draft) => {
      for (const docId of docIds) {
        const doc = draft.documents.find((d) => d.id === docId)
        if (doc) doc.status = action === "reject" ? "rejected" : "ready"
      }
      if (confIds.length > 0) {
        draft.conflicts = draft.conflicts.filter((c) => !confIds.includes(c.id))
      }
      draft.auditEvents.unshift({
        id: `aud_batch_${Date.now().toString(36)}`,
        username: DEMO_USER.username,
        event_type: `governance.batch.${action}`,
        target_type: "review_queue",
        target_id: "batch",
        details: { documents: docIds.length, conflicts: confIds.length },
        created_at: new Date().toISOString(),
      })
    })
    return {
      status: "ok",
      message: `Processed ${docIds.length} document(s) and ${confIds.length} conflict(s) (${action}).`,
    } as T
  }

  if (path.includes("/governance/conflicts")) {
    return state.conflicts as T
  }

  if (path.includes("/governance/review")) {
    const wsId = url.searchParams.get("workspace") || url.searchParams.get("workspace_id")
    return state.documents.filter((doc) => doc.status === "needs_review" && (!wsId || doc.workspace === wsId)) as T
  }

  if (path.includes("/governance/layers")) {
    return {
      status: "ok",
      total_layers: 9,
      layers_built: 9,
      compliance: "pass",
      specification: "v2.0.0-enterprise",
      timestamp: new Date().toISOString(),
      layers: [
        { layer: "L7", status: "active", name: "ABAC Permissions" },
        { layer: "L6", status: "active", name: "7-Rank Authority Ladder" },
        { layer: "L5", status: "active", name: "Temporal Validity" },
        { layer: "L4", status: "active", name: "Scoped Exceptions" },
        { layer: "L3", status: "active", name: "Evidence Sufficiency" },
        { layer: "L2", status: "active", name: "Answer State Ladder" },
        { layer: "L1", status: "active", name: "Decision Intelligence" },
        { layer: "L0", status: "active", name: "Immutable Audit & ZK" },
        { layer: "Core", status: "active", name: "Hybrid Retrieval & Settlement Engine" },
      ],
    } as T
  }

  if (path.includes("/audit/events")) {
    return state.auditEvents as T
  }

  // LORE Connect Zero-Config Remote MCP
  if (path.includes("/connect/status")) {
    return state.connect as T
  }
  if (path.includes("/connect/mode") && method === "POST") {
    await wait(450)
    const mode = String(payload.mode || "lore_connect") as ConnectStatusResponse["mode"]
    const nextStatus = mode === "local_only" ? "LOCAL_READY" : "PUBLIC_HTTPS_READY"
    updateEnterpriseDemo((draft) => {
      draft.connect.mode = mode
      draft.connect.status = nextStatus
    })
    return { mode, status: nextStatus } as T
  }
  if (path.includes("/connect/enroll") && method === "POST") {
    await wait(650)
    updateEnterpriseDemo((draft) => {
      draft.connect.status = "PUBLIC_HTTPS_READY"
      draft.connect.cloud_relay_status = "ready"
      draft.connect.auth_status = "authorized"
    })
    return {
      installation_id: state.connect.installation_id,
      public_mcp_url: state.connect.public_mcp_url,
      state: loadEnterpriseDemo().connect,
    } as T
  }
  if (path.includes("/connect/disconnect") && method === "POST") {
    await wait(450)
    updateEnterpriseDemo((draft) => {
      draft.connect.status = "OFFLINE"
      draft.connect.cloud_relay_status = "disconnected"
    })
    return { status: "OFFLINE", state: loadEnterpriseDemo().connect } as T
  }
  if (path.includes("/connect/revoke") && method === "POST") {
    await wait(500)
    updateEnterpriseDemo((draft) => {
      draft.connect.status = "REVOKED"
      draft.connect.connected_clients = []
    })
    return { installation_id: state.connect.installation_id, status: "REVOKED" } as T
  }
  if (path.includes("/connect/consent/approve") && method === "POST") {
    await wait(480)
    const consentId = String(payload.consent_id || "")
    updateEnterpriseDemo((draft) => {
      const pending = (draft.connect.pending_consents || []) as Array<Record<string, unknown>>
      const target = pending.find((c) => c.consent_id === consentId)
      draft.connect.pending_consents = pending.filter((c) => c.consent_id !== consentId) as ConnectStatusResponse["pending_consents"]
      if (target) {
        const clients = (draft.connect.connected_clients || []) as Array<Record<string, unknown>>
        clients.push({
          client_id: `client_${Date.now().toString(36)}`,
          client_name: String(target.client_name || "Approved MCP Client"),
          username: DEMO_USER.username,
          workspace_id: String(payload.workspace_id || "ws-gov"),
          scopes: (target.scopes as string[]) || ["mcp:query"],
          connected_at: new Date().toISOString(),
          last_seen_at: new Date().toISOString(),
        })
        draft.connect.connected_clients = clients as ConnectStatusResponse["connected_clients"]
      }
      draft.auditEvents.unshift({
        id: `aud_con_${Date.now().toString(36)}`,
        username: DEMO_USER.username,
        event_type: "mcp.consent.approved",
        target_type: "connect",
        target_id: consentId,
        details: { consent_id: consentId },
        created_at: new Date().toISOString(),
      })
    })
    return { status: "approved", consent_id: consentId } as T
  }
  if (path.includes("/connect/consent/deny") && method === "POST") {
    await wait(380)
    const consentId = String(payload.consent_id || "")
    updateEnterpriseDemo((draft) => {
      const pending = (draft.connect.pending_consents || []) as Array<Record<string, unknown>>
      draft.connect.pending_consents = pending.filter((c) => c.consent_id !== consentId) as ConnectStatusResponse["pending_consents"]
    })
    return { status: "denied", consent_id: consentId } as T
  }

  // Connectors
  if (path.includes("/connectors/sync") && method === "POST") {
    await wait(700)
    const nowIso = new Date().toISOString()
    updateEnterpriseDemo((draft) => {
      draft.connectors.forEach((c) => {
        c.last_synced_at = nowIso
        c.synced_documents += 1
      })
    })
    return { status: "synced", synced_at: nowIso } as T
  }
  if (path.includes("/connectors")) {
    return state.connectors as T
  }

  // Knowledge Grid Graph
  if (path.includes("/graph/nodes/") && path.includes("/lineage")) {
    await wait(320)
    const nodeId = decodeURIComponent(path.split("/graph/nodes/")[1].split("/")[0])
    return {
      status: "SUCCESS",
      node_id: nodeId,
      node: {
        id: nodeId,
        label: nodeId,
        node_type: "rule",
        authority_level: 7,
        status: "stable",
        statement: "Cloud procurement above $25,000 requires Finance VP + CISO dual sign-off.",
        confidence: 0.99,
      },
      from_source: {
        document_id: "doc-fin-04",
        title: "POL-FIN-04 Cloud Procurement Policy",
        document_code: "POL-FIN-04",
        version_number: 4,
        authority_level: 7,
        governance_status: "stable",
        effective_date: "2026-12-01T00:00:00Z",
      },
      supersedes_timeline: [{ relation_type: "SUPERSEDES", note: "Supersedes PROC-2025-11 ($10,000 single approver)" }],
      conflicts: [],
      overrides: [],
      governed_by: [{ query: "Cloud procurement approval thresholds", state: "supported", directive: "proceed_and_cite" }],
      upstream_nodes: [{ source_id: "Board Finance Charter", relationship: { relation_type: "AUTHORIZED_BY" } }],
      downstream_nodes: [{ target_id: "SOC 2 Vendor Intake", relationship: { relation_type: "APPLIES_TO" } }],
      traversal_depth: 2,
    } as T
  }
  // Health & Governance Telemetry (live from playground + ask runs)
  if (path.includes("/health/telemetry")) {
    const ragEvents = state.auditEvents.filter(
      (ev) => ev.event_type.startsWith("rag.query.") || ev.target_type === "playground"
    )
    const stateDistribution: Record<string, number> = {}
    const directiveDistribution: Record<string, number> = {}
    const latencies: number[] = []

    for (const ev of ragEvents) {
      const details = (ev.details || {}) as Record<string, unknown>
      const verdict = String(details.verdict || ev.event_type.replace("rag.query.", "") || "supported")
      const directive = String(details.directive || (verdict === "supported" ? "proceed_and_cite" : "abstain"))
      stateDistribution[verdict] = (stateDistribution[verdict] || 0) + 1
      directiveDistribution[directive] = (directiveDistribution[directive] || 0) + 1
      const lat = typeof details.latency_ms === "number" ? details.latency_ms : 210
      latencies.push(lat)
    }

    latencies.sort((a, b) => a - b)
    const pct = (p: number) =>
      latencies.length === 0 ? undefined : latencies[Math.min(latencies.length - 1, Math.floor((latencies.length - 1) * p))]

    const readyDocs = state.documents.filter((d) => d.status === "ready").length
    const reviewDocs = state.documents.filter((d) => ["needs_review", "quarantine", "conflict"].includes(d.status)).length

    return {
      total_governed_decisions: ragEvents.length,
      state_distribution: stateDistribution,
      directive_distribution: directiveDistribution,
      latency_percentiles_ms: {
        p50: pct(0.5),
        p95: pct(0.95),
        p99: pct(0.99),
        sample_size: latencies.length,
      },
      circuit_breakers: {
        vector_store: { name: "Vector Store", is_healthy: true, state: "CLOSED" },
        governance_gate: { name: "Governance Gate", is_healthy: true, state: "CLOSED" },
      },
      embedding_health: { is_healthy: true, status: "healthy" },
      index_health: {
        status: "healthy",
        ready_for_serving: true,
        identity_metrics: {
          searchable_indexable_chunks: Math.max(24, readyDocs * 18 + ragEvents.length * 2),
          future_effective_indexable_chunks: 4,
          superseded_indexable_chunks: 9,
          held_non_searchable_chunks: reviewDocs * 6,
          missing_vectors_count: 0,
          orphan_vectors_count: 0,
          duplicate_identity_count: 0,
          invalid_metadata_count: 0,
        },
      },
      slo_compliance: { current_adherence: 1.0, status: "compliant" },
    } as T
  }

  if (path.includes("/graph")) {
    const nodes = [
      { id: "POL-FIN-04", label: "POL-FIN-04 (Rank 7)", node_type: "policy", authority_level: 7, group: "CLOUD_PROCUREMENT" },
      { id: "PROC-2025-11", label: "PROC-2025-11 (Rank 5)", node_type: "handbook", authority_level: 5, group: "CLOUD_PROCUREMENT" },
      { id: "Board Finance Charter", label: "Board Finance Charter", node_type: "policy", authority_level: 7, group: "CLOUD_PROCUREMENT" },
      { id: "VP Finance + CISO", label: "VP Finance + CISO", node_type: "authority", authority_level: 7, group: "CLOUD_PROCUREMENT" },
      { id: "Threshold $25K", label: "Threshold $25K Dual Sign-Off", node_type: "rule", authority_level: 7, group: "CLOUD_PROCUREMENT" },
      { id: "Vendor SLA 2026", label: "Vendor SLA 2026", node_type: "evidence", authority_level: 4, group: "VENDOR_SECURITY" },
      { id: "SOC 2 Type II", label: "SOC 2 Type II", node_type: "requirement", authority_level: 6, group: "VENDOR_SECURITY" },
      { id: "ISO 27001 Cert", label: "ISO 27001 Certification", node_type: "requirement", authority_level: 6, group: "VENDOR_SECURITY" },
      { id: "Subprocessor Registry", label: "Subprocessor Registry", node_type: "evidence", authority_level: 5, group: "VENDOR_SECURITY" },
      { id: "PenTest 2026", label: "Annual PenTest Report", node_type: "evidence", authority_level: 5, group: "VENDOR_SECURITY" },
      { id: "DPA-EU-2026", label: "DPA-EU-2026 Addendum", node_type: "policy", authority_level: 6, group: "DATA_RESIDENCY" },
      { id: "GDPR Art. 28", label: "GDPR Art. 28 Controls", node_type: "requirement", authority_level: 7, group: "DATA_RESIDENCY" },
      { id: "EU-West KMS", label: "EU-West KMS Key Policy", node_type: "rule", authority_level: 6, group: "DATA_RESIDENCY" },
      { id: "PII Redaction Gate", label: "PII Redaction Gate", node_type: "rule", authority_level: 6, group: "DATA_RESIDENCY" },
      { id: "IRP-SEC-02", label: "IRP-SEC-02 Incident Policy", node_type: "policy", authority_level: 7, group: "INCIDENT_RESPONSE" },
      { id: "P1 4h Notification", label: "P1 4-Hour Notification", node_type: "rule", authority_level: 6, group: "INCIDENT_RESPONSE" },
      { id: "Audit Ledger L0", label: "Audit Ledger (L0)", node_type: "authority", authority_level: 7, group: "INCIDENT_RESPONSE" },
      { id: "Fail-Closed Gate", label: "Fail-Closed Abstain Gate", node_type: "rule", authority_level: 7, group: "INCIDENT_RESPONSE" },
    ]
    const edges = [
      { source: "Board Finance Charter", target: "POL-FIN-04", relation_type: "AUTHORIZED_BY" },
      { source: "POL-FIN-04", target: "PROC-2025-11", relation_type: "SUPERSEDES" },
      { source: "POL-FIN-04", target: "VP Finance + CISO", relation_type: "REQUIRES_APPROVAL" },
      { source: "POL-FIN-04", target: "Threshold $25K", relation_type: "GOVERNED_BY" },
      { source: "Threshold $25K", target: "VP Finance + CISO", relation_type: "APPLIES_TO" },
      { source: "POL-FIN-04", target: "SOC 2 Type II", relation_type: "REQUIRES_EVIDENCE" },
      { source: "Vendor SLA 2026", target: "SOC 2 Type II", relation_type: "CITES" },
      { source: "Vendor SLA 2026", target: "ISO 27001 Cert", relation_type: "CITES" },
      { source: "Vendor SLA 2026", target: "Subprocessor Registry", relation_type: "APPLIES_TO" },
      { source: "SOC 2 Type II", target: "PenTest 2026", relation_type: "REQUIRES_EVIDENCE" },
      { source: "ISO 27001 Cert", target: "PenTest 2026", relation_type: "CITES" },
      { source: "Subprocessor Registry", target: "DPA-EU-2026", relation_type: "GOVERNED_BY" },
      { source: "DPA-EU-2026", target: "GDPR Art. 28", relation_type: "CITES" },
      { source: "DPA-EU-2026", target: "EU-West KMS", relation_type: "REQUIRES_EVIDENCE" },
      { source: "GDPR Art. 28", target: "PII Redaction Gate", relation_type: "GOVERNED_BY" },
      { source: "EU-West KMS", target: "PII Redaction Gate", relation_type: "APPLIES_TO" },
      { source: "Vendor SLA 2026", target: "P1 4h Notification", relation_type: "GOVERNED_BY" },
      { source: "IRP-SEC-02", target: "P1 4h Notification", relation_type: "GOVERNED_BY" },
      { source: "IRP-SEC-02", target: "VP Finance + CISO", relation_type: "REQUIRES_APPROVAL" },
      { source: "IRP-SEC-02", target: "Audit Ledger L0", relation_type: "CITES" },
      { source: "P1 4h Notification", target: "Audit Ledger L0", relation_type: "APPLIES_TO" },
      { source: "Fail-Closed Gate", target: "Audit Ledger L0", relation_type: "CITES" },
      { source: "Fail-Closed Gate", target: "POL-FIN-04", relation_type: "GOVERNED_BY" },
      { source: "Fail-Closed Gate", target: "DPA-EU-2026", relation_type: "GOVERNED_BY" },
    ]
    const edgeTypes: Record<string, number> = {}
    for (const edge of edges) {
      edgeTypes[edge.relation_type] = (edgeTypes[edge.relation_type] || 0) + 1
    }
    return {
      total_nodes: nodes.length,
      total_edges: edges.length,
      active_rules_count: 14,
      relationships_count: edges.length,
      canonical_entities_count: 8,
      edge_types: edgeTypes,
      canonical_entities: [
        { id: "ent-pol-fin-04", name: "POL-FIN-04 Cloud Policy", entity_type: "policy", authority_level: 7, mention_count: 14 },
        { id: "ent-proc-2025", name: "PROC-2025-11 Thresholds", entity_type: "handbook", authority_level: 5, mention_count: 6 },
        { id: "ent-ciso", name: "CISO Dual Sign-Off", entity_type: "authority", authority_level: 7, mention_count: 9 },
        { id: "ent-soc2", name: "SOC 2 Type II Evidence", entity_type: "requirement", authority_level: 6, mention_count: 7 },
        { id: "ent-dpa-eu", name: "DPA-EU-2026 Addendum", entity_type: "policy", authority_level: 6, mention_count: 8 },
        { id: "ent-gdpr", name: "GDPR Art. 28 Controls", entity_type: "requirement", authority_level: 7, mention_count: 11 },
        { id: "ent-irp", name: "IRP-SEC-02 Incident Policy", entity_type: "policy", authority_level: 7, mention_count: 10 },
        { id: "ent-p1", name: "P1 4-Hour Notification", entity_type: "rule", authority_level: 6, mention_count: 5 },
      ],
      communities: [
        {
          id: "comm-fin",
          domain: "CLOUD_PROCUREMENT",
          level: 0,
          summary_text: "Board Rank 7 procurement rules superseding legacy Rank 5 operational spend thresholds.",
          token_count: 142,
          verified_token_bound: true,
          member_rule_count: 5,
          authority_tier: "Board Policy (Rank 7)",
        },
        {
          id: "comm-vendor",
          domain: "VENDOR_SECURITY",
          level: 0,
          summary_text: "Third-party SLA uptime, SOC 2 Type II / ISO 27001 evidence, and subprocessor attestations.",
          token_count: 118,
          verified_token_bound: true,
          member_rule_count: 5,
          authority_tier: "Security Standard (Rank 6)",
        },
        {
          id: "comm-residency",
          domain: "DATA_RESIDENCY",
          level: 0,
          summary_text: "EU-West KMS encryption, GDPR Art. 28 DPA controls, and PII redaction gates.",
          token_count: 126,
          verified_token_bound: true,
          member_rule_count: 4,
          authority_tier: "Legal Standard (Rank 6)",
        },
        {
          id: "comm-incident",
          domain: "INCIDENT_RESPONSE",
          level: 0,
          summary_text: "P1 4-hour escalation windows, fail-closed abstain gates, and immutable L0 audit receipts.",
          token_count: 134,
          verified_token_bound: true,
          member_rule_count: 4,
          authority_tier: "Board Policy (Rank 7)",
        },
      ],
      nodes,
      edges,
    } as T
  }

  if (method === "GET") return [] as T
  await wait(300)
  return { status: "ok", message: "Completed in the browser demo sandbox." } as T
}
