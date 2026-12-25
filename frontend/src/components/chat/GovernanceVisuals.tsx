'use client';

import React from 'react';
import {
  ArrowUpRight,
  Check,
  CircleHelp,
  Minus,
  OctagonX,
  Quote,
  type LucideIcon,
} from 'lucide-react';
import type { Citation, LayerBreakdown } from '@/lib/api';
import { TraceSteps, verdictPillClass, type TraceStepStatus } from '@/components/TraceSteps';

export type Tone = 'ok' | 'note' | 'warn' | 'fail' | 'idle';

export const TONE_COLOR: Record<Tone, string> = {
  ok: 'var(--ag-status-success-fg)',
  note: 'var(--ag-text-link)',
  warn: 'var(--ag-status-warning-fg)',
  fail: 'var(--ag-status-error-fg)',
  idle: 'var(--ag-text-muted)',
};

export const TONE_BG: Record<Tone, string> = {
  ok: 'var(--ag-status-success-bg)',
  note: 'var(--ag-bg-selection)',
  warn: 'var(--ag-status-warning-bg)',
  fail: 'var(--ag-status-error-bg)',
  idle: 'var(--ag-bg-control)',
};

/* ------------------------------------------------------------------ */
/* Verdict scale                                                       */
/* ------------------------------------------------------------------ */

// Precedence order of the L2 answer-state ladder, most restrictive first.
const VERDICT_LADDER: { id: string; label: string; summary: string; tone: Tone }[] = [
  { id: 'denied', label: 'Access denied', summary: 'You are not cleared for the sources this needs.', tone: 'fail' },
  { id: 'violation', label: 'Policy violation', summary: 'Answering would break an active policy.', tone: 'fail' },
  { id: 'conflicting', label: 'Conflicting sources', summary: 'Sources of equal authority disagree.', tone: 'warn' },
  { id: 'insufficient', label: 'Insufficient evidence', summary: 'Mandatory evidence is missing.', tone: 'warn' },
  { id: 'abstain', label: 'Abstained', summary: 'Not enough confidence to answer.', tone: 'warn' },
  { id: 'human_review', label: 'Needs human review', summary: 'A reviewer has to sign off first.', tone: 'note' },
  { id: 'qualified', label: 'Qualified', summary: 'Backed by sources, with conditions attached.', tone: 'ok' },
  { id: 'supported', label: 'Supported', summary: 'Fully backed by authoritative sources.', tone: 'ok' },
  { id: 'no_knowledge', label: 'No knowledge', summary: 'Nothing in this workspace covers it.', tone: 'idle' },
];

const DIRECTIVES: Record<string, { label: string; icon: LucideIcon; tone: Tone }> = {
  proceed: { label: 'Proceed', icon: Check, tone: 'ok' },
  proceed_and_cite: { label: 'Proceed, cite sources', icon: Quote, tone: 'ok' },
  ask_user: { label: 'Ask the user', icon: CircleHelp, tone: 'warn' },
  escalate: { label: 'Escalate', icon: ArrowUpRight, tone: 'note' },
  stop: { label: 'Stop', icon: OctagonX, tone: 'fail' },
};

export function getVerdict(state?: string) {
  const s = (state || '').toLowerCase();
  return VERDICT_LADDER.find((v) => v.id === s);
}

export function VerdictScale({ state, directive }: { state?: string; directive?: string }) {
  const verdict = getVerdict(state);
  const activeIndex = verdict ? VERDICT_LADDER.indexOf(verdict) : -1;
  const d = DIRECTIVES[(directive || '').toLowerCase()];
  const DirectiveIcon = d?.icon ?? Minus;
  const tone = verdict?.tone ?? 'idle';

  return (
    <div className="flex min-w-0 flex-1 items-start gap-3">
      <span
        className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full"
        style={{ backgroundColor: TONE_BG[d?.tone ?? 'idle'], color: TONE_COLOR[d?.tone ?? 'idle'] }}
        title={`Directive: ${d?.label ?? directive ?? 'unknown'}`}
        aria-hidden
      >
        <DirectiveIcon className="h-4 w-4" strokeWidth={2.5} />
      </span>

      <div className="min-w-0 flex-1 space-y-1.5">
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
          <span className="text-sm font-semibold" style={{ color: TONE_COLOR[tone] }}>
            {verdict?.label ?? (state || 'Unknown state')}
          </span>
          <span className="text-xs text-[var(--text-secondary)]">
            {d ? d.label : directive}
          </span>
        </div>

        <div
          className="flex max-w-[260px] items-end gap-0.5"
          role="img"
          aria-label={`Answer state ${activeIndex + 1} of ${VERDICT_LADDER.length}: ${verdict?.label ?? state}`}
        >
          {VERDICT_LADDER.map((v, i) => {
            const active = i === activeIndex;
            return (
              <span
                key={v.id}
                title={`${v.label}: ${v.summary}`}
                className="flex-1 rounded-full transition-all"
                style={{
                  height: active ? 8 : 4,
                  backgroundColor: TONE_COLOR[v.tone],
                  opacity: active ? 1 : 0.22,
                }}
              />
            );
          })}
        </div>
        {verdict && <p className="text-[11px] text-[var(--text-muted)]">{verdict.summary}</p>}
      </div>
    </div>
  );
}

/** One-line verdict for the answer header: directive icon, state, directive, ladder position. */
export function VerdictLine({ state, directive }: { state?: string; directive?: string }) {
  const verdict = getVerdict(state);
  const activeIndex = verdict ? VERDICT_LADDER.indexOf(verdict) : -1;
  const d = DIRECTIVES[(directive || '').toLowerCase()];
  const DirectiveIcon = d?.icon ?? Minus;
  const tone = verdict?.tone ?? 'idle';

  return (
    <div className="flex min-w-0 flex-wrap items-center gap-x-2.5 gap-y-1" title={verdict?.summary}>
      <span
        className="grid h-6 w-6 shrink-0 place-items-center rounded-full"
        style={{ backgroundColor: TONE_BG[d?.tone ?? tone], color: TONE_COLOR[d?.tone ?? tone] }}
        aria-hidden
      >
        <DirectiveIcon className="h-3.5 w-3.5" strokeWidth={2.5} />
      </span>
      <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold uppercase ${verdictPillClass(state)}`}>
        {verdict?.label ?? (state || 'Unknown state')}
      </span>
      <span className="rounded-md border border-[var(--ag-border-default)] bg-[var(--ag-bg-control)] px-2 py-0.5 font-mono text-[11px] text-[var(--ag-text-secondary)]">
        {d ? d.label : directive}
      </span>
      <span
        className="flex w-24 items-center gap-[2px]"
        role="img"
        aria-label={`Answer state ${activeIndex + 1} of ${VERDICT_LADDER.length}`}
      >
        {VERDICT_LADDER.map((v, i) => (
          <span
            key={v.id}
            title={`${v.label}: ${v.summary}`}
            className="flex-1 rounded-full"
            style={{
              height: i === activeIndex ? 6 : 3,
              backgroundColor: TONE_COLOR[v.tone],
              opacity: i === activeIndex ? 1 : 0.22,
            }}
          />
        ))}
      </span>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Layer checks                                                        */
/* ------------------------------------------------------------------ */

export function LayerDots({ breakdown, state }: { breakdown: LayerBreakdown; state?: string }) {
  const checks = deriveLayerChecks(breakdown, state);
  return (
    <span className="inline-flex items-center gap-[3px]" aria-hidden>
      {checks.map((c) => (
        <span key={c.id} className="h-2 w-2 rounded-full" style={{ backgroundColor: TONE_COLOR[c.tone] }} />
      ))}
    </span>
  );
}

export function summarizeLayers(breakdown: LayerBreakdown, state?: string) {
  const checks = deriveLayerChecks(breakdown, state);
  const flagged = checks.filter((c) => c.tone === 'warn' || c.tone === 'fail').length;
  return { total: checks.length, flagged };
}

interface LayerCheck {
  id: string;
  name: string;
  tone: Tone;
  detail: string;
}

export function deriveLayerChecks(b: LayerBreakdown, state?: string): LayerCheck[] {
  const checks: LayerCheck[] = [];

  const l7 = b.l7_permission;
  checks.push(
    l7?.status === 'denied'
      ? { id: 'L7', name: 'Permission', tone: 'fail', detail: l7.denials?.join(', ') || 'Access denied' }
      : { id: 'L7', name: 'Permission', tone: 'ok', detail: 'Access cleared' },
  );

  const l6 = b.l6_authority;
  checks.push(
    l6?.unresolved_tie
      ? { id: 'L6', name: 'Authority', tone: 'warn', detail: 'Unresolved tie between equal-rank sources' }
      : l6?.conflicts_count
        ? { id: 'L6', name: 'Authority', tone: 'note', detail: `${l6.conflicts_count} conflict${l6.conflicts_count === 1 ? '' : 's'} resolved by rank` }
        : { id: 'L6', name: 'Authority', tone: 'ok', detail: 'No conflicts' },
  );

  const l5 = b.l5_temporal;
  checks.push(
    l5?.stale_data
      ? { id: 'L5', name: 'Temporal', tone: 'warn', detail: l5.temporal_notes?.[0] || 'Stale or not-yet-effective data' }
      : { id: 'L5', name: 'Temporal', tone: 'ok', detail: 'All sources currently effective' },
  );

  const l4 = b.l4_exceptions;
  if (l4) {
    checks.push(
      l4.applied_count
        ? { id: 'L4', name: 'Exceptions', tone: 'note', detail: `${l4.applied_count} scoped exception${l4.applied_count === 1 ? '' : 's'} applied` }
        : { id: 'L4', name: 'Exceptions', tone: 'ok', detail: 'No exceptions applied' },
    );
  }

  const l3 = b.l3_sufficiency;
  checks.push(
    l3?.is_sufficient
      ? { id: 'L3', name: 'Sufficiency', tone: 'ok', detail: 'Mandatory evidence satisfied' }
      : { id: 'L3', name: 'Sufficiency', tone: 'fail', detail: `${l3?.missing_count ?? 0} mandatory item(s) missing` },
  );

  const finalState = b.l2_answer_state?.final_state || state;
  const verdict = getVerdict(finalState);
  checks.push({
    id: 'L2',
    name: 'Answer state',
    tone: verdict?.id === 'supported' ? 'ok' : verdict?.id === 'qualified' ? 'note' : verdict?.tone ?? 'idle',
    detail: verdict?.label ?? finalState ?? 'Unknown',
  });

  const l1 = b.l1_decision_intelligence;
  if (l1) {
    const risk = (l1.risk || '').toLowerCase();
    checks.push({
      id: 'L1',
      name: 'Decision',
      tone: risk === 'high' || risk === 'critical' ? 'warn' : 'ok',
      detail: [l1.decision_type?.replace(/_/g, ' '), risk && `${risk} risk`].filter(Boolean).join(' · ') || 'Classified',
    });
  }

  checks.push({ id: 'L0', name: 'Observability', tone: 'ok', detail: 'Recorded in audit ledger' });
  checks.push({ id: 'Core', name: 'Retrieval', tone: 'ok', detail: 'Hybrid Qdrant + BM25 + RRF engine' });
  return checks;
}

export function LayerChecks({
  breakdown,
  state,
  expanded,
  onToggle,
}: {
  breakdown: LayerBreakdown;
  state?: string;
  expanded: boolean;
  onToggle: () => void;
}) {
  const checks = deriveLayerChecks(breakdown, state);
  const flagged = checks.filter((c) => c.tone === 'warn' || c.tone === 'fail').length;

  return (
    <button
      type="button"
      onClick={onToggle}
      aria-expanded={expanded}
      className="group flex w-full flex-col gap-2 rounded-lg p-1 text-left transition-colors hover:bg-[var(--ag-bg-control-subtle)]"
    >
      <span className="flex items-center justify-between text-[11px] font-medium text-[var(--ag-text-muted)]">
        <span>Governance layers</span>
        <span style={{ color: flagged ? 'var(--ag-status-warning-fg)' : 'var(--ag-status-success-fg)' }}>
          {flagged ? `${flagged} flagged` : `${checks.length}/${checks.length} clear`}
        </span>
      </span>
      <span className="flex items-center gap-1.5">
        {checks.map((c) => (
          <span
            key={c.id}
            title={`${c.id} ${c.name}: ${c.detail}`}
            aria-label={`${c.id} ${c.name}: ${c.detail}`}
            className="grid h-6 min-w-6 flex-1 place-items-center rounded-md text-[10px] font-semibold tabular-nums"
            style={{ backgroundColor: TONE_BG[c.tone], color: TONE_COLOR[c.tone] }}
          >
            {c.id}
          </span>
        ))}
      </span>
    </button>
  );
}

export function LayerCheckList({ breakdown, state }: { breakdown: LayerBreakdown; state?: string }) {
  const checks = deriveLayerChecks(breakdown, state);
  const toneToStatus = (tone: Tone): TraceStepStatus => {
    if (tone === 'fail') return 'blocked';
    if (tone === 'warn') return 'warn';
    if (tone === 'idle') return 'skipped';
    return 'passed';
  };
  return (
    <TraceSteps
      title="Governance engine"
      columns={2}
      steps={checks.map((c) => ({
        id: c.id,
        label: `${c.id} · ${c.name}`,
        status: toneToStatus(c.tone),
        detail: c.detail,
      }))}
    />
  );
}

/* ------------------------------------------------------------------ */
/* Authority ladder                                                    */
/* ------------------------------------------------------------------ */

export const AUTHORITY_RANKS: Record<number, string> = {
  7: 'Approved Policy',
  6: 'Signed Contract',
  5: 'Team Convention',
  4: 'Maintained Procedure',
  3: 'Reviewed Document',
  2: 'Wiki Entry',
  1: 'Informal Note',
};

const MAX_STACK = 3;

export function citationTone(cit: Citation): Tone {
  const status = (cit.document_status || '').toLowerCase();
  if (status === 'superseded') return 'fail';
  if (status === 'draft' || status === 'future-effective') return 'warn';
  return 'note';
}

export function AuthorityLadder({
  citations,
  onSelect,
}: {
  citations: Citation[];
  onSelect: (index: number) => void;
}) {
  const byRank = new Map<number, { cit: Citation; index: number }[]>();
  citations.forEach((cit, index) => {
    const rank = Math.min(7, Math.max(1, cit.authority_level || 1));
    byRank.set(rank, [...(byRank.get(rank) ?? []), { cit, index }]);
  });
  const top = citations.length ? Math.max(...citations.map((c) => c.authority_level || 1)) : 0;
  const direct = citations.filter((c) => c.evidence_type === 'direct').length;

  return (
    <div className="flex flex-col gap-2 p-1">
      <span className="flex items-center justify-between gap-2 text-[11px] font-medium text-[var(--text-muted)]">
        <span>Evidence authority</span>
        <span className="truncate">
          {citations.length
            ? `Top: ${AUTHORITY_RANKS[top] ?? `R${top}`} · ${direct} direct`
            : 'No sources disclosed'}
        </span>
      </span>
      <div className="flex items-end gap-1.5">
        {[1, 2, 3, 4, 5, 6, 7].map((rank) => {
          const items = byRank.get(rank) ?? [];
          const shown = items.slice(0, MAX_STACK);
          const extra = items.length - shown.length;
          return (
            <div key={rank} className="flex min-w-6 flex-1 flex-col items-center gap-1">
              <div className="flex h-[46px] flex-col-reverse items-center justify-start gap-1">
                {shown.map(({ cit, index }) => {
                  const tone = citationTone(cit);
                  const isDirect = cit.evidence_type === 'direct';
                  return (
                    <button
                      key={cit.citation_id || index}
                      type="button"
                      onClick={() => onSelect(index)}
                      title={`${cit.document_title} · ${isDirect ? 'direct evidence' : 'inference'}${cit.document_status ? ` · ${cit.document_status}` : ''}`}
                      aria-label={`Source ${index + 1}: ${cit.document_title}, rank ${rank}, ${isDirect ? 'direct evidence' : 'inference'}`}
                      className="h-3 w-3 rounded-full border-2 transition-transform hover:scale-125"
                      style={{
                        borderColor: TONE_COLOR[tone],
                        backgroundColor: isDirect ? TONE_COLOR[tone] : 'transparent',
                      }}
                    />
                  );
                })}
                {extra > 0 && <span className="text-[9px] font-semibold text-[var(--text-muted)]">+{extra}</span>}
              </div>
              <span
                className="h-1 w-full rounded-full"
                style={{
                  backgroundColor: items.length ? 'var(--ag-chart-1)' : 'var(--ag-border-default)',
                  opacity: items.length ? 0.25 + (rank / 7) * 0.75 : 1,
                }}
              />
              <span
                className="text-[10px] tabular-nums"
                style={{ color: items.length ? 'var(--text-primary)' : 'var(--text-muted)', fontWeight: items.length ? 600 : 400 }}
                title={AUTHORITY_RANKS[rank]}
              >
                R{rank}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function RankPips({ level }: { level: number }) {
  const rank = Math.min(7, Math.max(1, level || 1));
  return (
    <span className="inline-flex items-center gap-1.5" title={`Authority rank ${rank} of 7`}>
      <span className="inline-flex items-end gap-[2px]" aria-hidden>
        {[1, 2, 3, 4, 5, 6, 7].map((i) => (
          <span
            key={i}
            className="w-[3px] rounded-full"
            style={{
              height: 4 + i,
              backgroundColor: i <= rank ? 'var(--ag-chart-1)' : 'var(--ag-border-default)',
            }}
          />
        ))}
      </span>
      <span className="text-[11px] text-[var(--text-secondary)]">
        {AUTHORITY_RANKS[rank]} <span className="text-[var(--text-muted)]">· R{rank}</span>
      </span>
    </span>
  );
}
