'use client';

import React from 'react';

export const inputClass =
  'h-9 w-full rounded-[var(--ag-radius-md)] border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] px-3 text-[13px] text-[var(--ag-text-primary)] placeholder:text-[var(--ag-text-muted)] focus:border-[var(--ag-text-link)] focus:outline-none focus:ring-2 focus:ring-[var(--ag-bg-selection)]';

export const primaryBtn =
  'ag-cta-primary inline-flex h-8 cursor-pointer items-center justify-center gap-1.5 px-3.5 text-[13px] font-medium transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40';

export const secondaryBtn =
  'ag-control-btn inline-flex h-8 cursor-pointer items-center justify-center gap-1.5 px-3 text-[13px] font-medium text-[var(--ag-text-primary)] transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40';

export const ghostBtn =
  'inline-flex h-8 cursor-pointer items-center justify-center gap-1.5 rounded-[var(--ag-radius-md)] px-2.5 text-[13px] text-[var(--ag-text-secondary)] transition-colors hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)]';

export function SectionHeader({ title, description }: { title: string; description?: React.ReactNode }) {
  return (
    <header className="mb-5">
      <h2 className="text-[18px] font-semibold tracking-tight text-[var(--ag-text-primary)]">{title}</h2>
      {description && <p className="mt-1 max-w-[60ch] text-[13px] leading-relaxed text-[var(--ag-text-muted)]">{description}</p>}
    </header>
  );
}

export function SettingsCard({
  title,
  description,
  aside,
  footer,
  danger,
  children,
}: {
  title?: string;
  description?: React.ReactNode;
  aside?: React.ReactNode;
  footer?: React.ReactNode;
  danger?: boolean;
  children: React.ReactNode;
}) {
  return (
    <section
      className="overflow-hidden rounded-[var(--ag-radius-xl)] border"
      style={{
        backgroundColor: 'var(--ag-bg-surface)',
        borderColor: danger ? 'color-mix(in srgb, var(--ag-status-error-fg) 35%, var(--ag-border-default))' : 'var(--ag-border-default)',
      }}
    >
      {(title || aside) && (
        <div className="flex items-start justify-between gap-4 px-5 pt-4">
          <div className="min-w-0">
            {title && (
              <h3 className="text-[14px] font-semibold" style={{ color: danger ? 'var(--ag-status-error-fg)' : 'var(--ag-text-primary)' }}>
                {title}
              </h3>
            )}
            {description && <p className="mt-0.5 text-[12.5px] leading-relaxed text-[var(--ag-text-muted)]">{description}</p>}
          </div>
          {aside && <div className="shrink-0">{aside}</div>}
        </div>
      )}
      <div className="divide-y divide-[var(--ag-border-subtle)] px-5">{children}</div>
      {footer && (
        <div
          className="flex flex-wrap items-center justify-end gap-2 border-t px-5 py-3"
          style={{ borderColor: 'var(--ag-border-subtle)', backgroundColor: 'var(--ag-bg-control-subtle)' }}
        >
          {footer}
        </div>
      )}
    </section>
  );
}

/** Label + help on the left, control on the right; stacks on narrow screens. */
export function SettingRow({
  label,
  description,
  htmlFor,
  children,
  stacked,
}: {
  label: React.ReactNode;
  description?: React.ReactNode;
  htmlFor?: string;
  children?: React.ReactNode;
  stacked?: boolean;
}) {
  return (
    <div className={`py-4 ${stacked ? 'space-y-3' : 'grid gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] sm:items-center sm:gap-8'}`}>
      <div className="min-w-0">
        <label htmlFor={htmlFor} className="block text-[13px] font-medium text-[var(--ag-text-primary)]">
          {label}
        </label>
        {description && <p className="mt-0.5 text-[12px] leading-relaxed text-[var(--ag-text-muted)]">{description}</p>}
      </div>
      {children && <div className="min-w-0">{children}</div>}
    </div>
  );
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className="relative inline-flex h-5 w-9 shrink-0 cursor-pointer items-center rounded-full transition-colors"
      style={{ backgroundColor: checked ? 'var(--ag-text-link)' : 'var(--ag-bg-control)', boxShadow: 'inset 0 0 0 1px var(--ag-border-control)' }}
    >
      <span
        className="inline-block h-4 w-4 rounded-full bg-white shadow transition-transform"
        style={{ transform: checked ? 'translateX(18px)' : 'translateX(2px)' }}
      />
    </button>
  );
}

export function StatusText({ tone, children }: { tone: 'ok' | 'error' | 'muted' | 'warn'; children: React.ReactNode }) {
  const color = tone === 'ok' ? 'var(--ag-status-success-fg)' : tone === 'error' ? 'var(--ag-status-error-fg)' : tone === 'warn' ? 'var(--ag-status-warning-fg)' : 'var(--ag-text-muted)';
  return (
    <span className="inline-flex items-center gap-1.5 text-[12px]" style={{ color }}>
      <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: color }} />
      {children}
    </span>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { id: T; label: string }[];
  onChange: (v: T) => void;
  label: string;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex flex-wrap gap-0.5 rounded-[var(--ag-radius-lg)] bg-[var(--ag-bg-control)] p-0.5">
      {options.map((o) => {
        const active = o.id === value;
        return (
          <button
            key={o.id}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onChange(o.id)}
            className="h-7 cursor-pointer rounded-[var(--ag-radius-md)] px-3 text-[12.5px] font-medium transition-colors"
            style={{
              backgroundColor: active ? 'var(--ag-bg-surface)' : 'transparent',
              color: active ? 'var(--ag-text-primary)' : 'var(--ag-text-secondary)',
              boxShadow: active ? '0 1px 2px rgba(0,0,0,0.08)' : undefined,
            }}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

export function Meter({ label, used, max, unit = '' }: { label: string; used: number; max: number; unit?: string }) {
  const pct = max ? Math.min(100, (used / max) * 100) : 0;
  const color = pct >= 90 ? 'var(--ag-status-error-fg)' : pct >= 75 ? 'var(--ag-status-warning-fg)' : 'var(--ag-text-link)';
  return (
    <div className="space-y-2">
      <div className="flex items-baseline justify-between gap-2 text-[13px]">
        <span className="text-[var(--ag-text-secondary)]">{label}</span>
        <span className="tabular-nums text-[var(--ag-text-primary)]">
          {used.toLocaleString()}
          <span className="text-[var(--ag-text-muted)]">
            {' '}/ {max.toLocaleString()}
            {unit}
          </span>
        </span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-[var(--ag-bg-control)]">
        <div className="h-full rounded-full transition-[width] duration-500" style={{ width: `${pct}%`, backgroundColor: color }} />
      </div>
    </div>
  );
}
