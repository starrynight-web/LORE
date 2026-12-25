'use client';

import React from 'react';
import {
  AlertCircle,
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock,
  RefreshCw,
  ShieldAlert,
  X,
  XCircle,
} from 'lucide-react';
import { IngestionJob } from '@/lib/api';
import {
  PIPELINE_STAGE_SEQUENCE,
  TrackedUploadRecord,
  formatDurationSeconds,
  getStageDisplayLabel,
  isActiveJobStatus,
  isTerminalJobStatus,
  resolveJobStageKey,
} from '@/lib/ingestionTracker';

interface TrackedIngestionListProps {
  records: TrackedUploadRecord[];
  jobsById: Record<string, IngestionJob>;
  onRetryJob: (jobId: string) => void;
  onCancelJob: (jobId: string) => void;
  onDismissRecord?: (jobIdOrId: string) => void;
  busyJobIds?: Record<string, boolean>;
}

export const TrackedIngestionList: React.FC<TrackedIngestionListProps> = ({
  records,
  jobsById,
  onRetryJob,
  onCancelJob,
  onDismissRecord,
  busyJobIds = {},
}) => {
  if (!records.length) return null;

  return (
    <div className="space-y-2.5">
      <div className="flex items-center justify-between text-xs font-semibold text-[var(--ag-text-secondary)] px-1">
        <span>Tracked Background Ingestion Jobs ({records.length})</span>
        <span className="text-[10px] font-mono text-[var(--ag-text-muted)]">
          Persisted across modal close
        </span>
      </div>

      <div className="space-y-2.5 max-h-72 overflow-y-auto pr-0.5">
        {records.map((rec) => {
          const liveJob = rec.jobId ? jobsById[rec.jobId] : undefined;
          const stageKey = resolveJobStageKey(liveJob, rec.dispatchStatus === 'dispatch_failed' ? 'dispatch_failed' : 'accepted');
          const status = liveJob?.status || (rec.dispatchStatus === 'dispatch_failed' ? 'queued' : 'queued');
          const isStalled = Boolean(liveJob?.is_stalled) || rec.dispatchStatus === 'dispatch_failed';
          const isTerminal = isTerminalJobStatus(status);
          const isActive = isActiveJobStatus(status) && !isStalled;
          const isFailed = status === 'failed' || rec.dispatchStatus === 'dispatch_failed';
          const isCancelled = status === 'cancelled';
          const isReady = status === 'ready';
          const isNeedsReview = status === 'needs_review' || status === 'quarantined';
          const isBusy = Boolean(busyJobIds[rec.jobId]);

          const traceId = liveJob?.trace_id || rec.traceId || '—';
          const elapsedSec = liveJob?.elapsed_seconds;
          const hbAgeSec = liveJob?.heartbeat_age_seconds;
          const attemptCount = liveJob?.attempt_count ?? 1;
          const processedPages = liveJob?.processed_pages ?? 0;
          const totalPages = liveJob?.total_pages ?? 0;
          const errMsg = liveJob?.error_message || rec.dispatchError || '';

          const currentSeqIdx = PIPELINE_STAGE_SEQUENCE.findIndex((s) => s.key === stageKey);

          return (
            <div
              key={rec.jobId || rec.id}
              className="p-3 rounded-xl border space-y-2 text-xs"
              style={{
                backgroundColor: 'var(--ag-bg-surface)',
                borderColor: isStalled
                  ? 'var(--ag-status-warning-fg)'
                  : isFailed
                  ? 'var(--ag-status-error-fg)'
                  : isReady
                  ? 'var(--ag-status-success-fg)'
                  : 'var(--ag-border-default)',
              }}
            >
              {/* Title & status pill */}
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="font-bold text-[var(--ag-text-primary)] truncate" title={rec.filename}>
                    {rec.title || rec.filename}
                  </div>
                  <div className="text-[10px] font-mono text-[var(--ag-text-muted)] flex flex-wrap gap-x-2 gap-y-0.5 mt-0.5">
                    <span>Doc: {rec.docId.slice(0, 8)}</span>
                    {rec.jobId && <span>Job: {rec.jobId.slice(0, 8)}</span>}
                    <span>Trace: {traceId}</span>
                    <span>Retries: {Math.max(0, attemptCount - 1)}</span>
                  </div>
                </div>

                <div className="flex items-center gap-1.5 flex-shrink-0">
                  {isReady && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)] border border-[var(--ag-border-default)]">
                      <CheckCircle2 className="w-3 h-3" />
                      <span>Ready</span>
                    </span>
                  )}
                  {isFailed && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)] border border-[var(--ag-border-default)]">
                      <XCircle className="w-3 h-3" />
                      <span>{rec.dispatchStatus === 'dispatch_failed' && !liveJob?.started_at ? 'Dispatch Failed' : 'Failed'}</span>
                    </span>
                  )}
                  {isCancelled && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-[var(--ag-bg-control-subtle)] text-[var(--ag-text-muted)] border border-[var(--ag-border-default)]">
                      <Ban className="w-3 h-3" />
                      <span>Cancelled</span>
                    </span>
                  )}
                  {isNeedsReview && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)] border border-[var(--ag-border-default)]">
                      <ShieldAlert className="w-3 h-3" />
                      <span>{status === 'quarantined' ? 'Quarantined' : 'Needs Review'}</span>
                    </span>
                  )}
                  {isStalled && !isTerminal && !isFailed && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)] border border-[var(--ag-border-default)]">
                      <AlertTriangle className="w-3 h-3" />
                      <span>Stalled</span>
                    </span>
                  )}
                  {isActive && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-[var(--ag-bg-selection)] text-[var(--ag-text-link)] border border-[var(--ag-border-default)]">
                      <Clock className="w-3 h-3 animate-spin" />
                      <span>{getStageDisplayLabel(stageKey)}</span>
                    </span>
                  )}
                  {onDismissRecord && isTerminal && (
                    <button
                      type="button"
                      onClick={() => onDismissRecord(rec.jobId || rec.id)}
                      className="p-0.5 rounded hover:bg-[var(--ag-bg-control-subtle)] text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)] cursor-pointer"
                      title="Dismiss from tracker"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>

              {/* Stage-based progress bar (truthful discrete stages, never fabricated percentages) */}
              <div className="flex flex-wrap gap-1">
                {PIPELINE_STAGE_SEQUENCE.map((st, idx) => {
                  const isDoneStep =
                    isReady ||
                    (currentSeqIdx >= 0 && idx < currentSeqIdx);
                  const isCurrentStep = !isTerminal && !isFailed && idx === currentSeqIdx;
                  return (
                    <span
                      key={st.key}
                      className={`px-1.5 py-0.5 rounded text-[9px] font-mono border ${
                        isDoneStep
                          ? 'bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)] border-[var(--ag-border-default)]'
                          : isCurrentStep
                          ? isStalled
                            ? 'bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)] border-[var(--ag-status-warning-fg)] font-bold'
                            : 'bg-[var(--ag-bg-selection)] text-[var(--ag-text-link)] border-[var(--ag-text-link)] font-bold'
                          : 'bg-[var(--ag-bg-control-subtle)] text-[var(--ag-text-muted)] border-[var(--ag-border-default)] opacity-60'
                      }`}
                    >
                      {st.label}
                    </span>
                  );
                })}
              </div>

              {/* Live telemetry row */}
              <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] font-mono text-[var(--ag-text-muted)]">
                <div className="flex flex-wrap gap-x-3 gap-y-0.5">
                  <span>Stage: <strong className="text-[var(--ag-text-primary)]">{getStageDisplayLabel(stageKey)}</strong></span>
                  {totalPages > 0 && stageKey === 'extraction' && (
                    <span>Pages: <strong className="text-[var(--ag-text-primary)]">{processedPages}/{totalPages}</strong></span>
                  )}
                  <span>Elapsed: <strong className="text-[var(--ag-text-primary)]">{formatDurationSeconds(elapsedSec)}</strong></span>
                  {hbAgeSec !== null && hbAgeSec !== undefined && (
                    <span className={isStalled ? 'text-[var(--ag-status-warning-fg)] font-bold' : ''}>
                      Last heartbeat: {formatDurationSeconds(hbAgeSec)} ago
                    </span>
                  )}
                  {liveJob?.queue_name && (
                    <span>Queue: {liveJob.queue_name}</span>
                  )}
                </div>

                {/* Safe Retry & Cancellation Controls */}
                <div className="flex items-center gap-1.5">
                  {rec.jobId && (isActive || status === 'queued' || isStalled) && !isTerminal && (
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => onCancelJob(rec.jobId)}
                      className="px-2 py-0.5 rounded-lg border text-[10px] font-semibold text-[var(--ag-status-error-fg)] border-[var(--ag-status-error-fg)] hover:bg-[var(--ag-status-error-bg)] disabled:opacity-50 cursor-pointer"
                    >
                      Cancel
                    </button>
                  )}
                  {rec.jobId && (isFailed || isStalled || isCancelled) && (
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => onRetryJob(rec.jobId)}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg border text-[10px] font-semibold bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)] border-[var(--ag-status-warning-fg)] disabled:opacity-50 cursor-pointer"
                    >
                      <RefreshCw className={`w-2.5 h-2.5 ${isBusy ? 'animate-spin' : ''}`} />
                      <span>Retry</span>
                    </button>
                  )}
                </div>
              </div>

              {/* Stale heartbeat warning */}
              {isStalled && !isTerminal && (
                <div className="p-2 rounded-lg border bg-[var(--ag-status-warning-bg)] border-[var(--ag-status-warning-fg)] text-[var(--ag-status-warning-fg)] text-[11px] flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                  <span>
                    {rec.dispatchStatus === 'dispatch_failed' || liveJob?.dispatch_status === 'dispatch_failed'
                      ? 'Worker dispatch failed — job is durably stored and can be retried once Celery/Redis is available.'
                      : 'Heartbeat stale — worker may have stalled or restarted. You can safely Retry or Cancel this job.'}
                  </span>
                </div>
              )}

              {/* Useful failure reason */}
              {errMsg && (isFailed || isStalled || isCancelled) && (
                <div className="p-2 rounded-lg border bg-[var(--ag-status-error-bg)] border-[var(--ag-border-default)] text-[var(--ag-status-error-fg)] text-[11px] font-mono flex items-start gap-1.5">
                  <AlertCircle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                  <span className="break-words">{errMsg}</span>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
