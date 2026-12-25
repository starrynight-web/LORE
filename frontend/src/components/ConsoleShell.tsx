'use client';

import React, { useState } from 'react';
import { Menu } from 'lucide-react';
import { toast } from 'sonner';
import { Workspace, Organization } from '@/lib/api';
import { resetEnterpriseDemo } from '@/lib/demo/store';
import { WindowTopBar } from '@/components/WindowTopBar';
import { Sidebar } from '@/components/Sidebar';
import { StatusBar } from '@/components/StatusBar';
import { DemoSetup } from '@/components/DemoSetup';

export interface ConsoleShellProps {
  activeTab: string;
  onTabChange: (tab: string) => void;
  workspaces?: Workspace[];
  currentWorkspace?: Workspace | null;
  onSelectWorkspace?: (ws: Workspace) => void;
  onCreateWorkspace?: (name: string) => Promise<void>;
  onOpenUpload?: () => void;
  onOpenSearch?: () => void;
  onOpenDemoSetup?: () => void;
  currentOrg?: Organization | null;
  isSyncing?: boolean;
  lastSynced?: Date | null;
  children: React.ReactNode;
}

export function ConsoleShell({
  activeTab,
  onTabChange,
  workspaces = [],
  currentWorkspace = null,
  onSelectWorkspace = () => {},
  onCreateWorkspace,
  onOpenUpload,
  onOpenSearch = () => {},
  onOpenDemoSetup,
  currentOrg = null,
  isSyncing = false,
  lastSynced = null,
  children,
}: ConsoleShellProps) {
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [localDemoSetupOpen, setLocalDemoSetupOpen] = useState(false);
  const isDemo = process.env.NEXT_PUBLIC_DEMO_MODE === 'true';

  const handleResetDemo = () => {
    resetEnterpriseDemo();
    toast.success('Demo workspace reset to seeded state');
    window.location.reload();
  };

  const handleConfigureDemo = () => {
    if (onOpenDemoSetup) {
      onOpenDemoSetup();
    } else {
      setLocalDemoSetupOpen(true);
    }
  };

  return (
    <div className="relative flex h-screen w-full flex-col overflow-hidden bg-[var(--ag-bg-shell)] text-[var(--ag-text-primary)]">
      {isDemo && (
        <div className="flex h-9 shrink-0 items-center gap-2.5 overflow-x-auto border-b border-[var(--ag-border-subtle)] bg-[var(--ag-bg-surface)] px-3 text-[12px]">
          <a
            href="https://lore.unleft.space"
            className="shrink-0 font-medium text-[var(--ag-text-link)] hover:underline"
          >
            ← LORE
          </a>
          <a
            href="https://lore.unleft.space/demo/solo/playground"
            className="shrink-0 text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
          >
            Solo
          </a>
          <a
            href="https://lore.unleft.space/demo/team"
            className="shrink-0 text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
          >
            Team
          </a>
          <a
            href="https://lore.unleft.space/demo/enterprise/playground"
            className="shrink-0 rounded-full bg-[var(--ag-bg-control)] px-2.5 py-0.5 font-medium text-[var(--ag-text-primary)]"
          >
            Enterprise
          </a>
          <span className="hidden shrink-0 items-center gap-1.5 rounded-full border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] px-2.5 py-0.5 text-[11px] text-[var(--ag-text-muted)] lg:inline-flex">
            Interactive Sandbox · Seeded Data ·{' '}
            <a
              href="https://github.com/starrynight-web/LORE/tree/enterprise"
              target="_blank"
              rel="noreferrer"
              className="underline hover:text-[var(--ag-text-primary)]"
            >
              Local Stack on GitHub
            </a>
          </span>
          <div className="ml-auto flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={handleConfigureDemo}
              className="rounded-md border border-[var(--ag-border-control)] px-2 py-0.5 text-[11px] font-medium transition-colors hover:bg-[var(--ag-bg-control)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none"
            >
              Configure demo
            </button>
            <button
              type="button"
              onClick={handleResetDemo}
              className="rounded-md border border-[var(--ag-border-control)] px-2 py-0.5 text-[11px] font-medium transition-colors hover:bg-[var(--ag-bg-control)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] focus-visible:outline-none"
            >
              Reset demo
            </button>
          </div>
        </div>
      )}

      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:bg-[var(--ag-bg-surface)] focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:shadow-lg"
      >
        Skip to content
      </a>

      <WindowTopBar onTabChange={onTabChange} onOpenSearch={onOpenSearch} />

      {/* Mobile top bar */}
      <div className="flex h-11 shrink-0 items-center justify-between border-b border-[var(--ag-border-subtle)] bg-[var(--ag-bg-shell)] px-3 md:hidden">
        <button
          type="button"
          onClick={() => setMobileSidebarOpen(true)}
          aria-label="Open navigation"
          className="inline-flex size-8 items-center justify-center rounded-md text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control)]"
        >
          <Menu className="size-4" />
        </button>
        <span className="text-xs font-semibold">LORE Enterprise</span>
        <div className="w-8" />
      </div>

      <div className="flex min-h-0 w-full flex-1">
        <Sidebar
          activeTab={activeTab}
          setActiveTab={onTabChange}
          workspaces={workspaces}
          currentWorkspace={currentWorkspace}
          onSelectWorkspace={onSelectWorkspace}
          onCreateWorkspace={onCreateWorkspace}
          onOpenUpload={onOpenUpload}
          onOpenSearch={onOpenSearch}
          currentOrg={currentOrg}
          mobileOpen={mobileSidebarOpen}
          onMobileClose={() => setMobileSidebarOpen(false)}
        />

        <div
          className="mx-2 mb-2 flex min-w-0 flex-1 flex-col overflow-hidden rounded-xl border border-[var(--ag-border-canvas)] md:my-2.5 md:mr-2.5 md:ml-0"
          style={{ background: 'var(--lore-canvas)' }}
        >
          <div className="lore-scroll h-full w-full overflow-y-auto">
            <main id="content" className="mx-auto flex min-h-full w-full max-w-[1280px] flex-col px-4 py-4 sm:px-6 md:py-5">
              {children}
            </main>
          </div>
        </div>
      </div>

      <div className="hidden md:block">
        <StatusBar isSyncing={isSyncing} lastSynced={lastSynced} />
      </div>

      {localDemoSetupOpen && (
        <DemoSetup
          onDone={() => {
            setLocalDemoSetupOpen(false);
            window.location.reload();
          }}
        />
      )}
    </div>
  );
}
