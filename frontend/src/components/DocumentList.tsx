'use client';

import React, { useState } from 'react';
import {
  FileText,
  Search,
  CheckCircle2,
  Clock,
  AlertTriangle,
  XCircle,
  Shield,
  ChevronRight,
  RefreshCw,
  Folder,
  Sparkles,
} from 'lucide-react';
import { SourceDocument, Collection } from '@/lib/api';
import { useI18n } from '@/lib/i18n';

interface DocumentListProps {
  documents: SourceDocument[];
  collections: Collection[];
  onSelectDocument: (doc: SourceDocument) => void;
  onRefresh: () => void;
  onAskAgent?: (docId: string) => void;
}

const AUTHORITY_LABELS: Record<number, string> = {
  7: 'Policy',
  6: 'Signed Contract',
  5: 'Convention',
  4: 'Procedure',
  3: 'Reviewed Doc',
  2: 'Wiki Entry',
  1: 'Informal Note',
};

export const DocumentList: React.FC<DocumentListProps> = ({
  documents,
  collections,
  onSelectDocument,
  onRefresh,
  onAskAgent,
}) => {
  const { t } = useI18n();
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCollection, setSelectedCollection] = useState<string>('all');
  const [selectedStatus, setSelectedStatus] = useState<string>('all');

  const filteredDocs = documents.filter((doc) => {
    const matchesSearch =
      doc.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      doc.original_filename.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesCollection =
      selectedCollection === 'all' || doc.collection === selectedCollection;
    const matchesStatus =
      selectedStatus === 'all' || doc.status === selectedStatus;
    return matchesSearch && matchesCollection && matchesStatus;
  });

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'ready':
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-[var(--ag-status-success-fg)]/25 bg-[var(--ag-status-success-bg)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--ag-status-success-fg)]">
            <CheckCircle2 className="h-3 w-3" />
            <span>{t('common.ready')}</span>
          </span>
        );
      case 'extracting':
      case 'normalizing':
      case 'chunking':
      case 'embedding':
      case 'indexing':
        return (
          <span className="inline-flex animate-pulse items-center gap-1 rounded-full border border-[var(--ag-border-selection)] bg-[var(--ag-bg-selection)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--ag-text-link)]">
            <Clock className="h-3 w-3" />
            <span className="capitalize">{status}</span>
          </span>
        );
      case 'needs_review':
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-[var(--ag-status-warning-fg)]/25 bg-[var(--ag-status-warning-bg)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--ag-status-warning-fg)]">
            <AlertTriangle className="h-3 w-3" />
            <span>{t('common.needs_review')}</span>
          </span>
        );
      case 'quarantined':
      case 'quarantine':
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-[var(--ag-status-error-fg)]/25 bg-[var(--ag-status-error-bg)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--ag-status-error-fg)]">
            <Shield className="h-3 w-3" />
            <span>{t('common.quarantined')}</span>
          </span>
        );
      case 'failed':
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-[var(--ag-status-error-fg)]/25 bg-[var(--ag-status-error-bg)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--ag-status-error-fg)]">
            <XCircle className="h-3 w-3" />
            <span>{t('common.failed')}</span>
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-[var(--ag-border-default)] bg-[var(--ag-bg-control)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--ag-text-muted)]">
            <span>{status}</span>
          </span>
        );
    }
  };

  const getAuthorityBadge = (level: number) => {
    const rank = Math.min(7, Math.max(1, level || 3));
    return (
      <span className="inline-flex items-center gap-1.5">
        <span className="rounded bg-[var(--ag-bg-control)] px-1.5 py-0.5 font-mono text-[10.5px] font-semibold text-[var(--ag-text-link)]">
          R{rank}
        </span>
        <span className="text-[11.5px] text-[var(--ag-text-secondary)]">
          {AUTHORITY_LABELS[rank]}
        </span>
      </span>
    );
  };

  return (
    <div className="space-y-4">
      {/* Search & Filter Bar */}
      <div className="flex flex-col items-center justify-between gap-3 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4 shadow-[var(--lore-card-shadow)] sm:flex-row">
        <div className="flex w-full items-center gap-2.5 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-3 py-2 text-sm sm:w-96">
          <Search className="h-4 w-4 shrink-0 text-[var(--ag-text-muted)]" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder={t('docs.search_placeholder')}
            className="w-full bg-transparent text-xs text-[var(--ag-text-primary)] placeholder-[var(--ag-text-muted)] focus:outline-none sm:text-sm"
          />
        </div>

        <div className="flex w-full items-center gap-2 sm:w-auto">
          <select
            value={selectedCollection}
            onChange={(e) => setSelectedCollection(e.target.value)}
            className="h-9 cursor-pointer rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-3 text-xs font-medium text-[var(--ag-text-primary)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none"
          >
            <option value="all">{t('docs.all_collections')}</option>
            {collections.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>

          <select
            value={selectedStatus}
            onChange={(e) => setSelectedStatus(e.target.value)}
            className="h-9 cursor-pointer rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-3 text-xs font-medium text-[var(--ag-text-primary)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none"
          >
            <option value="all">{t('docs.all_statuses')}</option>
            <option value="ready">{t('common.ready')}</option>
            <option value="extracting">{t('common.processing')}</option>
            <option value="needs_review">{t('common.needs_review')}</option>
            <option value="quarantined">{t('common.quarantined')}</option>
            <option value="failed">{t('common.failed')}</option>
          </select>

          <button
            type="button"
            onClick={onRefresh}
            className="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] text-[var(--ag-text-secondary)] transition-colors hover:bg-[var(--ag-bg-control)] hover:text-[var(--ag-text-primary)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none active:scale-95"
            title={t('common.refresh')}
            aria-label={t('common.refresh')}
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Documents Table */}
      <div className="overflow-hidden rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] shadow-[var(--lore-card-shadow)]">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs sm:text-sm">
            <thead className="border-b border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] text-[10.5px] font-semibold tracking-wider text-[var(--ag-text-muted)] uppercase">
              <tr>
                <th className="px-5 py-3">{t('docs.title')}</th>
                <th className="px-4 py-3">{t('docs.collection')}</th>
                <th className="px-4 py-3">Authority Rank</th>
                <th className="px-4 py-3">{t('common.status')}</th>
                <th className="px-4 py-3">OCR Conf.</th>
                <th className="px-4 py-3 text-right">{t('common.actions')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--ag-border-subtle)]">
              {filteredDocs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-12 text-center text-sm text-[var(--ag-text-muted)]">
                    {t('docs.empty_title')}
                  </td>
                </tr>
              ) : (
                filteredDocs.map((doc) => {
                  const ocrPct = doc.ocr_confidence > 0 ? Math.min(100, Math.round(doc.ocr_confidence * 100)) : 0;
                  return (
                    <tr
                      key={doc.id}
                      onClick={() => onSelectDocument(doc)}
                      className="group cursor-pointer transition-colors duration-150 hover:bg-[var(--ag-bg-control-subtle)]"
                    >
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-3">
                          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[var(--ag-border-selection)] bg-[var(--ag-bg-selection)] text-[var(--ag-text-link)]">
                            <FileText className="h-4 w-4" />
                          </div>
                          <div className="min-w-0">
                            <div className="max-w-sm truncate text-xs font-semibold text-[var(--ag-text-primary)] transition group-hover:text-[var(--ag-text-link)] sm:text-sm">
                              {doc.title}
                            </div>
                            <div className="truncate font-mono text-[10.5px] text-[var(--ag-text-muted)]">
                              {doc.original_filename} · {(doc.file_size / 1024).toFixed(1)} KB · {doc.page_count} pg
                            </div>
                          </div>
                        </div>
                      </td>

                      <td className="px-4 py-3.5">
                        {doc.collection_name ? (
                          <span className="inline-flex items-center gap-1.5 text-xs text-[var(--ag-text-secondary)]">
                            <Folder className="h-3.5 w-3.5 text-[var(--ag-text-link)]" />
                            <span>{doc.collection_name}</span>
                          </span>
                        ) : (
                          <span className="text-xs text-[var(--ag-text-muted)]">—</span>
                        )}
                      </td>

                      <td className="px-4 py-3.5">{getAuthorityBadge(doc.authority_level)}</td>

                      <td className="px-4 py-3.5">{getStatusBadge(doc.status)}</td>

                      <td className="px-4 py-3.5">
                        {doc.ocr_confidence > 0 ? (
                          <div className="flex items-center gap-2">
                            <span className="h-1.5 w-12 overflow-hidden rounded-full bg-[var(--ag-bg-control)]">
                              <span
                                className="block h-full rounded-full"
                                style={{
                                  width: `${ocrPct}%`,
                                  backgroundColor: 'var(--ag-chart-1)',
                                }}
                              />
                            </span>
                            <span className="font-mono text-[11px] font-semibold tabular-nums text-[var(--ag-text-primary)]">
                              {(doc.ocr_confidence * 100).toFixed(1)}%
                            </span>
                          </div>
                        ) : (
                          <span className="font-mono text-[11px] text-[var(--ag-text-muted)]">Digital</span>
                        )}
                      </td>

                      <td className="px-4 py-3.5 text-right">
                        <div className="flex items-center justify-end gap-1.5">
                          {onAskAgent && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                onAskAgent(doc.id);
                              }}
                              title="Ask Governed Agent about this PDF"
                              className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[var(--ag-border-selection)] bg-[var(--ag-bg-selection)] px-2.5 py-1 text-xs font-semibold text-[var(--ag-text-link)] transition-all hover:opacity-90 active:scale-95"
                            >
                              <Sparkles className="h-3.5 w-3.5" />
                              <span className="hidden sm:inline">Ask Agent</span>
                            </button>
                          )}
                          <span className="p-1 text-[var(--ag-text-muted)] transition group-hover:text-[var(--ag-text-link)]">
                            <ChevronRight className="h-4 w-4" />
                          </span>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
