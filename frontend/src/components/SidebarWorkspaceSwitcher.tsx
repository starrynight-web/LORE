'use client';

import React, { useState } from 'react';
import { Check, Copy, Loader2, Plus, Search } from 'lucide-react';
import { api, Organization, Workspace } from '@/lib/api';

interface SidebarWorkspaceSwitcherProps {
  workspaces: Workspace[];
  currentWorkspace: Workspace | null;
  currentOrg: Organization | null;
  onSelectWorkspace: (ws: Workspace) => void;
  onWorkspaceCreated?: (ws: Workspace) => void;
  onClose: () => void;
}

const SEARCH_THRESHOLD = 6;

export const SidebarWorkspaceSwitcher: React.FC<SidebarWorkspaceSwitcherProps> = ({
  workspaces,
  currentWorkspace,
  currentOrg,
  onSelectWorkspace,
  onWorkspaceCreated,
  onClose,
}) => {
  const [search, setSearch] = useState('');
  const [isCreating, setIsCreating] = useState(false);
  const [newWsName, setNewWsName] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const query = search.trim().toLowerCase();
  const filtered = query
    ? workspaces.filter(
        (ws) =>
          ws.name.toLowerCase().includes(query) ||
          (ws.organization_name || '').toLowerCase().includes(query)
      )
    : workspaces;

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const orgId = currentOrg?.id || currentWorkspace?.organization;
    if (!orgId) {
      setCreateError('No active organization found.');
      return;
    }
    const name = newWsName.trim();
    if (!name) return;

    setIsSubmitting(true);
    setCreateError(null);
    try {
      const newWs = await api.createWorkspace({
        organization: orgId,
        name,
        slug: name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '') || 'workspace',
        description: 'Enterprise sovereign partition',
      });
      setNewWsName('');
      setIsCreating(false);
      if (onWorkspaceCreated) onWorkspaceCreated(newWs);
      else onSelectWorkspace(newWs);
      onClose();
    } catch (err: unknown) {
      setCreateError(err instanceof Error ? err.message : 'Failed to create workspace.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      className="rounded-xl border p-1.5 space-y-1"
      style={{
        borderColor: 'var(--ag-border-subtle)',
        backgroundColor: 'var(--ag-bg-surface)',
        boxShadow: 'var(--ag-shadow-card)',
      }}
    >
      <div className="flex items-center justify-between px-1.5 pt-0.5">
        <span className="text-[10px] font-semibold tracking-[0.04em] uppercase text-[var(--ag-text-muted)]">
          Workspaces
        </span>
        <span className="text-[10px] font-mono text-[var(--ag-text-muted)] tabular-nums">
          {workspaces.length}
        </span>
      </div>

      {workspaces.length >= SEARCH_THRESHOLD && (
        <div
          className="flex items-center gap-1.5 h-7 px-2 rounded-md border"
          style={{
            borderColor: 'var(--ag-border-subtle)',
            backgroundColor: 'var(--ag-bg-control-subtle)',
          }}
        >
          <Search className="w-3 h-3 text-[var(--ag-text-muted)] shrink-0" aria-hidden="true" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter workspaces…"
            aria-label="Filter workspaces"
            className="bg-transparent w-full text-[12px] text-[var(--ag-text-primary)] placeholder:text-[var(--ag-text-muted)] focus:outline-none"
          />
        </div>
      )}

      <ul className="max-h-56 overflow-y-auto space-y-px" role="listbox" aria-label="Workspaces">
        {filtered.length === 0 && (
          <li className="px-2 py-2 text-[12px] text-[var(--ag-text-muted)]">No matching workspaces.</li>
        )}
        {filtered.map((ws) => {
          const isSelected = currentWorkspace?.id === ws.id;
          return (
            <li key={ws.id} role="option" aria-selected={isSelected}>
              <div
                className={[
                  'group w-full flex items-center gap-2 rounded-lg px-2 py-1.5 transition-colors',
                  isSelected ? 'bg-[var(--ag-bg-control)]' : 'hover:bg-[var(--ag-bg-control-subtle)]',
                ].join(' ')}
              >
                <button
                  type="button"
                  onClick={() => {
                    if (!isSelected) onSelectWorkspace(ws);
                    onClose();
                  }}
                  className="min-w-0 flex-1 text-left cursor-pointer"
                >
                  <div className="text-[12.5px] font-medium text-[var(--ag-text-primary)] truncate" title={ws.name}>
                    {ws.name}
                  </div>
                  <div className="text-[11px] text-[var(--ag-text-muted)] truncate capitalize">
                    {ws.is_default ? 'Default · ' : ''}
                    {(ws.role || 'member').replace(/_/g, ' ')}
                  </div>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard.writeText(ws.id);
                    setCopiedId(ws.id);
                    setTimeout(() => setCopiedId(null), 1500);
                  }}
                  title={`Copy workspace UUID (${ws.id})`}
                  aria-label="Copy workspace UUID"
                  className="hidden group-hover:grid group-focus-within:grid size-6 place-items-center rounded-md text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)] cursor-pointer shrink-0"
                >
                  {copiedId === ws.id ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                </button>
                {isSelected && (
                  <Check className="w-3.5 h-3.5 text-[var(--ag-text-primary)] shrink-0" aria-hidden="true" />
                )}
              </div>
            </li>
          );
        })}
      </ul>

      <div className="border-t pt-1" style={{ borderColor: 'var(--ag-border-subtle)' }}>
        {isCreating ? (
          <form onSubmit={handleCreate} className="p-1 space-y-1.5">
            <input
              type="text"
              autoFocus
              value={newWsName}
              onChange={(e) => setNewWsName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') {
                  e.stopPropagation();
                  setIsCreating(false);
                }
              }}
              placeholder="Workspace name"
              aria-label="New workspace name"
              className="w-full h-7 px-2 rounded-md border text-[12px] focus:outline-none focus:ring-2 focus:ring-[var(--lavender-deep)]"
              style={{
                borderColor: 'var(--ag-border-default)',
                backgroundColor: 'var(--ag-bg-control-subtle)',
                color: 'var(--ag-text-primary)',
              }}
            />
            {createError && <div className="text-[11px] text-[var(--red-text)]">{createError}</div>}
            <div className="flex items-center justify-end gap-1.5">
              <button
                type="button"
                onClick={() => {
                  setIsCreating(false);
                  setCreateError(null);
                }}
                className="h-6 px-2 rounded-md text-[11px] font-medium text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control-subtle)] cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={!newWsName.trim() || isSubmitting}
                className="ag-cta-primary h-6 px-2.5 text-[11px] font-medium flex items-center gap-1 disabled:opacity-50 cursor-pointer"
              >
                {isSubmitting && <Loader2 className="w-3 h-3 animate-spin" aria-hidden="true" />}
                Create
              </button>
            </div>
          </form>
        ) : (
          <button
            type="button"
            onClick={() => {
              setIsCreating(true);
              setCreateError(null);
              setNewWsName(search);
            }}
            className="w-full h-8 px-2 rounded-lg flex items-center gap-2 text-[12.5px] text-[var(--ag-text-secondary)] hover:text-[var(--ag-text-primary)] hover:bg-[var(--ag-bg-control-subtle)] transition-colors cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" aria-hidden="true" />
            New workspace
          </button>
        )}
      </div>
    </div>
  );
};
