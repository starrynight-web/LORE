'use client';

import React from 'react';

export interface Segment {
  key: string;
  label: string;
  value: number;
  color: string;
}

export function Legend({ segments, hideZero = true }: { segments: Segment[]; hideZero?: boolean }) {
  return (
    <ul className="flex flex-wrap gap-x-3.5 gap-y-1.5">
      {segments
        .filter((s) => !hideZero || s.value > 0)
        .map((s) => (
          <li key={s.key} className="flex items-center gap-1.5 text-[11.5px] text-[var(--ag-text-secondary)]">
            <span
              className="size-2 shrink-0 rounded-full ring-1 ring-black/10 dark:ring-white/10"
              style={{ backgroundColor: s.color }}
              aria-hidden
            />
            <span>{s.label}</span>
            <span className="font-mono text-[11px] tabular-nums text-[var(--ag-text-muted)]">{s.value}</span>
          </li>
        ))}
    </ul>
  );
}

export function Donut({
  segments,
  size = 116,
  thickness = 12,
  center,
}: {
  segments: Segment[];
  size?: number;
  thickness?: number;
  center?: React.ReactNode;
}) {
  const total = segments.reduce((sum, s) => sum + s.value, 0);
  const r = (size - thickness) / 2;
  const c = 2 * Math.PI * r;
  const gap = total > 1 ? 2 : 0;
  let offset = 0;

  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg
        width={size}
        height={size}
        className="-rotate-90"
        role="img"
        aria-label={segments.map((s) => `${s.label} ${s.value}`).join(', ')}
      >
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke="var(--ag-chart-grid)"
          strokeWidth={thickness}
        />
        {total > 0 &&
          segments
            .filter((s) => s.value > 0)
            .map((s) => {
              const len = (s.value / total) * c;
              const el = (
                <circle
                  key={s.key}
                  cx={size / 2}
                  cy={size / 2}
                  r={r}
                  fill="none"
                  stroke={s.color}
                  strokeWidth={thickness}
                  strokeDasharray={`${Math.max(0, len - gap)} ${c}`}
                  strokeDashoffset={-offset}
                  className="transition-[stroke-dasharray,stroke-dashoffset] duration-500"
                >
                  <title>{`${s.label}: ${s.value}`}</title>
                </circle>
              );
              offset += len;
              return el;
            })}
      </svg>
      {center && <div className="absolute inset-0 grid place-items-center text-center">{center}</div>}
    </div>
  );
}

export function HBar({
  label,
  sublabel,
  value,
  max,
  color,
  onClick,
}: {
  label: string;
  sublabel?: string;
  value: number;
  max: number;
  color: string;
  onClick?: () => void;
}) {
  const Comp = onClick ? 'button' : 'div';
  return (
    <Comp
      {...(onClick ? { type: 'button' as const, onClick } : {})}
      className={`grid w-full grid-cols-[minmax(0,11rem)_1fr_1.75rem] items-center gap-3 text-left ${
        onClick
          ? 'cursor-pointer rounded-md px-1 py-0.5 transition-colors hover:bg-[var(--ag-bg-control-subtle)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none'
          : ''
      }`}
    >
      <span className="flex min-w-0 items-center gap-1.5 text-[12px] text-[var(--ag-text-secondary)]">
        {sublabel && (
          <span className="shrink-0 rounded bg-[var(--ag-bg-control)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--ag-text-link)]">
            {sublabel}
          </span>
        )}
        <span className="truncate">{label}</span>
      </span>
      <span className="h-2 overflow-hidden rounded-full bg-[var(--ag-bg-control)]">
        <span
          className="block h-full rounded-full transition-[width] duration-500"
          style={{ width: max ? `${(value / max) * 100}%` : 0, backgroundColor: color }}
        />
      </span>
      <span
        className="text-right font-mono text-[11.5px] tabular-nums"
        style={{ color: value ? 'var(--ag-text-primary)' : 'var(--ag-text-muted)' }}
      >
        {value}
      </span>
    </Comp>
  );
}
