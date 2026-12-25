"use client";

import React, { useEffect, useState } from "react";
import { Menu, X } from "lucide-react";
import { AdminSidebar } from "@/components/AdminSidebar";
import { DemoSetup } from "@/components/DemoSetup";
import { TeamWalkthrough } from "@/components/TeamWalkthrough";
import { teamApi, type TeamOnboardingState } from "@/lib/api";
import { resetTeamDemo } from "@/lib/demo/store";

export function TeamShell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const [onboarding, setOnboarding] = useState<TeamOnboardingState | null>(null);

  useEffect(() => {
    teamApi
      .getOnboarding()
      .then(setOnboarding)
      .catch(() => setOnboarding({ completed: true, step: "done" }));
  }, []);

  useEffect(() => {
    function reopen() {
      setOnboarding({ completed: false, step: "welcome" });
    }
    window.addEventListener("lore-team-open-walkthrough", reopen);
    return () => window.removeEventListener("lore-team-open-walkthrough", reopen);
  }, []);

  return (
    <div className="flex h-screen w-full overflow-hidden bg-[var(--ag-bg-shell)] text-[var(--ag-text-primary)]">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:bg-[var(--ag-bg-surface)] focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      {open && (
        <button
          type="button"
          aria-label="Close navigation"
          className="fixed inset-0 z-30 bg-black/30 md:hidden"
          onClick={() => setOpen(false)}
        />
      )}
      <AdminSidebar mobileOpen={open} onNavigate={() => setOpen(false)} />
      <div className="flex min-w-0 flex-1 flex-col">
        {process.env.NEXT_PUBLIC_DEMO_MODE === "true" ? (
          <div className="flex h-9 shrink-0 items-center gap-3 px-3 text-[12px]">
            <a href="/">← LORE</a>
            <a href="/demo/solo/playground" className="text-[var(--ag-text-muted)]">Solo</a>
            <span className="rounded-full bg-[var(--ag-bg-control)] px-2 py-0.5">Team</span>
            <a href="/demo/enterprise" className="text-[var(--ag-text-muted)]">Enterprise</a>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] px-2.5 py-0.5 text-[11px] text-[var(--ag-text-muted)]">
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
            <button type="button" className="ml-auto" onClick={() => window.dispatchEvent(new Event("lore-team-open-walkthrough"))}>Configure demo</button>
            <button type="button" onClick={() => { resetTeamDemo(); window.location.reload() }}>Reset demo</button>
          </div>
        ) : null}
        <header
          className="flex h-11 shrink-0 items-center gap-2 border-b px-3 md:hidden"
          style={{ borderColor: "var(--ag-border-subtle)" }}
        >
          <button
            type="button"
            aria-label={open ? "Close menu" : "Open menu"}
            onClick={() => setOpen((value) => !value)}
            className="grid h-8 w-8 place-items-center rounded-md"
          >
            {open ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
          <span className="text-[13px] font-medium">LORE Team</span>
        </header>
        <div className="ag-main-canvas mx-2 mb-2 min-h-0 flex-1 overflow-y-auto md:my-2.5 md:mr-2.5 md:ml-0">
          <div className="mx-auto w-full max-w-[1116px] px-4 py-5 sm:px-6">
            <main id="content">{children}</main>
          </div>
        </div>
      </div>
      {onboarding && !onboarding.completed ? (
        process.env.NEXT_PUBLIC_DEMO_MODE === "true" ? (
          <DemoSetup
            onDone={() => {
              setOnboarding({ completed: true, step: "done" });
              window.location.reload();
            }}
          />
        ) : (
          <TeamWalkthrough
            initial={onboarding}
            onDone={() => {
              setOnboarding({ completed: true, step: "done" });
              window.location.reload();
            }}
          />
        )
      ) : null}
    </div>
  );
}
