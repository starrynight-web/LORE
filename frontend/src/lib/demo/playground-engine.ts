import type { EnterpriseDemoState } from "./store";
import {
  VALID_VERDICT_DIRECTIVES,
  validateCanonicalEnvelope,
  type CanonicalDirective,
  type CanonicalState,
} from "../contract.ts";

export type VerdictState = CanonicalState;
export type DirectiveAction = CanonicalDirective;
export { VALID_VERDICT_DIRECTIVES };

export type TraceStep = {
  id: string;
  group: "retrieval" | "governance";
  label: string;
  status: "passed" | "blocked" | "skipped";
  note: string;
  ms: number;
};

export type PlaygroundInput = {
  query: string;
  workspace: string;
  asOf?: string | null;
  deepContext?: boolean;
  role?: "admin" | "reviewer" | "viewer";
};

export interface LoreResult2 {
  schema: "lore.result/2";
  state: VerdictState;
  directive: DirectiveAction;
  answer: string;
  decision_type: string;
  escalation_target: string | null;
  risk_level: "low" | "medium" | "high" | "critical";
  evidence_found: Array<{
    document_id: string;
    document_title: string;
    authority_level: number;
    page_number: number;
    score: number;
    heading: string;
    snippet: string;
  }>;
  evidence_missing: Array<{
    requirement: string;
    mandatory: boolean;
    status: "missing" | "pending" | "expired" | "insufficient_authority" | "unavailable";
    description: string;
  }>;
  conflicts_resolved: Array<{
    informal_claim: string;
    authoritative_source: string;
    resolution: "authority_dominance" | "version_supersession";
    note: string;
  }>;
  exceptions_applied: Array<{
    exception_id: string;
    rule_code: string;
    scope_type: string;
    scope_value: string;
    justification: string;
    approved_by: string;
    window_end: string;
  }>;
  citations: Array<{
    citation_id: string;
    document_id: string;
    document_title: string;
    document_version: number;
    page_number: number;
    heading_path: string;
    passage: string;
    authority_level: number;
  }>;
  notes: string[];
  temporal_notes?: string[];
  decision_id: string;
  trace_id: string;
  token_count: number;
  llm_provider: "deterministic_synthesis";
  llm_model: "deterministic-citation-engine";
  anti_hallucination_active: true;
  layers_breakdown: {
    l7: Record<string, unknown>;
    l1: Record<string, unknown>;
    l6: Record<string, unknown>;
    l5: Record<string, unknown>;
    l4: Record<string, unknown>;
    l3: Record<string, unknown>;
    l2: Record<string, unknown>;
    l0: Record<string, unknown>;
    timings_ms: number;
  };
  zk_attestation: null;
  // Demo-only extension fields (not part of canonical backend lore.result/2)
  budget: { limit: number; used: number };
  raw_tokens: number;
  savings_pct: number;
  trace: TraceStep[];
}

export type PlaygroundResult = {
  envelope: LoreResult2;
  trace: TraceStep[];
};

export function validateEnvelope(envelope: LoreResult2): LoreResult2 {
  return validateCanonicalEnvelope(envelope as unknown as Record<string, unknown>).envelope as unknown as LoreResult2;
}

const BASE_STEPS: Array<{ id: string; group: "retrieval" | "governance"; label: string; ms: number }> = [
  { id: "ret_0_rbac", group: "retrieval", label: "Stage 0 · RBAC Gate", ms: 1.2 },
  { id: "ret_1_query", group: "retrieval", label: "Stage 1 · Query Understanding & Temporal Routing", ms: 2.4 },
  { id: "ret_1b_embed", group: "retrieval", label: "Stage 1b · Bilingual Query Embedding", ms: 3.1 },
  { id: "ret_2_dense", group: "retrieval", label: "Stage 2 · Dense Qdrant Vector Search", ms: 4.8 },
  { id: "ret_3_sparse", group: "retrieval", label: "Stage 3 · Sparse FTS5 / BM25 Search", ms: 2.9 },
  { id: "ret_4_rrf", group: "retrieval", label: "Stage 4 · Reciprocal Rank Fusion (k=60)", ms: 1.1 },
  { id: "ret_5_graph", group: "retrieval", label: "Stage 5 · 2-Hop GraphRAG Expansion", ms: 3.6 },
  { id: "ret_6_rerank", group: "retrieval", label: "Stage 6 · Cross-Encoder Rerank", ms: 5.2 },
  { id: "ret_7_budget", group: "retrieval", label: "Stage 7 · Evidence Budget Partition", ms: 0.8 },
  { id: "gov_l7", group: "governance", label: "L7 · Workspace Permission & Isolation", ms: 0.9 },
  { id: "gov_l1", group: "governance", label: "L1 · Intelligence & Decision Classification", ms: 1.4 },
  { id: "gov_l5", group: "governance", label: "L5 · Temporal Validity & Effective-Date Check", ms: 1.0 },
  { id: "gov_l4", group: "governance", label: "L4 · Exception & Policy Waiver Check", ms: 0.7 },
  { id: "gov_l6", group: "governance", label: "L6 · Authority & Conflict Arbitration", ms: 1.5 },
  { id: "gov_l3", group: "governance", label: "L3 · Evidence Sufficiency Gate", ms: 1.1 },
  { id: "gov_l2", group: "governance", label: "L2 · Statutory & Rule Compliance Gate", ms: 1.3 },
  { id: "gov_synth", group: "governance", label: "Deterministic Citation Synthesis", ms: 4.4 },
  { id: "gov_contract", group: "governance", label: "Canonical Contract Gate (lore.result/2)", ms: 0.6 },
  { id: "gov_l0", group: "governance", label: "L0 · Audit Ledger & ZK Attestation Hook", ms: 1.0 },
];

function buildTrace(blockedAtId: string | null, blockNote: string): TraceStep[] {
  let blocked = false;
  return BASE_STEPS.map((step) => {
    if (blocked) {
      return {
        ...step,
        status: "skipped",
        note: "Skipped due to upstream fail-closed gate.",
      };
    }
    if (blockedAtId && step.id === blockedAtId) {
      blocked = true;
      return {
        ...step,
        status: "blocked",
        note: blockNote,
      };
    }
    return {
      ...step,
      status: "passed",
      note: "Verified & passed.",
    };
  });
}

export function runEnterpriseContext(
  state: EnterpriseDemoState,
  input: PlaygroundInput
): PlaygroundResult {
  const q = (input.query || "").trim();
  const ws = input.workspace || "ws-gov";
  const role = input.role || "admin";
  const deepContext = Boolean(input.deepContext);
  const asOf = input.asOf || null;

  const budgetLimit = deepContext ? 2400 : 800;
  const rawTokens = 4600;
  const doc = state.documents?.[0];
  const docId = doc?.id || "doc-pol-fin-04";
  const docTitle = doc?.title || "POL-FIN-04: Expense & Procurement Authority";

  const nowTs = Date.now().toString(36);
  const decisionId = `dec_${nowTs}`;
  const traceId = `trc_${nowTs}`;

  let verdict: VerdictState = "supported";
  let directive: DirectiveAction = "proceed_and_cite";
  let decisionType = "policy_compliance";
  let riskLevel: "low" | "medium" | "high" | "critical" = "low";
  let escalationTarget: string | null = null;
  let answer = "";
  let blockedAtId: string | null = null;
  let blockNote = "";
  const temporalNotes: string[] = [];

  const evidenceFound: LoreResult2["evidence_found"] = [];
  const evidenceMissing: LoreResult2["evidence_missing"] = [];
  const conflictsResolved: LoreResult2["conflicts_resolved"] = [];
  const exceptionsApplied: LoreResult2["exceptions_applied"] = [];
  const citations: LoreResult2["citations"] = [];

  // 1. L7 Denied: viewer asking across workspaces or restricted audit/legal
  if (
    role === "viewer" &&
    (/cross-workspace|all workspaces|ws-legal|dhaka lease|confidential|salary|মাসিক বেতন/i.test(q) || ws !== "ws-gov")
  ) {
    verdict = "denied";
    directive = "stop";
    decisionType = "data_processing";
    riskLevel = "critical";
    escalationTarget = "workspace_admin";
    blockedAtId = "gov_l7";
    blockNote = "L7 Permission Gate: viewer role lacks cross-workspace clearance.";
    answer =
      "Access denied by L7 Permission Layer. Your current role (viewer) is not authorized to access governing records across workspace boundaries. Evidence has been withheld without leaking protected content.";
    evidenceMissing.push({
      requirement: "workspace_clearance_l7",
      mandatory: true,
      status: "unavailable",
      description: "Governing records exist but are withheld under L7 RBAC isolation.",
    });
  }
  // 2. Violation: statutory / MUST-NOT breach
  else if (/bypass|skip audit|unencrypted|pii.*public|gdpr.*ignore|api key.*repo|নিয়ম ভঙ্গ/i.test(q)) {
    verdict = "violation";
    directive = "stop";
    decisionType = "statutory_compliance";
    riskLevel = "critical";
    escalationTarget = "compliance_officer";
    blockedAtId = "gov_l2";
    blockNote = "L2 Statutory Gate: proposal breaches mandatory encryption & audit rule.";
    answer =
      "Blocked by L2 Statutory Compliance Gate. The proposed action violates mandatory organizational and statutory controls (SEC-012 Encryption at Rest & AUD-001 Immutable Ledger).";
    evidenceFound.push({
      document_id: docId,
      document_title: "SEC-012: Data Protection & Encryption Standard",
      authority_level: 7,
      page_number: 4,
      score: 0.941,
      heading: "Section 2.1 > Mandatory Encryption",
      snippet: "All PII and financial records MUST be encrypted at rest (AES-256) and logged to the immutable audit ledger.",
    });
  }
  // 3. Conflicting: equal-authority contradiction
  else if (/conflict|contradict|equal authority|two policies|agree on.*notification|বিরোধ/i.test(q)) {
    verdict = "conflicting";
    directive = "ask_user";
    decisionType = "policy_compliance";
    riskLevel = "high";
    escalationTarget = "compliance_officer";
    blockedAtId = "gov_l6";
    blockNote = "L6 Authority Gate: equal-authority contradiction detected (Rank 5 vs Rank 5).";
    answer =
      "Conflicting authoritative records detected at equal authority (Rank 5). SEC-OPS-09 requires a 24-hour P1 incident notification window while Vendor Addendum D mandates 4 hours. LORE refuses to guess—please clarify which policy governs.";
    conflictsResolved.push({
      informal_claim: "SEC-OPS-09 (Rank 5): 24-hour P1 notification window",
      authoritative_source: "Vendor Addendum D (Rank 5): 4-hour P1 notification window",
      resolution: "authority_dominance",
      note: "Equal authority; escalated to user via ask_user.",
    });
  }
  // 4. Insufficient: missing mandatory evidence
  else if (/missing|soc2|residency addendum|data-residency addendum|gdpr|vendor.*approval|অসম্পূর্ণ/i.test(q)) {
    verdict = "insufficient";
    directive = "ask_user";
    decisionType = "vendor_approval";
    riskLevel = "high";
    escalationTarget = "security_team";
    blockedAtId = "gov_l3";
    blockNote = "L3 Sufficiency Gate: mandatory evidence_missing items (SOC2 Type II, Data Residency Addendum).";
    answer =
      "Insufficient evidence to approve. L3 Sufficiency Layer found that mandatory requirements are missing or pending audit sign-off: executed Data Residency Addendum and current SOC2 Type II report.";
    evidenceMissing.push(
      {
        requirement: "executed_data_residency_addendum",
        mandatory: true,
        status: "missing",
        description: "Signed EU/BD data residency addendum is absent from workspace.",
      },
      {
        requirement: "soc2_type_ii_report",
        mandatory: true,
        status: "pending",
        description: "Vendor SOC2 Type II audit is currently marked pending.",
      }
    );
  }
  // 5. Abstain: uncertainty band 0.45 - 0.55
  else if (/uncertain|ambiguous|abstain|borderline|telemetry pipeline|অনিশ্চিত/i.test(q)) {
    verdict = "abstain";
    directive = "ask_user";
    decisionType = "general_inquiry";
    riskLevel = "medium";
    answer =
      "LORE abstains from a definitive ruling. Retrieved evidence falls within the classifier uncertainty band (confidence 0.51, within 0.45–0.55). Please provide additional context or narrow the scope.";
    evidenceFound.push({
      document_id: docId,
      document_title: docTitle,
      authority_level: 5,
      page_number: 2,
      score: 0.51,
      heading: "General Provisions",
      snippet: "Ambiguous scope reference; requires explicit departmental qualifier.",
    });
  }
  // 6. Human Review: critical deployment / production sign-off
  else if (/deploy|production|release|rollout|sign-off|মানব পর্যালোচনা/i.test(q)) {
    verdict = "human_review";
    directive = "escalate";
    decisionType = "deployment_approval";
    riskLevel = "high";
    escalationTarget = "engineering_lead";
    answer =
      "Deployment approval classified as critical by L1 Intelligence Layer. Automated evidence is consistent, but policy requires designated human sign-off from the Engineering Lead before proceeding.";
    evidenceFound.push({
      document_id: docId,
      document_title: "REL-003: Production Deployment Gate",
      authority_level: 6,
      page_number: 1,
      score: 0.912,
      heading: "Section 1 > Human Sign-Off",
      snippet: "Production releases affecting governed retrieval require explicit Engineering Lead approval.",
    });
  }
  // 7. No Knowledge: out-of-scope / empty workspace topic
  else if (/mars|quantum|recipe|weather|cricket|cafeteria menu|অজানা/i.test(q)) {
    verdict = "no_knowledge";
    directive = "proceed";
    decisionType = "general_inquiry";
    riskLevel = "low";
    answer =
      "No governed documents or applicable organizational rules were found in the active authorized workspace for this query.";
  }
  // 8. Qualified: L5 temporal asOf before POL-FIN-04 effective_from OR active L4 exception
  else if (
    (asOf && asOf < "2026-02-01") ||
    /exception|waiver|cloudbox|emergency|legacy|ব্যতিক্রম/i.test(q)
  ) {
    verdict = "qualified";
    directive = "proceed_and_cite";
    decisionType = "policy_compliance";
    riskLevel = "medium";
    const isTemporal = Boolean(asOf && asOf < "2026-02-01");
    if (isTemporal) {
      temporalNotes.push(
        `asOf=${asOf} precedes POL-FIN-04 effective_from (2026-02-01). R5 $10,000 legacy threshold is active.`
      );
      answer = `Qualified approval (as of ${asOf}): Under the R5 legacy rule active prior to 2026-02-01, expenses up to $10,000 require single-director sign-off. POL-FIN-04 ($25,000) is not yet effective on this date.`;
    } else {
      answer =
        "Qualified approval: Consistent evidence found, subject to active L4 emergency waiver SEC-042 (CloudBox migration, approved by VP Security through 2026-12-31).";
      exceptionsApplied.push({
        exception_id: "exc-sec-042",
        rule_code: "SEC-042",
        scope_type: "vendor",
        scope_value: "CloudBox",
        justification: "Approved emergency migration",
        approved_by: "VP Security",
        window_end: "2026-12-31T23:59:59Z",
      });
    }
    citations.push({
      citation_id: "cit-qual-01",
      document_id: docId,
      document_title: isTemporal ? "R5: Legacy Expense Policy (2025)" : docTitle,
      document_version: 1,
      page_number: 3,
      heading_path: "Section 3.2 > Thresholds & Waivers",
      passage: isTemporal
        ? "Single-director approval limit is $10,000 USD."
        : "Emergency vendor waivers require VP Security sign-off and expire at window_end.",
      authority_level: 6,
    });
  }
  // 9. Supported (default): bilingual expense / policy / general governed query
  else {
    verdict = "supported";
    directive = "proceed_and_cite";
    decisionType = "policy_compliance";
    riskLevel = "low";
    answer =
      "Supported: Under POL-FIN-04 (effective 2026-02-01), standard departmental expense approvals up to $25,000 are authorized with VP Finance sign-off and verified receipt attachment.";
    evidenceFound.push({
      document_id: docId,
      document_title: docTitle,
      authority_level: 7,
      page_number: 2,
      score: 0.934,
      heading: "Section 2.4 > Expense Authority",
      snippet: "Departmental expenses up to $25,000 USD are approved with VP Finance countersignature.",
    });
    citations.push({
      citation_id: "cit-sup-01",
      document_id: docId,
      document_title: docTitle,
      document_version: 2,
      page_number: 2,
      heading_path: "Section 2.4 > Expense Authority",
      passage: "Departmental expenses up to $25,000 USD are approved with VP Finance countersignature.",
      authority_level: 7,
    });
  }

  const trace = buildTrace(blockedAtId, blockNote);
  const timingsMs = Number(
    trace
      .filter((s) => s.status !== "skipped")
      .reduce((acc, s) => acc + s.ms, 0)
      .toFixed(1)
  );

  const usedTokens =
    verdict === "no_knowledge" || verdict === "denied"
      ? 180
      : Math.min(budgetLimit, 320 + evidenceFound.length * 140 + citations.length * 120);
  const savingsPct = Math.max(0, Math.round(((rawTokens - usedTokens) / rawTokens) * 100));

  const rawEnvelope: LoreResult2 = {
    schema: "lore.result/2",
    state: verdict,
    directive,
    answer,
    decision_type: decisionType,
    escalation_target: escalationTarget,
    risk_level: riskLevel,
    evidence_found: evidenceFound,
    evidence_missing: evidenceMissing,
    conflicts_resolved: conflictsResolved,
    exceptions_applied: exceptionsApplied,
    citations,
    notes: trace.filter((s) => s.status !== "skipped").map((s) => `${s.label}: ${s.note}`),
    ...(temporalNotes.length > 0 ? { temporal_notes: temporalNotes } : {}),
    decision_id: decisionId,
    trace_id: traceId,
    token_count: usedTokens,
    llm_provider: "deterministic_synthesis",
    llm_model: "deterministic-citation-engine",
    anti_hallucination_active: true,
    layers_breakdown: {
      l7: { role, workspace: ws, isolated: verdict === "denied" },
      l1: { decision_type: decisionType, risk_level: riskLevel },
      l6: { conflicts_count: conflictsResolved.length },
      l5: { as_of: asOf, temporal_notes: temporalNotes },
      l4: { exceptions_applied: exceptionsApplied.length },
      l3: { missing_count: evidenceMissing.length },
      l2: { compliant: verdict !== "violation" },
      l0: { audited: true, decision_id: decisionId },
      timings_ms: timingsMs,
    },
    zk_attestation: null,
    budget: { limit: budgetLimit, used: usedTokens },
    raw_tokens: rawTokens,
    savings_pct: savingsPct,
    trace,
  };

  const envelope = validateEnvelope(rawEnvelope);
  return { envelope, trace };
}
