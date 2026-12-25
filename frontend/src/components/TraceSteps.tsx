'use client';

import React from 'react';
import {
  AlertTriangleIcon,
  CheckCircle2Icon,
  CircleIcon,
  Loader2Icon,
  ShieldAlertIcon,
} from 'lucide-react';
import { cn } from '@/lib/utils';

export type TraceStepStatus = 'passed' | 'blocked' | 'skipped' | 'active' | 'pending' | 'warn';

export interface TraceStepItem {
  id: string;
  label: string;
  status: TraceStepStatus;
  detail?: string;
  ms?: number;
}

export function verdictPillClass(state?: string): string {
  switch ((state || '').toLowerCase()) {
    case 'supported':
    case 'qualified':
      return 'bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)] border-[var(--ag-status-success-fg)]/25';
    case 'conflicting':
    case 'insufficient':
    case 'abstain':
      return 'bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)] border-[var(--ag-status-warning-fg)]/25';
    case 'human_review':
      return 'bg-[var(--ag-bg-selection)] text-[var(--ag-text-link)] border-[var(--ag-border-selection)]';
    case 'violation':
    case 'denied':
      return 'bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)] border-[var(--ag-status-error-fg)]/25';
    case 'no_knowledge':
    default:
      return 'bg-[var(--ag-bg-control)] text-[var(--ag-text-muted)] border-[var(--ag-border-default)]';
  }
}

export interface TraceStepsProps {
  title?: string;
  steps: TraceStepItem[];
  className?: string;
  columns?: 1 | 2;
}

export function TraceSteps({ title, steps, className, columns = 1 }: TraceStepsProps) {
  return (
    <div
      className={cn(
        'flex flex-col gap-1.5 rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] p-3',
        className
      )}
    >
      {title && (
        <p className="text-[10.5px] font-semibold tracking-wide text-[var(--ag-text-muted)] uppercase">
          {title}
        </p>
      )}
      <div className={cn('grid gap-1.5', columns === 2 ? 'grid-cols-1 sm:grid-cols-2 sm:gap-x-5' : 'grid-cols-1')}>
        {steps.map((step) => {
          const isBlocked = step.status === 'blocked';
          const isWarn = step.status === 'warn';
          const isSkipped = step.status === 'skipped';
          const isActive = step.status === 'active';
          const isPending = step.status === 'pending';

          return (
            <div
              key={step.id}
              className={cn(
                'flex items-center justify-between gap-2 text-[11px]',
                (isSkipped || isPending) && 'opacity-50'
              )}
              title={step.detail}
            >
              <span className="flex min-w-0 items-center gap-1.5">
                {isBlocked ? (
                  <ShieldAlertIcon className="size-3.5 shrink-0 text-[var(--ag-status-error-fg)]" aria-hidden />
                ) : isWarn ? (
                  <AlertTriangleIcon className="size-3.5 shrink-0 text-[var(--ag-status-warning-fg)]" aria-hidden />
                ) : isActive ? (
                  <Loader2Icon className="size-3.5 shrink-0 animate-spin text-[var(--ag-text-link)]" aria-hidden />
                ) : isSkipped || isPending ? (
                  <CircleIcon className="size-3 shrink-0 text-[var(--ag-text-muted)]" aria-hidden />
                ) : (
                  <CheckCircle2Icon className="size-3.5 shrink-0 text-[var(--ag-status-success-fg)]" aria-hidden />
                )}
                <span className="truncate text-[var(--ag-text-primary)]">{step.label}</span>
              </span>
              {step.ms != null ? (
                <span className="shrink-0 font-mono text-[10px] tabular-nums text-[var(--ag-text-muted)]">
                  {step.ms}ms
                </span>
              ) : step.detail ? (
                <span className="max-w-[140px] shrink-0 truncate text-[10px] text-[var(--ag-text-muted)]">
                  {step.detail}
                </span>
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
}
