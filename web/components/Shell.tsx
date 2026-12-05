"use client"

import { usePathname } from "next/navigation"
import { useEffect, useState } from "react"

import { AppSidebar } from "@/components/app-sidebar"
import { Onboarding } from "@/components/onboarding"
import { SiteHeader } from "@/components/site-header"
import { api, type Onboarding as OnboardingState } from "@/lib/api"

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const [setup, setSetup] = useState<OnboardingState | null>(null)
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false)

  useEffect(() => {
    if (pathname === "/locked") return
    api<OnboardingState>("/api/onboarding")
      .then(setSetup)
      .catch(() => {})
  }, [pathname])

  useEffect(() => {
    setMobileSidebarOpen(false)
  }, [pathname])

  if (pathname === "/locked") {
    return <>{children}</>
  }

  const showWelcome = setup !== null && setup.completed === false

  return (
    <div className="relative flex h-screen w-full flex-col overflow-hidden bg-[var(--ag-bg-shell)] text-[var(--ag-text-primary)]">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:bg-[var(--ag-bg-surface)] focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:shadow-lg"
      >
        Skip to content
      </a>
      <SiteHeader
        sidebarOpen={mobileSidebarOpen}
        onToggleSidebar={() => setMobileSidebarOpen((open) => !open)}
      />
      <div className="flex min-h-0 w-full flex-1">
        <AppSidebar
          mobileOpen={mobileSidebarOpen}
          onMobileClose={() => setMobileSidebarOpen(false)}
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
      {showWelcome && setup ? (
        <Onboarding initial={setup} onDone={() => setSetup({ completed: true, step: "done" })} />
      ) : null}
    </div>
  )
}
