import { seedEnterpriseDemo, type EnterpriseDemoState } from "@/lib/demo/store"

export type EnterpriseDomain = "finance" | "legal" | "vendor"
export type EnterpriseGovernance = "supersede" | "conflict" | "clean"

export type EnterpriseDemoConfig = {
  domain: EnterpriseDomain
  governance: EnterpriseGovernance
}

export const DEFAULT_ENTERPRISE_CONFIG: EnterpriseDemoConfig = {
  domain: "finance",
  governance: "supersede",
}

export const ENTERPRISE_DOMAINS: Array<{ id: EnterpriseDomain; title: string; text: string }> = [
  { id: "finance", title: "Finance procurement", text: "Open Governance & Security with the Rank 7 cloud-spend policy." },
  { id: "legal", title: "Legal deeds", text: "Open Dhaka Legal with the bilingual lease registry." },
  { id: "vendor", title: "Vendor compliance", text: "Start on vendor SLA evidence and SOC 2 requirements." },
]

export const ENTERPRISE_GOVERNANCE: Array<{ id: EnterpriseGovernance; title: string; text: string }> = [
  { id: "supersede", title: "Rank 7 supersedes Rank 5", text: "Ask returns the current $25,000 dual sign-off rule." },
  { id: "conflict", title: "Equal-rank conflict", text: "Ask fails closed when two Rank 5 sources disagree." },
  { id: "clean", title: "Clean review queue", text: "Approve the scanned SLA up front so vendor answers are supported." },
]

export function applyEnterpriseDemoConfig(config: EnterpriseDemoConfig, completed = true): EnterpriseDemoState {
  const state = seedEnterpriseDemo()
  state.demoConfig = config
  state.onboarding = completed ? { completed: true, step: "done" } : { completed: false, step: "welcome" }

  const defaultId = config.domain === "legal" ? "ws-legal" : "ws-gov"
  state.workspaces = state.workspaces.map((workspace) => ({
    ...workspace,
    is_default: workspace.id === defaultId,
  }))

  if (config.governance === "clean") {
    state.documents = state.documents.map((doc) =>
      doc.id === "doc-scan" ? { ...doc, status: "ready", ocr_confidence: 0.96 } : doc
    )
  }

  if (config.domain === "legal") {
    state.conversations = [
      {
        ...state.conversations[0],
        title: "Dhaka lease registry deed",
        messages: [
          {
            ...state.conversations[0].messages[0],
            content: "Are there encumbrances on the Dhaka commercial lease, and what is the term?",
          },
          {
            ...state.conversations[0].messages[1],
            content:
              "Per the **Dhaka Lease Registry Deed (Rank 6)**, there are **no registered encumbrances**. The commercial lease term is **5 years** with a **10% rent adjustment every 2 years**.",
            citations: [
              {
                document_id: "doc-deed-bd",
                document_title: "Dhaka Lease Registry Deed (Bijoy Repaired)",
                authority_level: 6,
                page_number: 1,
                score: 0.95,
                heading: "Clause 1 — Encumbrances & Term",
                snippet: "সম্পত্তির উপর কোনো দায়বদ্ধতা বা ক্রোকাদেশ নেই। ইজারা মেয়াদ ৫ বছর।",
                evidence_type: "direct",
              },
            ],
          },
        ],
      },
    ]
  } else if (config.domain === "vendor" || config.governance === "clean") {
    const scanReady = config.governance === "clean"
    state.conversations = [
      {
        ...state.conversations[0],
        title: "Vendor SLA and SOC 2 requirements",
        messages: [
          {
            ...state.conversations[0].messages[0],
            content: "What must a third-party cloud vendor provide before onboarding?",
          },
          {
            ...state.conversations[0].messages[1],
            content: scanReady
              ? "Third-party cloud vendors must provide a **SOC 2 Type II report**, **99.95% monthly uptime**, and **4-hour P1 notification**, with Finance VP + CISO sign-off above **$25,000**."
              : "Third-party cloud vendors require a **SOC 2 Type II report** and dual sign-off above **$25,000**. The scanned vendor SLA is still in the review queue.",
            governance_state: scanReady ? "supported" : "qualified",
          },
        ],
      },
    ]
  } else if (config.governance === "conflict") {
    state.conversations = [
      {
        ...state.conversations[0],
        title: "P1 notification window conflict",
        messages: [
          {
            ...state.conversations[0].messages[0],
            content: "Do equal-rank sources disagree on the P1 incident notification window?",
          },
          {
            ...state.conversations[0].messages[1],
            content:
              "Two **equal-rank (Rank 5)** sources disagree: **SEC-OPS-09** specifies **24 hours**, while **Vendor Addendum D** specifies **4 hours**. LORE fails closed and asks a human.",
            governance_state: "conflicting",
            governance_directive: "ask_user",
          },
        ],
      },
    ]
  }

  return state
}
