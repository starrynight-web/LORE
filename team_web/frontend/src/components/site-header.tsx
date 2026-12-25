"use client"

import Image from "next/image"
import Link from "next/link"
import { useTheme } from "next-themes"
import { useSyncExternalStore } from "react"
import {
  MoonIcon,
  PanelLeftIcon,
  SearchIcon,
  SlidersHorizontalIcon,
  SunIcon,
} from "lucide-react"
import { toast } from "sonner"

import { cn } from "@/lib/utils"
import loreLogo from "@/app/icon.png"

const focusRing =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"

const iconBtn =
  "grid size-8 place-items-center rounded-lg text-[var(--ag-text-secondary)] transition-colors hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)]"

const emptySubscribe = () => () => {}

export function SiteHeader({
  sidebarOpen = false,
  onToggleSidebar,
}: {
  sidebarOpen?: boolean
  onToggleSidebar?: () => void
}) {
  const { resolvedTheme, setTheme } = useTheme()
  const mounted = useSyncExternalStore(emptySubscribe, () => true, () => false)

  const isDark = mounted && resolvedTheme === "dark"

  const openSearch = () => {
    toast.message("Search & commands", {
      description: "Jump to Playground, Skills, Members, or Amendments from the sidebar.",
    })
  }

  return (
    <header className="flex h-11 shrink-0 items-center justify-between gap-2 bg-[var(--ag-bg-shell)] px-3 md:hidden">
      <div className="flex items-center gap-1.5">
        <Link
          href="/"
          aria-label="Lore Team home"
          className={cn(
            "grid size-8 shrink-0 place-items-center rounded-lg transition-opacity hover:opacity-85",
            focusRing
          )}
        >
          <Image src={loreLogo} alt="Lore" width={20} height={20} className="size-5 rounded object-contain" />
        </Link>

        <button
          type="button"
          onClick={onToggleSidebar}
          aria-label={sidebarOpen ? "Close navigation sidebar" : "Open navigation sidebar"}
          aria-expanded={sidebarOpen}
          title="Toggle sidebar"
          className={cn(
            "grid size-8 place-items-center rounded-lg border transition-colors",
            focusRing,
            sidebarOpen
              ? "border-[var(--ag-border-focus)] bg-[var(--ag-bg-control)] text-[var(--ag-text-primary)]"
              : "border-transparent text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)]"
          )}
        >
          <PanelLeftIcon className="size-4" aria-hidden="true" />
        </button>

        <button
          type="button"
          onClick={openSearch}
          aria-label="Search and commands"
          title="Search"
          className={cn(iconBtn, focusRing)}
        >
          <SearchIcon className="size-4" aria-hidden="true" />
        </button>
      </div>

      <div className="flex items-center gap-1">
        <button
          type="button"
          onClick={() => setTheme(isDark ? "light" : "dark")}
          title={isDark ? "Switch to light theme" : "Switch to dark theme"}
          aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
          className={cn(iconBtn, focusRing)}
        >
          {isDark ? (
            <SunIcon className="size-4" aria-hidden="true" />
          ) : (
            <MoonIcon className="size-4" aria-hidden="true" />
          )}
        </button>

        <Link
          href="/admin/connect"
          aria-label="Settings"
          title="Settings"
          className={cn(iconBtn, focusRing)}
        >
          <SlidersHorizontalIcon className="size-4" aria-hidden="true" />
        </Link>
      </div>
    </header>
  )
}
