"use client"

import Link from "next/link"
import { ArrowRight, Check, Cloud, Server, Users } from "lucide-react"
import { useState } from "react"

import { MARKET_PRICING } from "@/lib/pricing-currency"
import { usePricingCurrency } from "@/components/pricing-currency-toggle"
import { PricingSubnav } from "@/components/pricing-subnav"
import { Reveal } from "@/components/reveal"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"

type BillingCycle = "annual" | "monthly"

const LOCAL_FEATURES = [
  "Full Django + DRF control plane & Next.js 16 admin console",
  "FastMCP team_mcp server with allowed_paths boundary enforcement",
  "Contract amendment & approval queue",
  "Shared persona packs & lore-solo team CLI",
  "Unlimited seats & repositories on your own infra",
  "MIT license — free forever when configured locally",
]

const CLOUD_FEATURES = [
  "Everything in Local Self-Hosted with zero server ops",
  "Managed cloud control plane, automatic upgrades & backups",
  "Hosted LORE Connect Cloud OAuth 2.1 zero-storage relay",
  "Shared replay dashboard & team onboarding links",
  "Unlimited governance checks — zero credit overages",
  "Email support & uptime monitoring",
]

export function TeamPricingPage() {
  const [billing, setBilling] = useState<BillingCycle>("annual")
  const { currency } = usePricingCurrency()
  const mp = MARKET_PRICING[currency]
  const zeroPrice = mp.zero
  const cloudSeatText = billing === "annual" ? mp.teamAnnualSeat : mp.teamMonthlySeat
  const cloudFloorText = billing === "annual" ? mp.teamAnnualFloor : mp.teamMonthlyFloor
  const compareRows = [
    {
      label: "License & Price",
      local: `${zeroPrice} / forever (MIT)`,
      cloud: `${mp.teamAnnualSeat}/seat/mo annual · ${mp.teamMonthlySeat} monthly`,
    },
    {
      label: "Minimum Seats",
      local: "None (unlimited)",
      cloud: `5-seat min (${mp.teamAnnualFloor}/mo or ${mp.teamMonthlyFloor}/mo floor)`,
    },
    { label: "Infrastructure", local: "You host (local / Docker / VPS)", cloud: "Managed by LORE Cloud (Future)" },
    { label: "Relay Infrastructure", local: "Self-configured tunnel / LAN", cloud: "Connect Cloud OAuth 2.1 (~$0.043/install/mo)" },
    { label: "Credit Overages", local: "None", cloud: "None — flat predictable pricing" },
    { label: "Availability", local: "Available Now", cloud: "Planned Cloud Option (Coming Soon)" },
  ]

  return (
    <div className="min-h-screen flex flex-col">
      <SiteHeader />

      <main className="flex-1 py-16 md:py-24">
        <div className="container">
          <PricingSubnav active="team" />

          <Reveal as="div" className="mx-auto max-w-3xl text-center mb-10" delay={30}>
            <div
              className="inline-flex items-center gap-2 rounded-full px-4 py-1.5 text-xs font-semibold tracking-wide uppercase mb-5"
              style={{
                background: "var(--lore-lavender-soft)",
                color: "var(--lore-lavender-active)",
                border: "1px solid var(--border)",
              }}
            >
              <Users size={14} aria-hidden="true" />
              Free Self-Hosted · Future Managed Cloud
            </div>

            <h1 className="text-4xl md:text-5xl font-extrabold tracking-tight leading-[1.08] mb-4">
              Lore Team Pricing
            </h1>
            <p className="text-base md:text-lg leading-relaxed mb-8" style={{ color: "var(--muted-foreground)" }}>
              Run Lore Team <strong>free forever</strong> when configured locally on your own infrastructure.
              When we launch our managed cloud infrastructure, pay one flat seat price with zero credit overages.
            </p>

            {/* Billing cycle toggle for Future Cloud */}
            <div
              className="inline-flex items-center gap-1 p-1.5 rounded-full"
              style={{
                background: "var(--card)",
                border: "1px solid var(--border-strong)",
                boxShadow: "var(--lore-card-shadow)",
              }}
              role="group"
              aria-label="Future cloud billing cycle"
            >
              <button
                type="button"
                onClick={() => setBilling("annual")}
                className="inline-flex items-center gap-2 rounded-full px-5 py-2 text-sm font-semibold transition-all"
                style={{
                  background: billing === "annual" ? "var(--lore-lavender-active)" : "transparent",
                  color: billing === "annual" ? "#ffffff" : "var(--muted-foreground)",
                }}
                aria-pressed={billing === "annual"}
              >
                Annual
                <span
                  className="rounded-full px-2 py-0.5 text-[11px] font-bold"
                  style={{
                    background: billing === "annual" ? "rgba(255,255,255,0.2)" : "var(--lore-sage-soft)",
                    color: billing === "annual" ? "#ffffff" : "var(--lore-sage-deep)",
                  }}
                >
                  Save 21%
                </span>
              </button>
              <button
                type="button"
                onClick={() => setBilling("monthly")}
                className="rounded-full px-5 py-2 text-sm font-semibold transition-all"
                style={{
                  background: billing === "monthly" ? "var(--lore-lavender-active)" : "transparent",
                  color: billing === "monthly" ? "#ffffff" : "var(--muted-foreground)",
                }}
                aria-pressed={billing === "monthly"}
              >
                Monthly
              </button>
            </div>
          </Reveal>

          {/* Two Deployment Options */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 max-w-5xl mx-auto mb-14 items-stretch">
            {/* Local / Self-Hosted */}
            <Reveal as="div" delay={80} className="flex">
              <div
                className="flex flex-col w-full rounded-[24px] p-8"
                style={{
                  background: "var(--card)",
                  border: "2px solid var(--lore-sage)",
                  boxShadow: "var(--lore-card-shadow)",
                }}
              >
                <div className="flex items-center justify-between mb-4">
                  <span className="inline-flex items-center gap-2 text-base font-bold">
                    <Server size={18} style={{ color: "var(--lore-sage-deep)" }} aria-hidden="true" />
                    Self-Hosted / Local Config
                  </span>
                  <span
                    className="rounded-full px-2.5 py-0.5 text-xs font-bold"
                    style={{ background: "var(--lore-sage-soft)", color: "var(--lore-sage-deep)" }}
                  >
                    Available Now
                  </span>
                </div>

                <p className="text-sm mb-6" style={{ color: "var(--muted-foreground)" }}>
                  Configure and run the full Lore Team stack on your own server, laptop, or private network.
                </p>

                <div className="flex items-baseline gap-2 mb-1">
                  <span className="text-5xl font-extrabold tracking-tight">{zeroPrice}</span>
                  <span className="text-sm font-medium" style={{ color: "var(--muted-foreground)" }}>
                    / forever
                  </span>
                </div>
                <p className="text-xs font-mono mb-7" style={{ color: "var(--muted-foreground)" }}>
                  MIT License · Unlimited seats · Self-managed
                </p>

                <a
                  href="https://github.com/starrynight-web/LORE/tree/team"
                  target="_blank"
                  rel="noreferrer"
                  className="btn btn-outline w-full justify-center mb-7"
                >
                  Deploy Locally from GitHub <ArrowRight size={15} aria-hidden="true" />
                </a>

                <ul className="space-y-3 text-sm mt-auto m-0 p-0 list-none">
                  {LOCAL_FEATURES.map((feat) => (
                    <li key={feat} className="flex items-start gap-2.5">
                      <Check
                        size={16}
                        className="shrink-0 mt-0.5"
                        style={{ color: "var(--lore-sage-deep)" }}
                        aria-hidden="true"
                      />
                      <span>{feat}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </Reveal>

            {/* Future Managed Cloud */}
            <Reveal as="div" delay={140} className="flex">
              <div
                className="flex flex-col w-full rounded-[24px] p-8 relative"
                style={{
                  background: "var(--card)",
                  border: "2px solid var(--lore-lavender)",
                  boxShadow: "0 20px 50px -18px rgba(95, 82, 196, 0.25)",
                }}
              >
                <div
                  className="absolute -top-3.5 left-8 rounded-full px-3.5 py-1 text-[11px] font-bold tracking-wide uppercase text-white"
                  style={{ background: "var(--lore-lavender-active)" }}
                >
                  Future Cloud Option
                </div>

                <div className="flex items-center justify-between mb-4 mt-1">
                  <span className="inline-flex items-center gap-2 text-base font-bold">
                    <Cloud size={18} style={{ color: "var(--lore-lavender-active)" }} aria-hidden="true" />
                    Managed Cloud Infrastructure
                  </span>
                  <span
                    className="rounded-full px-2.5 py-0.5 text-xs font-bold"
                    style={{ background: "var(--lore-lavender-soft)", color: "var(--lore-lavender-active)" }}
                  >
                    Coming Soon
                  </span>
                </div>

                <p className="text-sm mb-6" style={{ color: "var(--muted-foreground)" }}>
                  Zero-ops hosted control plane &amp; Connect Cloud relay for teams of 5–100 developers.
                </p>

                <div className="flex items-baseline gap-2 mb-1">
                  <span className="text-5xl font-extrabold tracking-tight">{cloudSeatText}</span>
                  <span className="text-sm font-medium" style={{ color: "var(--muted-foreground)" }}>
                    / seat / mo
                  </span>
                </div>
                <p className="text-xs font-mono mb-7" style={{ color: "var(--muted-foreground)" }}>
                  5-seat min · starts at {cloudFloorText}/mo ({billing})
                </p>

                <a href="/demo" className="btn btn-lavender w-full justify-center mb-7">
                  Try Interactive Demo <ArrowRight size={15} aria-hidden="true" />
                </a>

                <ul className="space-y-3 text-sm mt-auto m-0 p-0 list-none">
                  {CLOUD_FEATURES.map((feat) => (
                    <li key={feat} className="flex items-start gap-2.5">
                      <Check
                        size={16}
                        className="shrink-0 mt-0.5"
                        style={{ color: "var(--lore-lavender-active)" }}
                        aria-hidden="true"
                      />
                      <span>{feat}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </Reveal>
          </div>

          {/* Side-by-side comparison */}
          <Reveal as="div" delay={180} className="max-w-4xl mx-auto">
            <div
              className="rounded-[24px] overflow-x-auto"
              style={{
                background: "var(--card)",
                border: "1px solid var(--border)",
                boxShadow: "var(--lore-card-shadow)",
              }}
            >
              <table className="w-full text-left border-collapse min-w-[580px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--border-strong)", background: "var(--muted)" }}>
                    <th className="py-3.5 px-5 text-xs font-bold uppercase tracking-wider">Comparison</th>
                    <th className="py-3.5 px-5 text-xs font-bold uppercase tracking-wider">Self-Hosted Local ($0)</th>
                    <th className="py-3.5 px-5 text-xs font-bold uppercase tracking-wider">Managed Cloud (Future)</th>
                  </tr>
                </thead>
                <tbody>
                  {compareRows.map((row) => (
                    <tr key={row.label} style={{ borderBottom: "1px solid var(--border)" }}>
                      <td className="py-3.5 px-5 text-sm font-semibold">{row.label}</td>
                      <td className="py-3.5 px-5 text-xs font-mono" style={{ color: "var(--lore-sage-deep)" }}>
                        {row.local}
                      </td>
                      <td className="py-3.5 px-5 text-xs font-mono">{row.cloud}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <p className="text-center text-xs mt-5 font-mono" style={{ color: "var(--muted-foreground)" }}>
              {mp.marketNote}
            </p>
          </Reveal>
        </div>
      </main>

      <SiteFooter />
    </div>
  )
}
