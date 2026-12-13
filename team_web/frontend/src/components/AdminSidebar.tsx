"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  AlertTriangle,
  CheckSquare,
  FolderKanban,
  Layers,
  Moon,
  Plug,
  Sun,
  Users,
  type LucideIcon,
} from "lucide-react";

type WellTone = "sky" | "lavender" | "sage" | "amber";

interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  tone: WellTone;
  badge?: string;
}

const WELL_STYLES: Record<WellTone, { bg: string; fg: string }> = {
  sky: { bg: "var(--well-sky-bg)", fg: "var(--well-sky-fg)" },
  lavender: { bg: "var(--well-lavender-bg)", fg: "var(--well-lavender-fg)" },
  sage: { bg: "var(--well-sage-bg)", fg: "var(--well-sage-fg)" },
  amber: { bg: "var(--well-amber-bg)", fg: "var(--well-amber-fg)" },
};

const NAV_GROUPS: Array<{ title: string; items: NavItem[] }> = [
  {
    title: "CONTROL PLANE",
    items: [
      { href: "/", label: "Overview", icon: Layers, tone: "sky" },
      {
        href: "/admin/projects",
        label: "Projects",
        icon: FolderKanban,
        tone: "lavender",
      },
      {
        href: "/admin/members",
        label: "Team Members",
        icon: Users,
        tone: "sage",
      },
      {
        href: "/admin/connect",
        label: "Connect IDE",
        icon: Plug,
        tone: "sage",
      },
    ],
  },
  {
    title: "ORCHESTRATION",
    items: [
      {
        href: "/admin/tasks",
        label: "Task Assignments",
        icon: CheckSquare,
        tone: "sky",
      },
      {
        href: "/admin/amendments",
        label: "Pending Amendments",
        icon: AlertTriangle,
        tone: "amber",
        badge: "Bridge",
      },
    ],
  },
];

export function AdminSidebar() {
  const pathname = usePathname();
  const [dark, setDark] = useState(false);

  useEffect(() => {
    setDark(document.documentElement.classList.contains("dark"));
  }, []);

  const setTheme = (nextDark: boolean) => {
    setDark(nextDark);
    if (nextDark) {
      document.documentElement.classList.add("dark");
      localStorage.setItem("lore_theme", "dark");
    } else {
      document.documentElement.classList.remove("dark");
      localStorage.setItem("lore_theme", "light");
    }
  };

  return (
    <aside
      className="w-[268px] min-w-[268px] max-w-[268px] flex flex-col h-screen sticky top-0 select-none border-r z-20 shrink-0 transition-colors duration-200"
      style={{
        background: "var(--sidebar-gradient)",
        borderColor: "var(--hairline)",
      }}
    >
      <div className="p-3 pb-2 shrink-0">
        <div
          className="w-full text-left p-2.5 rounded-xl border flex items-center gap-2.5"
          style={{
            backgroundColor: "rgba(255, 255, 255, 0.45)",
            borderColor: "rgba(255, 255, 255, 0.60)",
          }}
        >
          <div
            className="w-8 h-8 rounded-lg flex items-center justify-center font-bold text-xs shrink-0 shadow-xs"
            style={{
              backgroundColor: "var(--lavender-deep)",
              color: "#ffffff",
            }}
          >
            L
          </div>
          <div className="min-w-0">
            <div className="text-[13px] font-bold text-[var(--text-primary)] truncate leading-tight">
              LORE Control Plane
            </div>
            <div className="text-[11px] text-[var(--text-secondary)] truncate leading-tight mt-0.5">
              Phase 2 · Team Orchestrator
            </div>
            <span
              className="inline-block mt-1 text-[9px] font-bold tracking-wider px-1.5 py-0.5 rounded"
              style={{
                backgroundColor: "var(--well-lavender-bg)",
                color: "var(--well-lavender-fg)",
              }}
            >
              ADMIN
            </span>
          </div>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-2 space-y-5">
        {NAV_GROUPS.map((group) => (
          <div key={group.title}>
            <div className="px-2.5 mb-1.5 text-[10px] font-bold tracking-[0.08em] text-[var(--text-muted)] uppercase">
              {group.title}
            </div>
            <div className="space-y-1">
              {group.items.map((item) => {
                const Icon = item.icon;
                const well = WELL_STYLES[item.tone];
                const isActive =
                  item.href === "/"
                    ? pathname === "/"
                    : pathname.startsWith(item.href);

                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`flex items-center justify-between px-2.5 py-2 rounded-xl text-[13px] font-medium transition-all ${
                      isActive
                        ? "bg-white/75 dark:bg-white/10 text-[var(--text-primary)] shadow-xs"
                        : "text-[var(--text-secondary)] hover:bg-white/40 dark:hover:bg-white/5 hover:text-[var(--text-primary)]"
                    }`}
                  >
                    <span className="flex items-center gap-2.5 min-w-0">
                      <span
                        className="w-6 h-6 rounded-lg flex items-center justify-center shrink-0"
                        style={{ backgroundColor: well.bg, color: well.fg }}
                      >
                        <Icon className="w-3.5 h-3.5" />
                      </span>
                      <span className="truncate">{item.label}</span>
                    </span>
                    {item.badge && (
                      <span
                        className="text-[10px] font-semibold px-1.5 py-0.5 rounded-md"
                        style={{
                          backgroundColor: well.bg,
                          color: well.fg,
                        }}
                      >
                        {item.badge}
                      </span>
                    )}
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="p-3 space-y-2.5 shrink-0">
        <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-black/5 dark:bg-white/5">
          <button
            type="button"
            onClick={() => setTheme(false)}
            className="flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-[11px] font-semibold transition-all cursor-pointer"
            style={{
              backgroundColor: !dark ? "var(--bg-card)" : "transparent",
              color: !dark ? "var(--text-primary)" : "var(--text-muted)",
              boxShadow: !dark ? "0 1px 3px rgba(0,0,0,0.08)" : "none",
            }}
          >
            <Sun className="w-3.5 h-3.5 text-[var(--well-amber-fg)]" />
            <span>Light</span>
          </button>
          <button
            type="button"
            onClick={() => setTheme(true)}
            className="flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-[11px] font-semibold transition-all cursor-pointer"
            style={{
              backgroundColor: dark ? "var(--bg-card)" : "transparent",
              color: dark ? "var(--text-primary)" : "var(--text-muted)",
              boxShadow: dark ? "0 1px 3px rgba(0,0,0,0.25)" : "none",
            }}
          >
            <Moon className="w-3.5 h-3.5 text-[var(--well-lavender-fg)]" />
            <span>Dark</span>
          </button>
        </div>

        <div
          className="p-2.5 rounded-xl border select-none"
          style={{
            backgroundColor: "rgba(255, 255, 255, 0.45)",
            borderColor: "rgba(255, 255, 255, 0.60)",
          }}
        >
          <div className="flex items-center gap-2 mb-1">
            <span className="relative flex h-2 w-2">
              <span
                className="animate-ping absolute inline-flex h-full w-full rounded-full opacity-75"
                style={{ backgroundColor: "var(--sage)" }}
              />
              <span
                className="relative inline-flex rounded-full h-2 w-2"
                style={{ backgroundColor: "var(--sage-deep)" }}
              />
            </span>
            <span className="text-[11px] font-semibold text-[var(--text-primary)]">
              State bridge active
            </span>
          </div>
          <p className="text-[10px] text-[var(--text-secondary)] leading-tight pl-4 font-mono">
            .lore/team/contracts/api_schema.yaml
          </p>
        </div>
      </div>
    </aside>
  );
}
