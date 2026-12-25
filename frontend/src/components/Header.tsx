'use client';

import React, { useState, useRef, useEffect } from 'react';
import {
  Search,
  LogOut,
  PanelLeft,
  Sun,
  Moon,
  User as UserIcon,
  Languages,
} from 'lucide-react';
import { Workspace, Organization, User as UserType } from '@/lib/api';
import { useI18n } from '@/lib/i18n';
import { useTheme } from '@/lib/theme';

interface HeaderProps {
  currentUser: UserType | null;
  currentOrg: Organization | null;
  currentWorkspace: Workspace | null;
  workspaces: Workspace[];
  isGuestMode?: boolean;
  onSelectWorkspace: (ws: Workspace) => void;
  onOpenUpload: (mode?: 'files' | 'zip' | 'scraper') => void;
  onSearchClick: () => void;
  onLogout: () => void;
  onOpenAuthModal?: () => void;
  isSidebarOpen?: boolean;
  onToggleSidebar?: () => void;
  onNavigateTab?: (tab: string) => void;
  onOpenWorkspaceSwitcher?: () => void;
}

/**
 * Mobile SiteHeader (solo pattern). Desktop chrome lives in the sidebar —
 * no dense top bar. Icon-only: toggle · search | theme · avatar.
 */
export const Header: React.FC<HeaderProps> = ({
  currentUser,
  isGuestMode = false,
  onSearchClick,
  onLogout,
  onOpenAuthModal,
  isSidebarOpen = true,
  onToggleSidebar,
  currentWorkspace,
  currentOrg,
}) => {
  const { language, setLanguage, t } = useI18n();
  const { theme, toggleTheme } = useTheme();
  const isDark = theme === 'dark';
  const [isProfileMenuOpen, setIsProfileMenuOpen] = useState(false);
  const profileMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (profileMenuRef.current && !profileMenuRef.current.contains(e.target as Node)) {
        setIsProfileMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const getInitials = (user: UserType | null) => {
    if (!user) return isGuestMode ? 'GS' : 'EU';
    if (user.first_name && user.last_name) {
      return `${user.first_name[0]}${user.last_name[0]}`.toUpperCase();
    }
    return user.username.slice(0, 2).toUpperCase();
  };

  const getDisplayName = (user: UserType | null) => {
    if (!user) {
      return isGuestMode
        ? t('header.guest_admin', 'Guest Admin')
        : t('header.enterprise_user', 'Enterprise User');
    }
    if (user.first_name || user.last_name) {
      return `${user.first_name} ${user.last_name}`.trim();
    }
    return user.username;
  };

  const currentRole =
    currentWorkspace?.role || currentOrg?.role || (isGuestMode ? 'Demo Admin' : 'Member');

  const iconBtn =
    'w-8 h-8 rounded-lg flex items-center justify-center text-[var(--ag-text-secondary)] hover:text-[var(--ag-text-primary)] hover:bg-[var(--ag-bg-control-subtle)] transition-colors cursor-pointer shrink-0';

  return (
    <header
      className="h-11 shrink-0 flex items-center justify-between gap-2 px-3 z-30 sticky top-0 border-b"
      style={{
        backgroundColor: 'var(--ag-bg-shell)',
        borderColor: 'var(--ag-border-subtle)',
      }}
      aria-label="Application toolbar"
    >
      {/* LEFT — solo pattern: toggle + search icons */}
      <div className="flex items-center gap-1.5 min-w-0">
        {onToggleSidebar && (
          <button
            type="button"
            onClick={onToggleSidebar}
            className={[
              iconBtn,
              'border',
              isSidebarOpen
                ? 'border-[var(--ag-border-control)] bg-[var(--ag-bg-control)] text-[var(--ag-text-primary)]'
                : 'border-transparent',
            ].join(' ')}
            title={isSidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'}
            aria-label={isSidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'}
            aria-expanded={isSidebarOpen}
          >
            <PanelLeft className="w-4 h-4" />
          </button>
        )}

        <button
          type="button"
          onClick={onSearchClick}
          className={iconBtn}
          title="Search and commands (⌘K)"
          aria-label="Search and commands"
        >
          <Search className="w-4 h-4" />
        </button>
      </div>

      {/* RIGHT — theme icon + avatar (solo mobile: theme · settings) */}
      <div className="flex items-center gap-1 shrink-0">
        <button
          type="button"
          onClick={toggleTheme}
          className={iconBtn}
          title={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
          aria-label={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
        >
          {isDark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
        </button>

        <div className="relative" ref={profileMenuRef}>
        <button
          type="button"
          onClick={() => setIsProfileMenuOpen(!isProfileMenuOpen)}
          className="w-8 h-8 rounded-full flex items-center justify-center text-[11px] font-bold text-white cursor-pointer transition-opacity hover:opacity-90"
          style={{
            backgroundColor: isGuestMode ? 'var(--well-muted-fg)' : 'var(--lavender-deep)',
          }}
          aria-label="Account menu"
          aria-expanded={isProfileMenuOpen}
          title={getDisplayName(currentUser)}
        >
          {getInitials(currentUser)}
        </button>

        {isProfileMenuOpen && (
          <div
            className="absolute right-0 top-10 w-64 sonoma-card sonoma-elevation p-2 z-50 space-y-1"
            style={{
              backgroundColor: 'var(--ag-bg-surface)',
              borderColor: 'var(--ag-border-default)',
            }}
            role="menu"
          >
            <div
              className="px-2.5 py-2 rounded-[var(--ag-radius-md)] mb-1"
              style={{ backgroundColor: 'var(--ag-bg-control-subtle)' }}
            >
              <div className="text-[13px] font-semibold text-[var(--ag-text-primary)] truncate">
                {getDisplayName(currentUser)}
              </div>
              <div className="text-[11px] text-[var(--ag-text-muted)] mt-0.5 truncate">
                {currentUser?.email ||
                  (isGuestMode ? 'admin@northstar.demo' : 'guest@lore.enterprise')}
              </div>
              <div className="text-[11px] text-[var(--ag-text-secondary)] mt-1 capitalize">
                {currentRole}
              </div>
            </div>

            {/* Language — moved out of always-visible bar */}
            <div className="px-2.5 py-1.5 flex items-center justify-between gap-2">
              <span className="text-[12px] text-[var(--ag-text-secondary)] inline-flex items-center gap-1.5">
                <Languages className="w-3.5 h-3.5" />
                {t('header.language', 'Language')}
              </span>
              <div
                className="inline-flex p-0.5 rounded-md border"
                style={{
                  backgroundColor: 'var(--ag-bg-control-subtle)',
                  borderColor: 'var(--ag-border-subtle)',
                }}
                role="group"
                aria-label="Language"
              >
                <button
                  type="button"
                  onClick={() => setLanguage('en')}
                  className="h-6 px-2 text-[11px] font-medium rounded cursor-pointer"
                  style={{
                    backgroundColor: language === 'en' ? 'var(--ag-bg-surface)' : 'transparent',
                    color:
                      language === 'en' ? 'var(--ag-text-primary)' : 'var(--ag-text-muted)',
                  }}
                >
                  EN
                </button>
                <button
                  type="button"
                  onClick={() => setLanguage('bn')}
                  className="h-6 px-2 text-[11px] font-medium rounded cursor-pointer"
                  style={{
                    backgroundColor: language === 'bn' ? 'var(--ag-bg-surface)' : 'transparent',
                    color:
                      language === 'bn' ? 'var(--ag-text-primary)' : 'var(--ag-text-muted)',
                  }}
                >
                  বাংলা
                </button>
              </div>
            </div>

            {/* Theme — moved out of always-visible bar */}
            <button
              type="button"
              onClick={() => {
                toggleTheme();
              }}
              className="w-full px-2.5 py-1.5 rounded-[var(--ag-radius-md)] text-[12px] font-medium text-[var(--ag-text-primary)] hover:bg-[var(--ag-bg-control-subtle)] flex items-center gap-2 cursor-pointer"
              role="menuitem"
            >
              {isDark ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
              <span>
                {isDark
                  ? t('header.switch_to_light', 'Switch to light')
                  : t('header.switch_to_dark', 'Switch to dark')}
              </span>
            </button>

            <div className="border-t my-1" style={{ borderColor: 'var(--ag-border-subtle)' }} />

            {isGuestMode ? (
              onOpenAuthModal && (
                <button
                  type="button"
                  onClick={() => {
                    setIsProfileMenuOpen(false);
                    onOpenAuthModal();
                  }}
                  className="w-full px-2.5 py-1.5 rounded-[var(--ag-radius-md)] text-[12px] font-medium text-[var(--ag-text-primary)] hover:bg-[var(--ag-bg-control-subtle)] flex items-center gap-2 cursor-pointer"
                  role="menuitem"
                >
                  <UserIcon className="w-3.5 h-3.5" />
                  <span>{t('header.sign_in_short', 'Sign in')}</span>
                </button>
              )
            ) : (
              <button
                type="button"
                onClick={() => {
                  setIsProfileMenuOpen(false);
                  onLogout();
                }}
                className="w-full px-2.5 py-1.5 rounded-[var(--ag-radius-md)] text-[12px] font-medium text-[var(--red)] hover:bg-[var(--ag-bg-control-subtle)] flex items-center gap-2 cursor-pointer"
                role="menuitem"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>Sign out</span>
              </button>
            )}
          </div>
        )}
        </div>
      </div>
    </header>
  );
};
