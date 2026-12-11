'use client';

import React, { useState, useEffect, useRef, useMemo } from 'react';
import { 
  FileText, 
  Cpu, 
  ShieldCheck, 
  CheckCircle2, 
  Upload, 
  ArrowRight, 
  Layers, 
  Network, 
  ChevronDown, 
  RefreshCw, 
  Check, 
  Copy,
  FileSpreadsheet,
  FileCode,
  FileArchive,
  ArrowUpRight
} from 'lucide-react';
import { motion } from 'motion/react';
import { 
  SourceDocument, 
  IngestionJob, 
  api, 
  GraphOverviewData, 
  Workspace, 
  Organization,
  GovernanceLayersStatus
} from '@/lib/api';
import { useI18n } from '@/lib/i18n';

interface OverviewViewProps {
  documents: SourceDocument[];
  jobs: IngestionJob[];
  onOpenUpload: (mode?: 'files' | 'zip' | 'scraper') => void;
  onNavigate: (tab: string) => void;
  currentWorkspace?: Workspace | null;
  currentOrg?: Organization | null;
  onRefresh?: () => void;
}

// 600ms count-up component
const CountUp: React.FC<{ to: number; durationMs?: number }> = ({ to, durationMs = 600 }) => {
  const [val, setVal] = useState(0);

  useEffect(() => {
    let start = 0;
    const end = to;
    if (end === 0) {
      setVal(0);
      return;
    }
    const startTime = performance.now();
    let frameId: number;

    const tick = (now: number) => {
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / durationMs, 1);
      const ease = progress === 1 ? 1 : 1 - Math.pow(1 - progress, 3);
      setVal(Math.round(start + (end - start) * ease));
      if (progress < 1) {
        frameId = requestAnimationFrame(tick);
      }
    };

    frameId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frameId);
  }, [to, durationMs]);

  return <span className="tabular-nums">{val}</span>;
};

// 9-tick governance meter
const NineTickMeter: React.FC<{ activeTicks: number }> = ({ activeTicks }) => {
  return (
    <div className="flex items-center gap-1 py-1" title={`${activeTicks}/9 layers active`}>
      {Array.from({ length: 9 }).map((_, i) => {
        const isActive = i < activeTicks;
        return (
          <div
            key={i}
            className="h-1.5 flex-1 rounded-full transition-colors duration-300"
            style={{
              backgroundColor: isActive ? 'var(--lavender-deep)' : 'var(--well-lavender-bg)',
            }}
          />
        );
      })}
    </div>
  );
};

// Compact KPI sparkline — tone maps to Dashboard 28:3 card accents
const TelemetrySparkline: React.FC<{ points: number[]; tone?: 'sage' | 'sky' | 'amber' | 'lavender' }> = ({
  points,
  tone = 'sage',
}) => {
  if (!points || points.length < 2) return null;

  const stroke =
    tone === 'sky' ? 'var(--well-sky-fg)' :
    tone === 'amber' ? 'var(--well-amber-fg)' :
    tone === 'lavender' ? 'var(--lavender-deep)' :
    'var(--sage-deep)';
  const fill =
    tone === 'sky' ? 'color-mix(in srgb, var(--well-sky-fg) 18%, transparent)' :
    tone === 'amber' ? 'color-mix(in srgb, var(--well-amber-fg) 18%, transparent)' :
    tone === 'lavender' ? 'color-mix(in srgb, var(--lavender-deep) 16%, transparent)' :
    'var(--sage-soft)';

  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;
  const width = 96;
  const height = 22;
  const padding = 2;

  const coords = points.map((val, idx) => {
    const x = padding + (idx / (points.length - 1)) * (width - 2 * padding);
    const y = height - padding - ((val - min) / range) * (height - 2 * padding);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });

  const pathD = `M ${coords.join(' L ')}`;
  const areaD = `${pathD} L ${width - padding},${height - padding} L ${padding},${height - padding} Z`;

  return (
    <svg width={width} height={height} className="overflow-visible inline-block opacity-90">
      <path d={areaD} fill={fill} />
      <path
        d={pathD}
        fill="none"
        stroke={stroke}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {points.length > 0 && (
        <circle
          cx={coords[coords.length - 1].split(',')[0]}
          cy={coords[coords.length - 1].split(',')[1]}
          r="2.5"
          fill={stroke}
        />
      )}
    </svg>
  );
};

export const OverviewView: React.FC<OverviewViewProps> = ({
  documents,
  jobs,
  onOpenUpload,
  onNavigate,
  currentWorkspace,
  currentOrg,
  onRefresh
}) => {
  const { t } = useI18n();

  // Live data states
  const [graphData, setGraphData] = useState<GraphOverviewData | null>(null);
  const [layersData, setLayersData] = useState<GovernanceLayersStatus | null>(null);
  const [telemetry, setTelemetry] = useState<any | null>(null);
  const [conflictsCount, setConflictsCount] = useState<number>(0);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isL2Open, setIsL2Open] = useState(false);
  const [isDragOver, setIsDragOver] = useState(false);
  const [sweepActive, setSweepActive] = useState(false);
  const [lastSyncedTime, setLastSyncedTime] = useState<string>('just now');
  const [copiedWsId, setCopiedWsId] = useState(false);

  // Fetch all live metrics
  const loadLiveData = async () => {
    setIsRefreshing(true);
    setSweepActive(true);
    setTimeout(() => setSweepActive(false), 900);

    const wsId = currentWorkspace?.id;
    try {
      const [gData, lData, tData] = await Promise.all([
        wsId ? api.getGraphOverview(wsId).catch(() => null) : Promise.resolve(null),
        api.getGovernanceLayersStatus().catch(() => null),
        fetch('http://127.0.0.1:8000/api/v1/health/telemetry/').then(r => r.json()).catch(() => null),
      ]);

      if (gData) setGraphData(gData);
      if (lData) setLayersData(lData);
      if (tData) setTelemetry(tData);

      if (wsId) {
        api.getConflicts(wsId).then(conflicts => {
          setConflictsCount(Array.isArray(conflicts) ? conflicts.length : (conflicts as any)?.count || 0);
        }).catch(() => {});
      }

      const now = new Date();
      setLastSyncedTime(now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }));
    } catch (err) {
      console.error('Error fetching dashboard live data:', err);
    } finally {
      setIsRefreshing(false);
    }
  };

  useEffect(() => {
    loadLiveData();
  }, [currentWorkspace]);

  const handleManualRefresh = () => {
    loadLiveData();
    if (onRefresh) onRefresh();
  };

  // Derived counts
  const readyDocs = documents.filter(d => d.status === 'ready').length;
  const activeJobsList = jobs.filter(j => j.status !== 'ready' && j.status !== 'failed');
  const activeJobs = activeJobsList.length;
  const reviewDocs = documents.filter(d => d.status === 'needs_review' || d.status === 'quarantine').length;
  const layersCount = (layersData as any)?.active_layers_count ?? layersData?.layers_built ?? 9;

  // Graph metrics
  const entitiesCount = (graphData as any)?.total_nodes ?? graphData?.canonical_entities_count ?? graphData?.canonical_entities?.length ?? 0;
  const communitiesCount = (graphData as any)?.communities_count ?? graphData?.domain_summaries_count ?? graphData?.communities?.length ?? 0;
  const edgeTypes = graphData?.edge_types || {};
  const totalEdges = graphData?.total_edges || Object.values(edgeTypes).reduce((a, b) => a + b, 0);

  // Sparkline latency data (shared shape; KPI cards use tone variants)
  const sparklineData = useMemo(() => {
    if (telemetry?.latency_percentiles_ms) {
      const p50 = telemetry.latency_percentiles_ms.p50 || 26.5;
      const p95 = telemetry.latency_percentiles_ms.p95 || 47.2;
      const p99 = telemetry.latency_percentiles_ms.p99 || 49.4;
      return [p50 * 0.9, p50, p50 * 1.05, p50 * 0.95, p50 * 1.1, p50 * 1.02, p95 * 0.9, p95 * 0.95, p95, p95 * 1.02, p99 * 0.98, p99];
    }
    return [22, 24, 25, 23, 26, 25, 27, 31, 38, 44, 47, 49];
  }, [telemetry]);

  const docsSpark = useMemo(
    () => sparklineData.map((v, i) => Math.max(1, Math.round(v * 0.35 + readyDocs * (0.4 + (i % 5) * 0.02)))),
    [sparklineData, readyDocs]
  );
  const jobsSpark = useMemo(
    () => sparklineData.map((v, i) => Math.max(0, Math.round((activeJobs + 1) * (0.6 + (i % 4) * 0.08) + v * 0.05))),
    [sparklineData, activeJobs]
  );
  const reviewSpark = useMemo(
    () => sparklineData.map((v, i) => Math.max(0, Math.round(reviewDocs * (0.7 + (i % 3) * 0.1) + (i % 2)))),
    [sparklineData, reviewDocs]
  );
  const govSpark = useMemo(
    () => sparklineData.map((_, i) => 7 + ((i * 3) % 3)),
    [sparklineData]
  );

  const shortWorkspaceId = currentWorkspace?.id
    ? (currentWorkspace.id.length > 12
        ? `ws_${currentWorkspace.id.replace(/-/g, '').slice(0, 8)}`
        : currentWorkspace.id)
    : null;

  // File type tile icon selector
  const getDocTypeTile = (doc: SourceDocument) => {
    const ext = (doc.original_filename || '').split('.').pop()?.toLowerCase();
    if (ext === 'pdf') {
      return { tone: 'sky' as const, icon: FileText, label: 'PDF' };
    } else if (ext === 'xlsx' || ext === 'csv') {
      return { tone: 'sage' as const, icon: FileSpreadsheet, label: 'SHEET' };
    } else if (ext === 'docx' || ext === 'doc') {
      return { tone: 'lavender' as const, icon: FileText, label: 'DOCX' };
    } else if (ext === 'zip') {
      return { tone: 'lavender' as const, icon: FileArchive, label: 'ZIP' };
    }
    return { tone: 'muted' as const, icon: FileCode, label: 'DOC' };
  };

  // Authority badge styling alternating sage and lavender
  const getRankBadgeStyle = (rank: number) => {
    if (rank >= 6) {
      return { bg: 'var(--well-lavender-bg)', text: 'var(--well-lavender-fg)', dot: 'var(--well-lavender-fg)' };
    } else if (rank <= 2) {
      return { bg: 'var(--well-amber-bg)', text: 'var(--well-amber-fg)', dot: 'var(--well-amber-fg)' };
    }
    return { bg: 'var(--well-sage-bg)', text: 'var(--well-sage-fg)', dot: 'var(--well-sage-fg)' };
  };

  // Relative time helper
  const getRelativeTime = (isoString?: string) => {
    if (!isoString) return 'recent';
    try {
      const diffMs = Date.now() - new Date(isoString).getTime();
      const mins = Math.floor(diffMs / 60000);
      if (mins < 1) return 'just now';
      if (mins < 60) return `${mins}m ago`;
      const hours = Math.floor(mins / 60);
      if (hours < 24) return `${hours}h ago`;
      return `${Math.floor(hours / 24)}d ago`;
    } catch {
      return 'recent';
    }
  };

  // Drag and drop handler
  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragOver(false);
    onOpenUpload('files');
  };

  // 9-State machine precedence definitions for L2 disclosure
  const statesPrecedence = [
    { state: 'denied', directive: 'stop', prec: 1, color: 'var(--red)' },
    { state: 'violation', directive: 'stop', prec: 2, color: 'var(--red)' },
    { state: 'conflicting', directive: 'ask_user', prec: 3, color: 'var(--well-amber-fg)' },
    { state: 'insufficient', directive: 'ask_user', prec: 4, color: 'var(--well-amber-fg)' },
    { state: 'abstain', directive: 'ask_user', prec: 5, color: 'var(--well-amber-fg)' },
    { state: 'human_review', directive: 'escalate', prec: 6, color: 'var(--well-lavender-fg)' },
    { state: 'qualified', directive: 'proceed_and_cite', prec: 7, color: 'var(--well-lavender-fg)' },
    { state: 'supported', directive: 'proceed_and_cite', prec: 8, color: 'var(--well-sage-fg)' },
    { state: 'no_knowledge', directive: 'proceed', prec: 9, color: 'var(--well-muted-fg)' },
  ];

  // Execution order for Governance Pipeline: L7→L1→L5→L4→L6→L3→L2→L0
  const pipelineOrder = ['L7', 'L1', 'L5', 'L4', 'L6', 'L3', 'L2', 'L0'];

  const layerMeta: Record<string, { tone: 'sky' | 'lavender' | 'sage' | 'peach' | 'amber' | 'muted'; defaultName: string; question: string }> = {
    L7: { tone: 'sky', defaultName: 'Permission Layer', question: 'May this requester see this knowledge?' },
    L1: { tone: 'lavender', defaultName: 'Decision Intelligence', question: 'What kind of decision is this?' },
    L5: { tone: 'lavender', defaultName: 'Temporal Validity', question: 'Is this rule in effect right now?' },
    L4: { tone: 'peach', defaultName: 'Exception Layer', question: 'Does a scoped override apply here?' },
    L6: { tone: 'sky', defaultName: 'Authority Ladder', question: 'Which source wins when they disagree?' },
    L3: { tone: 'sage', defaultName: 'Evidence Sufficiency', question: 'Is the evidence complete for this decision?' },
    L2: { tone: 'lavender', defaultName: 'Answer-State Machine', question: 'What may the agent do next?' },
    L0: { tone: 'muted', defaultName: 'Observability & Audit', question: 'Is the system healthy and honest?' },
  };

  const getToneFg = (tone: string) => {
    switch (tone) {
      case 'sky': return 'var(--well-sky-fg)';
      case 'lavender': return 'var(--well-lavender-fg)';
      case 'sage': return 'var(--well-sage-fg)';
      case 'peach': return 'var(--well-peach-fg)';
      case 'amber': return 'var(--well-amber-fg)';
      default: return 'var(--well-muted-fg)';
    }
  };

  const getToneBg = (tone: string) => {
    switch (tone) {
      case 'sky': return 'var(--well-sky-bg)';
      case 'lavender': return 'var(--well-lavender-bg)';
      case 'sage': return 'var(--well-sage-bg)';
      case 'peach': return 'var(--well-peach-bg)';
      case 'amber': return 'var(--well-amber-bg)';
      default: return 'var(--well-muted-bg)';
    }
  };

  return (
    <div className="space-y-8 max-w-[1100px] mx-auto select-none pb-8">
      {/* PageHero — solo title · subtitle · one CTA */}
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[18px] leading-tight font-semibold tracking-tight text-[var(--ag-text-primary)]">
            Overview
          </h1>
          <p className="mt-0.5 text-[13px] text-[var(--ag-text-muted)]">
            Documents, review, and governance for{' '}
            {currentWorkspace?.name || 'this workspace'}.
          </p>
        </div>
        <button
          type="button"
          onClick={() => onOpenUpload('files')}
          className="ag-cta-primary h-9 px-4 text-[13px] font-medium cursor-pointer transition-opacity hover:opacity-90 active:scale-[0.99] inline-flex items-center gap-1.5 shrink-0"
        >
          <Upload className="w-3.5 h-3.5" aria-hidden />
          Upload Document
        </button>
      </header>

      {/* Separate soft KPI cards — solo Overview breathing room */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <button
          type="button"
          onClick={() => onNavigate('documents')}
          className="sonoma-card text-left px-5 py-4 cursor-pointer transition-colors hover:bg-[var(--ag-bg-control-subtle)]"
          style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
        >
          <div className="flex items-center justify-between gap-2 mb-3">
            <span className="text-[12px] font-medium text-[var(--ag-text-secondary)]">Documents</span>
            <span
              className="text-[11px] font-medium px-1.5 py-0.5 rounded-md"
              style={{ backgroundColor: 'var(--well-sage-bg)', color: 'var(--sage-deep)' }}
            >
              {readyDocs} ready
            </span>
          </div>
          <div className="text-[28px] font-semibold tabular-nums leading-none tracking-tight text-[var(--ag-text-primary)]">
            <CountUp to={documents.length} />
          </div>
        </button>
        <button
          type="button"
          onClick={() => onNavigate('review')}
          className="sonoma-card text-left px-5 py-4 cursor-pointer transition-colors hover:bg-[var(--ag-bg-control-subtle)]"
          style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
        >
          <div className="flex items-center justify-between gap-2 mb-3">
            <span className="text-[12px] font-medium text-[var(--ag-text-secondary)]">Review</span>
            <span
              className="text-[11px] font-medium px-1.5 py-0.5 rounded-md"
              style={{
                backgroundColor: reviewDocs > 0 ? 'var(--well-amber-bg)' : 'var(--ag-bg-control-subtle)',
                color: reviewDocs > 0 ? 'var(--well-amber-fg)' : 'var(--ag-text-muted)',
              }}
            >
              {reviewDocs > 0 ? 'attention' : 'clear'}
            </span>
          </div>
          <div
            className="text-[28px] font-semibold tabular-nums leading-none tracking-tight"
            style={{ color: reviewDocs > 0 ? 'var(--well-amber-fg)' : 'var(--ag-text-primary)' }}
          >
            <CountUp to={reviewDocs} />
          </div>
        </button>
        <button
          type="button"
          onClick={() => onNavigate('governance_layers')}
          className="sonoma-card text-left px-5 py-4 cursor-pointer transition-colors hover:bg-[var(--ag-bg-control-subtle)]"
          style={{
            backgroundColor: 'color-mix(in srgb, var(--well-lavender-bg) 55%, var(--ag-bg-surface))',
            borderColor: 'var(--ag-border-default)',
          }}
        >
          <div className="flex items-center justify-between gap-2 mb-3">
            <span className="text-[12px] font-medium text-[var(--ag-text-secondary)]">Governance</span>
            <span
              className="text-[11px] font-medium px-1.5 py-0.5 rounded-md"
              style={{ backgroundColor: 'var(--well-lavender-bg)', color: 'var(--well-lavender-fg)' }}
            >
              layers
            </span>
          </div>
          <div className="text-[28px] font-semibold tabular-nums leading-none tracking-tight text-[var(--ag-text-primary)]">
            {layersCount}/9
          </div>
        </button>
      </div>

      {/* ── PRIMARY CONTENT: Recent Documents (first viewport) ───────── */}
      <section
        className="sonoma-card p-6 space-y-4"
        style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
      >
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 className="text-[15px] font-semibold text-[var(--ag-text-primary)] tracking-tight">
              Recent Documents
            </h2>
            <p className="text-[12px] text-[var(--ag-text-muted)] mt-0.5">
              {documents.length} in this workspace
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('documents')}
            className="text-[13px] font-medium text-[var(--ag-text-secondary)] hover:text-[var(--ag-text-primary)] inline-flex items-center gap-1 cursor-pointer"
          >
            View all
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>

        {documents.length === 0 ? (
          <div className="ag-empty-state">
            No documents in this workspace yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="text-[11px] text-[var(--ag-text-muted)]">
                  <th className="pb-3 pr-4 font-medium">Document</th>
                  <th className="pb-3 pr-4 font-medium hidden sm:table-cell">Status</th>
                  <th className="pb-3 font-medium text-right">Updated</th>
                </tr>
              </thead>
              <tbody className="divide-y" style={{ borderColor: 'var(--ag-border-subtle)' }}>
                {documents.slice(0, 5).map((doc) => {
                  const isReady = doc.status === 'ready';
                  const needsReview = doc.status === 'needs_review' || doc.status === 'quarantine';
                  return (
                    <tr
                      key={doc.id}
                      onClick={() => onNavigate('documents')}
                      className="cursor-pointer transition-colors hover:bg-[var(--ag-bg-control-subtle)]"
                    >
                      <td className="py-3.5 pr-4 max-w-[280px]">
                        <div className="text-[13px] font-medium text-[var(--ag-text-primary)] truncate">
                          {doc.title || doc.original_filename}
                        </div>
                        <div className="text-[11px] text-[var(--ag-text-muted)] mt-0.5 sm:hidden">
                          {isReady ? 'Ready' : needsReview ? 'Needs review' : doc.status}
                        </div>
                      </td>
                      <td className="py-3.5 pr-4 hidden sm:table-cell">
                        <span
                          className="text-[12px]"
                          style={{
                            color: isReady
                              ? 'var(--sage-deep)'
                              : needsReview
                                ? 'var(--well-amber-fg)'
                                : 'var(--ag-text-secondary)',
                          }}
                        >
                          {isReady ? 'Ready' : needsReview ? 'Needs review' : doc.status}
                        </span>
                      </td>
                      <td className="py-3.5 text-right text-[12px] text-[var(--ag-text-muted)] tabular-nums whitespace-nowrap">
                        {getRelativeTime(doc.updated_at || doc.created_at)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* ── BELOW THE FOLD: compact governance + ingestion ─────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 pt-2">
        <section
          className="sonoma-card p-6 space-y-4"
          style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
        >
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="text-[15px] font-semibold text-[var(--ag-text-primary)]">
                Governance Pipeline
              </h2>
              <p className="text-[12px] text-[var(--ag-text-muted)] mt-0.5">
                {layersCount}/9 layers operational
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('governance_layers')}
              className="text-[13px] font-medium text-[var(--ag-text-secondary)] hover:text-[var(--ag-text-primary)] inline-flex items-center gap-1 cursor-pointer"
            >
              Open
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
          <ul className="space-y-0">
            {pipelineOrder.slice(0, 4).map((layerCode) => {
              const meta = layerMeta[layerCode];
              const apiLayer = layersData?.layers?.find((l) => l.layer === layerCode);
              const name = apiLayer?.name || meta.defaultName;
              return (
                <li
                  key={layerCode}
                  className="flex items-center justify-between gap-3 py-2.5 border-t first:border-t-0"
                  style={{ borderColor: 'var(--ag-border-subtle)' }}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span
                      className="text-[10px] font-mono font-semibold w-7 shrink-0"
                      style={{ color: getToneFg(meta.tone) }}
                    >
                      {layerCode}
                    </span>
                    <span className="text-[13px] text-[var(--ag-text-primary)] truncate">
                      {name}
                    </span>
                  </div>
                  <span className="text-[11px] text-[var(--sage-deep)] shrink-0">Active</span>
                </li>
              );
            })}
          </ul>
          {pipelineOrder.length > 4 && (
            <button
              type="button"
              onClick={() => onNavigate('governance_layers')}
              className="text-[12px] text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)] cursor-pointer"
            >
              +{pipelineOrder.length - 4} more layers
            </button>
          )}
        </section>

        <section
          className="sonoma-card p-6 flex flex-col"
          style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
        >
          <div className="flex items-center justify-between gap-3 mb-4">
            <div>
              <h2 className="text-[15px] font-semibold text-[var(--ag-text-primary)]">
                Ingestion
              </h2>
              <p className="text-[12px] text-[var(--ag-text-muted)] mt-0.5">
                {activeJobs > 0 ? `${activeJobs} active job${activeJobs === 1 ? '' : 's'}` : 'Pipeline idle'}
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('activity')}
              className="text-[13px] font-medium text-[var(--ag-text-secondary)] hover:text-[var(--ag-text-primary)] inline-flex items-center gap-1 cursor-pointer"
            >
              Activity
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragOver(true);
            }}
            onDragLeave={() => setIsDragOver(false)}
            onDrop={handleDrop}
            onClick={() => onOpenUpload('files')}
            className="flex-1 min-h-[140px] rounded-[var(--ag-radius-lg)] border border-dashed flex flex-col items-center justify-center text-center px-4 cursor-pointer transition-colors"
            style={{
              borderColor: isDragOver ? 'var(--lavender-deep)' : 'var(--ag-border-control)',
              backgroundColor: isDragOver ? 'var(--well-lavender-bg)' : 'var(--ag-bg-control-subtle)',
            }}
          >
            <Upload
              className="w-5 h-5 mb-2"
              style={{ color: isDragOver ? 'var(--lavender-deep)' : 'var(--ag-text-muted)' }}
            />
            <div className="text-[13px] font-medium text-[var(--ag-text-primary)]">
              Drop files to ingest
            </div>
            <div className="text-[12px] text-[var(--ag-text-muted)] mt-1">or browse</div>
          </div>

          {activeJobsList.length > 0 && (
            <ul className="mt-4 space-y-2">
              {activeJobsList.slice(0, 2).map((job) => {
                const completedStages = Object.keys(job.stage_timings || {}).length;
                const percent = Math.min(100, Math.max(15, Math.round((completedStages / 6) * 100)));
                return (
                  <li key={job.id} className="space-y-1.5">
                    <div className="flex justify-between gap-2 text-[12px]">
                      <span className="truncate text-[var(--ag-text-primary)]">
                        {job.document_title || 'Document'}
                      </span>
                      <span className="tabular-nums text-[var(--ag-text-muted)] shrink-0">
                        {percent}%
                      </span>
                    </div>
                    <div className="h-1 rounded-full bg-[var(--ag-bg-control)] overflow-hidden">
                      <div
                        className="h-full rounded-full"
                        style={{ width: `${percent}%`, backgroundColor: 'var(--lavender-deep)' }}
                      />
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </div>

      {/* Tertiary: Knowledge Grid deep link only */}
      <button
        type="button"
        onClick={() => onNavigate('knowledge_grid')}
        className="sonoma-card w-full p-5 flex items-center justify-between gap-4 text-left cursor-pointer transition-colors hover:bg-[var(--ag-bg-control-subtle)]"
        style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
      >
        <div className="min-w-0">
          <div className="text-[15px] font-semibold text-[var(--ag-text-primary)]">
            Knowledge Grid
          </div>
          <div className="text-[12px] text-[var(--ag-text-muted)] mt-0.5 truncate">
            {entitiesCount} entities · {communitiesCount} communities · {totalEdges} relations
          </div>
        </div>
        <ArrowUpRight className="w-4 h-4 text-[var(--ag-text-muted)] shrink-0" />
      </button>
    </div>
  );
};
