'use client';

import React, { useState, useEffect } from 'react';
import { Sidebar } from '@/components/Sidebar';
import { Header } from '@/components/Header';
import { OverviewView } from '@/components/OverviewView';
import { DocumentList } from '@/components/DocumentList';
import { IngestionActivityView } from '@/components/IngestionActivityView';
import { GovernedRAGView } from '@/components/GovernedRAGView';
import { ReviewQueueView } from '@/components/ReviewQueueView';
import { AuditView } from '@/components/AuditView';
import { UploadModal } from '@/components/UploadModal';
import { DocumentDetailModal } from '@/components/DocumentDetailModal';
import { RealtimeOCRStudio } from '@/components/RealtimeOCRStudio';
import { AuthModal } from '@/components/AuthModal';
import { OrganizationSettingsView } from '@/components/OrganizationSettingsView';
import { EmailConnectorView } from '@/components/EmailConnectorView';
import { KnowledgeGridView } from '@/components/KnowledgeGridView';
import { EnterpriseConnectorsView } from '@/components/EnterpriseConnectorsView';
import { ConnectLoreView } from '@/components/ConnectLoreView';
import { CommandPalette } from '@/components/CommandPalette';
import { StatusBar } from '@/components/StatusBar';
import { DestinationTabs } from '@/components/DestinationTabs';
import { DemoSetup } from '@/components/DemoSetup';
import { EnterpriseWalkthrough } from '@/components/EnterpriseWalkthrough';
import { isActiveJobStatus } from '@/lib/ingestionTracker';
import { resetEnterpriseDemo } from '@/lib/demo/store';
import { 
  api, 
  Workspace, 
  Organization, 
  Collection, 
  SourceDocument, 
  IngestionJob, 
  AuditEvent,
  User as UserType,
  type EnterpriseOnboardingState,
} from '@/lib/api';

export default function Home() {
  const [activeTab, setActiveTab] = useState('overview');
  const [currentUser, setCurrentUser] = useState<UserType | null>(null);
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(false);
  const [isGuestMode, setIsGuestMode] = useState<boolean>(true);
  const [isAuthModalOpen, setIsAuthModalOpen] = useState<boolean>(false);
  const [currentOrg, setCurrentOrg] = useState<Organization | null>(null);
  const [currentWorkspace, setCurrentWorkspace] = useState<Workspace | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [collections, setCollections] = useState<Collection[]>([]);
  const [documents, setDocuments] = useState<SourceDocument[]>([]);
  const [jobs, setJobs] = useState<IngestionJob[]>([]);
  const [reviewDocs, setReviewDocs] = useState<SourceDocument[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);

  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [uploadIntakeMode, setUploadIntakeMode] = useState<'files' | 'zip' | 'scraper'>('files');
  const [isCommandPaletteOpen, setIsCommandPaletteOpen] = useState(false);
  const [isWorkspaceSwitcherOpen, setIsWorkspaceSwitcherOpen] = useState(false);
  const [selectedDocument, setSelectedDocument] = useState<SourceDocument | null>(null);
  const [ragScopedDocId, setRagScopedDocId] = useState<string | undefined>(undefined);
  const [isLoading, setIsLoading] = useState(true);
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [lastSyncedDate, setLastSyncedDate] = useState<Date | null>(null);
  const [isSyncing, setIsSyncing] = useState<boolean>(false);
  const [onboarding, setOnboarding] = useState<EnterpriseOnboardingState | null>(null);

  useEffect(() => {
    setLastSyncedDate(new Date());
  }, []);

  // Narrow: drawer closed. Desktop: sidebar always open (solo pattern).
  useEffect(() => {
    if (typeof window === 'undefined') return;
    const mq = window.matchMedia('(max-width: 767px)');
    const onChange = () => setIsSidebarOpen(!mq.matches);
    onChange();
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  // Authenticate and load initial data
  const loadWorkspaceData = async (wsId: string) => {
    setIsSyncing(true);
    try {
      const [docs, cList, jList, rList, aList] = await Promise.all([
        api.getDocuments(wsId),
        api.getCollections(wsId),
        api.getJobs(wsId),
        api.getReviewQueue(wsId),
        api.getAuditEvents(wsId),
      ]);
      setDocuments(docs);
      setCollections(cList);
      setJobs(jList);
      setReviewDocs(rList);
      setAuditEvents(aList);
      setLastSyncedDate(new Date());
    } catch (err) {
      console.error("Error loading workspace data:", err);
    } finally {
      setIsSyncing(false);
    }
  };

  const handleAuthSuccess = async (data: { user: UserType; organizations?: Organization[] }, isGuest: boolean = false) => {
    setIsLoading(true);
    setCurrentUser(data.user);
    setIsAuthenticated(true);
    setIsGuestMode(isGuest);
    try {
      const wsList = await api.getWorkspaces();
      setWorkspaces(wsList);

      if (wsList.length > 0) {
        const defaultWs = wsList.find((ws: Workspace) => ws.is_default) || wsList[0];
        setCurrentWorkspace(defaultWs);
        setCurrentOrg({
          id: defaultWs.organization,
          name: defaultWs.organization_name,
          slug: defaultWs.organization_name.toLowerCase().replace(/[^a-z0-9]+/g, '-'),
          description: '',
          role: defaultWs.role
        });
        await loadWorkspaceData(defaultWs.id);
      } else {
        setCurrentWorkspace(null);
        setDocuments([]);
      }
    } catch (err) {
      console.error("Post-auth error:", err);
    } finally {
      setIsLoading(false);
    }
    try {
      setOnboarding(await api.getOnboarding());
    } catch {
      setOnboarding({ completed: true, step: 'done' });
    }
  };

  const handleWorkspaceCreated = async (newWs: Workspace) => {
    try {
      const wsList = await api.getWorkspaces();
      setWorkspaces(wsList);
      setCurrentWorkspace(newWs);
      await loadWorkspaceData(newWs.id);
    } catch (err) {
      console.error('Failed to reload workspaces after creation:', err);
    }
  };

  const handleLogout = async () => {
    await api.logout();
    setIsAuthenticated(false);
    setIsAuthModalOpen(true);
  };

  useEffect(() => {
    const checkSession = async () => {
      setIsLoading(true);
      try {
        const meData = await api.me();
        await handleAuthSuccess(meData, false);
      } catch (err) {
        api.clearToken();
        try {
          const guestRes = await api.login('admin@northstar.demo', 'Northstar2026!');
          await handleAuthSuccess(guestRes, true);
        } catch (guestErr) {
          console.error("Guest mode auto-connect error:", guestErr);
          setIsAuthenticated(false);
          setIsAuthModalOpen(true);
        }
      } finally {
        setIsLoading(false);
      }
    };

    checkSession();
  }, []);

  // Poll for background ingestion updates while any job is active (queued/extracting/normalizing/chunking/embedding/indexing)
  useEffect(() => {
    if (!currentWorkspace) return;
    const interval = setInterval(() => {
      const hasActive = jobs.some(j => isActiveJobStatus(j.status));
      if (hasActive) {
        api.getJobs(currentWorkspace.id).then(setJobs).catch(() => {});
        api.getDocuments(currentWorkspace.id).then(setDocuments).catch(() => {});
        setLastSyncedDate(new Date());
      }
    }, 2500);
    return () => clearInterval(interval);
  }, [currentWorkspace, jobs]);

  // Global Keyboard Shortcuts (⌘K for Command Palette, ⌘U for Ingest Sheet, Esc to close)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      const isMac = typeof navigator !== 'undefined' && navigator.platform.toUpperCase().indexOf('MAC') >= 0;
      const cmdOrCtrl = isMac ? e.metaKey : e.ctrlKey;

      if (cmdOrCtrl && (e.key === 'k' || e.key === 'K')) {
        e.preventDefault();
        setIsCommandPaletteOpen(prev => !prev);
      } else if (cmdOrCtrl && (e.key === 'u' || e.key === 'U')) {
        e.preventDefault();
        handleOpenUploadWithMode('files');
      } else if (e.key === 'Escape') {
        if (isCommandPaletteOpen) setIsCommandPaletteOpen(false);
        if (isWorkspaceSwitcherOpen) setIsWorkspaceSwitcherOpen(false);
        if (isUploadModalOpen) setIsUploadModalOpen(false);
        if (selectedDocument) setSelectedDocument(null);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isCommandPaletteOpen, isWorkspaceSwitcherOpen, isUploadModalOpen, selectedDocument]);

  const handleRefreshCurrentWorkspace = () => {
    if (currentWorkspace) {
      loadWorkspaceData(currentWorkspace.id);
    }
  };

  const handleUploadSuccess = (docId: string, jobId: string) => {
    handleRefreshCurrentWorkspace();
    setActiveTab('activity');
  };

  const handleOpenUploadWithMode = (mode: 'files' | 'zip' | 'scraper' = 'files') => {
    if (!currentWorkspace && workspaces.length > 0) {
      const defaultWs = workspaces[0];
      setCurrentWorkspace(defaultWs);
      loadWorkspaceData(defaultWs.id);
    }
    setUploadIntakeMode(mode);
    setIsUploadModalOpen(true);
  };

  const activeJobsCount = jobs.filter(j => isActiveJobStatus(j.status)).length;

  return (
    <div
      className="ag-shell flex h-screen flex-col overflow-hidden transition-colors duration-200 select-none relative"
      style={{
        backgroundColor: 'var(--ag-bg-shell)',
        color: 'var(--text-primary)',
      }}
    >
      {process.env.NEXT_PUBLIC_DEMO_MODE === "true" ? (
        <div className="flex h-9 shrink-0 items-center gap-3 border-b border-[var(--ag-border-subtle)] bg-[var(--ag-bg-surface)] px-3 text-[12px]">
          <a href="/" className="font-medium text-[var(--ag-text-link)]">← LORE</a>
          <a href="/demo/solo/playground" className="text-[var(--ag-text-muted)]">Solo</a>
          <a href="/demo/team" className="text-[var(--ag-text-muted)]">Team</a>
          <span className="rounded-full bg-[var(--ag-bg-control)] px-2 py-0.5 font-medium">Enterprise</span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] px-2.5 py-0.5 text-[11px] text-[var(--ag-text-muted)]">
            Interactive Sandbox · Seeded Data ·{" "}
            <a
              href="https://github.com/starrynight-web/LORE/tree/enterprise"
              target="_blank"
              rel="noreferrer"
              className="underline hover:text-[var(--ag-text-primary)]"
            >
              Local Stack on GitHub
            </a>
          </span>
          <button
            type="button"
            className="ml-auto rounded-md border border-[var(--ag-border-control)] px-2 py-0.5 text-[11.5px] hover:bg-[var(--ag-bg-control-subtle)]"
            onClick={() => {
              void api.saveOnboarding({ step: 'welcome', completed: false }).catch(() => undefined);
              setOnboarding({ completed: false, step: 'welcome' });
            }}
          >
            Configure demo
          </button>
          <button
            type="button"
            className="rounded-md border border-[var(--ag-border-control)] px-2 py-0.5 text-[11.5px] hover:bg-[var(--ag-bg-control-subtle)]"
            onClick={() => {
              resetEnterpriseDemo();
              window.location.reload();
            }}
          >
            Reset demo
          </button>
        </div>
      ) : null}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:top-3 focus:left-3 focus:z-50 focus:px-3 focus:py-2 focus:bg-[var(--bg-card)] focus:text-[var(--text-primary)] focus:border focus:border-[var(--border)] focus:rounded-lg focus:shadow-md text-xs font-semibold"
      >
        Skip to main content
      </a>

      {/* Mobile-only SiteHeader (solo: desktop has no dense top bar) */}
      <div className="md:hidden shrink-0">
        <Header
          currentUser={currentUser}
          currentOrg={currentOrg}
          currentWorkspace={currentWorkspace}
          workspaces={workspaces}
          isGuestMode={isGuestMode}
          onSelectWorkspace={(ws) => {
            setCurrentWorkspace(ws);
            loadWorkspaceData(ws.id);
          }}
          onOpenUpload={handleOpenUploadWithMode}
          onSearchClick={() => setIsCommandPaletteOpen(true)}
          onLogout={handleLogout}
          onOpenAuthModal={() => setIsAuthModalOpen(true)}
          isSidebarOpen={isSidebarOpen}
          onToggleSidebar={() => setIsSidebarOpen(!isSidebarOpen)}
          onNavigateTab={setActiveTab}
          onOpenWorkspaceSwitcher={() => {
            setIsSidebarOpen(true);
            setIsWorkspaceSwitcherOpen(true);
          }}
        />
      </div>

      <div className="flex min-h-0 w-full flex-1 md:py-2.5 md:pr-2.5 md:pl-0">
        {/* Accordion sidebar — drawer under mobile header */}
        <Sidebar
          activeTab={activeTab}
          setActiveTab={(tab) => {
            setActiveTab(tab);
            if (typeof window !== 'undefined' && window.innerWidth < 768) {
              setIsSidebarOpen(false);
            }
          }}
          reviewCount={reviewDocs.length}
          activeJobsCount={activeJobsCount}
          isOpen={isSidebarOpen}
          onClose={() => setIsSidebarOpen(false)}
          currentOrg={currentOrg}
          currentWorkspace={currentWorkspace}
          workspaces={workspaces}
          onSelectWorkspace={(ws) => {
            setCurrentWorkspace(ws);
            loadWorkspaceData(ws.id);
          }}
          onOpenCommandPalette={() => setIsCommandPaletteOpen(true)}
          isWorkspaceMenuOpen={isWorkspaceSwitcherOpen}
          onWorkspaceMenuOpenChange={setIsWorkspaceSwitcherOpen}
          onWorkspaceCreated={handleWorkspaceCreated}
          onOpenUpload={() => handleOpenUploadWithMode('files')}
          currentUser={currentUser}
          isGuestMode={isGuestMode}
          onLogout={handleLogout}
          onOpenAuthModal={() => setIsAuthModalOpen(true)}
          onOpenWalkthrough={() => {
            void api.saveOnboarding({ step: 'welcome', completed: false }).catch(() => undefined);
            setOnboarding({ completed: false, step: 'welcome' });
          }}
          mobileInsetTop
        />

        {/* Floating rounded canvas (solo Shell pattern) */}
        <div className="ag-main-canvas mx-2 mb-2 flex min-w-0 flex-1 flex-col overflow-hidden md:mx-0 md:mb-0 md:ml-0 md:mr-0">
        {/* Canvas content */}
        <main
          id="main-content"
          className="flex-1 overflow-y-auto px-4 py-4 sm:px-6 md:px-8 md:py-6 transition-colors duration-200"
        >
          {isLoading ? (
            <div className="flex flex-col items-center justify-center h-full space-y-3">
              <div 
                className="w-8 h-8 border-2 border-t-transparent rounded-full animate-spin"
                style={{
                  borderColor: 'var(--accent)',
                  borderTopColor: 'transparent',
                }}
              />
              <div className="text-xs font-semibold text-[var(--text-secondary)]">Connecting to LORE Enterprise Grid...</div>
            </div>
          ) : (
            <>
              <DestinationTabs
                activeTab={activeTab}
                onSelect={setActiveTab}
                counts={{
                  review: { value: reviewDocs.length, warning: true },
                  activity: { value: activeJobsCount },
                }}
              />

              {activeTab === 'overview' && (
                <OverviewView
                  documents={documents}
                  jobs={jobs}
                  onOpenUpload={handleOpenUploadWithMode}
                  onNavigate={setActiveTab}
                  currentWorkspace={currentWorkspace}
                  currentOrg={currentOrg}
                  onRefresh={handleRefreshCurrentWorkspace}
                />
              )}

              {activeTab === 'knowledge_grid' && (
                <KnowledgeGridView
                  workspaceId={currentWorkspace?.id}
                  onNavigateToDocs={() => setActiveTab('documents')}
                />
              )}

              {activeTab === 'ocr' && (
                <RealtimeOCRStudio
                  workspaceId={currentWorkspace?.id}
                  collections={collections}
                  onDocumentSaved={() => handleRefreshCurrentWorkspace()}
                  onNavigateToRAG={(docId) => {
                    if (docId) setRagScopedDocId(docId);
                    setActiveTab('rag');
                  }}
                />
              )}

              {activeTab === 'documents' && (
                <DocumentList
                  documents={documents}
                  collections={collections}
                  onSelectDocument={(doc) => setSelectedDocument(doc)}
                  onRefresh={handleRefreshCurrentWorkspace}
                  onAskAgent={(docId) => {
                    setRagScopedDocId(docId);
                    setActiveTab('rag');
                  }}
                />
              )}

              {activeTab === 'connectors' && (
                <EnterpriseConnectorsView
                  workspaceId={currentWorkspace?.id}
                  onOpenWebScraperModal={() => handleOpenUploadWithMode('scraper')}
                />
              )}

              {activeTab === 'email_connect' && currentWorkspace && (
                <EmailConnectorView
                  workspaceId={currentWorkspace.id}
                  onNavigateToDocs={() => {
                    handleRefreshCurrentWorkspace();
                    setActiveTab('documents');
                  }}
                />
              )}

              {activeTab === 'activity' && (
                <IngestionActivityView
                  jobs={jobs}
                  workspaceId={currentWorkspace?.id}
                  onRefresh={handleRefreshCurrentWorkspace}
                />
              )}

              {activeTab === 'rag' && currentWorkspace && (
                <GovernedRAGView
                  workspaceId={currentWorkspace.id}
                  documents={documents}
                  initialDocumentId={ragScopedDocId}
                  onNavigate={setActiveTab}
                />
              )}

              {activeTab === 'review' && (
                <ReviewQueueView
                  documents={reviewDocs}
                  workspaceId={currentWorkspace?.id}
                  onRefresh={handleRefreshCurrentWorkspace}
                  onInspectDocument={(doc) => setSelectedDocument(doc)}
                />
              )}

              {activeTab === 'audit' && (
                <AuditView
                  events={auditEvents}
                  onRefresh={handleRefreshCurrentWorkspace}
                />
              )}

              {activeTab === 'connect_lore' && (
                <ConnectLoreView workspaceId={currentWorkspace?.id} />
              )}

              {(activeTab === 'settings' || activeTab === 'api_connect' || activeTab === 'mcp_server') && (
                <OrganizationSettingsView
                  currentOrg={currentOrg}
                  currentWorkspace={currentWorkspace}
                  userRole={currentOrg?.role}
                  onRefreshOrg={handleRefreshCurrentWorkspace}
                  initialSection={activeTab === 'api_connect' ? 'api' : activeTab === 'mcp_server' ? 'mcp' : 'all'}
                />
              )}

              {activeTab === 'governance_layers' && (
                <OrganizationSettingsView
                  mode="layers"
                  currentOrg={currentOrg}
                  currentWorkspace={currentWorkspace}
                  userRole={currentOrg?.role}
                  onRefreshOrg={handleRefreshCurrentWorkspace}
                />
              )}
            </>
          )}
        </main>

        {/* Quiet status strip — desktop only (solo has none on mobile) */}
        <div className="hidden md:block shrink-0">
          <StatusBar
            isSyncing={isSyncing}
            lastSynced={lastSyncedDate}
            layersCount={9}
            totalLayers={9}
          />
        </div>
        </div>
      </div>

      {/* 5 · ⌘K Command Palette (560px centered sheet) */}
      <CommandPalette
        isOpen={isCommandPaletteOpen}
        onClose={() => setIsCommandPaletteOpen(false)}
        workspaces={workspaces}
        currentWorkspace={currentWorkspace}
        documents={documents}
        onSelectWorkspace={(ws) => {
          setCurrentWorkspace(ws);
          loadWorkspaceData(ws.id);
        }}
        onNavigate={(tab) => setActiveTab(tab)}
        onOpenUpload={() => handleOpenUploadWithMode('files')}
      />

      {/* 7 · Auth Modal */}
      {isAuthModalOpen && (
        <AuthModal
          onSuccess={(data) => {
            setIsAuthModalOpen(false);
            handleAuthSuccess(data, false);
          }}
          onClose={() => setIsAuthModalOpen(false)}
        />
      )}

      {/* 8 · Ingest Sheet / Upload Modal (⌘U, 720px drawer) */}
      <UploadModal
        isOpen={isUploadModalOpen}
        onClose={() => setIsUploadModalOpen(false)}
        workspaceId={currentWorkspace?.id || workspaces[0]?.id || ''}
        collections={collections}
        onUploadSuccess={handleUploadSuccess}
        initialIntakeMode={uploadIntakeMode}
        workspaces={workspaces}
        onSelectWorkspace={(ws) => {
          setCurrentWorkspace(ws);
          loadWorkspaceData(ws.id);
        }}
      />

      {/* 9 · Document Detail Modal */}
      <DocumentDetailModal
        document={selectedDocument}
        onClose={() => setSelectedDocument(null)}
        onReprocessSuccess={handleRefreshCurrentWorkspace}
      />

      {isAuthenticated && onboarding && !onboarding.completed ? (
        process.env.NEXT_PUBLIC_DEMO_MODE === "true" ? (
          <DemoSetup
            onDone={() => {
              setOnboarding({ completed: true, step: 'done' });
              window.location.reload();
            }}
          />
        ) : (
          <EnterpriseWalkthrough
            initial={onboarding}
            currentWorkspace={currentWorkspace}
            currentOrg={currentOrg}
            workspaces={workspaces}
            onWorkspaceCreated={handleWorkspaceCreated}
            onDone={() => {
              setOnboarding({ completed: true, step: 'done' });
              handleRefreshCurrentWorkspace();
            }}
          />
        )
      ) : null}
    </div>
  );
}
