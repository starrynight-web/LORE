'use client';

import React, { useState } from 'react';
import { 
  ShieldCheck, 
  Sparkles, 
  FileText, 
  Activity, 
  Users, 
  Search, 
  Download, 
  Share2, 
  Lock, 
  Unlock, 
  Settings, 
  Printer, 
  Check, 
  ExternalLink,
  ChevronDown,
} from 'lucide-react';
import { DocsConfig } from '@/lib/docs-types';
import { getStandaloneDocsManifest } from '@/data/docsData';
import { ThemeToggle } from '@/components/theme-toggle';

export type DocsMode = 'pitch_deck' | 'whitepaper' | 'live_ops' | 'team';

interface DocsHeaderProps {
  mode: DocsMode;
  onModeChange: (mode: DocsMode) => void;
  searchQuery: string;
  onSearchChange: (q: string) => void;
  config?: DocsConfig;
  isAdmin: boolean;
  onOpenAdmin: () => void;
  currentUser?: string;
  onSignOut?: () => void;
}

export const DocsHeader: React.FC<DocsHeaderProps> = ({
  mode,
  onModeChange,
  searchQuery,
  onSearchChange,
  config,
  isAdmin,
  onOpenAdmin,
  currentUser,
  onSignOut,
}) => {
  const [showExportMenu, setShowExportMenu] = useState(false);
  const [copied, setCopied] = useState(false);

  const handleCopyLink = () => {
    if (typeof window !== 'undefined') {
      const url = `${window.location.origin}/enterprise/docs?mode=${mode}`;
      navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
      setShowExportMenu(false);
    }
  };

  const handlePrint = () => {
    setShowExportMenu(false);
    window.print();
  };

  
  const handleDownloadMarkdown = () => {
    setShowExportMenu(false);
    try {
      const manifest = getStandaloneDocsManifest();
      if (!manifest.whitepaper) return;
      let md = `# ${manifest.whitepaper.title}\nVersion: ${manifest.whitepaper.version}\n\n`;
      const sec = manifest.whitepaper.sections || {};
      for (const [k, v] of Object.entries(sec)) {
        if (typeof v === 'string') {
          md += `## ${k.toUpperCase()}\n\n${v}\n\n`;
        } else if (v && typeof v === 'object') {
          const heading = (v as any).heading || k.toUpperCase();
          const content = (v as any).content || JSON.stringify(v, null, 2);
          md += `## ${heading}\n\n${content}\n\n`;
        }
      }
      const blob = new Blob([md], { type: 'text/markdown;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `LORE-Enterprise-Whitepaper-v2.0.md`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Failed to export markdown:', err);
    }
  };

  const handleDownloadJSON = () => {
    setShowExportMenu(false);
    try {
      const manifest = getStandaloneDocsManifest();
      const blob = new Blob([JSON.stringify(manifest, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `LORE-Enterprise-Docs-Manifest.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Failed to export JSON:', err);
    }
  };

  return (
    <header className="docs-toolbar">
      <div className="docs-toolbar-inner">
          <div className="docs-toolbar-brand">
            <a href="/" className="flex items-center gap-2 group">
              <div className="w-9 h-9 rounded-xl flex items-center justify-center font-bold text-base shadow-lg transition-transform group-hover:scale-105"
                style={{
                  background: 'linear-gradient(135deg, var(--lore-lavender-deep) 0%, var(--lore-lavender-active) 100%)',
                  color: '#ffffff',
                }}
              >
                <ShieldCheck className="w-5 h-5 text-white" />
              </div>
              <div className="hidden sm:block">
                <div className="flex items-center gap-1.5">
                  <span className="font-extrabold text-sm tracking-tight text-[var(--foreground)]">
                    LORE
                  </span>
                  <span className="px-1.5 py-0.5 rounded text-[10px] font-bold tracking-wide uppercase bg-[var(--lore-lavender-soft)] text-[var(--lore-lavender-active)] border border-[var(--border)]">
                    /docs
                  </span>
                </div>
                <p className="text-[10px] text-[var(--muted-foreground)] font-mono leading-none mt-0.5">
                  v2.0.0-enterprise
                </p>
              </div>
            </a>

            {/* Publishing Status Badge */}
            {config && (
              <div className="hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border"
                style={{
                  backgroundColor: config.admin_override
                    ? 'var(--well-sage-bg)'
                    : config.is_currently_open
                    ? 'var(--well-sage-bg)'
                    : 'var(--well-amber-bg)',
                  borderColor: config.admin_override
                    ? 'var(--sage-soft)'
                    : config.is_currently_open
                    ? 'var(--sage-soft)'
                    : 'var(--well-amber-bg)',
                  color: config.admin_override
                    ? 'var(--sage-deep)'
                    : config.is_currently_open
                    ? 'var(--sage-deep)'
                    : 'var(--well-amber-fg)'
                }}
                title={config.admin_override ? 'Admin Override Active' : `Schedule Window: June 10 - June 14`}
              >
                <span className="w-2 h-2 rounded-full animate-pulse"
                  style={{ backgroundColor: config.is_currently_open ? 'var(--sage-deep)' : 'var(--well-amber-fg)' }}
                />
                <span>
                  {config.admin_override 
                    ? 'Preview Active (Override)' 
                    : config.is_currently_open 
                    ? 'Showcase Live (June 10-14)' 
                    : 'Restricted Showcase'}
                </span>
              </div>
            )}
          </div>

          <nav className="docs-toolbar-tabs" aria-label="Docs views">
            <button
              type="button"
              aria-pressed={mode === 'pitch_deck'}
              onClick={() => onModeChange('pitch_deck')}
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Pitch Deck</span>
            </button>

            <button
              type="button"
              aria-pressed={mode === 'whitepaper'}
              onClick={() => onModeChange('whitepaper')}
            >
              <FileText className="w-3.5 h-3.5" />
              <span>Technical Whitepaper</span>
            </button>

            <button
              type="button"
              aria-pressed={mode === 'live_ops'}
              onClick={() => onModeChange('live_ops')}
            >
              <Activity className="w-3.5 h-3.5" />
              <span>Live Ops</span>
            </button>

            <button
              type="button"
              aria-pressed={mode === 'team'}
              onClick={() => onModeChange('team')}
            >
              <Users className="w-3.5 h-3.5" />
              <span>Team</span>
            </button>
          </nav>

          <div className="docs-toolbar-actions">
            <div className="docs-toolbar-search">
              <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-[var(--muted-foreground)]" />
              <input
                type="text"
                placeholder="Search /docs..."
                value={searchQuery}
                onChange={(e) => onSearchChange(e.target.value)}
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => onSearchChange('')}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-xs text-[var(--muted-foreground)]"
                >
                  ×
                </button>
              )}
            </div>

            <ThemeToggle />

            <div className="relative">
              <button
                type="button"
                onClick={() => setShowExportMenu(!showExportMenu)}
                className="docs-toolbar-btn"
              >
                <Download className="w-3.5 h-3.5 text-[var(--lore-lavender-deep)]" />
                <span className="hidden sm:inline">Export</span>
                <ChevronDown className="w-3 h-3 text-[var(--muted-foreground)]" />
              </button>

              {showExportMenu && (
                <div 
                  className="absolute right-0 mt-2 w-56 rounded-xl border shadow-2xl p-1.5 z-50 animate-in fade-in zoom-in-95 backdrop-blur-md bg-[var(--card)] border-[var(--border)] shadow-[var(--lore-card-shadow)] text-[var(--foreground)]"
                >
                  <button
                    onClick={handlePrint}
                    className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium text-left hover:bg-slate-100 dark:hover:bg-slate-800 text-[var(--foreground)] transition-colors cursor-pointer"
                  >
                    <Printer className="w-4 h-4 text-emerald-500" />
                    <div>
                      <div className="font-semibold">Print / Save as PDF</div>
                      <div className="text-[10px] text-[var(--muted-foreground)]">Clean, print-ready document</div>
                    </div>
                  </button>

                  <button
                    onClick={handleDownloadMarkdown}
                    className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium text-left hover:bg-slate-100 dark:hover:bg-slate-800 text-[var(--foreground)] transition-colors cursor-pointer"
                  >
                    <FileText className="w-4 h-4 text-[#7c6fd6]" />
                    <div>
                      <div className="font-semibold">Download Markdown (.md)</div>
                      <div className="text-[10px] text-[var(--muted-foreground)]">Full technical whitepaper</div>
                    </div>
                  </button>

                  <button
                    onClick={handleDownloadJSON}
                    className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium text-left hover:bg-slate-100 dark:hover:bg-slate-800 text-[var(--foreground)] transition-colors cursor-pointer"
                  >
                    <Download className="w-4 h-4 text-[#8fbc8f]" />
                    <div>
                      <div className="font-semibold">Download JSON (.json)</div>
                      <div className="text-[10px] text-[var(--muted-foreground)]">Structured schema payload</div>
                    </div>
                  </button>

                  <div className="my-1 border-t border-[var(--border)]" />

                  <button
                    onClick={handleCopyLink}
                    className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium text-left hover:bg-slate-100 dark:hover:bg-slate-800 text-[var(--foreground)] transition-colors cursor-pointer"
                  >
                    {copied ? <Check className="w-4 h-4 text-emerald-500" /> : <Share2 className="w-4 h-4 text-amber-500" />}
                    <div>
                      <div className="font-semibold">{copied ? 'Link Copied!' : 'Copy Shareable Link'}</div>
                      <div className="text-[10px] text-[var(--muted-foreground)]">Direct deep link to current view</div>
                    </div>
                  </button>
                </div>
              )}
            </div>

            {/* User Profile & Sign Out */}
            {currentUser && (
              <div className="hidden md:flex items-center gap-2 pl-2 border-l border-[var(--border)] text-xs">
                <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-[var(--card)] border border-[var(--border)] text-[var(--foreground)] font-mono text-[11px] whitespace-nowrap">
                  <span className="w-1.5 h-1.5 rounded-full bg-[var(--lore-sage-deep)]" />
                  <span>{currentUser}</span>
                </div>
                {onSignOut && (
                  <button
                    type="button"
                    onClick={onSignOut}
                    className="text-[11px] text-[var(--muted-foreground)] hover:text-red-500 transition-colors cursor-pointer font-medium whitespace-nowrap"
                    title="Sign out of Enterprise Docs"
                  >
                    Sign Out
                  </button>
                )}
              </div>
            )}

            {/* Admin Controls Trigger */}
            <button
              type="button"
              onClick={onOpenAdmin}
              className="docs-toolbar-btn docs-toolbar-admin"
              title="Admin Access Control & Schedule Settings"
            >
              <Settings className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Admin & Schedule</span>
            </button>
          </div>
      </div>
    </header>
  );
};
