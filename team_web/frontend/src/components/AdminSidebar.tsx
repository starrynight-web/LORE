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
  Settings,
  Sparkles,
  Sun,
  Users,
  type LucideIcon,
} from "lucide-react";
import { teamApi } from "@/lib/api";

interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  badge?: string;
}

const GROUPS: Array<{ title: string; items: NavItem[] }> = [
  {
    title: "Control plane",
    items: [
      { href: "/", label: "Overview", icon: Layers },
      { href: "/admin/projects", label: "Projects", icon: FolderKanban },
      { href: "/admin/members", label: "Team members", icon: Users },
      { href: "/admin/connect", label: "Connect IDE", icon: Plug },
      { href: "/admin/playground", label: "Boundary playground", icon: Plug },
    ],
  },
  {
    title: "Orchestration",
    items: [
      { href: "/admin/tasks", label: "Task assignments", icon: CheckSquare },
      {
        href: "/admin/amendments",
        label: "Amendments",
        icon: AlertTriangle,
        badge: "Review",
      },
    ],
  },
];

export function AdminSidebar({
  mobileOpen = false,
  onNavigate,
}: {
  mobileOpen?: boolean;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  const [dark, setDark] = useState(false);

  useEffect(() => {
    setDark(document.documentElement.classList.contains("dark"));
    const stored = localStorage.getItem("lore_theme");
    if (stored === "dark") {
      document.documentElement.classList.add("dark");
      setDark(true);
    }
  }, []);

  const setTheme = (nextDark: boolean) => {
    setDark(nextDark);
    document.documentElement.classList.toggle("dark", nextDark);
    localStorage.setItem("lore_theme", nextDark ? "dark" : "light");
  };

  return (
    <aside
      className={[
        "flex w-[260px] min-w-[260px] max-w-[260px] shrink-0 flex-col select-none",
        "fixed inset-y-0 left-0 z-40 md:static md:z-20 md:translate-x-0",
        mobileOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0",
      ].join(" ")}
      style={{ backgroundColor: "var(--ag-bg-shell)" }}
      aria-label="LORE Team navigation"
    >
      <div className="px-3 pt-3 pb-2">
        <div
          className="flex h-9 items-center gap-2 rounded-[var(--ag-radius-md)] border px-2.5"
          style={{
            borderColor: "var(--ag-border-subtle)",
            backgroundColor: "var(--ag-bg-surface)",
          }}
        >
          <span
            className="grid h-6 w-6 place-items-center rounded-md text-[11px] font-bold text-white"
            style={{ backgroundColor: "#5f52c4" }}
          >
            L
          </span>
          <span className="min-w-0 truncate text-[13px] font-medium">LORE Team</span>
          <span
            className="ml-auto rounded-full px-2 py-0.5 text-[10px] font-medium"
            style={{
              backgroundColor: "var(--ag-bg-control)",
              color: "var(--ag-text-secondary)",
            }}
          >
            Team
          </span>
        </div>
      </div>

      <nav className="flex-1 space-y-4 overflow-y-auto px-3 py-2">
        {GROUPS.map((group) => (
          <div key={group.title}>
            <div className="mb-1 px-2.5 text-[10px] font-semibold tracking-[0.06em] text-[var(--ag-text-muted)] uppercase">
              {group.title}
            </div>
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const Icon = item.icon;
                const active =
                  item.href === "/"
                    ? pathname === "/"
                    : pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    prefetch={false}
                    onClick={onNavigate}
                    aria-current={active ? "page" : undefined}
                    className={[
                      "ag-nav-item flex items-center justify-between text-[13px]",
                      active
                        ? "ag-nav-item-active text-[var(--ag-text-primary)]"
                        : "text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control-subtle)]",
                    ].join(" ")}
                  >
                    <span className="flex min-w-0 items-center gap-2.5">
                      <Icon className="h-4 w-4 shrink-0 stroke-[1.75]" aria-hidden />
                      <span className="truncate">{item.label}</span>
                    </span>
                    {item.badge && (
                      <span className="text-[10px] font-medium text-[var(--ag-status-warning-fg)]">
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

      <div
        className="space-y-2 border-t px-3 py-3"
        style={{ borderColor: "var(--ag-border-subtle)" }}
      >
        <div
          className="flex items-center justify-between rounded-[var(--ag-radius-lg)] border p-2"
          style={{
            borderColor: "var(--ag-border-subtle)",
            backgroundColor: "var(--ag-bg-surface)",
          }}
        >
          <span className="px-1 text-[12px] text-[var(--ag-text-secondary)]">Theme</span>
          <div
            className="inline-flex rounded-lg border p-0.5"
            style={{
              borderColor: "var(--ag-border-subtle)",
              backgroundColor: "var(--ag-bg-control-subtle)",
            }}
          >
            <button
              type="button"
              aria-label="Light theme"
              aria-pressed={!dark}
              onClick={() => setTheme(false)}
              className="grid h-6 w-7 place-items-center rounded-md"
              style={{
                backgroundColor: !dark ? "var(--ag-bg-surface)" : "transparent",
                color: "var(--ag-text-primary)",
              }}
            >
              <Sun className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              aria-label="Dark theme"
              aria-pressed={dark}
              onClick={() => setTheme(true)}
              className="grid h-6 w-7 place-items-center rounded-md"
              style={{
                backgroundColor: dark ? "var(--ag-bg-surface)" : "transparent",
                color: "var(--ag-text-primary)",
              }}
            >
              <Moon className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
        <button
          type="button"
          className="ag-nav-item flex w-full items-center gap-2 text-left text-[13px] text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control-subtle)]"
          onClick={() => {
            void teamApi
              .saveOnboarding({ step: "welcome", completed: false })
              .catch(() => undefined)
              .finally(() => {
                window.dispatchEvent(new Event("lore-team-open-walkthrough"));
              });
          }}
        >
          <Sparkles className="h-4 w-4" aria-hidden />
          <span>{process.env.NEXT_PUBLIC_DEMO_MODE === "true" ? "Configure demo" : "Setup walkthrough"}</span>
        </button>
        <div className="ag-nav-item flex items-center gap-2 text-[13px] text-[var(--ag-text-secondary)]">
          <Settings className="h-4 w-4" aria-hidden />
          <span>Team settings</span>
        </div>
      </div>
    </aside>
  );
}
