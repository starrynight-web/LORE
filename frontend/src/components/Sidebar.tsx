'use client';

import React, { useEffect, useMemo, useState } from 'react';
import {
  FileText,
  Cpu,
  Search,
  AlertTriangle,
  ShieldCheck,
  Layers,
  Scan,
  Server,
  Shield,
  Mail,
  Network,
  Globe,
  ChevronDown,
  ChevronRight,
  Settings,
  Upload,
  Moon,
  Sun,
  LogOut,
  LogIn,
  LucideIcon,
} from 'lucide-react';
import { motion, AnimatePresence } from 'motion/react';
import { Organization, Workspace, User as UserType } from '@/lib/api';
import { useI18n } from '@/lib/i18n';
import { useTheme } from '@/lib/theme';
import { SidebarWorkspaceSwitcher } from '@/components/SidebarWorkspaceSwitcher';

interface NavItemDef {
  id: string;
  label: string;
  icon: LucideIcon;
  badge?: string | number;
  isWarning?: boolean;
}

interface NavGroupDef {
  id: string;
  title: string;
  items: NavItemDef[];
  summaryBadge?: string | number;
  summaryWarning?: boolean;
}

interface SidebarProps {
  activeTab: string;
  setActiveTab: (tab: string) => void;
  reviewCount?: number;
  activeJobsCount?: number;
  connectorCount?: number;
  isOpen?: boolean;
  onClose?: () => void;
  currentOrg?: Organization | null;
  currentWorkspace?: Workspace | null;
  workspaces?: Workspace[];
  onSelectWorkspace?: (ws: Workspace) => void;
  onOpenCommandPalette?: () => void;
  isWorkspaceMenuOpen?: boolean;
  onWorkspaceMenuOpenChange?: (open: boolean) => void;
  onWorkspaceCreated?: (ws: Workspace) => void;
  onOpenUpload?: () => void;
  currentUser?: UserType | null;
  isGuestMode?: boolean;
  onLogout?: () => void;
  onOpenAuthModal?: () => void;
  /** When true, drawer starts under the mobile SiteHeader (solo pattern). */
  mobileInsetTop?: boolean;
}

function findGroupIdForTab(groups: NavGroupDef[], tab: string): string {
  const match = groups.find((g) => g.items.some((item) => item.id === tab));
  return match?.id ?? groups[0]?.id ?? 'workspace';
}

/** Antigravity Sidebar Nav Item — 36px / 8px radius / hairline active control fill */
export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  setActiveTab,
  reviewCount = 0,
  activeJobsCount = 0,
  connectorCount = 5,
  isOpen = true,
  onClose,
  currentOrg,
  currentWorkspace,
  workspaces = [],
  onSelectWorkspace,
  isWorkspaceMenuOpen = false,
  onWorkspaceMenuOpenChange,
  onWorkspaceCreated,
  onOpenUpload,
  onOpenCommandPalette,
  mobileInsetTop = true,
  currentUser = null,
  isGuestMode = false,
  onLogout,
  onOpenAuthModal,
}) => {
  const { t, language, setLanguage } = useI18n();
  const { theme, setTheme } = useTheme();
  const isDark = theme === 'dark';

  const navGroups: NavGroupDef[] = useMemo(() => {
    const connectorsLabel =
      typeof connectorCount === 'number'
        ? `Enterprise Connectors (${connectorCount})`
        : 'Enterprise Connectors';

    return [
      {
        id: 'workspace',
        title: 'WORKSPACE',
        items: [
          { id: 'overview', label: t('nav.workspace_overview') || 'Overview', icon: Layers },
          { id: 'rag', label: t('nav.governed_rag') || 'Governed Search & RAG', icon: Search },
        ],
      },
      {
        id: 'knowledge',
        title: 'KNOWLEDGE',
        items: [
          { id: 'knowledge_grid', label: 'Knowledge Grid · v2.0', icon: Network },
          { id: 'documents', label: t('nav.all_documents') || 'All Documents', icon: FileText },
          { id: 'ocr', label: t('nav.live_ocr') || 'Live OCR Studio', icon: Scan },
        ],
      },
      {
        id: 'sources',
        title: 'SOURCES',
        summaryBadge: activeJobsCount > 0 ? activeJobsCount : undefined,
        items: [
          {
            id: 'connectors',
            label: connectorsLabel,
            icon: Globe,
          },
          { id: 'email_connect', label: 'Email Connectors (Gmail)', icon: Mail },
          {
            id: 'activity',
            label: t('nav.ingestion_activity') || 'Ingestion Activity',
            icon: Cpu,
            badge: activeJobsCount > 0 ? activeJobsCount : undefined,
          },
        ],
      },
      {
        id: 'governance',
        title: 'GOVERNANCE',
        summaryBadge: reviewCount > 0 ? reviewCount : undefined,
        summaryWarning: reviewCount > 0,
        items: [
          {
            id: 'governance_layers',
            label: '9 Governance Layers (9/9)',
            icon: Shield,
          },
          {
            id: 'review',
            label: t('nav.review_queue') || 'Review Queue',
            icon: AlertTriangle,
            badge: reviewCount > 0 ? reviewCount : undefined,
            isWarning: true,
          },
          { id: 'audit', label: t('nav.audit_ledger') || 'Audit Ledger', icon: ShieldCheck },
        ],
      },
      {
        id: 'platform',
        title: 'PLATFORM',
        items: [
          { id: 'mcp_server', label: 'MCP Server Hub (11)', icon: Server },
        ],
      },
    ];
  }, [t, reviewCount, activeJobsCount, connectorCount]);

  const [expandedGroupId, setExpandedGroupId] = useState(() =>
    findGroupIdForTab(navGroups, activeTab)
  );

  useEffect(() => {
    const belongs = navGroups.some((g) => g.items.some((item) => item.id === activeTab));
    if (belongs) {
      setExpandedGroupId(findGroupIdForTab(navGroups, activeTab));
    }
  }, [activeTab, navGroups]);

  const orgName = currentOrg?.name || currentWorkspace?.organization_name || 'Northstar Org';

  const selectLeaf = (tabId: string) => {
    setActiveTab(tabId);
    if (typeof window !== 'undefined' && window.innerWidth < 768 && onClose) {
      onClose();
    }
  };

  const toggleGroup = (groupId: string) => {
    setExpandedGroupId((prev) => (prev === groupId ? '' : groupId));
  };

  return (
    <>
      {isOpen && (
        <button
          type="button"
          aria-label="Close navigation"
          className="fixed inset-x-0 top-11 bottom-0 z-40 bg-black/20 backdrop-blur-[1px] md:hidden"
          onClick={onClose}
        />
      )}

      <aside
        className={[
          'w-[260px] min-w-[260px] max-w-[260px] flex flex-col select-none shrink-0 transition-transform duration-200 ease-out',
          // Mobile drawer under SiteHeader; desktop always sticky (solo pattern)
          'fixed left-0 z-50 md:static md:sticky md:top-0 md:bottom-auto md:z-20 md:h-auto md:self-stretch md:translate-x-0 md:pointer-events-auto',
          mobileInsetTop ? 'top-11 bottom-0' : 'inset-y-0',
          isOpen
            ? 'translate-x-0 pointer-events-auto'
            : '-translate-x-full pointer-events-none md:translate-x-0 md:pointer-events-auto',
        ].join(' ')}
        style={{
          backgroundColor: 'var(--ag-bg-shell)',
        }}
        aria-label="LORE Enterprise navigation"
      >
        <div className="flex flex-col gap-2 h-full overflow-clip pt-3 pb-3 px-3">
          {/* Brand row — org switcher + search (solo pattern) */}
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => onWorkspaceMenuOpenChange?.(!isWorkspaceMenuOpen)}
              aria-expanded={isWorkspaceMenuOpen}
              aria-label="Switch workspace"
              className="min-w-0 flex-1 h-10 px-1.5 rounded-lg flex items-center gap-2 cursor-pointer transition-colors hover:bg-[var(--ag-bg-control-subtle)]"
              title="Switch workspace"
            >
              <div
                className="relative rounded-[6px] size-[24px] shrink-0 overflow-hidden flex items-center justify-center text-[10px] font-bold"
                style={{
                  background: 'linear-gradient(135deg, #7c6fd6 0%, #5f52c4 100%)',
                  color: '#fff',
                }}
                aria-hidden="true"
              >
                L
              </div>
              <span className="min-w-0 flex-1 flex flex-col text-left leading-tight">
                <span className="text-[13px] font-semibold text-[var(--ag-text-primary)] truncate">
                  {currentWorkspace?.name || orgName}
                </span>
                {currentWorkspace && (
                  <span className="text-[11px] text-[var(--ag-text-muted)] truncate">{orgName}</span>
                )}
              </span>
              <ChevronDown
                className={[
                  'w-3.5 h-3.5 text-[var(--ag-text-muted)] shrink-0 transition-transform',
                  isWorkspaceMenuOpen ? 'rotate-180' : '',
                ].join(' ')}
                aria-hidden="true"
              />
            </button>
            {onOpenCommandPalette && (
              <button
                type="button"
                onClick={onOpenCommandPalette}
                className="grid size-7 shrink-0 place-items-center rounded-md text-[var(--ag-text-muted)] transition-colors hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)] cursor-pointer"
                title="Search (⌘K)"
                aria-label="Search and commands"
              >
                <Search className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            )}
          </div>

          <AnimatePresence initial={false}>
            {isWorkspaceMenuOpen && onSelectWorkspace && (
              <motion.div
                key="workspace-menu"
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: 'auto', opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                transition={{ duration: 0.16, ease: 'easeOut' }}
                className="overflow-hidden shrink-0"
              >
                <SidebarWorkspaceSwitcher
                  workspaces={workspaces}
                  currentWorkspace={currentWorkspace ?? null}
                  currentOrg={currentOrg ?? null}
                  onSelectWorkspace={onSelectWorkspace}
                  onWorkspaceCreated={onWorkspaceCreated}
                  onClose={() => onWorkspaceMenuOpenChange?.(false)}
                />
              </motion.div>
            )}
          </AnimatePresence>

          {/* Upload Document CTA — control surface, not lavender tint */}
          <button
            type="button"
            onClick={onOpenUpload}
            className="ag-control-btn w-full h-[38px] px-3.5 flex items-center justify-center gap-2 text-[13px] font-medium cursor-pointer transition-opacity hover:opacity-90 active:scale-[0.99]"
            style={{ color: 'var(--ag-text-primary)' }}
          >
            <Upload className="w-4 h-4" aria-hidden="true" />
            Upload Document
          </button>

          {/* Accordion nav */}
          <nav className="flex-1 overflow-y-auto space-y-0.5 py-1" aria-label="Main Navigation">
            {navGroups.map((group) => {
              const isExpanded = expandedGroupId === group.id;
              const groupOwnsActive = group.items.some((item) => item.id === activeTab);

              return (
                <div key={group.id} className="pb-0.5">
                  <button
                    type="button"
                    onClick={() => toggleGroup(group.id)}
                    aria-expanded={isExpanded}
                    className="w-full h-8 min-h-[32px] pl-2.5 pr-2 rounded-lg flex items-center justify-between text-left cursor-pointer transition-colors hover:bg-[var(--ag-bg-control-subtle)]"
                    style={{
                      color: groupOwnsActive ? 'var(--ag-text-primary)' : 'var(--ag-text-muted)',
                    }}
                  >
                    <span className="text-[10px] font-semibold tracking-[0.04em] uppercase select-none">
                      {group.title}
                    </span>
                    <span className="flex items-center gap-1.5 shrink-0">
                      {group.summaryBadge !== undefined && (
                        <span
                          className="text-[10px] font-mono font-medium px-1.5 py-0.5 rounded-md tabular-nums"
                          style={{
                            backgroundColor: group.summaryWarning
                              ? 'var(--well-amber-bg)'
                              : 'var(--ag-bg-control-subtle)',
                            color: group.summaryWarning
                              ? 'var(--well-amber-fg)'
                              : 'var(--ag-text-secondary)',
                          }}
                        >
                          {group.summaryBadge}
                        </span>
                      )}
                      {isExpanded ? (
                        <ChevronDown className="w-3.5 h-3.5 text-[var(--ag-text-muted)]" aria-hidden="true" />
                      ) : (
                        <ChevronRight className="w-3.5 h-3.5 text-[var(--ag-text-muted)]" aria-hidden="true" />
                      )}
                    </span>
                  </button>

                  <AnimatePresence initial={false}>
                    {isExpanded && (
                      <motion.div
                        key={`${group.id}-leaves`}
                        initial={{ height: 0, opacity: 0 }}
                        animate={{ height: 'auto', opacity: 1 }}
                        exit={{ height: 0, opacity: 0 }}
                        transition={{ duration: 0.16, ease: 'easeOut' }}
                        className="overflow-hidden"
                      >
                        <div className="flex flex-col gap-px pb-1">
                          {group.items.map((item) => {
                            const Icon = item.icon;
                            const isActive = activeTab === item.id;

                            return (
                              <button
                                key={item.id}
                                type="button"
                                onClick={() => selectLeaf(item.id)}
                                aria-current={isActive ? 'page' : undefined}
                                className={[
                                  'ag-nav-item w-full relative flex items-center justify-between text-left cursor-pointer transition-colors select-none',
                                  isActive ? 'ag-nav-item-active' : 'hover:bg-[var(--ag-bg-control-subtle)] border border-transparent',
                                ].join(' ')}
                                style={{
                                  color: 'var(--ag-text-primary)',
                                }}
                              >
                                <div className="relative z-10 flex items-center gap-2.5 min-w-0 pr-1">
                                  <Icon
                                    className="w-4 h-4 shrink-0 stroke-[1.75]"
                                    style={{
                                      color: isActive
                                        ? 'var(--ag-text-primary)'
                                        : 'var(--ag-text-secondary)',
                                    }}
                                    aria-hidden="true"
                                  />
                                  <span
                                    className="text-[13px] truncate"
                                    style={{ fontWeight: isActive ? 500 : 400 }}
                                  >
                                    {item.label}
                                  </span>
                                </div>

                                {item.badge !== undefined && (
                                  <span
                                    className="relative z-10 text-[10px] font-mono font-medium px-1.5 py-0.5 rounded-md shrink-0 tabular-nums"
                                    style={{
                                      backgroundColor: item.isWarning
                                        ? 'var(--well-amber-bg)'
                                        : 'var(--ag-bg-control-subtle)',
                                      color: item.isWarning
                                        ? 'var(--well-amber-fg)'
                                        : 'var(--ag-text-secondary)',
                                    }}
                                  >
                                    {item.badge}
                                  </span>
                                )}
                              </button>
                            );
                          })}
                        </div>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>
              );
            })}
          </nav>

          {/* Appearance — theme + language */}
          <div
            className="shrink-0 rounded-xl border p-2.5 space-y-2"
            style={{
              borderColor: 'var(--ag-border-subtle)',
              backgroundColor: 'var(--ag-bg-surface)',
            }}
          >
            <div className="text-[10px] font-semibold tracking-[0.04em] uppercase text-[var(--ag-text-muted)] px-0.5">
              Appearance
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12px] text-[var(--ag-text-secondary)] px-0.5">Theme</span>
              <SegmentedControl
                label="Color theme"
                options={[
                  { id: 'light', label: 'Light theme', icon: Sun },
                  { id: 'dark', label: 'Dark theme', icon: Moon },
                ]}
                value={isDark ? 'dark' : 'light'}
                onChange={(v) => setTheme(v as 'light' | 'dark')}
              />
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12px] text-[var(--ag-text-secondary)] px-0.5">Language</span>
              <SegmentedControl
                label="Interface language"
                options={[
                  { id: 'en', label: 'English', text: 'EN' },
                  { id: 'bn', label: 'বাংলা (Bengali)', text: 'বাং' },
                ]}
                value={language}
                onChange={(v) => setLanguage(v as 'en' | 'bn')}
              />
            </div>
          </div>

          {/* Footer — Settings + account */}
          <div
            className="pt-2.5 shrink-0 border-t space-y-1"
            style={{ borderColor: 'var(--ag-border-subtle)' }}
          >
            <button
              type="button"
              onClick={() => selectLeaf('settings')}
              aria-current={activeTab === 'settings' || activeTab === 'api_connect' ? 'page' : undefined}
              className={[
                'ag-nav-item w-full flex items-center gap-2.5 cursor-pointer transition-colors min-w-0',
                activeTab === 'settings' || activeTab === 'api_connect'
                  ? 'ag-nav-item-active'
                  : 'hover:bg-[var(--ag-bg-control-subtle)] border border-transparent',
              ].join(' ')}
              style={{ color: 'var(--ag-text-primary)' }}
            >
              <Settings className="w-4 h-4 shrink-0 stroke-[1.75]" aria-hidden="true" />
              <span className="text-[13px] font-normal truncate">Settings</span>
            </button>
            <AccountRow
              user={currentUser}
              isGuestMode={isGuestMode}
              role={currentWorkspace?.role || currentOrg?.role}
              onLogout={onLogout}
              onOpenAuthModal={onOpenAuthModal}
            />
          </div>
        </div>
      </aside>
    </>
  );
};

interface SegmentOption {
  id: string;
  label: string;
  icon?: LucideIcon;
  text?: string;
}

function SegmentedControl({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: SegmentOption[];
  value: string;
  onChange: (id: string) => void;
}) {
  return (
    <div
      className="inline-flex items-center rounded-lg border p-0.5 shrink-0"
      style={{
        borderColor: 'var(--ag-border-subtle)',
        backgroundColor: 'var(--ag-bg-control-subtle)',
      }}
      role="group"
      aria-label={label}
    >
      {options.map((opt) => {
        const selected = opt.id === value;
        const Icon = opt.icon;
        return (
          <button
            key={opt.id}
            type="button"
            onClick={() => onChange(opt.id)}
            title={opt.label}
            aria-label={opt.label}
            aria-pressed={selected}
            className={[
              'h-6 min-w-6 px-1.5 grid place-items-center rounded-md text-[11px] font-medium transition-colors cursor-pointer',
              selected
                ? 'bg-[var(--ag-bg-surface)] text-[var(--ag-text-primary)] shadow-xs'
                : 'text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]',
            ].join(' ')}
          >
            {Icon ? <Icon className="w-3.5 h-3.5" aria-hidden="true" /> : opt.text}
          </button>
        );
      })}
    </div>
  );
}

function AccountRow({
  user,
  isGuestMode,
  role,
  onLogout,
  onOpenAuthModal,
}: {
  user: UserType | null;
  isGuestMode: boolean;
  role?: string;
  onLogout?: () => void;
  onOpenAuthModal?: () => void;
}) {
  const fullName = user ? `${user.first_name || ''} ${user.last_name || ''}`.trim() : '';
  const displayName = user ? fullName || user.username : isGuestMode ? 'Guest Admin' : 'Enterprise User';
  const initials = user
    ? user.first_name && user.last_name
      ? `${user.first_name[0]}${user.last_name[0]}`.toUpperCase()
      : user.username.slice(0, 2).toUpperCase()
    : isGuestMode
      ? 'GS'
      : 'EU';
  const roleLabel = (role || (isGuestMode ? 'Demo Admin' : 'Member')).replace(/_/g, ' ');
  const showSignIn = isGuestMode && !user;
  const action = showSignIn ? onOpenAuthModal : onLogout;
  const ActionIcon = showSignIn ? LogIn : LogOut;
  const actionLabel = showSignIn ? 'Sign in' : 'Sign out';

  return (
    <div className="flex items-center gap-2.5 h-11 px-2 rounded-lg" title={user?.email || displayName}>
      <div
        className="size-7 rounded-full grid place-items-center text-[11px] font-bold text-white shrink-0"
        style={{ backgroundColor: isGuestMode ? 'var(--well-muted-fg)' : 'var(--lavender-deep)' }}
        aria-hidden="true"
      >
        {initials}
      </div>
      <div className="min-w-0 flex-1 leading-tight">
        <div className="text-[12.5px] font-medium text-[var(--ag-text-primary)] truncate">{displayName}</div>
        <div className="text-[11px] text-[var(--ag-text-muted)] truncate capitalize">{roleLabel}</div>
      </div>
      {action && (
        <button
          type="button"
          onClick={action}
          title={actionLabel}
          aria-label={actionLabel}
          className="grid size-7 place-items-center rounded-md text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)] hover:bg-[var(--ag-bg-control-subtle)] transition-colors cursor-pointer shrink-0"
        >
          <ActionIcon className="w-3.5 h-3.5" aria-hidden="true" />
        </button>
      )}
    </div>
  );
}
