'use client';

import React, { useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  ArrowUpRightIcon,
  CheckIcon,
  Loader2Icon,
  PlayIcon,
  TerminalIcon,
} from 'lucide-react';
import { toast } from 'sonner';

import { ConsoleShell } from '@/components/ConsoleShell';
import { PageHero } from '@/components/page-hero';
import { TraceSteps, verdictPillClass } from '@/components/TraceSteps';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { api } from '@/lib/api';
import { validateCanonicalEnvelope } from '@/lib/contract';
import {
  type LoreResult2,
  type TraceStep,
  type VerdictState,
} from '@/lib/demo/playground-engine';
import { PLAYGROUND_PRESETS, type PlaygroundPreset } from '@/lib/demo/playground-presets';
import { cn } from '@/lib/utils';

const AUTHORITY_LABELS: Array<{ rank: number; label: string }> = [
  { rank: 7, label: 'R7 · Statutory / Board' },
  { rank: 6, label: 'R6 · Enterprise Policy' },
  { rank: 5, label: 'R5 · Operational SOP' },
  { rank: 4, label: 'R4 · Vendor / SLA' },
  { rank: 3, label: 'R3 · Team Runbook' },
  { rank: 2, label: 'R2 · Wiki / Notes' },
  { rank: 1, label: 'R1 · Informal Chat' },
];

export default function PlaygroundPage() {
  const router = useRouter();
  const [query, setQuery] = useState<string>(PLAYGROUND_PRESETS[0].query);
  const [workspace, setWorkspace] = useState<string>(PLAYGROUND_PRESETS[0].workspace);
  const [role, setRole] = useState<'admin' | 'reviewer' | 'viewer'>(PLAYGROUND_PRESETS[0].role);
  const [asOf, setAsOf] = useState<string>(PLAYGROUND_PRESETS[0].asOf ?? '');
  const [deepContext, setDeepContext] = useState<boolean>(PLAYGROUND_PRESETS[0].deepContext);

  const [envelope, setEnvelope] = useState<LoreResult2 | null>(null);
  const [running, setRunning] = useState(false);
  const [activeStep, setActiveStep] = useState<number>(-1);
  const [logging, setLogging] = useState(false);
  const [loggedIds, setLoggedIds] = useState<Set<string>>(new Set());
  const [history, setHistory] = useState<
    Array<{
      id: string;
      decisionType: string;
      query: string;
      used: number;
      limit: number;
      verdict: VerdictState;
    }>
  >([]);
  const runIdRef = useRef(0);

  useEffect(() => {
    return () => {
      runIdRef.current += 1;
    };
  }, []);

  const command = useMemo(() => {
    const payload = {
      query,
      workspace_id: workspace,
      deep_context: deepContext,
      as_of: asOf.trim() ? asOf.trim() : null,
    };
    return `lore.get_context ${JSON.stringify(payload)}`;
  }, [query, workspace, deepContext, asOf]);

  async function run(overrides?: Partial<PlaygroundPreset>) {
    const nextQuery = overrides?.query ?? query;
    const nextWs = overrides?.workspace ?? workspace;
    const nextRole = overrides?.role ?? role;
    const nextAsOf = overrides?.asOf !== undefined ? overrides.asOf : asOf.trim() || null;
    const nextDeep = overrides?.deepContext ?? deepContext;

    const token = ++runIdRef.current;
    setRunning(true);
    setEnvelope(null);
    setActiveStep(0);

    const prefersReducedMotion =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    let validatedEnvelope: LoreResult2;
    try {
      const raw = await api.runGovernedPlayground({
        query: nextQuery,
        workspace: nextWs,
        role: nextRole,
        as_of: nextAsOf,
        deep_context: nextDeep,
      });
      const checked = validateCanonicalEnvelope(raw);
      if (!checked.valid) {
        toast.warning('Contract gate failed closed on invalid response envelope.');
      }
      validatedEnvelope = checked.envelope as unknown as LoreResult2;
    } catch (err) {
      const checked = validateCanonicalEnvelope(null);
      validatedEnvelope = {
        ...(checked.envelope as unknown as LoreResult2),
        answer:
          err instanceof Error
            ? `Fail-closed gate: ${err.message}`
            : 'Fail-closed gate: unable to reach governed-query endpoint.',
        trace: [],
        budget: { limit: nextDeep ? 2400 : 800, used: 0 },
        raw_tokens: 4600,
        savings_pct: 0,
      };
    }

    const traceList = Array.isArray(validatedEnvelope.trace) ? validatedEnvelope.trace : [];
    const totalSteps = traceList.length;

    if (!prefersReducedMotion && totalSteps > 0) {
      for (let i = 0; i < totalSteps; i += 1) {
        if (runIdRef.current !== token) return;
        setActiveStep(i);
        if (traceList[i]?.status === 'blocked') {
          await new Promise((resolve) => window.setTimeout(resolve, 140));
          break;
        }
        await new Promise((resolve) => window.setTimeout(resolve, 110));
      }
    }

    if (runIdRef.current !== token) return;
    setEnvelope(validatedEnvelope);
    setActiveStep(totalSteps);
    setRunning(false);
    setHistory((prev) => [
      {
        id: validatedEnvelope.decision_id,
        decisionType: validatedEnvelope.decision_type || 'general_inquiry',
        query: nextQuery,
        used: validatedEnvelope.budget?.used ?? validatedEnvelope.token_count ?? 0,
        limit: validatedEnvelope.budget?.limit ?? (nextDeep ? 2400 : 800),
        verdict: validatedEnvelope.state,
      },
      ...prev.filter((item) => item.id !== validatedEnvelope.decision_id).slice(0, 4),
    ]);
  }

  async function logReceipt() {
    if (!envelope || logging || loggedIds.has(envelope.decision_id)) return;
    setLogging(true);
    try {
      await api.logAuditEvent({
        event_type: `rag.query.${envelope.state}`,
        target_type: 'playground',
        target_id: envelope.decision_id,
        details: {
          trace_id: envelope.trace_id,
          verdict: envelope.state,
          directive: envelope.directive,
          decision_type: envelope.decision_type,
          query: query.slice(0, 120),
        },
      });
      setLoggedIds((prev) => new Set(prev).add(envelope.decision_id));
      toast.success(`Logged ${envelope.decision_id} to Audit ledger.`);
    } finally {
      setLogging(false);
    }
  }

  const budgetPct = envelope
    ? Math.min(100, Math.round((envelope.budget.used / Math.max(1, envelope.budget.limit)) * 100))
    : 0;
  const isLogged = envelope ? loggedIds.has(envelope.decision_id) : false;

  const retrievalSteps: TraceStep[] = envelope
    ? envelope.trace.filter((s) => s.group === 'retrieval')
    : [];
  const governanceSteps: TraceStep[] = envelope
    ? envelope.trace.filter((s) => s.group === 'governance')
    : [];

  const presentRanks = useMemo(() => {
    if (!envelope) return new Set<number>();
    const ranks = new Set<number>();
    envelope.evidence_found.forEach((e) => ranks.add(e.authority_level));
    envelope.citations.forEach((c) => ranks.add(c.authority_level));
    return ranks;
  }, [envelope]);

  return (
    <ConsoleShell
      activeTab="rag"
      onTabChange={(tab) => {
        router.push(`/?tab=${encodeURIComponent(tab)}`);
      }}
    >
      <div className="flex flex-1 flex-col gap-4">
        <PageHero
          title="Agent playground"
          subtitle="Run a governed LORE context call against the in-browser sandbox and watch the 10-stage retrieval path, 9-layer governance, and token packing in real time."
        />

        <div className="grid gap-4 lg:grid-cols-2">
          {/* Left Card */}
          <div className="flex flex-col gap-4">
            <Card className="flex flex-col gap-3.5 p-5">
              <div>
                <p className="mb-2 text-[11.5px] font-semibold tracking-wide text-[var(--ag-text-muted)] uppercase">
                  Try a scenario
                </p>
                <div className="flex flex-wrap gap-2">
                  {PLAYGROUND_PRESETS.map((preset) => {
                    const selected = query === preset.query;
                    return (
                      <button
                        key={preset.id}
                        type="button"
                        disabled={running}
                        onClick={() => {
                          setQuery(preset.query);
                          setWorkspace(preset.workspace);
                          setRole(preset.role);
                          setAsOf(preset.asOf ?? '');
                          setDeepContext(preset.deepContext);
                          void run(preset);
                        }}
                        className={cn(
                          'inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-left text-[12px] transition-colors focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none',
                          selected
                            ? 'border-[var(--lore-lavender)] bg-[var(--ag-bg-control)] font-medium text-[var(--ag-text-primary)]'
                            : 'border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]'
                        )}
                      >
                        <span className="font-mono text-[10px] font-semibold text-[var(--ag-text-link)]">
                          {preset.tag}
                        </span>
                        <span className="max-w-[200px] truncate">{preset.query}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Query textarea */}
              <div className="flex flex-col gap-1.5">
                <label
                  htmlFor="pg-query"
                  className="text-[11.5px] font-semibold tracking-wide text-[var(--ag-text-muted)] uppercase"
                >
                  Query
                </label>
                <textarea
                  id="pg-query"
                  rows={3}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Ask a governed question across workspace policies..."
                  className="w-full rounded-[10px] border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-3 py-2 text-sm text-[var(--ag-text-primary)] placeholder:text-[var(--ag-text-muted)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none"
                />
              </div>

              {/* Controls row */}
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                <div className="flex flex-col gap-1">
                  <label
                    htmlFor="pg-workspace"
                    className="text-[11px] font-medium text-[var(--ag-text-muted)]"
                  >
                    Workspace
                  </label>
                  <select
                    id="pg-workspace"
                    value={workspace}
                    onChange={(e) => setWorkspace(e.target.value)}
                    className="h-8 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-2.5 text-xs text-[var(--ag-text-primary)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none"
                  >
                    <option value="ws-gov">Governance & Security (ws-gov)</option>
                    <option value="ws-legal">Dhaka Legal (ws-legal)</option>
                  </select>
                </div>

                <div className="flex flex-col gap-1">
                  <label
                    htmlFor="pg-role"
                    className="text-[11px] font-medium text-[var(--ag-text-muted)]"
                  >
                    Role
                  </label>
                  <select
                    id="pg-role"
                    value={role}
                    onChange={(e) => setRole(e.target.value as 'admin' | 'reviewer' | 'viewer')}
                    className="h-8 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-2.5 text-xs text-[var(--ag-text-primary)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none"
                  >
                    <option value="admin">admin</option>
                    <option value="reviewer">reviewer</option>
                    <option value="viewer">viewer</option>
                  </select>
                </div>

                <div className="flex flex-col gap-1">
                  <label
                    htmlFor="pg-asof"
                    className="text-[11px] font-medium text-[var(--ag-text-muted)]"
                  >
                    as_of (optional)
                  </label>
                  <input
                    id="pg-asof"
                    type="date"
                    value={asOf}
                    onChange={(e) => setAsOf(e.target.value)}
                    className="h-8 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-2.5 text-xs text-[var(--ag-text-primary)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none"
                  />
                </div>

                <div className="flex flex-col gap-1">
                  <span className="text-[11px] font-medium text-[var(--ag-text-muted)]">
                    Budget
                  </span>
                  <div className="grid h-8 grid-cols-2 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] p-0.5 text-[11px]">
                    <button
                      type="button"
                      onClick={() => setDeepContext(false)}
                      className={cn(
                        'rounded-md font-medium transition-colors',
                        !deepContext
                          ? 'bg-[var(--ag-bg-segmented-active)] text-[var(--ag-text-primary)] shadow-xs'
                          : 'text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]'
                      )}
                    >
                      Standard 800t
                    </button>
                    <button
                      type="button"
                      onClick={() => setDeepContext(true)}
                      className={cn(
                        'rounded-md font-medium transition-colors',
                        deepContext
                          ? 'bg-[var(--ag-bg-segmented-active)] text-[var(--ag-text-primary)] shadow-xs'
                          : 'text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]'
                      )}
                    >
                      Deep 2400t
                    </button>
                  </div>
                </div>
              </div>

              {/* MCP Command Box */}
              <div className="overflow-hidden rounded-lg border border-[var(--ag-border-default)] bg-[var(--ag-bg-code)]">
                <div className="flex items-center justify-between border-b border-[var(--ag-border-subtle)] px-3 py-1.5 text-[11px] text-[var(--ag-text-muted)]">
                  <span className="inline-flex items-center gap-1.5 font-medium">
                    <TerminalIcon className="size-3" />
                    MCP tool call
                  </span>
                  <span className="font-mono text-[10px]">schema: lore.result/2</span>
                </div>
                <pre className="overflow-x-auto p-3 font-mono text-[11.5px] leading-relaxed text-[var(--ag-text-code)]">
                  {command}
                </pre>
              </div>

              {/* Action buttons */}
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  disabled={running || !query.trim()}
                  onClick={() => void run()}
                  className="gap-1.5"
                >
                  {running ? (
                    <>
                      <Loader2Icon className="size-3.5 animate-spin" />
                      Routing context…
                    </>
                  ) : (
                    <>
                      <PlayIcon className="size-3.5" />
                      Run context
                    </>
                  )}
                </Button>

                <Button
                  type="button"
                  variant="outline"
                  disabled={!envelope || logging || isLogged}
                  onClick={() => void logReceipt()}
                  className="gap-1.5"
                >
                  {isLogged ? (
                    <>
                      <CheckIcon className="size-3.5 text-[var(--ag-status-success-fg)]" />
                      Logged {envelope?.decision_id}
                    </>
                  ) : (
                    'Log receipt'
                  )}
                </Button>

                {isLogged && (
                  <Link
                    href="/?tab=audit"
                    className="inline-flex items-center gap-1 rounded-full border border-[var(--ag-border-selection)] bg-[var(--ag-bg-selection)] px-2.5 py-1 text-[11px] font-medium text-[var(--ag-text-link)] hover:underline"
                  >
                    View in Audit ledger
                    <ArrowUpRightIcon className="size-3" />
                  </Link>
                )}
              </div>
            </Card>

            {/* Recent playground runs */}
            {history.length > 0 && (
              <Card className="flex flex-col gap-2.5 p-4">
                <p className="text-[11.5px] font-semibold tracking-wide text-[var(--ag-text-muted)] uppercase">
                  Recent playground runs
                </p>
                <div className="flex flex-col gap-1.5">
                  {history.map((item) => (
                    <div
                      key={item.id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] px-2.5 py-1.5 text-xs"
                    >
                      <div className="flex min-w-0 items-center gap-2">
                        <span className="font-mono text-[10.5px] text-[var(--ag-text-link)]">
                          {item.id}
                        </span>
                        <span className="rounded bg-[var(--ag-bg-control)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--ag-text-secondary)]">
                          {item.decisionType}
                        </span>
                        <span className="truncate text-[var(--ag-text-primary)]">{item.query}</span>
                      </div>
                      <span className="shrink-0 font-mono text-[10.5px] text-[var(--ag-text-muted)]">
                        {item.used}/{item.limit} tok
                      </span>
                    </div>
                  ))}
                </div>
              </Card>
            )}
          </div>

          {/* Right Card: Execution & envelope */}
          <Card className="flex flex-col gap-4 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--ag-border-subtle)] pb-3">
              <h2 className="text-sm font-semibold text-[var(--ag-text-primary)]">
                Execution &amp; envelope
              </h2>
              <div className="flex items-center gap-2">
                {running && (
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--ag-border-selection)] bg-[var(--ag-bg-selection)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--ag-text-link)]">
                    <Loader2Icon className="size-3 animate-spin" />
                    Running
                  </span>
                )}
                {envelope && !running && (
                  <>
                    <span
                      className={cn(
                        'inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase',
                        verdictPillClass(envelope.state)
                      )}
                    >
                      {envelope.state}
                    </span>
                    <span className="rounded-md border border-[var(--ag-border-default)] bg-[var(--ag-bg-control)] px-2 py-0.5 font-mono text-[11px] text-[var(--ag-text-secondary)]">
                      {envelope.directive}
                    </span>
                  </>
                )}
              </div>
            </div>

            {!envelope && !running ? (
              <div className="flex flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-[var(--ag-border-default)] p-8 text-center">
                <p className="max-w-sm text-xs leading-relaxed text-[var(--ag-text-muted)]">
                  Pick a scenario or run a custom task — LORE resolves authority, checks temporal
                  validity and sufficiency, and emits a typed{' '}
                  <code className="font-mono text-[var(--ag-text-code)]">lore.result/2</code>{' '}
                  envelope.
                </p>
              </div>
            ) : (
              <div className="flex flex-col gap-4">
                {/* Answer banner */}
                {envelope && (
                  <div className="rounded-lg border border-[var(--ag-border-default)] bg-[var(--ag-bg-control-subtle)] p-3 text-xs leading-relaxed text-[var(--ag-text-primary)]">
                    {envelope.answer}
                  </div>
                )}

                {/* Two grouped step lists (shared TraceSteps component) */}
                {envelope && (
                  <div className="grid gap-3 sm:grid-cols-2">
                    <TraceSteps
                      title="Retrieval read path"
                      steps={retrievalSteps.map((s) => ({
                        id: s.id,
                        label: s.label,
                        status: s.status,
                        detail: s.note,
                        ms: s.ms,
                      }))}
                    />
                    <TraceSteps
                      title="Governance engine"
                      steps={governanceSteps.map((s) => ({
                        id: s.id,
                        label: s.label,
                        status: s.status,
                        detail: s.note,
                        ms: s.ms,
                      }))}
                    />
                  </div>
                )}

                {/* Running placeholder */}
                {running && !envelope && (
                  <div className="flex items-center gap-2 rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] p-3 text-xs text-[var(--ag-text-secondary)]">
                    <Loader2Icon className="size-4 animate-spin text-[var(--ag-text-link)]" />
                    <span>Executing step {activeStep + 1} of 19…</span>
                  </div>
                )}

                {/* Authority ladder + Budget bar */}
                {envelope && (
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="flex flex-col gap-1.5 rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] p-3">
                      <p className="text-[10.5px] font-semibold tracking-wide text-[var(--ag-text-muted)] uppercase">
                        Authority ladder
                      </p>
                      <div className="flex flex-col gap-1">
                        {AUTHORITY_LABELS.map((item) => {
                          const active = presentRanks.has(item.rank);
                          const isTie =
                            envelope.state === 'conflicting' && item.rank === 6;
                          return (
                            <div
                              key={item.rank}
                              className="flex items-center justify-between gap-2 text-[10.5px]"
                            >
                              <span
                                className={cn(
                                  active || isTie
                                    ? 'font-medium text-[var(--ag-text-primary)]'
                                    : 'text-[var(--ag-text-muted)]'
                                )}
                              >
                                {item.label}
                              </span>
                              <span
                                className={cn(
                                  'h-1.5 w-12 rounded-full',
                                  isTie
                                    ? 'bg-[var(--ag-status-warning-fg)]'
                                    : active
                                      ? 'bg-[var(--ag-status-success-fg)]'
                                      : 'bg-[var(--ag-border-default)]'
                                )}
                              />
                            </div>
                          );
                        })}
                      </div>
                    </div>

                    <div className="flex flex-col justify-between gap-2 rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] p-3">
                      <div>
                        <p className="text-[10.5px] font-semibold tracking-wide text-[var(--ag-text-muted)] uppercase">
                          Token budget
                        </p>
                        <p className="mt-1 font-mono text-xs text-[var(--ag-text-primary)]">
                          {envelope.budget.used}/{envelope.budget.limit} tokens{' '}
                          <span className="text-[var(--ag-status-success-fg)]">
                            ({envelope.savings_pct}% saved vs ~{envelope.raw_tokens})
                          </span>
                        </p>
                      </div>
                      <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--ag-bg-control)]">
                        <div
                          className="h-full rounded-full"
                          style={{
                            width: `${budgetPct}%`,
                            background: 'linear-gradient(90deg, var(--lore-lavender), var(--sage))',
                          }}
                        />
                      </div>
                    </div>
                  </div>
                )}

                {/* Evidence found & missing */}
                {envelope && (envelope.evidence_found.length > 0 || envelope.evidence_missing.length > 0) && (
                  <div className="flex flex-wrap gap-2">
                    {envelope.evidence_found.map((ev, idx) => (
                      <span
                        key={`${ev.document_id}-${idx}`}
                        className="inline-flex items-center gap-1.5 rounded-full border border-[var(--ag-status-success-fg)]/25 bg-[var(--ag-status-success-bg)] px-2.5 py-1 text-[11px] text-[var(--ag-status-success-fg)]"
                      >
                        <span className="font-semibold">{ev.document_title}</span>
                        <span className="font-mono text-[10px]">
                          R{ev.authority_level} · p.{ev.page_number}
                        </span>
                      </span>
                    ))}
                    {envelope.evidence_missing.map((miss, idx) => (
                      <span
                        key={`${miss.requirement}-${idx}`}
                        className={cn(
                          'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px]',
                          miss.mandatory
                            ? 'border-[var(--ag-status-error-fg)]/25 bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)]'
                            : 'border-[var(--ag-status-warning-fg)]/25 bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)]'
                        )}
                      >
                        <span className="font-mono text-[10px] uppercase">{miss.status}</span>
                        <span>{miss.requirement}</span>
                      </span>
                    ))}
                  </div>
                )}

                {/* Conflicts resolved & Exceptions applied */}
                {envelope && envelope.conflicts_resolved.length > 0 && (
                  <div className="flex flex-col gap-1 rounded-lg border border-[var(--ag-status-warning-fg)]/25 bg-[var(--ag-status-warning-bg)] p-2.5 text-[11px] text-[var(--ag-status-warning-fg)]">
                    {envelope.conflicts_resolved.map((c, idx) => (
                      <div key={idx}>
                        <span className="font-semibold uppercase">{c.resolution}:</span>{' '}
                        {c.informal_claim} vs {c.authoritative_source} — {c.note}
                      </div>
                    ))}
                  </div>
                )}

                {envelope && envelope.exceptions_applied.length > 0 && (
                  <div className="flex flex-col gap-1 rounded-lg border border-[var(--ag-border-selection)] bg-[var(--ag-bg-selection)] p-2.5 text-[11px] text-[var(--ag-text-link)]">
                    {envelope.exceptions_applied.map((ex) => (
                      <div key={ex.exception_id}>
                        <span className="font-mono font-semibold">{ex.rule_code}</span> ({ex.scope_type}:{' '}
                        {ex.scope_value}) — approved by {ex.approved_by} until {ex.window_end}
                      </div>
                    ))}
                  </div>
                )}

                {/* Citations */}
                {envelope && envelope.citations.length > 0 && (
                  <div className="flex flex-col gap-1.5">
                    <p className="text-[10.5px] font-semibold tracking-wide text-[var(--ag-text-muted)] uppercase">
                      Citations
                    </p>
                    {envelope.citations.map((cit) => (
                      <div
                        key={cit.citation_id}
                        className="flex flex-col gap-0.5 rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] p-2.5 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-[var(--ag-text-primary)]">
                            {cit.heading_path}
                          </span>
                          <span className="rounded bg-[var(--ag-bg-control)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--ag-text-muted)]">
                            R{cit.authority_level} · p.{cit.page_number}
                          </span>
                        </div>
                        <p className="text-[11px] text-[var(--ag-text-secondary)]">{cit.passage}</p>
                      </div>
                    ))}
                  </div>
                )}

                {/* Full envelope JSON */}
                {envelope && (
                  <div className="overflow-hidden rounded-lg border border-[var(--ag-border-default)] bg-[var(--ag-bg-code)]">
                    <div className="border-b border-[var(--ag-border-subtle)] px-3 py-1.5 text-[10.5px] font-medium text-[var(--ag-text-muted)]">
                      Canonical envelope JSON (lore.result/2)
                    </div>
                    <pre className="max-h-[340px] overflow-auto p-3 font-mono text-[11px] leading-relaxed text-[var(--ag-text-code)] lore-scroll">
                      {JSON.stringify(envelope, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            )}
          </Card>
        </div>
      </div>
    </ConsoleShell>
  );
}
