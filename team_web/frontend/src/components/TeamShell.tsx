"use client"

import { usePathname } from "next/navigation"
import { useEffect, useState } from "react"

import { AdminSidebar } from "@/components/AdminSidebar"
import { DemoSetup } from "@/components/DemoSetup"
import { SiteHeader } from "@/components/site-header"
import { TeamWalkthrough } from "@/components/TeamWalkthrough"
import { teamApi, type TeamOnboardingState } from "@/lib/api"
import { resetTeamDemo } from "@/lib/demo/store"

export function TeamShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const [mobileOpenForPath, setMobileOpenForPath] = useState<string | null>(null)
  const [onboarding, setOnboarding] = useState<TeamOnboardingState | null>(null)
  const mobileSidebarOpen = mobileOpenForPath === pathname

  useEffect(() => {
    teamApi
      .getOnboarding()
      .then(setOnboarding)
      .catch(() => setOnboarding({ completed: true, step: "done" }))
  }, [pathname])

  useEffect(() => {
    function reopen() {
      setOnboarding({ completed: false, step: "welcome" })
    }
    window.addEventListener("lore-team-open-walkthrough", reopen)
    return () => window.removeEventListener("lore-team-open-walkthrough", reopen)
  }, [])

  const demo = process.env.NEXT_PUBLIC_DEMO_MODE === "true"

  return (
    <div className="relative flex h-screen w-full flex-col overflow-hidden bg-[var(--ag-bg-shell)] text-[var(--ag-text-primary)]">
      {demo ? (
        <div className="flex h-9 shrink-0 items-center gap-3 border-b border-[var(--ag-border-subtle)] bg-[var(--ag-bg-surface)] px-3 text-[12px]">
          {/* Cross-app navigation intentionally leaves NEXT_PUBLIC_BASE_PATH (/demo/team) */}
          {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
          <a href="/" className="font-medium text-[var(--ag-text-link)]">
            ← LORE
          </a>
          <a href="/demo/solo/playground" className="text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]">
            Solo
          </a>
          <span className="rounded-full bg-[var(--ag-bg-control)] px-2 py-0.5 font-medium text-[var(--ag-text-primary)]">
            Team
          </span>
          <a href="/demo/enterprise" className="text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]">
            Enterprise
          </a>
          <span className="hidden items-center gap-1.5 rounded-full border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] px-2.5 py-0.5 text-[11px] text-[var(--ag-text-muted)] sm:inline-flex">
            Interactive Sandbox · Seeded Data ·{" "}
            <a
              href="https://github.com/starrynight-web/LORE/tree/team"
              target="_blank"
              rel="noreferrer"
              className="underline hover:text-[var(--ag-text-primary)]"
            >
              Local Stack on GitHub
            </a>
          </span>
          <button
            type="button"
            className="ml-auto rounded-md border border-[var(--ag-border-control)] px-2 py-0.5 hover:bg-[var(--ag-bg-control-subtle)]"
            onClick={() => window.dispatchEvent(new Event("lore-team-open-walkthrough"))}
          >
            Configure demo
          </button>
          <button
            type="button"
            className="rounded-md border border-[var(--ag-border-control)] px-2 py-0.5 hover:bg-[var(--ag-bg-control-subtle)]"
            onClick={() => {
              resetTeamDemo()
              window.location.reload()
            }}
          >
            Reset demo
          </button>
        </div>
      ) : null}

      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:bg-[var(--ag-bg-surface)] focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:shadow-lg"
      >
        Skip to content
      </a>

      <SiteHeader
        sidebarOpen={mobileSidebarOpen}
        onToggleSidebar={() =>
          setMobileOpenForPath((cur) => (cur === pathname ? null : pathname))
        }
      />

      <div className="flex min-h-0 w-full flex-1">
        <AdminSidebar
          mobileOpen={mobileSidebarOpen}
          onMobileClose={() => setMobileOpenForPath(null)}
        />
        <div
          className="mx-2 mb-2 flex min-w-0 flex-1 flex-col overflow-hidden rounded-xl border border-[var(--ag-border-canvas)] md:my-2.5 md:mr-2.5 md:ml-0"
          style={{ background: "var(--lore-canvas)" }}
        >
          <div className="lore-scroll h-full w-full overflow-y-auto">
            <div className="mx-auto flex min-h-full w-full max-w-[1280px] flex-col px-4 py-4 sm:px-6 md:py-5">
              <main id="content" className="flex flex-1 flex-col gap-4">
                {children}
              </main>
            </div>
          </div>
        </div>
      </div>

      {onboarding && !onboarding.completed ? (
        demo ? (
          <DemoSetup
            onDone={() => {
              setOnboarding({ completed: true, step: "done" })
              window.location.reload()
            }}
          />
        ) : (
          <TeamWalkthrough
            initial={onboarding}
            onDone={() => {
              setOnboarding({ completed: true, step: "done" })
              window.location.reload()
            }}
          />
        )
      ) : null}
    </div>
  )
}
