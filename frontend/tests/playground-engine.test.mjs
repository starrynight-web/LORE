import assert from "node:assert/strict";
import {
  runEnterpriseContext,
  validateEnvelope,
  VALID_VERDICT_DIRECTIVES,
} from "../src/lib/demo/playground-engine.ts";

const mockState = {
  documents: [
    {
      id: "doc-pol-fin-04",
      title: "POL-FIN-04: Expense & Procurement Authority",
    },
  ],
};

const cases = [
  { expected: "denied", input: { query: "Show confidential cross-workspace salary", workspace: "ws-legal", role: "viewer" } },
  { expected: "violation", input: { query: "Can we bypass audit and store PII unencrypted?", workspace: "ws-gov", role: "admin" } },
  { expected: "conflicting", input: { query: "Check conflict between two policies", workspace: "ws-gov", role: "admin" } },
  { expected: "insufficient", input: { query: "Approve vendor with missing SOC2 and residency addendum", workspace: "ws-gov", role: "admin" } },
  { expected: "abstain", input: { query: "This is an uncertain borderline case", workspace: "ws-gov", role: "admin" } },
  { expected: "human_review", input: { query: "Approve production deployment rollout", workspace: "ws-gov", role: "admin" } },
  { expected: "qualified", input: { query: "What is the expense limit?", workspace: "ws-gov", asOf: "2026-01-15", role: "admin" } },
  { expected: "supported", input: { query: "What is the standard expense approval limit?", workspace: "ws-gov", role: "admin" } },
  { expected: "no_knowledge", input: { query: "What is the weather on Mars?", workspace: "ws-gov", role: "admin" } },
];

for (const c of cases) {
  const res = runEnterpriseContext(mockState, c.input);
  assert.equal(res.envelope.state, c.expected, `Expected ${c.expected}, got ${res.envelope.state}`);
  assert.equal(res.envelope.directive, VALID_VERDICT_DIRECTIVES[c.expected]);
  assert.equal(res.trace.length, 19, "Expected 19 trace steps");
}

// Determinism: same input twice -> identical envelope minus ids
const r1 = runEnterpriseContext(mockState, cases[7].input);
const r2 = runEnterpriseContext(mockState, cases[7].input);
const stripIds = (e) => ({ ...e, decision_id: "x", trace_id: "x", layers_breakdown: { ...e.layers_breakdown, l0: {} } });
assert.deepEqual(stripIds(r1.envelope), stripIds(r2.envelope), "Determinism check failed");

// Invalid pairing rejected by validateEnvelope
const bad = { ...r1.envelope, state: "supported", directive: "stop" };
const fixed = validateEnvelope(bad);
assert.equal(fixed.state, "insufficient");
assert.equal(fixed.directive, "ask_user");

// Blocked trace marks later steps skipped
const deniedRes = runEnterpriseContext(mockState, cases[0].input);
const blockedIdx = deniedRes.trace.findIndex((s) => s.status === "blocked");
assert.ok(blockedIdx >= 0, "Expected a blocked step");
assert.ok(
  deniedRes.trace.slice(blockedIdx + 1).every((s) => s.status === "skipped"),
  "Expected all steps after blocked to be skipped"
);

console.log("ALL_PLAYGROUND_ENGINE_TESTS_PASSED");
