'use client';

import React, { useEffect, useRef } from 'react';
import { AlertTriangle, X } from 'lucide-react';
import type { Citation } from '@/lib/api';
import { AuthorityLadder, RankPips, TONE_COLOR, citationTone } from './GovernanceVisuals';

interface SourcesPanelProps {
  citations: Citation[];
  focusIndex: number | null;
  onFocus: (index: number) => void;
  onClose: () => void;
}

const STATUS_LABEL: Record<string, string> = {
  approved: 'Approved',
  draft: 'Draft',
  'future-effective': 'Future-effective',
  superseded: 'Superseded',
};

export function SourcesPanel({ citations, focusIndex, onFocus, onClose }: SourcesPanelProps) {
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (focusIndex == null) return;
    listRef.current
      ?.querySelector(`[data-source-index="${focusIndex}"]`)
      ?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [focusIndex, citations]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <aside
      className="fixed inset-y-3 right-3 z-40 flex w-[min(380px,calc(100vw-24px))] flex-col overflow-hidden rounded-xl border shadow-[var(--lore-card-shadow)] lg:static lg:inset-auto lg:z-auto lg:w-[360px] lg:shrink-0"
      style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
      aria-label="Sources"
    >
      <div className="flex items-center justify-between px-4 pb-2 pt-3.5">
        <h2 className="text-[13px] font-semibold text-[var(--ag-text-primary)]">
          Sources <span className="font-normal tabular-nums text-[var(--ag-text-muted)]">{citations.length}</span>
        </h2>
        <button
          type="button"
          onClick={onClose}
          className="grid h-7 w-7 cursor-pointer place-items-center rounded-md text-[var(--ag-text-muted)] hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)]"
          aria-label="Close sources"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="mx-3 mb-2 rounded-xl px-1 py-1" style={{ backgroundColor: 'var(--ag-bg-control-subtle)' }}>
        <AuthorityLadder citations={citations} onSelect={onFocus} />
      </div>

      <div ref={listRef} className="flex-1 space-y-2 overflow-y-auto px-3 pb-3">
        {citations.length === 0 && (
          <p className="px-1 py-6 text-center text-[12px] text-[var(--ag-text-muted)]">
            No sources were disclosed for this answer. Access rules may prevent showing them.
          </p>
        )}
        {citations.map((cit, idx) => {
          const tone = citationTone(cit);
          const status = (cit.document_status || '').toLowerCase();
          const isDirect = cit.evidence_type === 'direct';
          const focused = focusIndex === idx;
          const inaccessible = Boolean((cit as Citation & { is_inaccessible?: boolean }).is_inaccessible);

          return (
            <article
              key={cit.citation_id || idx}
              data-source-index={idx}
              onClick={() => onFocus(idx)}
              className="scroll-mt-2 cursor-pointer space-y-2 rounded-xl border p-3 transition-colors"
              style={{
                borderColor: focused ? 'var(--ag-border-selection)' : 'var(--ag-border-default)',
                backgroundColor: focused ? 'var(--ag-status-success-bg)' : 'var(--ag-bg-control-subtle)',
              }}
            >
              <div className="flex items-start gap-2.5">
                <span
                  className="mt-px grid h-5 min-w-5 shrink-0 place-items-center rounded-md px-1 font-mono text-[10px] font-semibold tabular-nums"
                  style={{ backgroundColor: 'var(--ag-status-success-bg)', color: 'var(--ag-status-success-fg)' }}
                >
                  {idx + 1}
                </span>
                <div className="min-w-0 flex-1">
                  <h3 className="text-[13px] font-medium leading-snug text-[var(--ag-text-primary)]">{cit.document_title}</h3>
                  <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px]">
                    <span
                      className="rounded-full border px-1.5 py-px font-mono text-[10px] font-semibold"
                      style={{
                        backgroundColor: 'var(--ag-status-success-bg)',
                        borderColor: 'color-mix(in srgb, var(--ag-status-success-fg) 25%, transparent)',
                        color: status === 'approved' ? 'var(--ag-status-success-fg)' : TONE_COLOR[tone],
                      }}
                    >
                      {STATUS_LABEL[status] ?? (cit.document_status || 'Approved')}
                    </span>
                    <span className="rounded bg-[var(--ag-bg-control)] px-1.5 py-px font-mono text-[10px] font-semibold text-[var(--ag-text-link)]">
                      R{cit.authority_level || 1}
                    </span>
                    <span className="inline-flex items-center gap-1 text-[var(--ag-text-secondary)]">
                      <span
                        className="h-2 w-2 rounded-full border-[1.5px]"
                        style={{ borderColor: 'var(--ag-chart-1)', backgroundColor: isDirect ? 'var(--ag-chart-1)' : 'transparent' }}
                        aria-hidden
                      />
                      {isDirect ? 'Direct' : 'Inference'}
                    </span>
                    {cit.page_number != null && (
                      <>
                        <span className="text-[var(--ag-text-muted)]" aria-hidden>·</span>
                        <span className="font-mono text-[10.5px] text-[var(--ag-text-muted)]">p.{cit.page_number}</span>
                      </>
                    )}
                  </div>
                </div>
              </div>

              {inaccessible ? (
                <p className="flex items-center gap-1.5 rounded-lg px-2.5 py-2 text-[12px]" style={{ backgroundColor: 'var(--ag-status-warning-bg)', color: 'var(--ag-status-warning-fg)' }}>
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                  Source was archived or removed; the quote is withheld.
                </p>
              ) : (
                <blockquote
                  className={`border-l-2 pl-3 text-[12.5px] leading-relaxed text-[var(--ag-text-secondary)] ${focused ? '' : 'line-clamp-4'}`}
                  style={{ borderColor: 'var(--ag-border-default)' }}
                >
                  {cit.shortest_passage || cit.passage}
                </blockquote>
              )}

              <RankPips level={cit.authority_level} />
            </article>
          );
        })}
      </div>
    </aside>
  );
}
