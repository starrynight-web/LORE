"use client"

import Link from "next/link"
import { useTheme } from "next-themes"
import { CheckIcon, SearchIcon, SlidersHorizontalIcon } from "lucide-react"
import { toast } from "sonner"

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { cn } from "@/lib/utils"

const menuTrigger =
  "rounded-md px-1.5 py-0.5 text-xs font-medium text-[var(--ag-text-secondary)] transition-colors outline-none hover:text-[var(--ag-text-primary)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] aria-expanded:text-[var(--ag-text-primary)]"

const itemClass = "cursor-pointer rounded-md px-2.5 py-1.5 text-xs font-medium"

type LinkItem = { href: string; label: string }

function LinkMenu({
  label,
  items,
  strong,
}: {
  label: string
  items: LinkItem[]
  strong?: boolean
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className={cn(menuTrigger, strong && "text-[var(--ag-text-primary)]")}>
        {label}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-48 rounded-lg p-1">
        {items.map((item) => (
          <DropdownMenuItem
            key={item.href}
            className={itemClass}
            render={<Link href={item.href} />}
          >
            {item.label}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function ViewMenu() {
  const { theme, setTheme } = useTheme()
  const options = [
    { value: "light", label: "Light theme" },
    { value: "dark", label: "Dark theme" },
    { value: "system", label: "Match system" },
  ]
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className={menuTrigger}>View</DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-44 rounded-lg p-1">
        <DropdownMenuGroup>
          <DropdownMenuLabel className="text-[11px] text-[var(--ag-text-muted)]">
            Appearance
          </DropdownMenuLabel>
          {options.map((option) => (
            <DropdownMenuItem
              key={option.value}
              className={itemClass}
              onClick={() => setTheme(option.value)}
            >
              <span className="flex-1">{option.label}</span>
              {theme === option.value ? <CheckIcon className="size-3.5" /> : null}
            </DropdownMenuItem>
          ))}
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function WindowMenu() {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className={menuTrigger}>Window</DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-44 rounded-lg p-1">
        <DropdownMenuItem className={itemClass} onClick={() => window.location.reload()}>
          Reload
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          className={itemClass}
          onClick={() => {
            if (document.fullscreenElement) void document.exitFullscreen()
            else void document.documentElement.requestFullscreen?.()
          }}
        >
          Toggle full screen
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

const iconButton =
  "grid size-6 place-items-center rounded-md text-[var(--ag-text-muted)] transition-colors outline-none hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)] focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"

/** Compact 32px desktop window chrome bar matching the Antigravity Dashboard Design System. */
export function WindowTopBar() {
  return (
    <header className="sticky top-0 z-30 hidden h-8 shrink-0 items-center justify-between border-b border-[var(--ag-border-subtle)] bg-[var(--ag-bg-shell)] px-4 md:flex">
      <nav aria-label="Application menu" className="flex items-center gap-2.5">
        <LinkMenu
          strong
          label="Lore"
          items={[
            { href: "/", label: "Overview" },
            { href: "/connect", label: "Connect" },
            { href: "/settings", label: "Settings" },
          ]}
        />
        <LinkMenu
          label="Workspace"
          items={[
            { href: "/skills", label: "Skills Library" },
            { href: "/personas", label: "Personas" },
            { href: "/conventions", label: "Conventions" },
            { href: "/codebase", label: "Codebase" },
            { href: "/replay", label: "Decisions" },
          ]}
        />
        <ViewMenu />
        <WindowMenu />
      </nav>
      <div className="flex items-center gap-1">
        <button
          type="button"
          aria-label="Search and commands"
          title="Search and commands (Ctrl+K)"
          className={iconButton}
          onClick={() =>
            toast.message("Search & commands", {
              description: "Jump to Skills, Personas, or Settings from here soon.",
            })
          }
        >
          <SearchIcon className="size-3.5" aria-hidden="true" />
        </button>
        <Link href="/settings" aria-label="Settings" title="Settings" className={iconButton}>
          <SlidersHorizontalIcon className="size-3.5" aria-hidden="true" />
        </Link>
      </div>
    </header>
  )
}
