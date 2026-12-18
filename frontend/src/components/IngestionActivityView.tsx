'use client';

import React, { useState, useEffect, useMemo } from 'react';
import {
  CheckCircle2,
  AlertCircle,
  RotateCw,
  ShieldAlert,
  ChevronDown,
  ChevronRight,
  ArrowUpRight,
  Undo2,
  X,
} from 'lucide-react';
import {
  IngestionJob,
  PipelineRun,
  RetrievalConfiguration,
  RetrievalMetrics,
  EndToEndEvaluationRun,
  EvaluationFailureRecord,
  api,
} from '@/lib/api';
import { ghostBtn, primaryBtn, secondaryBtn } from '@/components/settings/SettingsPrimitives';
import {
  formatDurationSeconds,
  getStageDisplayLabel,
  isActiveJobStatus,
  isTerminalJobStatus,
  resolveJobStageKey,
} from '@/lib/ingestionTracker';

interface IngestionActivityViewProps {
  jobs: IngestionJob[];
  workspaceId?: string;
  onRefresh: () => void;
}

const STAGES = [
  { id: 'run_1_ingestion', short: 'Ingest' },
  { id: 'run_2_quality', short: 'Quality' },
  { id: 'run_3_retrieval', short: 'Retrieval' },
  { id: 'run_4_decision', short: 'Decision' },
] as const;

type StageTone = 'ok' | 'run' | 'fail' | 'warn' | 'muted';

function stageTone(status?: string): StageTone {
  if (!status) return 'muted';
  if (['passed', 'ready', 'completed'].includes(status)) return 'ok';
  if (status === 'running') return 'run';
  if (['failed', 'quarantined'].includes(status)) return 'fail';
  if (['needs_review', 'improvement_proposed', 'blocked', 'blocked_missing_evaluation_dataset'].includes(status)) return 'warn';
  return 'muted';
}

function toneColor(tone: StageTone) {
  switch (tone) {
    case 'ok':
      return 'var(--success)';
    case 'run':
      return 'var(--brand-accent)';
    case 'fail':
      return 'var(--error)';
    case 'warn':
      return 'var(--warning)';
    default:
      return 'var(--ag-text-muted)';
  }
}

function jobStatusLabel(status: string) {
  switch (status) {
    case 'ready':
    case 'passed':
    case 'completed':
      return { label: 'Ready', tone: 'ok' as StageTone };
    case 'running':
    case 'extracting':
    case 'normalizing':
    case 'chunking':
    case 'embedding':
    case 'indexing':
      return { label: getStageDisplayLabel(status), tone: 'run' as StageTone };
    case 'queued':
      return { label: 'Queued', tone: 'warn' as StageTone };
    case 'cancelled':
      return { label: 'Cancelled', tone: 'muted' as StageTone };
    case 'failed':
    case 'quarantined':
      return { label: status === 'quarantined' ? 'Quarantined' : 'Failed', tone: 'fail' as StageTone };
    case 'needs_review':
    case 'improvement_proposed':
      return { label: 'Needs review', tone: 'warn' as StageTone };
    default:
      return { label: status.replace(/_/g, ' ') || 'Pending', tone: 'muted' as StageTone };
  }
}

function decisionLabel(decision?: string) {
  if (!decision) return null;
  return decision.replace(/_/g, ' ').toLowerCase();
}

function pct(n?: number) {
  return `${((n || 0) * 100).toFixed(1)}%`;
}

function getRunsMap(job: IngestionJob): Record<string, PipelineRun | any> {
  const runsMap: Record<string, PipelineRun | any> = {};
  if (job.pipeline_runs?.length) {
    for (const r of job.pipeline_runs) runsMap[r.stage] = r;
  } else if (job.pipeline_summary) {
    for (const [k, v] of Object.entries(job.pipeline_summary)) runsMap[k] = v;
  }
  return runsMap;
}

function jobHeadline(job: IngestionJob, runsMap: Record<string, any>) {
  const retrieval = runsMap['run_3_retrieval']?.diagnostics || {};
  if (job.status === 'failed') return job.error_message || 'Ingestion failed';
  if (job.status === 'quarantined') return 'Quarantined — promotion blocked';
  if (job.status === 'needs_review') return 'Waiting on review';
  if (job.status === 'running') return `Running ${job.current_stage?.replace(/_/g, ' ') || 'pipeline'}`;
  if (!retrieval.evaluation_dataset_available) return 'Indexed · evaluation blocked (no ground-truth dataset)';
  if (retrieval.candidate_optimization) return `Indexed · ${String(retrieval.candidate_optimization).replace(/_/g, ' ')}`;
  if (job.status === 'ready' || job.status === 'passed') return 'Indexed and verified';
  return job.status.replace(/_/g, ' ');
}

export const IngestionActivityView: React.FC<IngestionActivityViewProps> = ({
  jobs,
  workspaceId,
  onRefresh,
}) => {
  const [expandedJobId, setExpandedJobId] = useState<string | null>(null);
  const [activeConfig, setActiveConfig] = useState<RetrievalConfiguration | null>(null);
  const [activeBaseline, setActiveBaseline] = useState<EndToEndEvaluationRun | null>(null);
  const [isRunningOpt, setIsRunningOpt] = useState(false);
  const [isRunningEval, setIsRunningEval] = useState(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [promotingRunId, setPromotingRunId] = useState<string | null>(null);
  const [promotingBaselineRunId, setPromotingBaselineRunId] = useState<string | null>(null);
  const [rollingBack, setRollingBack] = useState(false);
  const [rollingBackBaseline, setRollingBackBaseline] = useState(false);
  const [viewingFailuresRunId, setViewingFailuresRunId] = useState<string | null>(null);
  const [failuresData, setFailuresData] = useState<Record<string, EvaluationFailureRecord[]> | null>(null);
  const [loadingFailures, setLoadingFailures] = useState(false);

  const loadActiveConfig = async () => {
    if (!workspaceId) return;
    try {
      const res = await api.getRetrievalConfigurations(workspaceId);
      if (res?.active_configuration) setActiveConfig(res.active_configuration);
    } catch (err) {
      console.warn('Could not load retrieval configurations:', err);
    }
  };

  const loadActiveBaseline = async () => {
    if (!workspaceId) return;
    try {
      const res = await api.getEvaluationBaseline(workspaceId);
      setActiveBaseline(res?.active_baseline || null);
    } catch (err) {
      console.warn('Could not load evaluation baseline:', err);
    }
  };

  useEffect(() => {
    loadActiveConfig();
    loadActiveBaseline();
  }, [workspaceId]);

  const counts = useMemo(() => {
    const ready = jobs.filter((j) => ['ready', 'passed', 'completed'].includes(j.status)).length;
    const running = jobs.filter((j) => isActiveJobStatus(j.status) || j.status === 'running').length;
    const blocked = jobs.filter((j) => ['failed', 'quarantined', 'needs_review', 'cancelled'].includes(j.status) || j.is_stalled || j.dispatch_status === 'dispatch_failed').length;
    return { ready, running, blocked };
  }, [jobs]);

  const handleRetry = async (jobId: string) => {
    try {
      await api.retryJob(jobId);
      setActionMessage('Retry dispatched for job ' + jobId.slice(0, 8) + '.');
      onRefresh();
    } catch (err: any) {
      setActionMessage(`Retry failed: ${err?.message || 'Unknown error'}`);
    }
  };

  const handleCancelJob = async (jobId: string) => {
    try {
      await api.cancelJob(jobId);
      setActionMessage('Cancellation requested for job ' + jobId.slice(0, 8) + '.');
      onRefresh();
    } catch (err: any) {
      setActionMessage(`Cancel failed: ${err?.message || 'Unknown error'}`);
    }
  };

  const handleRecoverStalled = async () => {
    if (!workspaceId) return;
    try {
      const res = await api.recoverStalledJobs(workspaceId);
      setActionMessage(`Stalled recovery: ${res.recovered_count} recovered, ${res.exhausted_count} exhausted.`);
      onRefresh();
    } catch (err: any) {
      setActionMessage(`Stalled recovery failed: ${err?.message || 'Unknown error'}`);
    }
  };

  const handleTriggerOptimization = async () => {
    if (!workspaceId) return;
    setIsRunningOpt(true);
    setActionMessage(null);
    try {
      const res = await api.runRetrievalOptimization(workspaceId);
      setActionMessage(`Benchmark finished: ${res.decision} (${res.eval_cases_count} cases).`);
      await loadActiveConfig();
      onRefresh();
    } catch (err: any) {
      setActionMessage(`Benchmark failed: ${err.message || 'Unknown error'}`);
    } finally {
      setIsRunningOpt(false);
    }
  };

  const handlePromote = async (optRunId: string) => {
    setPromotingRunId(optRunId);
    setActionMessage(null);
    try {
      const res = await api.promoteRetrievalConfiguration(optRunId);
      setActionMessage(res.message || 'Configuration promoted to production.');
      await loadActiveConfig();
      onRefresh();
    } catch (err: any) {
      setActionMessage(`Promotion failed: ${err.message || 'Unknown error'}`);
    } finally {
      setPromotingRunId(null);
    }
  };

  const handleRollback = async () => {
    if (!workspaceId) return;
    setRollingBack(true);
    setActionMessage(null);
    try {
      const res = await api.rollbackRetrievalConfiguration(workspaceId);
      setActionMessage(res.message || 'Configuration rolled back.');
      await loadActiveConfig();
      onRefresh();
    } catch (err: any) {
      setActionMessage(`Rollback failed: ${err.message || 'Unknown error'}`);
    } finally {
      setRollingBack(false);
    }
  };

  const handleTriggerEvaluation = async () => {
    if (!workspaceId) return;
    setIsRunningEval(true);
    setActionMessage(null);
    try {
      const res = await api.runEvaluation(workspaceId);
      setActionMessage(`Evaluation finished: ${res.decision} (${res.eval_cases_passed}/${res.eval_cases_total} passed).`);
      await loadActiveBaseline();
      onRefresh();
    } catch (err: any) {
      setActionMessage(`Evaluation failed: ${err.message || 'Unknown error'}`);
    } finally {
      setIsRunningEval(false);
    }
  };

  const handlePromoteBaseline = async (runId: string) => {
    setPromotingBaselineRunId(runId);
    setActionMessage(null);
    try {
      const res = await api.promoteEvaluationBaseline(runId);
      setActionMessage(res.message || 'Promoted to production baseline.');
      await loadActiveBaseline();
      onRefresh();
    } catch (err: any) {
      setActionMessage(`Baseline promotion failed: ${err.message || 'Unknown error'}`);
    } finally {
      setPromotingBaselineRunId(null);
    }
  };

  const handleRollbackBaseline = async () => {
    if (!workspaceId) return;
    setRollingBackBaseline(true);
    setActionMessage(null);
    try {
      const res = await api.rollbackEvaluationBaseline(workspaceId);
      setActionMessage(res.message || 'Baseline rolled back.');
      await loadActiveBaseline();
      onRefresh();
    } catch (err: any) {
      setActionMessage(`Baseline rollback failed: ${err.message || 'Unknown error'}`);
    } finally {
      setRollingBackBaseline(false);
    }
  };

  const handleViewFailures = async (runId: string) => {
    setViewingFailuresRunId(runId);
    setLoadingFailures(true);
    try {
      const res = await api.getEvaluationFailures(runId);
      setFailuresData(res.grouped_by_root_cause || {});
    } catch (err) {
      console.warn('Could not load failure records:', err);
      setFailuresData({});
    } finally {
      setLoadingFailures(false);
    }
  };

  return (
    <div className="space-y-5 pb-8">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-[18px] font-semibold tracking-tight text-[var(--ag-text-primary)]">Ingestion activity</h1>
          <p className="mt-0.5 text-[13px] text-[var(--ag-text-muted)]">
            {jobs.length} job{jobs.length === 1 ? '' : 's'}
            {counts.ready ? ` · ${counts.ready} ready` : ''}
            {counts.running ? ` · ${counts.running} running` : ''}
            {counts.blocked ? ` · ${counts.blocked} need attention` : ''}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {workspaceId && (
            <>
              <button type="button" onClick={handleTriggerOptimization} disabled={isRunningOpt} className={secondaryBtn}>
                {isRunningOpt ? 'Running benchmark…' : 'Run benchmark'}
              </button>
              <button type="button" onClick={handleTriggerEvaluation} disabled={isRunningEval} className={secondaryBtn}>
                {isRunningEval ? 'Running evaluation…' : 'Run evaluation'}
              </button>
            </>
          )}
          {workspaceId && jobs.some((j) => j.is_stalled) && (
            <button type="button" onClick={handleRecoverStalled} className={secondaryBtn}>
              <AlertCircle className="h-3.5 w-3.5" />
              Recover stalled
            </button>
          )}
          <button type="button" onClick={onRefresh} className={ghostBtn}>
            <RotateCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
      </header>

      {actionMessage && (
        <div
          role="status"
          className="flex items-start gap-2 rounded-[var(--ag-radius-lg)] px-3.5 py-2.5 text-[13px]"
          style={{
            backgroundColor: /fail/i.test(actionMessage) ? 'var(--error-bg)' : 'var(--success-bg)',
            color: /fail/i.test(actionMessage) ? 'var(--error)' : 'var(--success)',
          }}
        >
          <span className="min-w-0 flex-1">{actionMessage}</span>
          <button type="button" onClick={() => setActionMessage(null)} className="cursor-pointer opacity-70 hover:opacity-100" aria-label="Dismiss">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Production strip — one card, two rows */}
      <section
        className="overflow-hidden rounded-[var(--ag-radius-xl)] border"
        style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
      >
        <div className="grid gap-0 divide-y divide-[var(--ag-border-subtle)] md:grid-cols-2 md:divide-x md:divide-y-0">
          <div className="flex items-start justify-between gap-3 px-4 py-3.5">
            <div className="min-w-0">
              <div className="text-[12px] font-medium text-[var(--ag-text-muted)]">Retrieval config</div>
              {activeConfig ? (
                <>
                  <div className="mt-0.5 truncate text-[13px] font-medium text-[var(--ag-text-primary)]">
                    {activeConfig.name} · v{activeConfig.version}
                  </div>
                  <p className="mt-1 text-[12px] text-[var(--ag-text-secondary)]">
                    limit {activeConfig.limit} · rrf {activeConfig.rrf_k} · score {activeConfig.min_relevance_threshold} ·{' '}
                    {activeConfig.context_budget_tokens} tokens
                    {activeConfig.enable_graph_expansion ? ' · graph on' : ''}
                  </p>
                </>
              ) : (
                <p className="mt-0.5 text-[13px] text-[var(--ag-text-muted)]">No active configuration</p>
              )}
            </div>
            {activeConfig && activeConfig.version > 1 && (
              <button type="button" onClick={handleRollback} disabled={rollingBack} className={`${ghostBtn} shrink-0`}>
                <Undo2 className="h-3.5 w-3.5" />
                {rollingBack ? 'Reverting…' : 'Rollback'}
              </button>
            )}
          </div>

          <div className="flex items-start justify-between gap-3 px-4 py-3.5">
            <div className="min-w-0">
              <div className="text-[12px] font-medium text-[var(--ag-text-muted)]">Evaluation baseline</div>
              {activeBaseline ? (
                <>
                  <div className="mt-0.5 text-[13px] font-medium capitalize text-[var(--ag-text-primary)]">
                    {decisionLabel(activeBaseline.decision)}
                  </div>
                  <p className="mt-1 text-[12px] text-[var(--ag-text-secondary)]">
                    precision {pct(activeBaseline.retrieval_metrics?.precision_k)} · recall{' '}
                    {pct(activeBaseline.retrieval_metrics?.recall_k)} · grounding{' '}
                    {pct(activeBaseline.answer_metrics?.factual_correctness)}
                  </p>
                </>
              ) : (
                <p className="mt-0.5 text-[13px] text-[var(--ag-text-muted)]">None promoted yet</p>
              )}
            </div>
            {activeBaseline && (
              <button type="button" onClick={handleRollbackBaseline} disabled={rollingBackBaseline} className={`${ghostBtn} shrink-0`}>
                <Undo2 className="h-3.5 w-3.5" />
                {rollingBackBaseline ? 'Reverting…' : 'Rollback'}
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Job list */}
      {jobs.length === 0 ? (
        <div className="rounded-[var(--ag-radius-xl)] border px-5 py-12 text-center text-[13px] text-[var(--ag-text-muted)]" style={{ borderColor: 'var(--ag-border-default)', backgroundColor: 'var(--ag-bg-surface)' }}>
          No jobs yet. Upload a document to start ingestion.
        </div>
      ) : (
        <ul
          className="divide-y overflow-hidden rounded-[var(--ag-radius-xl)] border"
          style={{ borderColor: 'var(--ag-border-default)', backgroundColor: 'var(--ag-bg-surface)' }}
        >
          {jobs.map((job) => {
            const isExpanded = expandedJobId === job.id;
            const isFailed = job.status === 'failed' || job.dispatch_status === 'dispatch_failed';
            const isStalled = Boolean(job.is_stalled);
            const isTerminal = isTerminalJobStatus(job.status);
            const isActive = isActiveJobStatus(job.status) || job.status === 'running';
            const stageKey = resolveJobStageKey(job);
            const isDone = job.status === 'ready' || job.status === 'passed' || job.status === 'completed';
            const runsMap = getRunsMap(job);
            const status = jobStatusLabel(job.status);
            const headline = jobHeadline(job, runsMap);
            const qRefine = runsMap['run_2_quality']?.diagnostics || {};
            const qRetriev = runsMap['run_3_retrieval']?.diagnostics || {};
            const qDecision = runsMap['run_4_decision']?.diagnostics || {};
            const baselineM: RetrievalMetrics | undefined = qRetriev.baseline_metrics;
            const candidateM: RetrievalMetrics | undefined = qRetriev.candidate_metrics;
            const categoryBreakdown = qRetriev.category_breakdown || {};
            const proposedConfigId = qRetriev.proposed_config_id;
            const optRunId = qRetriev.optimization_run_id;
            const canPromote = qRetriev.optimization_status === 'improvement_proposed' && proposedConfigId && optRunId;

            return (
              <li key={job.id} style={{ borderColor: 'var(--ag-border-subtle)' }}>
                <div className="flex items-start gap-3 px-4 py-3.5">
                  <button
                    type="button"
                    onClick={() => setExpandedJobId(isExpanded ? null : job.id)}
                    className="mt-0.5 cursor-pointer rounded p-0.5 text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
                    aria-expanded={isExpanded}
                    aria-label={isExpanded ? 'Collapse job details' : 'Expand job details'}
                  >
                    {isExpanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                  </button>

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <button
                        type="button"
                        onClick={() => setExpandedJobId(isExpanded ? null : job.id)}
                        className="cursor-pointer truncate text-left text-[13px] font-medium text-[var(--ag-text-primary)] hover:underline"
                      >
                        {job.document_title}
                      </button>
                      <span className="text-[12px] capitalize" style={{ color: toneColor(status.tone) }}>
                        {status.label}
                      </span>
                    </div>
                    <p className="mt-0.5 truncate text-[12px] text-[var(--ag-text-muted)]">
                      {headline}
                      {' · '}
                      {getStageDisplayLabel(stageKey)}
                      {job.elapsed_seconds != null ? ` · ${formatDurationSeconds(job.elapsed_seconds)}` : ''}
                      {isStalled ? ' · stalled' : ''}
                    </p>

                    {/* Compact stage strip — one visual that earns its space */}
                    <div className="mt-2.5 flex flex-wrap items-center gap-1.5" role="list" aria-label="Pipeline stages">
                      {STAGES.map((st, i) => {
                        const run = runsMap[st.id];
                        let stStatus = run?.status as string | undefined;
                        if (!stStatus) stStatus = isDone ? 'passed' : 'pending';
                        const tone = stageTone(stStatus);
                        return (
                          <React.Fragment key={st.id}>
                            {i > 0 && <span className="text-[10px] text-[var(--ag-text-muted)]" aria-hidden>→</span>}
                            <span
                              role="listitem"
                              title={`${st.short}: ${stStatus}`}
                              className="inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-[11px]"
                              style={{ backgroundColor: 'var(--ag-bg-control-subtle)', color: toneColor(tone) }}
                            >
                              <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: toneColor(tone) }} />
                              {st.short}
                              {run?.duration_ms != null && (
                                <span className="tabular-nums text-[var(--ag-text-muted)]">{run.duration_ms}ms</span>
                              )}
                            </span>
                          </React.Fragment>
                        );
                      })}
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-1.5 pt-0.5">
                    {isActive && !isTerminal && (
                      <button type="button" onClick={() => handleCancelJob(job.id)} className={ghostBtn}>
                        Cancel
                      </button>
                    )}
                    {(isFailed || isStalled || job.status === 'cancelled') && (
                      <button type="button" onClick={() => handleRetry(job.id)} className={secondaryBtn}>
                        Retry
                      </button>
                    )}
                    <span className="hidden text-[11px] tabular-nums text-[var(--ag-text-muted)] sm:inline">
                      {job.document_type?.toUpperCase()} · try {job.attempt_count}
                    </span>
                  </div>
                </div>

                {isExpanded && (
                  <div className="space-y-4 border-t px-4 py-4" style={{ borderColor: 'var(--ag-border-subtle)', backgroundColor: 'var(--ag-bg-control-subtle)' }}>
                    <dl className="grid gap-3 text-[12.5px] sm:grid-cols-2 lg:grid-cols-4">
                      <div>
                        <dt className="text-[var(--ag-text-muted)]">Quality</dt>
                        <dd className="mt-0.5 text-[var(--ag-text-primary)]">
                          OCR {(job.ocr_confidence ?? 1).toFixed(2)} · {qRefine.embeddings_reused || 0} reused ·{' '}
                          {qRefine.embeddings_regenerated || 0} fresh
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[var(--ag-text-muted)]">Retrieval</dt>
                        <dd className="mt-0.5 text-[var(--ag-text-primary)]">
                          {qRetriev.evaluation_dataset_available
                            ? `${qRetriev.eval_cases_count || 0} cases · ${String(qRetriev.decision || 'retained').replace(/_/g, ' ')}`
                            : 'No ground-truth dataset'}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[var(--ag-text-muted)]">Decision</dt>
                        <dd className="mt-0.5 text-[var(--ag-text-primary)]">
                          {String(qDecision.decision || job.status).replace(/_/g, ' ')}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[var(--ag-text-muted)]">Job</dt>
                        <dd className="mt-0.5 truncate font-mono text-[11px] text-[var(--ag-text-secondary)]" title={job.id}>
                          {job.id}
                        </dd>
                      </div>
                    </dl>

                    {job.error_message && (
                      <p className="rounded-[var(--ag-radius-md)] px-3 py-2 text-[12.5px]" style={{ backgroundColor: 'var(--error-bg)', color: 'var(--error)' }}>
                        {job.error_message}
                      </p>
                    )}

                    {baselineM && typeof baselineM.precision_k === 'number' && (
                      <div className="overflow-hidden rounded-[var(--ag-radius-lg)] border" style={{ borderColor: 'var(--ag-border-default)', backgroundColor: 'var(--ag-bg-surface)' }}>
                        <div className="flex flex-wrap items-center justify-between gap-2 border-b px-3 py-2" style={{ borderColor: 'var(--ag-border-subtle)' }}>
                          <span className="text-[12.5px] font-medium text-[var(--ag-text-primary)]">Retrieval comparison</span>
                          {canPromote && (
                            <button type="button" onClick={() => handlePromote(optRunId)} disabled={promotingRunId === optRunId} className={primaryBtn}>
                              <ArrowUpRight className="h-3.5 w-3.5" />
                              {promotingRunId === optRunId ? 'Promoting…' : 'Promote config'}
                            </button>
                          )}
                        </div>
                        <table className="w-full text-left text-[12px]">
                          <thead>
                            <tr className="border-b text-[var(--ag-text-muted)]" style={{ borderColor: 'var(--ag-border-subtle)' }}>
                              <th className="px-3 py-2 font-medium">Metric</th>
                              <th className="px-3 py-2 font-medium">Baseline</th>
                              <th className="px-3 py-2 font-medium">Candidate</th>
                              <th className="px-3 py-2 font-medium">Delta</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y text-[var(--ag-text-secondary)]" style={{ borderColor: 'var(--ag-border-subtle)' }}>
                            {(
                              [
                                ['Precision@K', baselineM.precision_k, candidateM?.precision_k, true],
                                ['Recall@K', baselineM.recall_k, candidateM?.recall_k, true],
                                ['MRR', baselineM.mrr, candidateM?.mrr, false],
                                ['nDCG@K', baselineM.ndcg_k, candidateM?.ndcg_k, false],
                                ['Latency (ms)', baselineM.avg_latency_ms, candidateM?.avg_latency_ms, false, true],
                              ] as [string, number | undefined, number | undefined, boolean, boolean?][]
                            ).map(([label, base, cand, isPct, lowerBetter]) => {
                              if (typeof base !== 'number') return null;
                              const delta = typeof cand === 'number' ? cand - base : null;
                              const good = delta == null ? null : lowerBetter ? delta <= 0 : delta >= 0;
                              const fmt = (n: number) => (isPct ? pct(n) : n.toFixed(lowerBetter ? 0 : 3));
                              return (
                                <tr key={label}>
                                  <td className="px-3 py-1.5">{label}</td>
                                  <td className="px-3 py-1.5 tabular-nums">{fmt(base)}</td>
                                  <td className="px-3 py-1.5 tabular-nums text-[var(--ag-text-primary)]">
                                    {typeof cand === 'number' ? fmt(cand) : '—'}
                                  </td>
                                  <td
                                    className="px-3 py-1.5 tabular-nums"
                                    style={{ color: good == null ? 'var(--ag-text-muted)' : good ? 'var(--success)' : 'var(--error)' }}
                                  >
                                    {delta == null
                                      ? '—'
                                      : `${delta > 0 && !lowerBetter ? '+' : ''}${isPct ? (delta * 100).toFixed(1) + '%' : delta.toFixed(lowerBetter ? 0 : 3)}`}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                        {Object.keys(categoryBreakdown).length > 0 && (
                          <p className="border-t px-3 py-2 text-[12px] text-[var(--ag-text-muted)]" style={{ borderColor: 'var(--ag-border-subtle)' }}>
                            By category:{' '}
                            {Object.entries(categoryBreakdown)
                              .map(([k, v]: [string, any]) => `${k.replace(/_/g, ' ')} ${v.passed}/${v.total}`)
                              .join(' · ')}
                          </p>
                        )}
                      </div>
                    )}

                    {(() => {
                      const totalCases = Number(qDecision.eval_cases_total || 0);
                      const hasRealEval =
                        Boolean(qDecision.e2e_evaluation_run_id) &&
                        (totalCases > 0 ||
                          qDecision.regressions_detected?.length > 0 ||
                          qDecision.proposed_actions?.length > 0 ||
                          ['PASS', 'IMPROVEMENT_DEMONSTRATED', 'REGRESSION_DETECTED', 'FAILED'].includes(qDecision.e2e_decision));
                      if (!hasRealEval) {
                        return !qRetriev.evaluation_dataset_available && isDone ? (
                          <p className="flex items-start gap-1.5 text-[12.5px] text-[var(--ag-text-muted)]">
                            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                            No gold benchmark for this document — production retrieval settings were left unchanged.
                          </p>
                        ) : null;
                      }
                      return (
                        <div className="space-y-3 rounded-[var(--ag-radius-lg)] border p-3" style={{ borderColor: 'var(--ag-border-default)', backgroundColor: 'var(--ag-bg-surface)' }}>
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <div className="text-[12.5px] font-medium capitalize text-[var(--ag-text-primary)]">
                                Final evaluation · {decisionLabel(qDecision.e2e_decision || qDecision.decision)}
                              </div>
                              <p className="mt-0.5 text-[12px] text-[var(--ag-text-muted)]">
                                {qDecision.eval_cases_passed || 0}/{totalCases} cases · precision{' '}
                                {pct(qDecision.retrieval_metrics?.precision_k)} · grounding{' '}
                                {pct(qDecision.answer_metrics?.factual_correctness)} · citations{' '}
                                {pct(qDecision.answer_metrics?.citation_accuracy)}
                              </p>
                            </div>
                            <div className="flex flex-wrap gap-2">
                              <button type="button" onClick={() => handleViewFailures(qDecision.e2e_evaluation_run_id)} className={ghostBtn}>
                                View failures
                              </button>
                              {(qDecision.e2e_decision === 'IMPROVEMENT_DEMONSTRATED' || qDecision.e2e_decision === 'PASS') && (
                                <button
                                  type="button"
                                  onClick={() => handlePromoteBaseline(qDecision.e2e_evaluation_run_id)}
                                  disabled={promotingBaselineRunId === qDecision.e2e_evaluation_run_id}
                                  className={primaryBtn}
                                >
                                  <ArrowUpRight className="h-3.5 w-3.5" />
                                  {promotingBaselineRunId === qDecision.e2e_evaluation_run_id ? 'Promoting…' : 'Promote baseline'}
                                </button>
                              )}
                            </div>
                          </div>

                          {qDecision.regressions_detected?.length > 0 ? (
                            <ul className="space-y-1 text-[12.5px]" style={{ color: 'var(--error)' }}>
                              {qDecision.regressions_detected.map((r: any, idx: number) => (
                                <li key={idx}>
                                  <ShieldAlert className="mr-1 inline h-3.5 w-3.5" />
                                  {r.metric} regressed {(r.regression * 100).toFixed(1)}% (max {(r.max_allowed_regression * 100).toFixed(1)}%)
                                </li>
                              ))}
                            </ul>
                          ) : (
                            <p className="flex items-center gap-1.5 text-[12.5px] text-[var(--ag-text-muted)]">
                              <CheckCircle2 className="h-3.5 w-3.5 text-[var(--success)]" />
                              {qDecision.decision_notes || 'No regressions detected.'}
                            </p>
                          )}

                          {qDecision.proposed_actions?.length > 0 && (
                            <ul className="list-inside list-disc text-[12.5px] text-[var(--ag-text-secondary)]">
                              {qDecision.proposed_actions.map((act: string, idx: number) => (
                                <li key={idx}>{act}</li>
                              ))}
                            </ul>
                          )}
                        </div>
                      );
                    })()}

                    {qRefine.issues_detected?.length > 0 && (
                      <p className="text-[12.5px] text-[var(--warning)]">Quality notes: {qRefine.issues_detected.join(' · ')}</p>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}

      {/* Failures modal */}
      {viewingFailuresRunId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div
            className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-[var(--ag-radius-xl)] border"
            style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
            role="dialog"
            aria-labelledby="failures-title"
          >
            <div className="flex items-center justify-between border-b px-4 py-3" style={{ borderColor: 'var(--ag-border-subtle)' }}>
              <div>
                <h3 id="failures-title" className="text-[14px] font-semibold text-[var(--ag-text-primary)]">
                  Failure diagnostics
                </h3>
                <p className="font-mono text-[11px] text-[var(--ag-text-muted)]">{viewingFailuresRunId}</p>
              </div>
              <button
                type="button"
                className={ghostBtn}
                onClick={() => {
                  setViewingFailuresRunId(null);
                  setFailuresData(null);
                }}
                aria-label="Close"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 space-y-3 overflow-y-auto p-4 text-[13px]">
              {loadingFailures ? (
                <p className="py-10 text-center text-[var(--ag-text-muted)]">Loading…</p>
              ) : !failuresData || Object.keys(failuresData).length === 0 ? (
                <p className="py-10 text-center text-[var(--ag-text-muted)]">No failure records for this run.</p>
              ) : (
                Object.entries(failuresData).map(([group, records]) => (
                  <div key={group} className="rounded-[var(--ag-radius-lg)] border p-3" style={{ borderColor: 'var(--ag-border-default)' }}>
                    <div className="mb-2 flex items-center justify-between text-[12.5px]">
                      <span className="font-medium capitalize text-[var(--ag-text-primary)]">{group.replace(/_/g, ' ')}</span>
                      <span className="text-[var(--ag-text-muted)]">
                        {records.length} case{records.length === 1 ? '' : 's'}
                      </span>
                    </div>
                    <ul className="space-y-2">
                      {records.map((rec) => (
                        <li key={rec.id} className="rounded-md bg-[var(--ag-bg-control-subtle)] px-3 py-2 text-[12px]">
                          <div className="font-medium text-[var(--ag-text-primary)]">
                            {rec.case_id} · {rec.category}
                          </div>
                          <p className="mt-1 text-[var(--ag-text-secondary)]">“{rec.query}”</p>
                          <p className="mt-1" style={{ color: 'var(--error)' }}>
                            {rec.failure_detail}
                          </p>
                          {rec.proposed_remedy && <p className="mt-1 text-[var(--ag-text-muted)]">Remedy: {rec.proposed_remedy}</p>}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))
              )}
            </div>
            <div className="flex justify-end border-t px-4 py-3" style={{ borderColor: 'var(--ag-border-subtle)' }}>
              <button
                type="button"
                className={secondaryBtn}
                onClick={() => {
                  setViewingFailuresRunId(null);
                  setFailuresData(null);
                }}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
