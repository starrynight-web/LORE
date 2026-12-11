'use client';

import React from 'react';
import { useI18n } from '@/lib/i18n';
import { destinationForTab } from '@/lib/navigation';

interface DestinationTabsProps {
  activeTab: string;
  onSelect: (tab: string) => void;
  counts?: Record<string, { value: number; warning?: boolean } | undefined>;
}

export function DestinationTabs({ activeTab, onSelect, counts = {} }: DestinationTabsProps) {
  const { t } = useI18n();
  const destination = destinationForTab(activeTab);
  if (!destination || destination.views.length < 2) return null;

  return (
    <div
      role="tablist"
      aria-label={t(destination.labelKey, destination.fallback)}
      className="mb-5 flex items-center gap-1 overflow-x-auto border-b"
      style={{ borderColor: 'var(--ag-border-default)' }}
    >
      {destination.views.map((view) => {
        const Icon = view.icon;
        const selected = view.tab === activeTab;
        const count = counts[view.tab];
        return (
          <button
            key={view.tab}
            type="button"
            role="tab"
            aria-selected={selected}
            onClick={() => onSelect(view.tab)}
            className="-mb-px flex shrink-0 cursor-pointer items-center gap-1.5 border-b-2 px-3 py-2 text-[13px] transition-colors hover:text-[var(--ag-text-primary)]"
            style={{
              borderColor: selected ? 'var(--ag-text-primary)' : 'transparent',
              color: selected ? 'var(--ag-text-primary)' : 'var(--ag-text-secondary)',
              fontWeight: selected ? 500 : 400,
            }}
          >
            <Icon className="h-4 w-4 stroke-[1.75]" aria-hidden="true" />
            <span>{t(view.labelKey, view.fallback)}</span>
            {count && count.value > 0 && (
              <span
                className="rounded-md px-1.5 py-0.5 font-mono text-[10px] font-medium tabular-nums"
                style={{
                  backgroundColor: count.warning ? 'var(--well-amber-bg)' : 'var(--ag-bg-control-subtle)',
                  color: count.warning ? 'var(--well-amber-fg)' : 'var(--ag-text-secondary)',
                }}
              >
                {count.value}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
