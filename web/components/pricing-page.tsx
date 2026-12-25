"use client"

import Link from "next/link"
import {
  ArrowRight,
  Building2,
  Check,
  ChevronDown,
  Cpu,
  Globe,
  Layers,
  ShieldCheck,
  Sparkles,
  Terminal,
  Users,
} from "lucide-react"
import { useState } from "react"

import { MARKET_PRICING } from "@/lib/pricing-currency"
import { usePricingCurrency } from "@/components/pricing-currency-toggle"
import { PricingSubnav } from "@/components/pricing-subnav"
import { Reveal } from "@/components/reveal"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"

type BillingCycle = "annual" | "monthly"

const UNIT_METRICS = [
  {
    value: "$0.043",
    label: "Relay cost / active install / mo",
    detail: "~$43/mo covers 1,000 installations (300 online). One 5-seat annual Team ($75/mo) funds ~1,000 installs.",
    icon: Globe,
  },
  {
    value: "$0.00",
    label: "Release-gate LLM cost",
    detail: "Deterministic CPU governance evaluates policy checks with zero per-token GPU COGS.",
    icon: Cpu,
  },
  {
    value: "1.10s",
    label: "Mean evaluation latency",
    detail: "1,102.2 ms average latency · 12/12 core benchmark passed · 0 unsupported claims & 0 leaks.",
    icon: ShieldCheck,
  },
  {
    value: "85–90%+",
    label: "Future Cloud Team margin",
    detail: "~75–85% blended margin with Enterprise onboarding, air-gap ops, and SLA support.",
    icon: Layers,
  },
]

const COMPETITORS = [
  {
    name: "LORE",
    highlight: true,
    model: "MIT Free Local + Future Cloud",
    price: "$0 local · Future: $15–$19 seat / $25K+ yr",
    credits: "None (zero overages)",
    edge: "Solo always local & free; Team/Enterprise free self-hosted",
  },
  {
    name: "Glean",
    highlight: false,
    model: "Sales-led Flex + FlexCredits",
    price: "$30–$75/user/mo (~$90K–$100K ACV)",
    credits: "FlexCredits + ~10% support fee",
    edge: "7–12% annual escalators; no deterministic conflict refusal",
  },
  {
    name: "Onyx (fka Danswer)",
    highlight: false,
    model: "MIT Open-Core + Cloud + Enterprise",
    price: "$0 / ~$20–$25 user/mo / Custom",
    credits: "Usage / LLM BYO",
    edge: "Broad chat/search; no authority ladder or allowed_paths MCP",
  },
  {
    name: "Dust.tt",
    highlight: false,
    model: "Per-seat + Credit pool",
    price: "$24–$30 Pro / $120–$150 Max",
    credits: "8k–40k credits/seat/mo",
    edge: "Agent orchestration, not policy governance or IDE boundaries",
  },
  {
    name: "Context7 (Upstash)",
    highlight: false,
    model: "Per-seat + Metered API",
    price: "$0 / $10 seat/mo / ~$30 Ent.",
    credits: "$5/1k calls + $5/1M tokens",
    edge: "Public library docs lookup; not internal policy governance",
  },
  {
    name: "Sourcegraph Cody",
    highlight: false,
    model: "Annual contracts (retiring)",
    price: "$16,000/yr min",
    credits: "Pooled credits",
    edge: "Free/Pro retired; EOL announced Jan 31, 2027 (pivot to Amp)",
  },
]

const FAQS = [
  {
    q: "Are Lore Team and LORE Enterprise really free when configured locally?",
    a: "Yes. Both Lore Team and LORE Enterprise are MIT-licensed and free forever when you configure, host, and maintain them on your own infrastructure (local machine, Docker, private VPS, or air-gapped enclave). Future pricing applies strictly to our optional managed cloud infrastructure, hosted Connect Cloud relay, SLAs, and compliance/onboarding packs.",
  },
  {
    q: "Will Lore Solo ever have a paid cloud tier?",
    a: "No. Lore Solo is intentionally local-first, MIT-licensed, and free forever — no cloud subscription, no accounts, and no telemetry.",
  },
  {
    q: "Why flat seat pricing instead of per-token or per-query credits?",
    a: "Safety and boundary checks should never be metered. LORE runs governance deterministically on CPU ($0.00 release-gate cost), so future managed cloud plans can stay predictable with zero credit overages.",
  },
  {
    q: "Who are the first paying customers when cloud launches?",
    a: "(1) AI-heavy engineering teams (10–30 devs) wanting zero-ops managed Team boundary control ($15–$19/seat/mo); and (2) Bangladeshi & South Asian banks, telcos, and compliance teams needing managed sovereign Enterprise SLAs + built-in Bengali OCR packs.",
  },
]

export function PricingPage() {
  const [billing, setBilling] = useState<BillingCycle>("annual")
  const [openFaq, setOpenFaq] = useState<number | null>(0)
  const { currency } = usePricingCurrency()
  const mp = MARKET_PRICING[currency]

  const zeroPrice = mp.zero
  const teamPriceText = billing === "annual" ? mp.teamAnnualSeat : mp.teamMonthlySeat
  const teamFloorText = billing === "annual" ? mp.teamAnnualFloor : mp.teamMonthlyFloor
  const enterpriseFloorText = mp.enterpriseFloor

  return (
    <div className="min-h-screen flex flex-col">
      <SiteHeader />

      <main className="flex-1">
        {/* Hero */}
        <section className="py-16 md:py-24">
          <div className="container">
            <PricingSubnav active="overview" />

            <Reveal as="div" className="mx-auto max-w-3xl text-center" delay={30}>
              <div
                className="inline-flex items-center gap-2 rounded-full px-4 py-1.5 text-xs font-semibold tracking-wide uppercase mb-6"
                style={{
                  background: "var(--lore-lavender-soft)",
                  color: "var(--lore-lavender-active)",
                  border: "1px solid var(--border)",
                }}
              >
                <Sparkles size={14} aria-hidden="true" />
                Free Self-Hosted Today · Future Managed Cloud
              </div>

              <h1 className="text-4xl md:text-5xl lg:text-[3.3rem] font-extrabold tracking-tight leading-[1.08] mb-5">
                Free when you run it locally. Predictable when we host it.
              </h1>

              <p
                className="text-base md:text-lg leading-relaxed mx-auto max-w-2xl mb-8"
                style={{ color: "var(--muted-foreground)" }}
              >
                <strong>Lore Solo</strong> is always local and free forever. <strong>Lore Team</strong> and{" "}
                <strong>LORE Enterprise</strong> are also <strong>$0</strong> when configured on your own
                infrastructure — explore each product&apos;s dedicated pricing page below, including planned
                managed cloud rates.
              </p>

              {/* Billing toggle for Future Cloud preview */}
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
                  Annual (Cloud)
                  <span
                    className="rounded-full px-2 py-0.5 text-[11px] font-bold"
                    style={{
                      background: billing === "annual" ? "rgba(255, 255, 255, 0.2)" : "var(--lore-sage-soft)",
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
                  Monthly (Cloud)
                </button>
              </div>
            </Reveal>

            {/* 3 Product Cards linking to dedicated pricing pages */}
            <div className="mt-14 grid grid-cols-1 lg:grid-cols-3 gap-6 items-stretch">
              {/* Solo */}
              <Reveal as="div" delay={80} className="flex">
                <div
                  className="flex flex-col w-full rounded-[24px] p-7 md:p-8"
                  style={{
                    background: "var(--card)",
                    border: "1px solid var(--border)",
                    boxShadow: "var(--lore-card-shadow)",
                  }}
                >
                  <div className="flex items-center justify-between mb-4">
                    <span className="inline-flex items-center gap-2 text-sm font-bold">
                      <Terminal size={17} aria-hidden="true" style={{ color: "var(--lore-sage-deep)" }} />
                      Lore Solo
                    </span>
                    <span
                      className="rounded-full px-2.5 py-0.5 text-xs font-semibold"
                      style={{ background: "var(--lore-sage-soft)", color: "var(--lore-sage-deep)" }}
                    >
                      Always Local
                    </span>
                  </div>

                  <div className="mb-1 flex items-baseline gap-1.5">
                    <span className="text-5xl font-extrabold tracking-tight">{zeroPrice}</span>
                    <span className="text-sm font-medium" style={{ color: "var(--muted-foreground)" }}>
                      / forever
                    </span>
                  </div>
                  <p className="text-xs mb-5 font-mono" style={{ color: "var(--lore-sage-deep)" }}>
                    Local-only · No paid cloud tier
                  </p>

                  <p className="text-sm mb-6" style={{ color: "var(--muted-foreground)" }}>
                    CLI-first personal memory and verified decision receipts for individual developers.
                  </p>

                  <ul className="space-y-2.5 text-sm mb-7 m-0 p-0 list-none">
                    <li className="flex items-start gap-2">
                      <Check size={15} className="shrink-0 mt-0.5" style={{ color: "var(--lore-sage-deep)" }} />
                      <span>100% local <code className="font-mono text-xs">.lore/</code> Markdown DB</span>
                    </li>
                    <li className="flex items-start gap-2">
                      <Check size={15} className="shrink-0 mt-0.5" style={{ color: "var(--lore-sage-deep)" }} />
                      <span>ATR / SkillSpector security scan</span>
                    </li>
                    <li className="flex items-start gap-2">
                      <Check size={15} className="shrink-0 mt-0.5" style={{ color: "var(--lore-sage-deep)" }} />
                      <span>MIT license — zero accounts</span>
                    </li>
                  </ul>

                  <Link href="/pricing/solo" className="btn btn-outline w-full justify-center mt-auto">
                    View Solo Pricing <ArrowRight size={15} aria-hidden="true" />
                  </Link>
                </div>
              </Reveal>

              {/* Team */}
              <Reveal as="div" delay={140} className="flex">
                <div
                  className="flex flex-col w-full rounded-[24px] p-7 md:p-8 relative"
                  style={{
                    background: "var(--card)",
                    border: "2px solid var(--lore-lavender)",
                    boxShadow: "0 20px 50px -18px rgba(95, 82, 196, 0.28)",
                  }}
                >
                  <div
                    className="absolute -top-3.5 left-7 rounded-full px-3.5 py-1 text-[11px] font-bold tracking-wide uppercase text-white"
                    style={{ background: "var(--lore-lavender-active)" }}
                  >
                    Free Local · Future Cloud
                  </div>

                  <div className="flex items-center justify-between mb-4 mt-1">
                    <span className="inline-flex items-center gap-2 text-sm font-bold">
                      <Users size={17} aria-hidden="true" style={{ color: "var(--lore-lavender-active)" }} />
                      Lore Team
                    </span>
                    <span
                      className="rounded-full px-2.5 py-0.5 text-xs font-semibold"
                      style={{ background: "var(--lore-lavender-soft)", color: "var(--lore-lavender-active)" }}
                    >
                      5–100 Devs
                    </span>
                  </div>

                  <div className="mb-1 flex items-baseline gap-2">
                    <span className="text-5xl font-extrabold tracking-tight">{zeroPrice}</span>
                    <span className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--lore-sage-deep)" }}>
                      self-hosted
                    </span>
                  </div>
                  <p className="text-xs mb-5 font-mono" style={{ color: "var(--lore-lavender-active)" }}>
                    Future Cloud: {teamPriceText}/seat/mo ({teamFloorText}/mo min)
                  </p>

                  <p className="text-sm mb-6" style={{ color: "var(--muted-foreground)" }}>
                    Free when configured locally; flat predictable pricing when managed cloud launches.
                  </p>

                  <ul className="space-y-2.5 text-sm mb-7 m-0 p-0 list-none">
                    <li className="flex items-start gap-2">
                      <Check size={15} className="shrink-0 mt-0.5" style={{ color: "var(--lore-lavender-active)" }} />
                      <span>team_mcp allowed_paths enforcement</span>
                    </li>
                    <li className="flex items-start gap-2">
                      <Check size={15} className="shrink-0 mt-0.5" style={{ color: "var(--lore-lavender-active)" }} />
                      <span>Future Connect Cloud OAuth 2.1 relay</span>
                    </li>
                    <li className="flex items-start gap-2">
                      <Check size={15} className="shrink-0 mt-0.5" style={{ color: "var(--lore-lavender-active)" }} />
                      <span>Zero credit overages</span>
                    </li>
                  </ul>

                  <Link href="/pricing/team" className="btn btn-lavender w-full justify-center mt-auto">
                    View Team Pricing <ArrowRight size={15} aria-hidden="true" />
                  </Link>
                </div>
              </Reveal>

              {/* Enterprise */}
              <Reveal as="div" delay={200} className="flex">
                <div
                  className="flex flex-col w-full rounded-[24px] p-7 md:p-8"
                  style={{
                    background: "var(--card)",
                    border: "1px solid var(--border)",
                    boxShadow: "var(--lore-card-shadow)",
                  }}
                >
                  <div className="flex items-center justify-between mb-4">
                    <span className="inline-flex items-center gap-2 text-sm font-bold">
                      <Building2 size={17} aria-hidden="true" />
                      LORE Enterprise
                    </span>
                    <span
                      className="rounded-full px-2.5 py-0.5 text-xs font-semibold"
                      style={{ background: "var(--muted)", color: "var(--foreground)" }}
                    >
                      Sovereign Grid
                    </span>
                  </div>

                  <div className="mb-1 flex items-baseline gap-2">
                    <span className="text-5xl font-extrabold tracking-tight">{zeroPrice}</span>
                    <span className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--lore-sage-deep)" }}>
                      self-hosted
                    </span>
                  </div>
                  <p className="text-xs mb-5 font-mono" style={{ color: "var(--lore-lavender-active)" }}>
                    Future Cloud &amp; SLA: {enterpriseFloorText}/yr
                  </p>

                  <p className="text-sm mb-6" style={{ color: "var(--muted-foreground)" }}>
                    Free when self-hosted in your enclave; managed sovereign cloud &amp; SLA coming soon.
                  </p>

                  <ul className="space-y-2.5 text-sm mb-7 m-0 p-0 list-none">
                    <li className="flex items-start gap-2">
                      <Check size={15} className="shrink-0 mt-0.5" style={{ color: "var(--lore-lavender-active)" }} />
                      <span>9-layer governance &amp; SCIM 2.0</span>
                    </li>
                    <li className="flex items-start gap-2">
                      <Check size={15} className="shrink-0 mt-0.5" style={{ color: "var(--lore-lavender-active)" }} />
                      <span>Built-in Bengali OCR repair</span>
                    </li>
                    <li className="flex items-start gap-2">
                      <Check size={15} className="shrink-0 mt-0.5" style={{ color: "var(--lore-lavender-active)" }} />
                      <span>Optional compliance &amp; SLA packs</span>
                    </li>
                  </ul>

                  <Link href="/pricing/enterprise" className="btn btn-outline w-full justify-center mt-auto">
                    View Enterprise Pricing <ArrowRight size={15} aria-hidden="true" />
                  </Link>
                </div>
              </Reveal>
            </div>

            <p className="text-center text-xs mt-6 font-mono" style={{ color: "var(--muted-foreground)" }}>
              {mp.marketNote}
            </p>
          </div>
        </section>

        {/* Unit Economics Strip */}
        <section className="py-10 md:py-14">
          <div className="container">
            <Reveal as="div" className="text-center max-w-2xl mx-auto mb-10">
              <p
                className="text-xs font-bold uppercase tracking-widest mb-2"
                style={{ color: "var(--lore-lavender-active)" }}
              >
                Verified Unit Economics
              </p>
              <h2 className="text-2xl md:text-3xl font-extrabold tracking-tight">
                Why flat cloud pricing works at scale
              </h2>
            </Reveal>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
              {UNIT_METRICS.map((item, idx) => {
                const Icon = item.icon
                return (
                  <Reveal key={item.label} as="div" delay={idx * 60}>
                    <div
                      className="rounded-[20px] p-6 h-full"
                      style={{
                        background: "var(--card)",
                        border: "1px solid var(--border)",
                        boxShadow: "var(--lore-card-shadow)",
                      }}
                    >
                      <div
                        className="w-10 h-10 rounded-xl flex items-center justify-center mb-4"
                        style={{
                          background: "var(--lore-lavender-soft)",
                          color: "var(--lore-lavender-active)",
                        }}
                      >
                        <Icon size={18} aria-hidden="true" />
                      </div>
                      <p className="text-3xl font-extrabold tracking-tight mb-1">{item.value}</p>
                      <p className="text-sm font-semibold mb-2">{item.label}</p>
                      <p className="text-xs leading-relaxed m-0" style={{ color: "var(--muted-foreground)" }}>
                        {item.detail}
                      </p>
                    </div>
                  </Reveal>
                )
              })}
            </div>
          </div>
        </section>

        {/* Competitor Comparison Table */}
        <section className="py-12 md:py-16">
          <div className="container">
            <Reveal as="div" className="text-center max-w-2xl mx-auto mb-10">
              <p
                className="text-xs font-bold uppercase tracking-widest mb-2"
                style={{ color: "var(--lore-lavender-active)" }}
              >
                2025–2026 Market Benchmark
              </p>
              <h2 className="text-2xl md:text-3xl font-extrabold tracking-tight mb-2">
                How LORE compares to the market
              </h2>
            </Reveal>

            <Reveal as="div" delay={80}>
              <div
                className="rounded-[24px] overflow-x-auto"
                style={{
                  background: "var(--card)",
                  border: "1px solid var(--border)",
                  boxShadow: "var(--lore-card-shadow)",
                }}
              >
                <table className="w-full text-left border-collapse min-w-[720px]">
                  <thead>
                    <tr style={{ borderBottom: "1px solid var(--border-strong)", background: "var(--muted)" }}>
                      <th className="py-3.5 px-5 text-xs font-bold uppercase tracking-wider">Platform</th>
                      <th className="py-3.5 px-5 text-xs font-bold uppercase tracking-wider">Model</th>
                      <th className="py-3.5 px-5 text-xs font-bold uppercase tracking-wider">Pricing Standard</th>
                      <th className="py-3.5 px-5 text-xs font-bold uppercase tracking-wider">Credits / Overages</th>
                      <th className="py-3.5 px-5 text-xs font-bold uppercase tracking-wider">Key Note vs. LORE</th>
                    </tr>
                  </thead>
                  <tbody>
                    {COMPETITORS.map((row) => (
                      <tr
                        key={row.name}
                        style={{
                          borderBottom: "1px solid var(--border)",
                          background: row.highlight ? "var(--lore-lavender-soft)" : "transparent",
                        }}
                      >
                        <td className="py-4 px-5 text-sm font-bold whitespace-nowrap">
                          {row.name}
                          {row.highlight ? (
                            <span
                              className="ml-2 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase text-white"
                              style={{ background: "var(--lore-lavender-active)" }}
                            >
                              Us
                            </span>
                          ) : null}
                        </td>
                        <td className="py-4 px-5 text-xs" style={{ color: "var(--muted-foreground)" }}>
                          {row.model}
                        </td>
                        <td className="py-4 px-5 text-xs font-mono font-semibold">{row.price}</td>
                        <td className="py-4 px-5 text-xs" style={{ color: "var(--muted-foreground)" }}>
                          {row.credits}
                        </td>
                        <td className="py-4 px-5 text-xs" style={{ color: row.highlight ? "var(--foreground)" : "var(--muted-foreground)" }}>
                          {row.edge}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Reveal>
          </div>
        </section>

        {/* FAQ */}
        <section className="py-12 md:py-20">
          <div className="container max-w-3xl">
            <Reveal as="div" className="text-center mb-10">
              <h2 className="text-2xl md:text-3xl font-extrabold tracking-tight">
                Pricing FAQ
              </h2>
            </Reveal>

            <div className="space-y-3">
              {FAQS.map((item, idx) => {
                const isOpen = openFaq === idx
                return (
                  <Reveal key={item.q} as="div" delay={idx * 40}>
                    <div
                      className="rounded-[18px] overflow-hidden"
                      style={{
                        background: "var(--card)",
                        border: "1px solid var(--border)",
                        boxShadow: "var(--lore-card-shadow)",
                      }}
                    >
                      <button
                        type="button"
                        onClick={() => setOpenFaq(isOpen ? null : idx)}
                        className="w-full flex items-center justify-between gap-4 px-6 py-4 text-left text-sm md:text-base font-bold"
                        aria-expanded={isOpen}
                      >
                        <span>{item.q}</span>
                        <ChevronDown
                          size={18}
                          className="shrink-0 transition-transform"
                          style={{
                            color: "var(--muted-foreground)",
                            transform: isOpen ? "rotate(180deg)" : "rotate(0deg)",
                          }}
                          aria-hidden="true"
                        />
                      </button>
                      {isOpen ? (
                        <div className="px-6 pb-5 text-sm leading-relaxed" style={{ color: "var(--muted-foreground)" }}>
                          {item.a}
                        </div>
                      ) : null}
                    </div>
                  </Reveal>
                )
              })}
            </div>
          </div>
        </section>
      </main>

      <SiteFooter />
    </div>
  )
}
