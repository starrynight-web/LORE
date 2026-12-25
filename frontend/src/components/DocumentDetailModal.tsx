'use client';

import React, { useState, useEffect } from 'react';
import {
  X,
  FileText,
  Eye,
  RefreshCw,
  Shield,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import { SourceDocument, DocumentPage, api } from '@/lib/api';
import { useI18n } from '@/lib/i18n';

interface DocumentDetailModalProps {
  document: SourceDocument | null;
  onClose: () => void;
  onReprocessSuccess: () => void;
}

export const DocumentDetailModal: React.FC<DocumentDetailModalProps> = ({
  document,
  onClose,
  onReprocessSuccess,
}) => {
  const { t } = useI18n();
  const [activeTab, setActiveTab] = useState<'text' | 'pages'>('text');
  const [pages, setPages] = useState<DocumentPage[]>([]);
  const [selectedPageIndex, setSelectedPageIndex] = useState(0);
  const [selectedBox, setSelectedBox] = useState<any | null>(null);
  const [isLoadingPages, setIsLoadingPages] = useState(false);
  const [isReprocessing, setIsReprocessing] = useState(false);

  useEffect(() => {
    if (document) {
      setIsLoadingPages(true);
      api
        .getDocumentPages(document.id)
        .then((data) => {
          setPages(data);
          setSelectedPageIndex(0);
        })
        .catch((err) => console.error('Error loading document pages:', err))
        .finally(() => setIsLoadingPages(false));
    }
  }, [document]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  if (!document) return null;

  const handleReprocess = async () => {
    setIsReprocessing(true);
    try {
      await api.reprocessDocument(document.id);
      onReprocessSuccess();
      onClose();
    } catch (err) {
      console.error('Error triggering reprocessing:', err);
    } finally {
      setIsReprocessing(false);
    }
  };

  const currentPage = pages[selectedPageIndex] || null;

  return (
    <div
      className="fixed inset-0 z-50 flex cursor-pointer items-center justify-center bg-black/60 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="flex h-[90vh] w-full max-w-5xl cursor-default flex-col overflow-hidden rounded-2xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface-elevated)] shadow-2xl animate-in fade-in zoom-in-95 duration-150"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex shrink-0 items-center justify-between gap-4 border-b border-[var(--ag-border-subtle)] bg-[var(--ag-bg-surface)] px-6 py-4">
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[var(--ag-border-selection)] bg-[var(--ag-bg-selection)] text-[var(--ag-text-link)]">
              <FileText className="h-5 w-5" />
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <h2
                  className="truncate text-sm font-bold tracking-wide text-[var(--ag-text-primary)] sm:text-base"
                  title={document.title}
                >
                  {document.title}
                </h2>
                <span className="shrink-0 rounded border border-[var(--ag-border-selection)] bg-[var(--ag-bg-selection)] px-2 py-0.5 font-mono text-[10px] font-bold text-[var(--ag-text-link)] uppercase">
                  {document.document_type}
                </span>
                <span className="shrink-0 rounded bg-[var(--ag-bg-control)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--ag-text-link)]">
                  R{document.authority_level}
                </span>
              </div>
              <div className="mt-0.5 flex items-center gap-2 truncate font-mono text-[11px] text-[var(--ag-text-muted)]">
                <span>SHA-256: {document.file_hash.substring(0, 20)}…</span>
                <span>·</span>
                <span>{(document.file_size / 1024).toFixed(1)} KB</span>
              </div>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={handleReprocess}
              disabled={isReprocessing}
              className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] px-3 py-1.5 text-xs font-semibold text-[var(--ag-text-primary)] transition hover:bg-[var(--ag-bg-control)] active:scale-95"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${isReprocessing ? 'animate-spin' : ''}`} />
              <span>{t('docs.reprocess')}</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close modal"
              className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] px-3 py-1.5 text-xs font-semibold text-[var(--ag-text-muted)] transition hover:bg-[var(--ag-bg-control)] hover:text-[var(--ag-text-primary)] active:scale-95"
            >
              <X className="h-4 w-4" />
              <span>Close</span>
            </button>
          </div>
        </div>

        {/* Tab Navigation */}
        <div className="flex items-center border-b border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] px-6 text-xs font-semibold sm:text-sm">
          <button
            type="button"
            onClick={() => setActiveTab('text')}
            className="flex cursor-pointer items-center gap-2 border-b-2 px-4 py-3 transition-colors"
            style={{
              borderColor: activeTab === 'text' ? 'var(--ag-text-link)' : 'transparent',
              color: activeTab === 'text' ? 'var(--ag-text-link)' : 'var(--ag-text-muted)',
            }}
          >
            <FileText className="h-4 w-4" />
            <span>Extracted Text</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('pages')}
            className="flex cursor-pointer items-center gap-2 border-b-2 px-4 py-3 transition-colors"
            style={{
              borderColor: activeTab === 'pages' ? 'var(--ag-text-link)' : 'transparent',
              color: activeTab === 'pages' ? 'var(--ag-text-link)' : 'var(--ag-text-muted)',
            }}
          >
            <Eye className="h-4 w-4" />
            <span>Pages &amp; OCR Bounding Boxes ({pages.length})</span>
          </button>
        </div>

        {/* Content Body */}
        <div className="flex-1 overflow-hidden bg-[var(--ag-bg-shell)] p-6">
          {activeTab === 'text' && (
            <div className="h-full overflow-y-auto rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-code)] p-5 font-mono text-xs leading-relaxed whitespace-pre-wrap text-[var(--ag-text-primary)] select-text lore-scroll">
              {pages.length > 0 ? (
                pages.map((p) => (
                  <div
                    key={p.id}
                    className="mb-6 border-b border-[var(--ag-border-subtle)] pb-5 last:mb-0 last:border-none"
                  >
                    <div className="mb-3 flex items-center justify-between rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-surface)] px-3.5 py-1.5 font-sans text-[11px] font-semibold text-[var(--ag-text-secondary)]">
                      <span>
                        PAGE {p.page_number} · {p.extraction_type.toUpperCase()} ({p.engine})
                      </span>
                      <span className="font-mono text-[var(--ag-text-link)]">
                        Confidence: {(p.confidence * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="text-[var(--ag-text-code)]">{p.text}</div>
                  </div>
                ))
              ) : (
                <div className="py-12 text-center font-sans text-sm text-[var(--ag-text-muted)]">
                  {isLoadingPages
                    ? 'Loading extracted text…'
                    : 'No text extracted yet or processing in progress.'}
                </div>
              )}
            </div>
          )}

          {activeTab === 'pages' && (
            <div className="flex h-full flex-col gap-4">
              {/* Page Carousel Bar */}
              <div className="flex items-center justify-between rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-3">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setSelectedPageIndex(Math.max(0, selectedPageIndex - 1))}
                    disabled={selectedPageIndex === 0}
                    className="cursor-pointer rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] p-1 text-[var(--ag-text-primary)] transition disabled:opacity-40"
                    aria-label="Previous page"
                  >
                    <ChevronLeft className="h-4 w-4" />
                  </button>
                  <span className="px-2 font-mono text-xs font-semibold text-[var(--ag-text-primary)]">
                    Page {selectedPageIndex + 1} of {pages.length || 1}
                  </span>
                  <button
                    type="button"
                    onClick={() => setSelectedPageIndex(Math.min(pages.length - 1, selectedPageIndex + 1))}
                    disabled={selectedPageIndex >= pages.length - 1}
                    className="cursor-pointer rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] p-1 text-[var(--ag-text-primary)] transition disabled:opacity-40"
                    aria-label="Next page"
                  >
                    <ChevronRight className="h-4 w-4" />
                  </button>
                </div>

                {currentPage && (
                  <div className="flex items-center gap-3 text-xs text-[var(--ag-text-muted)]">
                    <span>
                      Engine: <b className="font-mono text-[var(--ag-text-primary)]">{currentPage.engine}</b>
                    </span>
                    <span>
                      Tokens: <b className="font-mono text-[var(--ag-text-primary)]">{currentPage.words_count}</b>
                    </span>
                    <span>
                      Confidence:{' '}
                      <b className="font-mono text-[var(--ag-text-link)]">
                        {(currentPage.confidence * 100).toFixed(1)}%
                      </b>
                    </span>
                  </div>
                )}
              </div>

              {/* Interactive Bounding Box Stage */}
              <div className="flex flex-1 gap-4 overflow-hidden">
                <div className="relative flex flex-1 flex-col items-center justify-center overflow-auto rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4">
                  {currentPage ? (
                    <div className="relative flex h-full w-full max-w-2xl flex-col overflow-hidden rounded-lg border border-[var(--ag-border-default)] bg-[var(--ag-bg-code)]">
                      <div className="flex items-center justify-between border-b border-[var(--ag-border-subtle)] bg-[var(--ag-bg-surface)] p-3 text-xs font-semibold text-[var(--ag-text-secondary)]">
                        <span>OCR Token Spatial Grid</span>
                        <span className="text-[11px] font-medium text-[var(--ag-text-link)]">
                          Hover token to inspect provenance
                        </span>
                      </div>

                      <div className="relative flex-1 overflow-y-auto p-5 lore-scroll">
                        <div className="flex flex-wrap gap-1.5 leading-relaxed">
                          {currentPage.bounding_boxes && currentPage.bounding_boxes.length > 0 ? (
                            currentPage.bounding_boxes.map((box, bIdx) => (
                              <span
                                key={bIdx}
                                onMouseEnter={() => setSelectedBox(box)}
                                onMouseLeave={() => setSelectedBox(null)}
                                className="cursor-pointer rounded border px-1.5 py-0.5 font-mono text-xs transition"
                                style={{
                                  backgroundColor:
                                    selectedBox === box
                                      ? 'var(--ag-chart-1)'
                                      : box.confidence >= 0.8
                                        ? 'var(--ag-bg-surface)'
                                        : 'var(--ag-status-warning-bg)',
                                  color:
                                    selectedBox === box
                                      ? '#0a0a0c'
                                      : box.confidence >= 0.8
                                        ? 'var(--ag-text-primary)'
                                        : 'var(--ag-status-warning-fg)',
                                  borderColor:
                                    selectedBox === box
                                      ? 'var(--ag-border-focus)'
                                      : 'var(--ag-border-default)',
                                }}
                              >
                                {box.word}
                              </span>
                            ))
                          ) : (
                            <div className="font-mono text-xs whitespace-pre-wrap text-[var(--ag-text-code)]">
                              {currentPage.text || 'No tokens extracted.'}
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="text-sm text-[var(--ag-text-muted)]">No page selected.</div>
                  )}
                </div>

                {/* Token Provenance Inspector */}
                <div className="flex w-72 flex-col overflow-y-auto rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4 text-xs text-[var(--ag-text-primary)] lore-scroll">
                  <div className="mb-3 flex items-center gap-1.5 border-b border-[var(--ag-border-subtle)] pb-2 font-bold text-[var(--ag-text-primary)]">
                    <Shield className="h-3.5 w-3.5 text-[var(--ag-text-link)]" />
                    <span>OCR Provenance Inspector</span>
                  </div>

                  {selectedBox ? (
                    <div className="space-y-3">
                      <div>
                        <span className="block text-[11px] text-[var(--ag-text-muted)]">Selected Token</span>
                        <span className="break-words text-base font-bold text-[var(--ag-text-link)]">
                          {selectedBox.word}
                        </span>
                      </div>

                      <div className="space-y-2 rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-code)] p-3 font-mono text-[11px]">
                        <div className="flex justify-between">
                          <span className="text-[var(--ag-text-muted)]">OCR Confidence:</span>
                          <span className="font-bold text-[var(--ag-status-success-fg)]">
                            {(selectedBox.confidence * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-[var(--ag-text-muted)]">Pixel Left (X):</span>
                          <span className="text-[var(--ag-text-primary)]">{selectedBox.x} px</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-[var(--ag-text-muted)]">Pixel Top (Y):</span>
                          <span className="text-[var(--ag-text-primary)]">{selectedBox.y} px</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-[var(--ag-text-muted)]">Dimensions (WxH):</span>
                          <span className="text-[var(--ag-text-primary)]">
                            {selectedBox.w} × {selectedBox.h}
                          </span>
                        </div>
                      </div>

                      {selectedBox.normalized_box && (
                        <div>
                          <span className="mb-1 block text-[11px] text-[var(--ag-text-muted)]">
                            Normalized Box [ymin, xmin, ymax, xmax]
                          </span>
                          <pre className="overflow-x-auto rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-code)] p-2.5 font-mono text-[11px] text-[var(--ag-text-code)]">
                            {JSON.stringify(selectedBox.normalized_box)}
                          </pre>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="py-8 text-center leading-relaxed text-[var(--ag-text-muted)]">
                      Hover over any word in the token mesh to view its exact coordinate provenance and confidence score.
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex shrink-0 items-center justify-between border-t border-[var(--ag-border-subtle)] bg-[var(--ag-bg-surface)] px-6 py-3 text-xs">
          <div className="flex items-center gap-2 text-[var(--ag-text-muted)]">
            <span>
              Press{' '}
              <kbd className="rounded border border-[var(--ag-border-default)] bg-[var(--ag-bg-control)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--ag-text-secondary)]">
                Esc
              </kbd>{' '}
              or click outside to dismiss
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="cursor-pointer rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] px-4 py-2 text-xs font-semibold text-[var(--ag-text-primary)] transition hover:bg-[var(--ag-bg-control)] active:scale-95"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
