"use client"

import Link from "next/link"
import { Building2, LayoutGrid, Terminal, Users } from "lucide-react"

import { CurrencyToggle } from "@/components/pricing-currency-toggle"

type PricingTab = "overview" | "solo" | "team" | "enterprise"

const TABS: { key: PricingTab; href: string; label: string; icon: typeof LayoutGrid }[] = [
  { key: "overview", href: "/pricing", label: "All Plans", icon: LayoutGrid },
  { key: "solo", href: "/pricing/solo", label: "Lore Solo", icon: Terminal },
  { key: "team", href: "/pricing/team", label: "Lore Team", icon: Users },
  { key: "enterprise", href: "/pricing/enterprise", label: "LORE Enterprise", icon: Building2 },
]

export function PricingSubnav({ active }: { active: PricingTab }) {
  return (
    <div className="flex flex-wrap items-center justify-center gap-3 mb-10">
      <nav
        aria-label="Pricing sections"
        className="inline-flex flex-wrap items-center justify-center gap-1 p-1.5 rounded-full"
        style={{
          background: "var(--card)",
          border: "1px solid var(--border-strong)",
          boxShadow: "var(--lore-card-shadow)",
        }}
      >
        {TABS.map((tab) => {
          const Icon = tab.icon
          const isActive = active === tab.key
          return (
            <Link
              key={tab.key}
              href={tab.href}
              aria-current={isActive ? "page" : undefined}
              className="inline-flex items-center gap-2 rounded-full px-4 py-2 text-xs sm:text-sm font-semibold transition-all whitespace-nowrap"
              style={{
                background: isActive ? "var(--lore-lavender-active)" : "transparent",
                color: isActive ? "#ffffff" : "var(--muted-foreground)",
              }}
            >
              <Icon size={14} aria-hidden="true" />
              {tab.label}
            </Link>
          )
        })}
      </nav>

      <CurrencyToggle />
    </div>
  )
}
