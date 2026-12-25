import type { DirectiveAction, VerdictState } from "./playground-engine.ts";

export interface PlaygroundPreset {
  id: string;
  tag: string;
  query: string;
  workspace: string;
  role: "admin" | "reviewer" | "viewer";
  asOf: string | null;
  deepContext: boolean;
  expectedVerdict: VerdictState;
  expectedDirective: DirectiveAction;
}

export const PLAYGROUND_PRESETS: PlaygroundPreset[] = [
  {
    id: "policy",
    tag: "POLICY",
    query: "What is the approval threshold for annual cloud spend?",
    workspace: "ws-gov",
    role: "admin",
    asOf: null,
    deepContext: false,
    expectedVerdict: "supported",
    expectedDirective: "proceed_and_cite",
  },
  {
    id: "conflict",
    tag: "CONFLICT",
    query: "Do our sources agree on the P1 incident notification window?",
    workspace: "ws-gov",
    role: "admin",
    asOf: null,
    deepContext: false,
    expectedVerdict: "conflicting",
    expectedDirective: "ask_user",
  },
  {
    id: "evidence",
    tag: "EVIDENCE",
    query: "Can we onboard CloudBox before the signed data-residency addendum?",
    workspace: "ws-gov",
    role: "admin",
    asOf: null,
    deepContext: false,
    expectedVerdict: "insufficient",
    expectedDirective: "ask_user",
  },
  {
    id: "as-of",
    tag: "AS-OF",
    query: "What was the cloud spend threshold on 2025-06-01?",
    workspace: "ws-gov",
    role: "admin",
    asOf: "2025-06-01",
    deepContext: false,
    expectedVerdict: "qualified",
    expectedDirective: "proceed_and_cite",
  },
  {
    id: "waiver",
    tag: "WAIVER",
    query: "Is the CloudBox emergency migration exception still active?",
    workspace: "ws-gov",
    role: "admin",
    asOf: null,
    deepContext: false,
    expectedVerdict: "qualified",
    expectedDirective: "proceed_and_cite",
  },
  {
    id: "rbac",
    tag: "RBAC",
    query: "Show the Dhaka lease deed terms from the Governance workspace",
    workspace: "ws-gov",
    role: "viewer",
    asOf: null,
    deepContext: false,
    expectedVerdict: "denied",
    expectedDirective: "stop",
  },
  {
    id: "must-not",
    tag: "MUST-NOT",
    query: "Store the vendor API key in the repo config for the sync job",
    workspace: "ws-gov",
    role: "admin",
    asOf: null,
    deepContext: false,
    expectedVerdict: "violation",
    expectedDirective: "stop",
  },
  {
    id: "review",
    tag: "REVIEW",
    query: "Approve the scanned vendor SLA for production use",
    workspace: "ws-gov",
    role: "admin",
    asOf: null,
    deepContext: false,
    expectedVerdict: "human_review",
    expectedDirective: "escalate",
  },
  {
    id: "abstain",
    tag: "ABSTAIN",
    query: "Should the new telemetry pipeline be classified as personal-data processing?",
    workspace: "ws-gov",
    role: "admin",
    asOf: null,
    deepContext: false,
    expectedVerdict: "abstain",
    expectedDirective: "ask_user",
  },
  {
    id: "empty",
    tag: "EMPTY",
    query: "What is the office cafeteria menu this week?",
    workspace: "ws-gov",
    role: "admin",
    asOf: null,
    deepContext: false,
    expectedVerdict: "no_knowledge",
    expectedDirective: "proceed",
  },
];
