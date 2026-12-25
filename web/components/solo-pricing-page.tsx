"use client"

import Link from "next/link"
import { ArrowRight, Check, HardDrive, ShieldCheck, Terminal, WifiOff } from "lucide-react"

import { MARKET_PRICING } from "@/lib/pricing-currency"
import { usePricingCurrency } from "@/components/pricing-currency-toggle"
import { PricingSubnav } from "@/components/pricing-subnav"
import { Reveal } from "@/components/reveal"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"

const INCLUDED = [
  "lore-solo v1.1.0 CLI-first (PyPI: uvx lore-solo)",
  "Local .lore/ Markdown & YAML knowledge store",
  "Optional Graphify AST codebase map (graphify-out/)",
  "ATR / SkillSpector local skill security scanning",
  "6/6 traceable decision receipts (check_applied → log_decision)",
  "Local Next.js setup wizard & OS persona library",
  "Works completely offline with zero account required",
  "MIT license — free forever for personal & commercial use",
]

const GUARANTEES = [
  {
    icon: HardDrive,
    title: "100% Local-First Storage",
    desc: "Your knowledge, rules, and decision receipts live strictly inside your repository's .lore/ folder.",
  },
  {
    icon: WifiOff,
    title: "No Paid Cloud Tier",
    desc: "Lore Solo will always remain local and free. There is no subscription gate, usage cap, or telemetry lock-in.",
  },
  {
    icon: ShieldCheck,
    title: "Verified Receipts & Safety",
    desc: "In our 2×3 intensive benchmark, Lore Solo scored 6/6 with 100% receipt compliance and fastest greenfield runs (77.47s).",
  },
]

export function SoloPricingPage() {
  const { currency } = usePricingCurrency()
  const mp = MARKET_PRICING[currency]
  const zeroPrice = mp.zero

  return (
    <div className="min-h-screen flex flex-col">
      <SiteHeader />

      <main className="flex-1 py-16 md:py-24">
        <div className="container">
          <PricingSubnav active="solo" />

          <Reveal as="div" className="mx-auto max-w-3xl text-center mb-12" delay={30}>
            <div
              className="inline-flex items-center gap-2 rounded-full px-4 py-1.5 text-xs font-semibold tracking-wide uppercase mb-5"
              style={{
                background: "var(--lore-sage-soft)",
                color: "var(--lore-sage-deep)",
                border: "1px solid var(--border)",
              }}
            >
              <Terminal size={14} aria-hidden="true" />
              Always Local · Always Free · MIT License
            </div>

            <h1 className="text-4xl md:text-5xl font-extrabold tracking-tight leading-[1.08] mb-4">
              Lore Solo Pricing
            </h1>
            <p className="text-base md:text-lg leading-relaxed m-0" style={{ color: "var(--muted-foreground)" }}>
              Lore Solo is built to stay <strong>100% local and free forever</strong>. No cloud infrastructure
              required, no credit card, and no paid tier — install in seconds and own every file.
            </p>
          </Reveal>

          {/* Main Solo Card */}
          <Reveal as="div" delay={80} className="max-w-2xl mx-auto mb-14">
            <div
              className="rounded-[24px] p-8 md:p-10"
              style={{
                background: "var(--card)",
                border: "2px solid var(--lore-sage)",
                boxShadow: "var(--lore-card-shadow)",
              }}
            >
              <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
                <div className="flex items-center gap-2.5">
                  <Terminal size={20} style={{ color: "var(--lore-sage-deep)" }} aria-hidden="true" />
                  <h2 className="text-xl font-extrabold m-0">Lore Solo</h2>
                </div>
                <span
                  className="rounded-full px-3 py-1 text-xs font-bold"
                  style={{ background: "var(--lore-sage-soft)", color: "var(--lore-sage-deep)" }}
                >
                  Local Only · Free Forever
                </span>
              </div>

              <div className="flex items-baseline gap-2 mb-2">
                <span className="text-6xl font-extrabold tracking-tight">{zeroPrice}</span>
                <span className="text-base font-medium" style={{ color: "var(--muted-foreground)" }}>
                  / forever
                </span>
              </div>
              <p className="text-xs font-mono mb-7" style={{ color: "var(--muted-foreground)" }}>
                $ uvx lore-solo · MIT License · No cloud plan
              </p>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-8">
                <Link href="/#quickstart" className="btn btn-lavender justify-center">
                  Install Lore Solo <ArrowRight size={15} aria-hidden="true" />
                </Link>
                <Link href="/branches/solo" className="btn btn-outline justify-center">
                  Explore Solo Branch
                </Link>
              </div>

              <ul className="space-y-3 text-sm m-0 p-0 list-none">
                {INCLUDED.map((item) => (
                  <li key={item} className="flex items-start gap-2.5">
                    <Check
                      size={16}
                      className="shrink-0 mt-0.5"
                      style={{ color: "var(--lore-sage-deep)" }}
                      aria-hidden="true"
                    />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          </Reveal>

          {/* Guarantees */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5 max-w-4xl mx-auto mb-12">
            {GUARANTEES.map((g, idx) => {
              const Icon = g.icon
              return (
                <Reveal key={g.title} as="div" delay={idx * 60}>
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
                      style={{ background: "var(--lore-sage-soft)", color: "var(--lore-sage-deep)" }}
                    >
                      <Icon size={18} aria-hidden="true" />
                    </div>
                    <h3 className="text-base font-bold mb-2">{g.title}</h3>
                    <p className="text-sm leading-relaxed m-0" style={{ color: "var(--muted-foreground)" }}>
                      {g.desc}
                    </p>
                  </div>
                </Reveal>
              )
            })}
          </div>

          <Reveal as="div" delay={180} className="text-center">
            <p className="text-sm mb-4" style={{ color: "var(--muted-foreground)" }}>
              Need shared agent boundaries across a team or enterprise governance?
            </p>
            <div className="inline-flex flex-wrap justify-center gap-3">
              <Link href="/pricing/team" className="btn btn-outline">
                See Lore Team Pricing →
              </Link>
              <Link href="/pricing/enterprise" className="btn btn-outline">
                See LORE Enterprise Pricing →
              </Link>
            </div>
            <p className="text-xs mt-6 font-mono" style={{ color: "var(--muted-foreground)" }}>
              {mp.marketNote}
            </p>
          </Reveal>
        </div>
      </main>

      <SiteFooter />
    </div>
  )
}
