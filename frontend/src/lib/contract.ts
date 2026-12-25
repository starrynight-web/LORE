/**
 * Client-side Canonical Governance Contract Validator (`lore.result/2`).
 * Mirrors backend `validate_canonical_envelope()` from `docs/GOVERNANCE_CONTRACT.md`.
 */

export const CANONICAL_STATES = [
  'denied',
  'violation',
  'conflicting',
  'insufficient',
  'abstain',
  'human_review',
  'qualified',
  'supported',
  'no_knowledge',
] as const;

export const CANONICAL_DIRECTIVES = [
  'stop',
  'ask_user',
  'escalate',
  'proceed_and_cite',
  'proceed',
] as const;

export type CanonicalState = (typeof CANONICAL_STATES)[number];
export type CanonicalDirective = (typeof CANONICAL_DIRECTIVES)[number];

export const VALID_VERDICT_DIRECTIVES: Record<CanonicalState, CanonicalDirective> = {
  denied: 'stop',
  violation: 'stop',
  conflicting: 'ask_user',
  insufficient: 'ask_user',
  abstain: 'ask_user',
  human_review: 'escalate',
  qualified: 'proceed_and_cite',
  supported: 'proceed_and_cite',
  no_knowledge: 'proceed',
};

export interface EvidenceMissingLike {
  requirement?: string;
  mandatory?: boolean;
  status?: string;
  description?: string;
}

export interface CanonicalEnvelopeLike {
  schema?: string;
  state?: string;
  directive?: string;
  answer?: string;
  risk_level?: string;
  evidence_missing?: EvidenceMissingLike[];
  notes?: string[];
  [key: string]: unknown;
}

export interface ValidationResult<T extends CanonicalEnvelopeLike> {
  valid: boolean;
  reason?: string;
  envelope: T;
}

export function validateCanonicalEnvelope<T extends CanonicalEnvelopeLike>(
  raw: T | null | undefined
): ValidationResult<T> {
  if (!raw || typeof raw !== 'object') {
    const failClosed = {
      schema: 'lore.result/2',
      state: 'insufficient',
      directive: 'ask_user',
      risk_level: 'high',
      answer: 'Fail-closed contract gate triggered: empty or malformed response envelope.',
      evidence_found: [],
      evidence_missing: [
        {
          requirement: 'canonical_envelope',
          mandatory: true,
          status: 'missing',
          description: 'Backend or sandbox returned a null/non-object envelope.',
        },
      ],
      conflicts_resolved: [],
      exceptions_applied: [],
      citations: [],
      notes: ['Contract Gate: null or non-object envelope converted to (insufficient, ask_user).'],
      decision_id: `dec_fc_${Date.now().toString(36)}`,
      trace_id: `trc_fc_${Date.now().toString(36)}`,
    } as unknown as T;
    return { valid: false, reason: 'Malformed or empty envelope', envelope: failClosed };
  }

  const state = (raw.state || '') as CanonicalState;
  const directive = (raw.directive || '') as CanonicalDirective;
  const expectedDirective = VALID_VERDICT_DIRECTIVES[state];

  if (!expectedDirective || !CANONICAL_DIRECTIVES.includes(directive) || directive !== expectedDirective) {
    const reason = `Invalid verdict-directive pairing (${String(raw.state)}, ${String(raw.directive)})`;
    const existingNotes = Array.isArray(raw.notes) ? raw.notes : [];
    const failClosed = {
      ...raw,
      schema: raw.schema || 'lore.result/2',
      state: 'insufficient',
      directive: 'ask_user',
      risk_level: 'high',
      answer:
        'Fail-closed contract gate triggered: invalid verdict-directive pairing rejected by validateCanonicalEnvelope().',
      notes: [...existingNotes, `Contract Gate: ${reason} -> converted to (insufficient, ask_user).`],
    } as T;
    return { valid: false, reason, envelope: failClosed };
  }

  // Mandatory-evidence invariant: supported or qualified is strictly impossible
  // if any mandatory requirement has status !== 'satisfied'.
  const missingList = Array.isArray(raw.evidence_missing) ? raw.evidence_missing : [];
  const unsatisfiedMandatory = missingList.find(
    (item) => item && item.mandatory === true && item.status !== 'satisfied'
  );
  if ((state === 'supported' || state === 'qualified') && unsatisfiedMandatory) {
    const reason = `Verdict '${state}' violates mandatory-evidence invariant (requirement '${unsatisfiedMandatory.requirement || 'unknown'}' has status '${unsatisfiedMandatory.status || 'missing'}')`;
    const existingNotes = Array.isArray(raw.notes) ? raw.notes : [];
    const failClosed = {
      ...raw,
      schema: raw.schema || 'lore.result/2',
      state: 'insufficient',
      directive: 'ask_user',
      risk_level: 'high',
      answer:
        'Fail-closed contract gate triggered: mandatory evidence is unsatisfied, so approval is blocked.',
      notes: [...existingNotes, `Contract Gate: ${reason} -> converted to (insufficient, ask_user).`],
    } as T;
    return { valid: false, reason, envelope: failClosed };
  }

  return { valid: true, envelope: raw };
}
