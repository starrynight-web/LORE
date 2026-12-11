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
    <ul className="flex flex-wrap gap-x-3 gap-y-1">
      {segments
        .filter((s) => !hideZero || s.value > 0)
        .map((s) => (
          <li key={s.key} className="flex items-center gap-1.5 text-[11px] text-[var(--ag-text-secondary)]">
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: s.color }} aria-hidden />
            {s.label}
            <span className="tabular-nums text-[var(--ag-text-muted)]">{s.value}</span>
          </li>
        ))}
    </ul>
  );
}

export function Donut({ segments, size = 112, thickness = 12, center }: { segments: Segment[]; size?: number; thickness?: number; center?: React.ReactNode }) {
  const total = segments.reduce((sum, s) => sum + s.value, 0);
  const r = (size - thickness) / 2;
  const c = 2 * Math.PI * r;
  const gap = total > 1 ? 2 : 0;
  let offset = 0;

  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90" role="img" aria-label={segments.map((s) => `${s.label} ${s.value}`).join(', ')}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--ag-bg-control)" strokeWidth={thickness} />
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

export function HBar({ label, sublabel, value, max, color, onClick }: { label: string; sublabel?: string; value: number; max: number; color: string; onClick?: () => void }) {
  const Comp = onClick ? 'button' : 'div';
  return (
    <Comp
      {...(onClick ? { type: 'button' as const, onClick } : {})}
      className={`grid w-full grid-cols-[minmax(0,9.5rem)_1fr_1.5rem] items-center gap-3 text-left ${onClick ? 'cursor-pointer rounded-md hover:bg-[var(--ag-bg-control-subtle)]' : ''}`}
    >
      <span className="min-w-0 truncate text-[12px] text-[var(--ag-text-secondary)]">
        {label}
        {sublabel && <span className="ml-1 text-[var(--ag-text-muted)]">{sublabel}</span>}
      </span>
      <span className="h-2 overflow-hidden rounded-full" style={{ backgroundColor: 'var(--ag-bg-control)' }}>
        <span
          className="block h-full rounded-full transition-[width] duration-500"
          style={{ width: max ? `${(value / max) * 100}%` : 0, backgroundColor: color }}
        />
      </span>
      <span className="text-right text-[12px] tabular-nums" style={{ color: value ? 'var(--ag-text-primary)' : 'var(--ag-text-muted)' }}>
        {value}
      </span>
    </Comp>
  );
}
