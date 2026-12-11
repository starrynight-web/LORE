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
  Building2,
  LucideIcon,
  ExternalLink,
} from 'lucide-react';
import { motion, AnimatePresence } from 'motion/react';
import { Organization, Workspace } from '@/lib/api';
import { useI18n } from '@/lib/i18n';

type WellTone = 'sky' | 'lavender' | 'sage' | 'peach' | 'amber' | 'muted';

interface NavItemDef {
  id: string;
  label: string;
  icon: LucideIcon;
  tone: WellTone;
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
  onOpenWorkspaceSwitcher?: () => void;
  onOpenUpload?: () => void;
}

const WELL_STYLES: Record<WellTone, { bg: string; fg: string }> = {
  sky: { bg: 'var(--well-sky-bg)', fg: 'var(--well-sky-fg)' },
  lavender: { bg: 'var(--well-lavender-bg)', fg: 'var(--well-lavender-fg)' },
  sage: { bg: 'var(--well-sage-bg)', fg: 'var(--well-sage-fg)' },
  peach: { bg: 'var(--well-peach-bg)', fg: 'var(--well-peach-fg)' },
  amber: { bg: 'var(--well-amber-bg)', fg: 'var(--well-amber-fg)' },
  muted: { bg: 'var(--well-muted-bg)', fg: 'var(--well-muted-fg)' },
};

function findGroupIdForTab(groups: NavGroupDef[], tab: string): string {
  const match = groups.find((g) => g.items.some((item) => item.id === tab));
  return match?.id ?? groups[0]?.id ?? 'workspace';
}

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  setActiveTab,
  reviewCount = 0,
  activeJobsCount = 0,
  connectorCount,
  isOpen = true,
  onClose,
  currentOrg,
  currentWorkspace,
  onOpenWorkspaceSwitcher,
  onOpenUpload,
}) => {
  const { t } = useI18n();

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
          { id: 'overview', label: t('nav.workspace_overview') || 'Overview', icon: Layers, tone: 'sky' },
          { id: 'rag', label: t('nav.governed_rag') || 'Governed Search & RAG', icon: Search, tone: 'sky' },
        ],
      },
      {
        id: 'knowledge',
        title: 'KNOWLEDGE',
        items: [
          { id: 'knowledge_grid', label: 'Knowledge Grid', icon: Network, tone: 'lavender' },
          { id: 'documents', label: t('nav.all_documents') || 'All Documents', icon: FileText, tone: 'lavender' },
          { id: 'ocr', label: t('nav.live_ocr') || 'Live OCR Studio', icon: Scan, tone: 'sage' },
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
            tone: 'peach',
            badge: typeof connectorCount === 'number' ? connectorCount : undefined,
          },
          { id: 'email_connect', label: 'Email Connectors', icon: Mail, tone: 'peach' },
          {
            id: 'activity',
            label: t('nav.ingestion_activity') || 'Ingestion Activity',
            icon: Cpu,
            tone: 'muted',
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
            label: 'Governance Layers',
            icon: Shield,
            tone: 'lavender',
            badge: '9/9',
          },
          {
            id: 'review',
            label: t('nav.review_queue') || 'Review Queue',
            icon: AlertTriangle,
            tone: 'amber',
            badge: reviewCount > 0 ? reviewCount : undefined,
            isWarning: true,
          },
          { id: 'audit', label: t('nav.audit_ledger') || 'Audit Ledger', icon: ShieldCheck, tone: 'muted' },
        ],
      },
      {
        id: 'platform',
        title: 'PLATFORM',
        items: [
          { id: 'mcp_server', label: 'MCP Server Hub', icon: Server, tone: 'lavender' },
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
      {/* Narrow overlay — closes drawer */}
      {isOpen && (
        <button
          type="button"
          aria-label="Close navigation"
          className="fixed inset-0 z-40 bg-black/40 md:hidden"
          onClick={onClose}
        />
      )}

      <aside
        className={[
          'w-[268px] min-w-[268px] max-w-[268px] flex flex-col select-none border-r shrink-0 transition-transform duration-200 ease-out',
          // Narrow: fixed modal drawer
          'fixed inset-y-0 left-0 z-50 h-screen md:sticky md:top-0 md:z-20',
          isOpen
            ? 'translate-x-0 pointer-events-auto'
            : '-translate-x-full pointer-events-none md:hidden md:translate-x-0',
        ].join(' ')}
        style={{
          background: 'var(--sidebar-gradient)',
          borderColor: 'var(--hairline)',
        }}
        aria-label="LORE Enterprise navigation"
        aria-hidden={!isOpen}
      >
      {/* 1 · Org switcher (slim: glyph + name + Enterprise badge) */}
      <div className="p-3 pb-2 shrink-0">
        <button
          type="button"
          onClick={onOpenWorkspaceSwitcher}
          className="w-full text-left h-11 px-2.5 rounded-lg border flex items-center justify-between cursor-pointer transition-all hover:bg-white/50 dark:hover:bg-white/10 active:scale-[0.99]"
          style={{
            backgroundColor: 'rgba(255, 255, 255, 0.55)',
            borderColor: 'var(--hairline)',
          }}
          title="Switch organization / workspace"
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <div
              className="w-7 h-7 rounded-md flex items-center justify-center shrink-0"
              style={{
                backgroundColor: 'var(--lavender-deep)',
                color: '#ffffff',
              }}
              aria-hidden="true"
            >
              <Building2 className="w-3.5 h-3.5" />
            </div>
            <div className="min-w-0 flex items-center gap-1.5">
              <span className="text-[13px] font-semibold text-[var(--text-primary)] truncate leading-tight">
                {orgName}
              </span>
              <span
                className="text-[9px] font-bold tracking-wide px-1.5 py-0.5 rounded-full shrink-0 inline-flex items-center gap-0.5"
                style={{
                  backgroundColor: 'var(--well-lavender-bg)',
                  color: 'var(--well-lavender-fg)',
                }}
              >
                <Shield className="w-2.5 h-2.5" aria-hidden="true" />
                Enterprise
              </span>
            </div>
          </div>
          <ChevronDown className="w-3.5 h-3.5 text-[var(--text-muted)] shrink-0" aria-hidden="true" />
        </button>
      </div>

      {/* 2 · Upload Document CTA */}
      <div className="px-3 pb-3 shrink-0">
        <button
          type="button"
          onClick={onOpenUpload}
          className="w-full h-9 px-3 rounded-lg border flex items-center justify-center gap-2 text-[12.5px] font-semibold cursor-pointer transition-colors hover:brightness-[0.98] active:scale-[0.99]"
          style={{
            backgroundColor: 'var(--well-lavender-bg)',
            borderColor: 'rgba(124, 111, 214, 0.22)',
            color: 'var(--lavender-deep)',
          }}
        >
          <Upload className="w-3.5 h-3.5" aria-hidden="true" />
          Upload Document
        </button>
      </div>

      {/* 3 · Accordion nav (all widths) */}
      <nav className="flex-1 px-2.5 overflow-y-auto space-y-0.5 py-1" aria-label="Main Navigation">
        {navGroups.map((group) => {
          const isExpanded = expandedGroupId === group.id;
          const groupOwnsActive = group.items.some((item) => item.id === activeTab);

          return (
            <div key={group.id} className="pb-0.5">
              <button
                type="button"
                onClick={() => toggleGroup(group.id)}
                aria-expanded={isExpanded}
                className="w-full h-9 min-h-[36px] px-2.5 rounded-lg flex items-center justify-between text-left cursor-pointer transition-colors hover:bg-black/[0.03] dark:hover:bg-white/[0.06]"
                style={{
                  color: groupOwnsActive ? 'var(--text-primary)' : 'var(--text-secondary)',
                }}
              >
                <span className="text-[10px] font-bold tracking-[0.08em] uppercase select-none">
                  {group.title}
                </span>
                <span className="flex items-center gap-1.5 shrink-0">
                  {group.summaryBadge !== undefined && (
                    <span
                      className="text-[10px] font-mono font-medium px-1.5 py-0.5 rounded-md tabular-nums"
                      style={{
                        backgroundColor: group.summaryWarning
                          ? 'var(--well-amber-bg)'
                          : 'rgba(0, 0, 0, 0.06)',
                        color: group.summaryWarning
                          ? 'var(--well-amber-fg)'
                          : 'var(--text-secondary)',
                      }}
                    >
                      {group.summaryBadge}
                    </span>
                  )}
                  {isExpanded ? (
                    <ChevronDown className="w-3.5 h-3.5 text-[var(--text-muted)]" aria-hidden="true" />
                  ) : (
                    <ChevronRight className="w-3.5 h-3.5 text-[var(--text-muted)]" aria-hidden="true" />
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
                    <div className="space-y-0.5 pb-1">
                      {group.items.map((item) => {
                        const Icon = item.icon;
                        const isActive = activeTab === item.id;
                        const wellStyle = WELL_STYLES[item.tone] || WELL_STYLES.muted;

                        return (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() => selectLeaf(item.id)}
                            aria-current={isActive ? 'page' : undefined}
                            className="w-full h-9 min-h-[36px] relative flex items-center justify-between px-2.5 rounded-lg text-left cursor-pointer transition-colors select-none"
                            style={{
                              color: isActive ? 'var(--lavender-deep)' : 'var(--text-secondary)',
                              backgroundColor: isActive ? 'var(--well-lavender-bg)' : 'transparent',
                              boxShadow: isActive ? 'inset 0 0 0 1px rgba(124, 111, 214, 0.22)' : 'none',
                            }}
                          >
                            <div className="relative z-10 flex items-center gap-2.5 min-w-0 pr-1">
                              <div
                                className="w-6 h-6 rounded-md flex items-center justify-center shrink-0"
                                aria-hidden="true"
                                style={{
                                  backgroundColor: isActive ? 'rgba(255, 255, 255, 0.45)' : wellStyle.bg,
                                  color: isActive ? 'var(--lavender-deep)' : wellStyle.fg,
                                }}
                              >
                                <Icon className="w-3.5 h-3.5 stroke-[2]" />
                              </div>
                              <span
                                className="text-[12.5px] truncate"
                                style={{ fontWeight: isActive ? 600 : 500 }}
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
                                    : item.badge === '9/9'
                                      ? 'var(--well-lavender-bg)'
                                      : 'rgba(0, 0, 0, 0.06)',
                                  color: item.isWarning
                                    ? 'var(--well-amber-fg)'
                                    : item.badge === '9/9'
                                      ? 'var(--well-lavender-fg)'
                                      : 'var(--text-secondary)',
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

      {/* 4 · Footer: Organization Settings only */}
      <div className="p-3 pt-2 shrink-0 border-t" style={{ borderColor: 'var(--hairline)' }}>
        <button
          type="button"
          onClick={() => selectLeaf('settings')}
          aria-current={activeTab === 'settings' || activeTab === 'api_connect' ? 'page' : undefined}
          className="w-full h-9 min-h-[36px] px-2.5 rounded-lg flex items-center justify-between cursor-pointer transition-colors"
          style={{
            color:
              activeTab === 'settings' || activeTab === 'api_connect'
                ? 'var(--lavender-deep)'
                : 'var(--text-secondary)',
            backgroundColor:
              activeTab === 'settings' || activeTab === 'api_connect'
                ? 'var(--well-lavender-bg)'
                : 'transparent',
            boxShadow:
              activeTab === 'settings' || activeTab === 'api_connect'
                ? 'inset 0 0 0 1px rgba(124, 111, 214, 0.22)'
                : 'none',
          }}
        >
          <span className="flex items-center gap-2.5 min-w-0">
            <Settings className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
            <span className="text-[12.5px] font-medium truncate">
              {t('nav.settings') || 'Organization Settings'}
            </span>
          </span>
          <ExternalLink className="w-3 h-3 text-[var(--text-muted)] shrink-0" aria-hidden="true" />
        </button>
      </div>
      </aside>
    </>
  );
};
