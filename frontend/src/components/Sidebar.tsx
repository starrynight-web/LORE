'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  Search,
  Plus,
  Settings,
  Sun,
  Moon,
  Sparkles,
  Building2,
  X,
  Check,
} from 'lucide-react';
import { Workspace, Organization } from '@/lib/api';
import { DESTINATIONS } from '@/lib/navigation';
import { useI18n } from '@/lib/i18n';
import { useTheme } from '@/lib/theme';
import { cn } from '@/lib/utils';

export interface SidebarProps {
  activeTab: string;
  setActiveTab: (tab: string) => void;
  workspaces: Workspace[];
  currentWorkspace: Workspace | null;
  onSelectWorkspace: (ws: Workspace) => void;
  onCreateWorkspace?: (name: string) => Promise<void>;
  onOpenUpload?: () => void;
  onOpenSearch?: () => void;
  currentOrg: Organization | null;
  mobileOpen?: boolean;
  onMobileClose?: () => void;
  collapsed?: boolean;
  onToggleCollapse?: () => void;
}

const DEFAULT_DEMO_WORKSPACES: Array<{ id: string; name: string }> = [
  { id: 'ws-gov', name: 'Governance & Security' },
  { id: 'ws-legal', name: 'Dhaka Legal' },
];

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  setActiveTab,
  workspaces,
  currentWorkspace,
  onSelectWorkspace,
  onOpenUpload,
  onOpenSearch,
  currentOrg,
  mobileOpen = false,
  onMobileClose,
}) => {
  const pathname = usePathname();
  const { t } = useI18n();
  const { theme, toggleTheme } = useTheme();
  const isDemo = process.env.NEXT_PUBLIC_DEMO_MODE === 'true';
  const isPlayground = pathname === '/playground' || pathname?.endsWith('/playground');

  const workspaceList =
    workspaces.length > 0
      ? workspaces
      : DEFAULT_DEMO_WORKSPACES.map((w) => ({
          id: w.id,
          name: w.name,
          slug: w.id,
          organization: 'org-1',
          organization_name: 'LORE Enterprise',
          description: '',
          is_default: w.id === 'ws-gov',
          role: 'admin',
        }));

  const handleTabClick = (tab: string) => {
    setActiveTab(tab);
    onMobileClose?.();
  };

  const navContent = (
    <div className="flex h-full flex-col justify-between px-2.5 py-3 select-none">
      <div className="flex flex-col gap-3 overflow-y-auto lore-scroll pr-0.5">
        {/* Top: Logo + Workspace badge */}
        <div className="flex items-center justify-between px-1.5">
          <div className="flex items-center gap-2 min-w-0">
            <div className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-[var(--ag-bg-cta-primary)] text-[var(--ag-text-on-cta)] text-xs font-bold shadow-sm">
              L
            </div>
            <div className="min-w-0">
              <div className="truncate text-xs font-semibold text-[var(--ag-text-primary)]">
                {currentOrg?.name === 'Northstar Org'
                  ? t('org.northstar', 'Northstar Org')
                  : currentOrg?.name || t('sidebar.enterprise_title', 'LORE Enterprise')}
              </div>
              <div className="truncate text-[10px] text-[var(--ag-text-muted)]">
                {currentWorkspace?.name || t('sidebar.default_workspace', 'Governance & Security')}
              </div>
            </div>
          </div>
          {onMobileClose && (
            <button
              type="button"
              onClick={onMobileClose}
              aria-label="Close navigation"
              className="inline-flex size-7 items-center justify-center rounded-md text-[var(--ag-text-muted)] hover:bg-[var(--ag-bg-control)] hover:text-[var(--ag-text-primary)] md:hidden"
            >
              <X className="size-4" />
            </button>
          )}
        </div>

        {/* Search + Quick Upload */}
        <div className="flex flex-col gap-1.5">
          {onOpenSearch && (
            <button
              type="button"
              onClick={() => {
                onOpenSearch();
                onMobileClose?.();
              }}
              className="flex h-8 w-full items-center justify-between rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-surface)] px-2.5 text-xs text-[var(--ag-text-muted)] transition-colors hover:border-[var(--ag-border-default)] hover:text-[var(--ag-text-primary)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none"
            >
              <span className="flex items-center gap-2">
                <Search className="size-3.5" />
                <span>{t('common.search', 'Search')}…</span>
              </span>
              <kbd className="rounded bg-[var(--ag-bg-control)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--ag-text-muted)]">
                ⌘K
              </kbd>
            </button>
          )}
          {onOpenUpload && (
            <button
              type="button"
              onClick={() => {
                onOpenUpload();
                onMobileClose?.();
              }}
              className="flex h-8 w-full items-center justify-center gap-1.5 rounded-lg bg-[var(--ag-bg-cta-primary)] px-2.5 text-xs font-medium text-[var(--ag-text-on-cta)] transition-opacity hover:opacity-90 focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none"
            >
              <Plus className="size-3.5" />
              <span>{t('common.upload', 'Upload Document')}</span>
            </button>
          )}
        </div>

        {/* Primary Navigation */}
        <nav aria-label="Primary" className="flex flex-col gap-3">
          {/* Playground (Demo mode only) */}
          {isDemo && (
            <div className="flex flex-col gap-0.5">
              <Link
                href="/playground"
                onClick={() => onMobileClose?.()}
                className={cn(
                  'flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none',
                  isPlayground
                    ? 'bg-[var(--ag-bg-control)] text-[var(--ag-text-primary)]'
                    : 'text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control)]/60 hover:text-[var(--ag-text-primary)]'
                )}
              >
                <Sparkles className="size-3.5 shrink-0 text-[var(--ag-text-link)]" />
                <span className="truncate">{t('sidebar.playground', 'Playground')}</span>
              </Link>
            </div>
          )}

          {/* Destinations from navigation.ts */}
          {DESTINATIONS.map((dest) => {
            const isSingle = dest.views.length === 1;
            if (isSingle) {
              const view = dest.views[0];
              const Icon = view.icon;
              const isActive = !isPlayground && activeTab === view.tab;
              return (
                <div key={dest.id} className="flex flex-col gap-0.5">
                  <button
                    type="button"
                    onClick={() => handleTabClick(view.tab)}
                    className={cn(
                      'flex w-full items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none',
                      isActive
                        ? 'bg-[var(--ag-bg-control)] text-[var(--ag-text-primary)]'
                        : 'text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control)]/60 hover:text-[var(--ag-text-primary)]'
                    )}
                  >
                    <Icon className="size-3.5 shrink-0" />
                    <span className="truncate">{t(view.labelKey, view.fallback)}</span>
                  </button>
                </div>
              );
            }

            return (
              <div key={dest.id} className="flex flex-col gap-0.5">
                <div className="px-2.5 pb-0.5 text-[10px] font-semibold tracking-wider text-[var(--ag-text-muted)] uppercase">
                  {t(dest.labelKey, dest.fallback)}
                </div>
                {dest.views.map((view) => {
                  const Icon = view.icon;
                  const isActive = !isPlayground && activeTab === view.tab;
                  return (
                    <button
                      key={view.tab}
                      type="button"
                      onClick={() => handleTabClick(view.tab)}
                      className={cn(
                        'flex w-full items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none',
                        isActive
                          ? 'bg-[var(--ag-bg-control)] text-[var(--ag-text-primary)]'
                          : 'text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control)]/60 hover:text-[var(--ag-text-primary)]'
                      )}
                    >
                      <Icon className="size-3.5 shrink-0" />
                      <span className="truncate">{t(view.labelKey, view.fallback)}</span>
                    </button>
                  );
                })}
              </div>
            );
          })}

          {/* Workspaces Group */}
          <div className="flex flex-col gap-0.5">
            <div className="px-2.5 pb-0.5 text-[10px] font-semibold tracking-wider text-[var(--ag-text-muted)] uppercase">
              {t('sidebar.workspaces', 'Workspaces')}
            </div>
            {workspaceList.map((ws) => {
              const isSelected = currentWorkspace?.id === ws.id;
              return (
                <button
                  key={ws.id}
                  type="button"
                  onClick={() => {
                    onSelectWorkspace(ws);
                    onMobileClose?.();
                  }}
                  className={cn(
                    'flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none',
                    isSelected
                      ? 'bg-[var(--ag-bg-control)] text-[var(--ag-text-primary)]'
                      : 'text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control)]/60 hover:text-[var(--ag-text-primary)]'
                  )}
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <Building2 className="size-3.5 shrink-0" />
                    <span className="truncate">{ws.name}</span>
                  </span>
                  {isSelected && <Check className="size-3 shrink-0 text-[var(--ag-text-link)]" />}
                </button>
              );
            })}
          </div>
        </nav>
      </div>

      {/* Bottom: Settings + Theme Toggle */}
      <div className="mt-2 flex items-center justify-between gap-1 border-t border-[var(--ag-border-subtle)] pt-2.5">
        <button
          type="button"
          onClick={() => handleTabClick('settings')}
          className={cn(
            'flex flex-1 items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none',
            !isPlayground && (activeTab === 'settings' || activeTab === 'api_connect' || activeTab === 'mcp_server')
              ? 'bg-[var(--ag-bg-control)] text-[var(--ag-text-primary)]'
              : 'text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control)]/60 hover:text-[var(--ag-text-primary)]'
          )}
        >
          <Settings className="size-3.5 shrink-0" />
          <span>{t('sidebar.settings', 'Settings')}</span>
        </button>
        <button
          type="button"
          onClick={toggleTheme}
          aria-label="Toggle theme"
          className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg text-[var(--ag-text-secondary)] transition-colors hover:bg-[var(--ag-bg-control)] hover:text-[var(--ag-text-primary)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none"
        >
          {theme === 'dark' ? <Sun className="size-3.5" /> : <Moon className="size-3.5" />}
        </button>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop floating rail */}
      <aside className="hidden w-56 shrink-0 flex-col bg-[var(--ag-bg-shell)] md:flex">
        {navContent}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/50 backdrop-blur-xs"
            onClick={onMobileClose}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex h-full w-64 flex-col border-r border-[var(--ag-border-default)] bg-[var(--ag-bg-shell)] shadow-xl">
            {navContent}
          </aside>
        </div>
      )}
    </>
  );
};
