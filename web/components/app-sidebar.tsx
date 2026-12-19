"use client"

import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import { useTheme } from "next-themes"
import { useEffect, useState, type ComponentType } from "react"
import {
  CableIcon,
  FolderIcon,
  FolderTreeIcon,
  HistoryIcon,
  LayersIcon,
  LibraryIcon,
  MoonIcon,
  PlayIcon,
  PlusIcon,
  ScrollTextIcon,
  SearchIcon,
  SettingsIcon,
  SunIcon,
  UsersIcon,
} from "lucide-react"
import { toast } from "sonner"

import { api, type Codebase } from "@/lib/api"
import { CODEBASES_CHANGED, codebaseHref } from "@/lib/routes"
import { cn } from "@/lib/utils"
import loreLogo from "@/app/icon.png"

type NavItem = {
  href: string
  title: string
  icon: ComponentType<{ className?: string }>
}

const primary: NavItem[] = [
  { href: "/", title: "Overview", icon: LayersIcon },
  { href: "/connect", title: "Connect", icon: CableIcon },
]

const groups: { label: string; items: NavItem[] }[] = [
  {
    label: "Library",
    items: [
      { href: "/skills", title: "Skills Library", icon: LibraryIcon },
      { href: "/personas", title: "Personas", icon: UsersIcon },
      { href: "/conventions", title: "Conventions", icon: ScrollTextIcon },
    ],
  },
  {
    label: "Project",
    items: [
      { href: "/codebase", title: "Codebase", icon: FolderTreeIcon },
      { href: "/replay", title: "Decisions", icon: HistoryIcon },
    ],
  },
]

const PREFETCH_ROUTES = [
  "/",
  "/connect",
  "/skills",
  "/personas",
  "/conventions",
  "/codebase",
  "/replay",
  "/settings",
]

const focusRing =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"

function isCurrent(href: string, pathname: string) {
  if (href === "/") return pathname === "/"
  return pathname === href || pathname.startsWith(`${href}/`)
}

function NavLink({
  item,
  active,
  onNavigate,
}: {
  item: NavItem
  active: boolean
  onNavigate?: () => void
}) {
  const Icon = item.icon
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex h-9 w-full items-center gap-2.5 rounded-lg border px-2.5 text-[13px] transition-colors",
        focusRing,
        active
          ? "border-[var(--ag-border-active)] bg-[var(--ag-bg-control)] font-medium text-[var(--ag-text-primary)] shadow-[inset_0_1px_0_var(--ag-highlight-bevel-soft)]"
          : "border-transparent font-normal text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)]"
      )}
    >
      <Icon
        className={cn(
          "size-4 shrink-0",
          active ? "text-[var(--ag-text-primary)]" : "text-[var(--ag-text-muted)]"
        )}
        aria-hidden="true"
      />
      <span className="min-w-0 truncate">{item.title}</span>
    </Link>
  )
}

function WorkspacesList({
  pathname,
  onNavigate,
}: {
  pathname: string
  onNavigate?: () => void
}) {
  const [projects, setProjects] = useState<Codebase[] | null>(null)

  useEffect(() => {
    let live = true
    function load() {
      api<{ codebases: Codebase[] }>("/api/codebases")
        .then((res) => {
          if (live) setProjects(res.codebases ?? [])
        })
        .catch(() => {
          if (live) setProjects([])
        })
    }
    load()
    window.addEventListener(CODEBASES_CHANGED, load)
    return () => {
      live = false
      window.removeEventListener(CODEBASES_CHANGED, load)
    }
  }, [pathname])

  return (
    <div className="mt-3" role="group" aria-labelledby="nav-group-workspaces">
      <div
        id="nav-group-workspaces"
        className="px-2.5 pb-1.5 text-[11px] font-medium text-[var(--ag-text-muted)]"
      >
        Workspaces
      </div>
      <ul className="flex flex-col gap-0.5">
        {projects === null ? (
          <li className="px-2.5 py-1.5 text-[12px] text-[var(--ag-text-muted)]">Loading…</li>
        ) : projects.length === 0 ? (
          <li>
            <Link
              href="/codebase"
              onClick={onNavigate}
              className={cn(
                "flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-[13px] text-[var(--ag-text-secondary)] transition-colors hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)]",
                focusRing
              )}
            >
              <FolderIcon className="size-4 shrink-0 text-[var(--ag-text-muted)]" aria-hidden="true" />
              <span className="truncate">Add workspace</span>
            </Link>
          </li>
        ) : (
          projects.map((project) => {
            const href = codebaseHref(project.id)
            const active = isCurrent(href, pathname)
            return (
              <li key={project.id}>
                <Link
                  href={href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  title={project.path}
                  className={cn(
                    "flex h-9 items-center gap-2.5 rounded-lg border px-2.5 text-[13px] transition-colors",
                    focusRing,
                    active
                      ? "border-[var(--ag-border-active)] bg-[var(--ag-bg-control)] font-medium text-[var(--ag-text-primary)]"
                      : "border-transparent text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)]"
                  )}
                >
                  <FolderIcon
                    className={cn(
                      "size-4 shrink-0",
                      active ? "text-[var(--ag-text-primary)]" : "text-[var(--ag-text-muted)]"
                    )}
                    aria-hidden="true"
                  />
                  <span className="min-w-0 truncate">{project.name}</span>
                </Link>
              </li>
            )
          })
        )}
      </ul>
    </div>
  )
}

function SidebarBody({
  pathname,
  isDark,
  setTheme,
  openSearch,
  onNavigate,
  showBrand = true,
}: {
  pathname: string
  isDark: boolean
  setTheme: (theme: string) => void
  openSearch: () => void
  onNavigate?: () => void
  showBrand?: boolean
}) {
  return (
    <>
      {showBrand ? (
        <div className="mb-3 flex items-center justify-between px-1">
          <Link
            href="/"
            onClick={onNavigate}
            aria-label="Lore Solo home"
            className={cn(
              "flex items-center gap-2 rounded-md px-1 py-1 text-[13px] font-semibold text-[var(--ag-text-primary)] transition-opacity hover:opacity-85",
              focusRing
            )}
          >
            <img
              src={loreLogo.src}
              alt="Lore"
              className="size-6 shrink-0 rounded-md object-contain"
            />
            <span>Lore Solo</span>
          </Link>
          <button
            type="button"
            onClick={openSearch}
            aria-label="Search and commands"
            title="Search (Ctrl+K)"
            className={cn(
              "grid size-7 place-items-center rounded-md text-[var(--ag-text-muted)] transition-colors hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)]",
              focusRing
            )}
          >
            <SearchIcon className="size-3.5" aria-hidden="true" />
          </button>
        </div>
      ) : null}

      <Link
        href="/skills"
        onClick={onNavigate}
        className={cn(
          "mb-3 flex h-[38px] w-full shrink-0 items-center justify-center gap-1.5 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-control)] px-3 text-[13px] font-medium text-[var(--ag-text-primary)] shadow-[inset_0_1px_0_var(--ag-highlight-bevel-top),0_1px_2px_rgba(0,0,0,0.08)] transition-opacity hover:opacity-90",
          focusRing
        )}
      >
        <PlusIcon className="size-3.5" aria-hidden="true" />
        <span>Add skill</span>
      </Link>

      <nav aria-label="Main" className="flex min-h-0 flex-1 flex-col">
        <div className="flex flex-col gap-0.5">
          {(process.env.NEXT_PUBLIC_DEMO_MODE === "true"
            ? [{ href: "/playground", title: "Playground", icon: PlayIcon }, ...primary]
            : primary
          ).map((item) => (
            <NavLink
              key={item.href}
              item={item}
              active={isCurrent(item.href, pathname)}
              onNavigate={onNavigate}
            />
          ))}
        </div>

        {groups.map((group) => {
          const headingId = `nav-group-${group.label.toLowerCase()}`
          return (
            <div key={group.label} className="mt-3.5" role="group" aria-labelledby={headingId}>
              <div
                id={headingId}
                className="px-2.5 pb-1.5 text-[11px] font-medium text-[var(--ag-text-muted)]"
              >
                {group.label}
              </div>
              <div className="flex flex-col gap-0.5">
                {group.items.map((item) => (
                  <NavLink
                    key={item.href}
                    item={item}
                    active={isCurrent(item.href, pathname)}
                    onNavigate={onNavigate}
                  />
                ))}
              </div>
            </div>
          )
        })}

        <WorkspacesList pathname={pathname} onNavigate={onNavigate} />
      </nav>

      <div className="mt-auto flex items-center justify-between gap-2 border-t border-[var(--ag-border-subtle)] pt-2.5">
        <Link
          href="/settings"
          onClick={onNavigate}
          aria-current={isCurrent("/settings", pathname) ? "page" : undefined}
          className={cn(
            "flex h-8 flex-1 items-center gap-2.5 rounded-lg px-2.5 text-[13px] transition-colors",
            focusRing,
            isCurrent("/settings", pathname)
              ? "bg-[var(--ag-bg-control)] font-medium text-[var(--ag-text-primary)]"
              : "text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)]"
          )}
        >
          <SettingsIcon className="size-4 shrink-0 text-[var(--ag-text-muted)]" aria-hidden="true" />
          <span>Settings</span>
        </Link>
        <div
          className="inline-flex items-center rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] p-0.5"
          role="group"
          aria-label="Color theme"
        >
          <button
            type="button"
            onClick={() => setTheme("dark")}
            title="Dark theme"
            aria-label="Dark theme"
            aria-pressed={isDark}
            className={cn(
              "grid size-6 place-items-center rounded-md transition-colors",
              focusRing,
              isDark
                ? "bg-[var(--ag-bg-segmented-active)] text-[var(--ag-text-primary)] shadow-xs"
                : "text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
            )}
          >
            <MoonIcon className="size-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setTheme("light")}
            title="Light theme"
            aria-label="Light theme"
            aria-pressed={!isDark}
            className={cn(
              "grid size-6 place-items-center rounded-md transition-colors",
              focusRing,
              !isDark
                ? "bg-[var(--ag-bg-segmented-active)] text-[var(--ag-text-primary)] shadow-xs"
                : "text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
            )}
          >
            <SunIcon className="size-3.5" />
          </button>
        </div>
      </div>
    </>
  )
}

export function AppSidebar({
  mobileOpen = false,
  onMobileClose,
}: {
  mobileOpen?: boolean
  onMobileClose?: () => void
}) {
  const pathname = usePathname()
  const router = useRouter()
  const { resolvedTheme, setTheme } = useTheme()
  const [mounted, setMounted] = useState(false)

  useEffect(() => {
    setMounted(true)
  }, [])

  // Warm route bundles in the background after initial render so first-time
  // sidebar transitions feel instantaneous.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      for (const route of PREFETCH_ROUTES) {
        router.prefetch(route)
      }
    }, 250)
    return () => window.clearTimeout(timer)
  }, [router])

  useEffect(() => {
    if (!mobileOpen) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onMobileClose?.()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [mobileOpen, onMobileClose])

  const isDark = mounted && resolvedTheme === "dark"

  const openSearch = () => {
    toast.message("Search & commands", {
      description: "Jump to Skills, Personas, or Settings from here soon.",
    })
  }

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault()
        openSearch()
      }
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [])

  return (
    <>
      <aside
        aria-label="Workspace"
        className="sticky top-0 z-20 hidden h-screen w-[260px] shrink-0 flex-col overflow-y-auto bg-[var(--ag-bg-shell)] px-3 pt-3 pb-3 md:flex"
      >
        <SidebarBody
          pathname={pathname}
          isDark={isDark}
          setTheme={setTheme}
          openSearch={openSearch}
        />
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-x-0 top-11 bottom-0 z-40 flex md:hidden">
          <aside
            aria-label="Mobile navigation"
            className="lore-scroll relative z-10 flex h-full w-[260px] shrink-0 flex-col overflow-y-auto bg-[var(--ag-bg-shell)] px-3 pt-2 pb-3 shadow-xl"
          >
            <SidebarBody
              pathname={pathname}
              isDark={isDark}
              setTheme={setTheme}
              openSearch={openSearch}
              onNavigate={onMobileClose}
              showBrand={false}
            />
          </aside>
          <button
            type="button"
            aria-label="Close navigation sidebar"
            onClick={onMobileClose}
            className="flex-1 bg-black/20 backdrop-blur-[1px]"
          />
        </div>
      ) : null}
    </>
  )
}
