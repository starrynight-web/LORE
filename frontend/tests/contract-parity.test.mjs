import assert from "node:assert/strict";
import {
  validateCanonicalEnvelope,
  VALID_VERDICT_DIRECTIVES,
  CANONICAL_STATES,
  CANONICAL_DIRECTIVES,
} from "../src/lib/contract.ts";
import { runEnterpriseContext } from "../src/lib/demo/playground-engine.ts";
import { PLAYGROUND_PRESETS } from "../src/lib/demo/playground-presets.ts";

const mockState = {
  documents: [
    {
      id: "doc-pol-fin-04",
      title: "POL-FIN-04: Expense & Procurement Authority",
    },
  ],
};

// 1. All 10 presets produce envelopes that pass validateCanonicalEnvelope() and match expected verdicts/directives
assert.equal(PLAYGROUND_PRESETS.length, 10, "Expected 10 playground presets");

for (const preset of PLAYGROUND_PRESETS) {
  const { envelope } = runEnterpriseContext(mockState, {
    query: preset.query,
    workspace: preset.workspace,
    role: preset.role,
    asOf: preset.asOf,
    deepContext: preset.deepContext,
  });

  const check = validateCanonicalEnvelope(envelope);
  assert.equal(check.valid, true, `Preset ${preset.id} failed contract validation: ${check.reason}`);
  assert.equal(envelope.schema, "lore.result/2");
  assert.equal(envelope.state, preset.expectedVerdict, `Preset ${preset.id} verdict mismatch`);
  assert.equal(envelope.directive, preset.expectedDirective, `Preset ${preset.id} directive mismatch`);
  assert.equal(VALID_VERDICT_DIRECTIVES[envelope.state], envelope.directive);
  assert.ok(CANONICAL_STATES.includes(envelope.state));
  assert.ok(CANONICAL_DIRECTIVES.includes(envelope.directive));
}

// 2. Invalid pairing fails closed to (insufficient, ask_user)
const invalidPair = validateCanonicalEnvelope({
  schema: "lore.result/2",
  state: "supported",
  directive: "stop",
  notes: [],
});
assert.equal(invalidPair.valid, false);
assert.equal(invalidPair.envelope.state, "insufficient");
assert.equal(invalidPair.envelope.directive, "ask_user");

// 3. Mandatory-evidence invariant: supported/qualified with mandatory missing evidence fails closed
const missingEvidence = validateCanonicalEnvelope({
  schema: "lore.result/2",
  state: "supported",
  directive: "proceed_and_cite",
  evidence_missing: [
    { requirement: "signed_addendum", mandatory: true, status: "missing" },
  ],
  notes: [],
});
assert.equal(missingEvidence.valid, false);
assert.equal(missingEvidence.envelope.state, "insufficient");
assert.equal(missingEvidence.envelope.directive, "ask_user");

// 4. Null/malformed envelope fails closed cleanly
const malformed = validateCanonicalEnvelope(null);
assert.equal(malformed.valid, false);
assert.equal(malformed.envelope.state, "insufficient");
assert.equal(malformed.envelope.directive, "ask_user");

console.log("ALL_CONTRACT_PARITY_TESTS_PASSED");
