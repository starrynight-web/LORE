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
  LucideIcon,
} from 'lucide-react';
import { motion, AnimatePresence } from 'motion/react';
import { Organization, Workspace } from '@/lib/api';
import { useI18n } from '@/lib/i18n';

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
  onOpenWorkspaceSwitcher?: () => void;
  onOpenUpload?: () => void;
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
          className="fixed inset-0 z-40 bg-black/40 md:hidden"
          onClick={onClose}
        />
      )}

      <aside
        className={[
          'w-[268px] min-w-[268px] max-w-[268px] flex flex-col select-none shrink-0 transition-transform duration-200 ease-out',
          'fixed inset-y-0 left-0 z-50 h-screen md:sticky md:top-0 md:z-20',
          isOpen
            ? 'translate-x-0 pointer-events-auto'
            : '-translate-x-full pointer-events-none md:hidden md:translate-x-0',
        ].join(' ')}
        style={{
          backgroundColor: 'var(--sidebar-bg, transparent)',
        }}
        aria-label="LORE Enterprise navigation"
        aria-hidden={!isOpen}
      >
        <div className="flex flex-col gap-2 h-full overflow-clip pt-1 pb-2 px-3">
          {/* Org switcher — Antigravity Edition Switcher */}
          <button
            type="button"
            onClick={onOpenWorkspaceSwitcher}
            className="w-full h-9 px-1.5 rounded-lg flex items-center gap-2 cursor-pointer transition-colors hover:bg-[var(--ag-bg-control-subtle)]"
            title="Switch organization / workspace"
          >
            <div
              className="relative rounded-[6px] size-[22px] shrink-0 overflow-hidden flex items-center justify-center text-[10px] font-bold"
              style={{
                background: 'linear-gradient(135deg, #7c6fd6 0%, #5f52c4 100%)',
                color: '#fff',
              }}
              aria-hidden="true"
            >
              L
            </div>
            <span className="text-[13px] font-semibold text-[var(--ag-text-primary)] truncate leading-tight">
              {orgName}
            </span>
            <span
              className="text-[12px] font-medium px-2 py-0.5 rounded-full shrink-0 tracking-[0.1px]"
              style={{
                backgroundColor: 'var(--ag-bg-control-subtle)',
                border: '1px solid var(--ag-border-subtle)',
                color: 'var(--ag-text-secondary)',
              }}
            >
              Enterprise
            </span>
            <span className="flex-1 min-w-0" />
            <ChevronDown className="w-3.5 h-3.5 text-[var(--ag-text-muted)] shrink-0" aria-hidden="true" />
          </button>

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

          {/* Footer — Organization Settings */}
          <div className="pt-1 shrink-0 border-t" style={{ borderColor: 'var(--ag-border-subtle)' }}>
            <button
              type="button"
              onClick={() => selectLeaf('settings')}
              aria-current={activeTab === 'settings' || activeTab === 'api_connect' ? 'page' : undefined}
              className={[
                'ag-nav-item w-full flex items-center gap-2.5 cursor-pointer transition-colors',
                activeTab === 'settings' || activeTab === 'api_connect'
                  ? 'ag-nav-item-active'
                  : 'hover:bg-[var(--ag-bg-control-subtle)] border border-transparent',
              ].join(' ')}
              style={{ color: 'var(--ag-text-primary)' }}
            >
              <Settings className="w-4 h-4 shrink-0 stroke-[1.75]" aria-hidden="true" />
              <span className="text-[13px] font-normal truncate">
                Organization Settings
              </span>
            </button>
          </div>
        </div>
      </aside>
    </>
  );
};
