'use client';

import React, { useState, useEffect, useMemo } from 'react';
import { ArrowRight, Upload } from 'lucide-react';
import {
  SourceDocument,
  IngestionJob,
  api,
  GraphOverviewData,
  Workspace,
  Organization,
  GovernanceLayersStatus,
} from '@/lib/api';
import { AUTHORITY_RANKS, getVerdict } from '@/components/chat/GovernanceVisuals';
import { Donut, HBar, Legend, type Segment } from '@/components/overview/OverviewCharts';
import { isActiveJobStatus } from '@/lib/ingestionTracker';

interface OverviewViewProps {
  documents: SourceDocument[];
  jobs: IngestionJob[];
  onOpenUpload: (mode?: 'files' | 'zip' | 'scraper') => void;
  onNavigate: (tab: string) => void;
  currentWorkspace?: Workspace | null;
  currentOrg?: Organization | null;
  onRefresh?: () => void;
}

interface Telemetry {
  total_governed_decisions?: number;
  state_distribution?: Record<string, number>;
  directive_distribution?: Record<string, number>;
  latency_percentiles_ms?: { p50?: number; p95?: number; p99?: number; sample_size?: number };
  circuit_breakers?: Record<string, { name?: string; is_healthy?: boolean; state?: string }>;
  embedding_health?: { is_healthy?: boolean; status?: string };
  index_health?: {
    status?: string;
    ready_for_serving?: boolean;
    identity_metrics?: Record<string, number>;
  };
  slo_compliance?: { current_adherence?: number; status?: string };
}

const PIPELINE: { id: string; name: string }[] = [
  { id: 'L7', name: 'Permission' },
  { id: 'L1', name: 'Decision' },
  { id: 'L5', name: 'Temporal' },
  { id: 'L4', name: 'Exceptions' },
  { id: 'L6', name: 'Authority' },
  { id: 'L3', name: 'Evidence' },
  { id: 'L2', name: 'Answer state' },
  { id: 'L0', name: 'Audit' },
  { id: 'Core', name: 'Retrieval' },
];

const VERDICT_ORDER = ['supported', 'qualified', 'no_knowledge', 'human_review', 'abstain', 'insufficient', 'conflicting', 'violation', 'denied'];
const VERDICT_COLOR: Record<string, string> = {
  supported: 'var(--success)',
  qualified: 'color-mix(in srgb, var(--success) 55%, var(--ag-bg-surface))',
  no_knowledge: 'var(--ag-text-muted)',
  human_review: 'var(--brand-accent)',
  abstain: 'color-mix(in srgb, var(--warning) 60%, var(--ag-bg-surface))',
  insufficient: 'var(--warning)',
  conflicting: 'color-mix(in srgb, var(--warning) 70%, var(--error))',
  violation: 'color-mix(in srgb, var(--error) 70%, var(--ag-bg-surface))',
  denied: 'var(--error)',
};

const RANK_COLOR = (rank: number) =>
  `color-mix(in srgb, var(--brand-accent) ${Math.round(30 + (rank / 7) * 70)}%, var(--ag-bg-surface))`;

const getRelativeTime = (isoString?: string) => {
  if (!isoString) return 'recent';
  const mins = Math.floor((Date.now() - new Date(isoString).getTime()) / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
};

const docStatusLabel = (status: string): { label: string; color: string } | null => {
  if (status === 'ready') return null;
  if (status === 'failed') return { label: 'Failed', color: 'var(--error)' };
  if (['needs_review', 'quarantine', 'conflict'].includes(status)) return { label: 'In review', color: 'var(--warning)' };
  return { label: 'Processing', color: 'var(--brand-accent)' };
};

function Card({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return (
    <section
      className={`sonoma-card p-5 ${className}`}
      style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
    >
      {children}
    </section>
  );
}

function CardHeader({ title, subtitle, action }: { title: string; subtitle?: string; action?: { label: string; onClick: () => void } }) {
  return (
    <div className="mb-4 flex items-start justify-between gap-3">
      <div className="min-w-0">
        <h2 className="text-[14px] font-semibold tracking-tight text-[var(--ag-text-primary)]">{title}</h2>
        {subtitle && <p className="mt-0.5 text-[12px] text-[var(--ag-text-muted)]">{subtitle}</p>}
      </div>
      {action && (
        <button
          type="button"
          onClick={action.onClick}
          className="inline-flex shrink-0 cursor-pointer items-center gap-1 text-[12px] font-medium text-[var(--ag-text-secondary)] hover:text-[var(--ag-text-primary)]"
        >
          {action.label}
          <ArrowRight className="h-3.5 w-3.5" />
        </button>
      )}
    </div>
  );
}

function Kpi({ label, value, unit, onClick, children }: { label: string; value: React.ReactNode; unit?: string; onClick?: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="sonoma-card flex cursor-pointer flex-col gap-3 px-4 py-4 text-left transition-colors hover:bg-[var(--ag-bg-control-subtle)]"
      style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
    >
      <span className="text-[12px] font-medium text-[var(--ag-text-secondary)]">{label}</span>
      <span className="text-[26px] font-semibold leading-none tracking-tight tabular-nums text-[var(--ag-text-primary)]">
        {value}
        {unit && <span className="ml-1 text-[13px] font-medium text-[var(--ag-text-muted)]">{unit}</span>}
      </span>
      <span className="mt-auto block truncate text-[12px] text-[var(--ag-text-muted)]">{children}</span>
    </button>
  );
}

export const OverviewView: React.FC<OverviewViewProps> = ({
  documents,
  jobs,
  onOpenUpload,
  onNavigate,
  currentWorkspace,
}) => {
  const [graphData, setGraphData] = useState<GraphOverviewData | null>(null);
  const [layersData, setLayersData] = useState<GovernanceLayersStatus | null>(null);
  const [telemetry, setTelemetry] = useState<Telemetry | null>(null);

  useEffect(() => {
    let cancelled = false;
    const wsId = currentWorkspace?.id;
    Promise.all([
      wsId ? api.getGraphOverview(wsId).catch(() => null) : Promise.resolve(null),
      api.getGovernanceLayersStatus().catch(() => null),
      process.env.NEXT_PUBLIC_DEMO_MODE === 'true'
        ? Promise.resolve(null)
        : fetch('http://127.0.0.1:8000/api/v1/health/telemetry/').then((r) => r.json()).catch(() => null),
    ]).then(([g, l, tm]) => {
      if (cancelled) return;
      if (g) setGraphData(g);
      if (l) setLayersData(l);
      if (tm) setTelemetry(tm);
    });
    return () => {
      cancelled = true;
    };
  }, [currentWorkspace]);

  // Documents
  const statusSegments: Segment[] = useMemo(() => {
    const count = (pred: (d: SourceDocument) => boolean) => documents.filter(pred).length;
    const review = (d: SourceDocument) => ['needs_review', 'quarantine', 'conflict'].includes(d.status);
    return [
      { key: 'ready', label: 'Ready', value: count((d) => d.status === 'ready'), color: 'var(--success)' },
      { key: 'processing', label: 'Processing', value: count((d) => !['ready', 'failed'].includes(d.status) && !review(d)), color: 'var(--brand-accent)' },
      { key: 'review', label: 'In review', value: count(review), color: 'var(--warning)' },
      { key: 'failed', label: 'Failed', value: count((d) => d.status === 'failed'), color: 'var(--error)' },
    ];
  }, [documents]);
  const reviewCount = statusSegments[2].value;
  const docSummary = statusSegments
    .filter((seg) => seg.key !== 'review' && seg.value > 0)
    .map((seg) => `${seg.value} ${seg.label.toLowerCase()}`);

  const rankCounts = useMemo(() => {
    const counts: Record<number, number> = {};
    documents.forEach((d) => {
      const r = Math.min(7, Math.max(1, d.authority_level || 1));
      counts[r] = (counts[r] || 0) + 1;
    });
    return counts;
  }, [documents]);
  const maxRankCount = Math.max(1, ...Object.values(rankCounts));
  const avgOcr = documents.length
    ? documents.reduce((s, d) => s + (d.ocr_confidence ?? 0), 0) / documents.length
    : 0;

  // Answers
  const verdictSegments: Segment[] = VERDICT_ORDER.map((id) => ({
    key: id,
    label: getVerdict(id)?.label ?? id,
    value: telemetry?.state_distribution?.[id] ?? 0,
    color: VERDICT_COLOR[id],
  }));
  const totalAnswers = telemetry?.total_governed_decisions ?? verdictSegments.reduce((s, v) => s + v.value, 0);
  const proceeded = (telemetry?.state_distribution?.supported ?? 0) + (telemetry?.state_distribution?.qualified ?? 0);
  const proceedRate = totalAnswers ? Math.round((proceeded / totalAnswers) * 100) : 0;
  const directives = Object.entries(telemetry?.directive_distribution ?? {});

  // Latency + health
  const lat = telemetry?.latency_percentiles_ms;
  const healthChecks = [
    { name: 'Search index', ok: telemetry?.index_health?.ready_for_serving ?? true },
    { name: 'Embeddings', ok: telemetry?.embedding_health?.is_healthy ?? true },
    ...Object.entries(telemetry?.circuit_breakers ?? {}).map(([k, cb]) => ({
      name: k.replace(/_/g, ' ').replace(/\b\w/g, (m) => m.toUpperCase()),
      ok: cb.is_healthy ?? cb.state === 'CLOSED',
    })),
    { name: 'Zero-hallucination SLO', ok: (telemetry?.slo_compliance?.current_adherence ?? 1) >= 1 },
  ];
  const healthyCount = healthChecks.filter((h) => h.ok).length;
  const failingChecks = healthChecks.filter((h) => !h.ok);

  // Index
  const im = telemetry?.index_health?.identity_metrics ?? {};
  const integrityIssues =
    (im.missing_vectors_count ?? 0) + (im.orphan_vectors_count ?? 0) + (im.duplicate_identity_count ?? 0) + (im.invalid_metadata_count ?? 0);
  const indexRows: [string, React.ReactNode, string?][] = [
    ['Searchable chunks', im.searchable_indexable_chunks ?? 0],
    ['Future-effective', im.future_effective_indexable_chunks ?? 0],
    ['Superseded', im.superseded_indexable_chunks ?? 0],
    ['Held from search', im.held_non_searchable_chunks ?? 0, (im.held_non_searchable_chunks ?? 0) ? 'var(--warning)' : undefined],
    ['Integrity', integrityIssues ? `${integrityIssues} issues` : 'No issues', integrityIssues ? 'var(--error)' : 'var(--success)'],
  ];

  // Pipeline
  const layerOk = (id: string) => {
    const l = layersData?.layers?.find((x) => x.layer === id) as { status?: string } | undefined;
    return !l?.status || ['active', 'operational', 'built', 'ok', 'healthy'].includes(l.status.toLowerCase());
  };
  const layersActive = PIPELINE.filter((p) => layerOk(p.id)).length;

  // Knowledge graph
  const g = graphData as (GraphOverviewData & { total_nodes?: number; communities_count?: number }) | null;
  const entitiesCount = g?.total_nodes ?? g?.canonical_entities_count ?? g?.canonical_entities?.length ?? 0;
  const communitiesCount = g?.communities_count ?? g?.domain_summaries_count ?? g?.communities?.length ?? 0;
  const edgeTypes = Object.entries(graphData?.edge_types ?? {}).sort((a, b) => b[1] - a[1]);
  const totalEdges = graphData?.total_edges ?? edgeTypes.reduce((s, [, v]) => s + v, 0);

  const activeJobsList = jobs.filter((j) => isActiveJobStatus(j.status));

  return (
    <div className="space-y-5 pb-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[18px] font-semibold leading-tight tracking-tight text-[var(--ag-text-primary)]">Overview</h1>
          <p className="mt-0.5 text-[13px] text-[var(--ag-text-muted)]">
            Knowledge, answers and system health for {currentWorkspace?.name || 'this workspace'}.
          </p>
        </div>
        <button
          type="button"
          onClick={() => onOpenUpload('files')}
          className="ag-cta-primary inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 px-4 text-[13px] font-medium transition-opacity hover:opacity-90 active:scale-[0.99]"
        >
          <Upload className="h-3.5 w-3.5" aria-hidden />
          Upload Document
        </button>
      </header>

      {/* KPI strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Documents" value={documents.length} onClick={() => onNavigate('documents')}>
          {docSummary.length ? docSummary.join(' · ') : 'No documents yet'}
          {reviewCount > 0 && <span style={{ color: 'var(--warning)' }}> · {reviewCount} in review</span>}
        </Kpi>

        <Kpi label="Governed answers" value={totalAnswers} onClick={() => onNavigate('rag')}>
          {totalAnswers ? `${proceedRate}% allowed to proceed` : 'No answers yet'}
        </Kpi>

        <Kpi label="Answer latency" value={lat?.p50 != null ? Math.round(lat.p50) : '—'} unit="ms median" onClick={() => onNavigate('audit')}>
          {lat?.p95 != null ? `p95 ${Math.round(lat.p95)} ms · p99 ${Math.round(lat.p99 ?? 0)} ms` : 'No samples yet'}
        </Kpi>

        <Kpi label="System health" value={`${healthyCount}/${healthChecks.length}`} unit="checks passing" onClick={() => onNavigate('audit')}>
          {failingChecks.length ? (
            <span style={{ color: 'var(--error)' }}>{failingChecks.map((h) => h.name).join(', ')} degraded</span>
          ) : (
            `All services OK · ${layersActive}/${PIPELINE.length} layers active`
          )}
        </Kpi>
      </div>

      {/* Authority mix + answer outcomes */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="Library by authority"
            subtitle={`Higher-ranked sources win conflicts · avg. OCR confidence ${(avgOcr * (avgOcr <= 1 ? 100 : 1)).toFixed(0)}%`}
            action={{ label: 'Library', onClick: () => onNavigate('documents') }}
          />
          <div className="space-y-2">
            {[7, 6, 5, 4, 3, 2, 1].map((rank) => (
              <HBar
                key={rank}
                label={AUTHORITY_RANKS[rank]}
                sublabel={`R${rank}`}
                value={rankCounts[rank] ?? 0}
                max={maxRankCount}
                color={RANK_COLOR(rank)}
              />
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Answer outcomes"
            subtitle={`${totalAnswers} governed decisions`}
            action={{ label: 'Ask', onClick: () => onNavigate('rag') }}
          />
          <div className="flex flex-col items-center gap-5 sm:flex-row sm:items-center">
            <Donut
              segments={verdictSegments}
              center={
                <span>
                  <span className="block text-[20px] font-semibold tabular-nums text-[var(--ag-text-primary)]">{proceedRate}%</span>
                  <span className="block text-[10px] text-[var(--ag-text-muted)]">proceed</span>
                </span>
              }
            />
            <div className="min-w-0 flex-1 space-y-3">
              <Legend segments={verdictSegments} />
              {directives.length > 0 && (
                <p className="border-t pt-3 text-[12px] text-[var(--ag-text-muted)]" style={{ borderColor: 'var(--ag-border-subtle)' }}>
                  Agent was told to{' '}
                  {directives.map(([d, n], i) => (
                    <span key={d}>
                      {i > 0 && (i === directives.length - 1 ? ' and ' : ', ')}
                      <span className="text-[var(--ag-text-secondary)]">{d.replace(/_/g, ' ')}</span> ({n})
                    </span>
                  ))}
                  .
                </p>
              )}
            </div>
          </div>
        </Card>
      </div>

      {/* Recent documents + index/graph */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[1.4fr_1fr]">
        <Card>
          <CardHeader title="Recent documents" subtitle={`${documents.length} in this workspace`} action={{ label: 'View all', onClick: () => onNavigate('documents') }} />
          {documents.length === 0 ? (
            <div className="ag-empty-state">No documents in this workspace yet.</div>
          ) : (
            <ul className="-mx-2">
              {documents.slice(0, 5).map((doc) => {
                const status = docStatusLabel(doc.status);
                return (
                  <li key={doc.id}>
                    <button
                      type="button"
                      onClick={() => onNavigate('documents')}
                      className="flex w-full cursor-pointer items-center gap-3 rounded-lg px-2 py-2.5 text-left hover:bg-[var(--ag-bg-control-subtle)]"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[13px] font-medium text-[var(--ag-text-primary)]">{doc.title || doc.original_filename}</span>
                        <span className="mt-0.5 block truncate text-[12px] text-[var(--ag-text-muted)]">
                          {AUTHORITY_RANKS[Math.min(7, Math.max(1, doc.authority_level || 1))]} · R{doc.authority_level || 1}
                          {status && <span style={{ color: status.color }}> · {status.label}</span>}
                        </span>
                      </span>
                      <span className="shrink-0 text-[11px] tabular-nums text-[var(--ag-text-muted)]">{getRelativeTime(doc.updated_at || doc.created_at)}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>

        <div className="flex flex-col gap-5">
          <Card>
            <CardHeader
              title="Search index"
              subtitle={telemetry?.index_health?.status ? `Status: ${telemetry.index_health.status.toLowerCase()}` : 'Chunks available to answers'}
              action={{ label: 'Activity', onClick: () => onNavigate('activity') }}
            />
            <dl className="space-y-1.5 text-[13px]">
              {indexRows.map(([label, value, tone]) => (
                <div key={label} className="flex justify-between gap-3">
                  <dt className="text-[var(--ag-text-secondary)]">{label}</dt>
                  <dd className="tabular-nums" style={{ color: tone ?? 'var(--ag-text-primary)' }}>{value}</dd>
                </div>
              ))}
            </dl>

            {activeJobsList.length > 0 && (
              <ul className="mt-4 space-y-2 border-t pt-3" style={{ borderColor: 'var(--ag-border-subtle)' }}>
                {activeJobsList.slice(0, 3).map((job) => {
                  const percent = Math.min(100, Math.max(15, Math.round((Object.keys(job.stage_timings || {}).length / 6) * 100)));
                  return (
                    <li key={job.id} className="space-y-1">
                      <div className="flex justify-between gap-2 text-[12px]">
                        <span className="truncate text-[var(--ag-text-primary)]">{job.document_title || 'Document'}</span>
                        <span className="shrink-0 tabular-nums text-[var(--ag-text-muted)]">{percent}%</span>
                      </div>
                      <div className="h-1 overflow-hidden rounded-full bg-[var(--ag-bg-control)]">
                        <div className="h-full rounded-full" style={{ width: `${percent}%`, backgroundColor: 'var(--brand-accent)' }} />
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>

          <Card>
            <CardHeader
              title="Knowledge graph"
              subtitle={`${entitiesCount} entities · ${communitiesCount} communities · ${totalEdges} relations`}
              action={{ label: 'Explore', onClick: () => onNavigate('knowledge_grid') }}
            />
            {edgeTypes.length > 0 && (
              <p className="text-[12px] text-[var(--ag-text-muted)]">
                Most common:{' '}
                {edgeTypes.slice(0, 4).map(([k, v], i) => (
                  <span key={k}>
                    {i > 0 && ', '}
                    <span className="text-[var(--ag-text-secondary)]">{k.replace(/_/g, ' ').toLowerCase()}</span> ({v})
                  </span>
                ))}
              </p>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
};
