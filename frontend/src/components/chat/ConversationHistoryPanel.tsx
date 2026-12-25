'use client';

import React, { useState } from 'react';
import {
  Search,
  Trash2,
  Edit3,
  Check,
  X,
  FileText,
  AlertCircle,
  Download,
} from 'lucide-react';
import { ConversationSummary } from '@/lib/api';

interface ConversationHistoryPanelProps {
  conversations: ConversationSummary[];
  activeConversationId: string | null;
  isLoading: boolean;
  searchQuery: string;
  onSearchChange: (query: string) => void;
  onSelectConversation: (id: string) => void;
  onNewConversation: () => void;
  onRenameConversation: (id: string, newTitle: string) => Promise<void>;
  onDeleteConversation: (id: string) => Promise<void>;
  onExportConversation?: (id: string, e: React.MouseEvent) => void;
}

export const ConversationHistoryPanel: React.FC<ConversationHistoryPanelProps> = ({
  conversations,
  activeConversationId,
  isLoading,
  searchQuery,
  onSearchChange,
  onSelectConversation,
  onRenameConversation,
  onDeleteConversation,
  onExportConversation,
}) => {
  const [isSearching, setIsSearching] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [isSubmittingRename, setIsSubmittingRename] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  const startRename = (conv: ConversationSummary, e: React.MouseEvent) => {
    e.stopPropagation();
    setEditingId(conv.id);
    setEditTitle(conv.title);
    setConfirmDeleteId(null);
  };

  const handleSaveRename = async (id: string, e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!editTitle.trim() || isSubmittingRename) return;
    setIsSubmittingRename(true);
    try {
      await onRenameConversation(id, editTitle.trim());
      setEditingId(null);
    } catch (err) {
      console.error('Rename failed:', err);
    } finally {
      setIsSubmittingRename(false);
    }
  };

  const handleDelete = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (confirmDeleteId !== id) {
      setConfirmDeleteId(id);
      return;
    }
    setIsDeleting(true);
    try {
      await onDeleteConversation(id);
      setConfirmDeleteId(null);
    } catch (err) {
      console.error('Delete failed:', err);
    } finally {
      setIsDeleting(false);
    }
  };

  const groups = groupByRecency(conversations);

  return (
    <div className="space-y-1">
      <div className="flex h-7 items-center justify-between gap-2 pl-2.5 pr-1">
        <span className="text-[11px] font-medium text-[var(--ag-text-muted)]">Recent questions</span>
        <button
          type="button"
          onClick={() => {
            if (isSearching) onSearchChange('');
            setIsSearching(!isSearching);
          }}
          className="grid h-6 w-6 cursor-pointer place-items-center rounded-md text-[var(--ag-text-muted)] hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)]"
          aria-label={isSearching ? 'Close search' : 'Search history'}
          aria-expanded={isSearching}
        >
          {isSearching ? <X className="h-3.5 w-3.5" /> : <Search className="h-3.5 w-3.5" />}
        </button>
      </div>

      {isSearching && (
        <label className="mx-1 mb-1 flex h-8 items-center gap-2 rounded-lg px-2.5" style={{ backgroundColor: 'var(--ag-bg-control-subtle)' }}>
          <span className="sr-only">Search history</span>
          <input
            id="lore-search-conversations-input"
            type="text"
            autoFocus
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search questions"
            className="w-full bg-transparent text-[12px] text-[var(--ag-text-primary)] placeholder-[var(--ag-text-muted)] focus:outline-none"
          />
        </label>
      )}

      {isLoading && conversations.length === 0 ? (
        <p className="px-2.5 py-2 text-[12px] text-[var(--ag-text-muted)]">Loading…</p>
      ) : conversations.length === 0 ? (
        <p className="px-2.5 py-2 text-[12px] leading-relaxed text-[var(--ag-text-muted)]">
          {searchQuery ? 'No matching questions.' : 'Questions you ask are saved here with their audit trail.'}
        </p>
      ) : (
        groups.map((group) => (
          <div key={group.label} className="pt-1">
            <div className="px-2.5 pb-0.5 pt-1.5 text-[10px] font-medium uppercase tracking-[0.04em] text-[var(--ag-text-muted)]">
              {group.label}
            </div>
            {group.items.map((conv) => {
              const isActive = conv.id === activeConversationId;
              const isEditing = conv.id === editingId;
              const isConfirming = conv.id === confirmDeleteId;

              if (isEditing) {
                return (
                  <form key={conv.id} onSubmit={(e) => handleSaveRename(conv.id, e)} className="flex items-center gap-1 px-1 py-0.5">
                    <input
                      type="text"
                      autoFocus
                      value={editTitle}
                      onChange={(e) => setEditTitle(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Escape') {
                          setEditingId(null);
                          setEditTitle('');
                        }
                      }}
                      aria-label="Question title"
                      className="h-8 w-full rounded-md border bg-[var(--ag-bg-surface)] px-2 text-[12px] text-[var(--ag-text-primary)] focus:outline-none"
                      style={{ borderColor: 'var(--ag-border-default)' }}
                    />
                    <button
                      type="submit"
                      disabled={isSubmittingRename}
                      className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-[var(--ag-bg-cta-primary)] text-[var(--ag-text-on-cta)]"
                      aria-label="Save title"
                    >
                      <Check className="h-3.5 w-3.5" />
                    </button>
                  </form>
                );
              }

              return (
                <div key={conv.id}>
                  <div
                    className={`group relative flex h-8 items-center rounded-lg transition-colors ${
                      isActive ? 'bg-[var(--ag-bg-control)]' : 'hover:bg-[var(--ag-bg-control-subtle)]'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => onSelectConversation(conv.id)}
                      aria-current={isActive ? 'page' : undefined}
                      title={conv.title}
                      className="flex h-full min-w-0 flex-1 cursor-pointer items-center gap-1.5 pl-2.5 pr-1 text-left"
                    >
                      <span
                        className={`truncate text-[13px] ${isActive ? 'font-medium text-[var(--ag-text-primary)]' : 'text-[var(--ag-text-secondary)] group-hover:text-[var(--ag-text-primary)]'}`}
                      >
                        {conv.title}
                      </span>
                      {conv.document_id && <FileText className="h-3 w-3 shrink-0 text-[var(--ag-text-muted)]" aria-label="Scoped to one document" />}
                    </button>
                    <div className="hidden shrink-0 items-center pr-1 group-focus-within:flex group-hover:flex">
                      {onExportConversation && (
                        <button
                          type="button"
                          onClick={(e) => onExportConversation(conv.id, e)}
                          className="grid h-6 w-6 place-items-center rounded text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
                          aria-label="Export"
                          title="Export"
                        >
                          <Download className="h-3 w-3" />
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={(e) => startRename(conv, e)}
                        className="grid h-6 w-6 place-items-center rounded text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
                        aria-label="Rename"
                        title="Rename"
                      >
                        <Edit3 className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={(e) => handleDelete(conv.id, e)}
                        className="grid h-6 w-6 place-items-center rounded text-[var(--ag-text-muted)] hover:text-[var(--ag-status-error-fg)]"
                        aria-label="Delete"
                        title="Delete"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>

                  {isConfirming && (
                    <div
                      className="mx-1 my-1 flex items-center justify-between gap-2 rounded-md border px-2 py-1 text-[11px]"
                      style={{
                        backgroundColor: 'var(--ag-status-error-bg)',
                        borderColor: 'color-mix(in srgb, var(--ag-status-error-fg) 25%, transparent)',
                        color: 'var(--ag-status-error-fg)',
                      }}
                    >
                      <span className="flex items-center gap-1 font-medium">
                        <AlertCircle className="h-3 w-3" />
                        Delete?
                      </span>
                      <span className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={(e) => handleDelete(conv.id, e)}
                          disabled={isDeleting}
                          className="rounded px-1.5 py-0.5 font-medium text-white"
                          style={{ backgroundColor: 'var(--ag-status-error-fg)' }}
                        >
                          Delete
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(null)}
                          className="rounded px-1.5 py-0.5 text-[var(--ag-text-secondary)]"
                        >
                          Cancel
                        </button>
                      </span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        ))
      )}
    </div>
  );
};

function groupByRecency(conversations: ConversationSummary[]) {
  const startOfToday = new Date();
  startOfToday.setHours(0, 0, 0, 0);
  const day = 24 * 60 * 60 * 1000;
  const buckets: { label: string; items: ConversationSummary[] }[] = [
    { label: 'Today', items: [] },
    { label: 'Yesterday', items: [] },
    { label: 'Previous 7 days', items: [] },
    { label: 'Older', items: [] },
  ];
  for (const conv of conversations) {
    const ts = new Date(conv.last_activity_at || conv.updated_at || 0).getTime();
    const bucket =
      ts >= startOfToday.getTime() ? 0 : ts >= startOfToday.getTime() - day ? 1 : ts >= startOfToday.getTime() - 7 * day ? 2 : 3;
    buckets[bucket].items.push(conv);
  }
  return buckets.filter((b) => b.items.length > 0);
}
