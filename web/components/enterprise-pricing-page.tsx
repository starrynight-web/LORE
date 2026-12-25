"use client"

import Link from "next/link"
import { ArrowRight, Building2, Check, Cloud, Globe, Languages, Lock, Server, Store, Wrench } from "lucide-react"

import { MARKET_PRICING } from "@/lib/pricing-currency"
import { usePricingCurrency } from "@/components/pricing-currency-toggle"
import { PricingSubnav } from "@/components/pricing-subnav"
import { Reveal } from "@/components/reveal"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"

const LOCAL_FEATURES = [
  "Full 9-layer fail-closed governance & 7-rank authority ladder",
  "Self-hosted Qdrant Hybrid RRF + bounded 2-hop GraphRAG",
  "Temporal as_of queries & immutable evidence lineage",
  "SCIM 2.0 (Okta, Entra ID, Google) + SSO + RBAC/ABAC",
  "Dual-stream OCR + built-in Bengali Bijoy/SutonnyMJ → Unicode",
  "lore-enterprise-mcp server on your own air-gap / VPC / servers",
  "MIT license — free forever when configured locally by your team",
]

const CLOUD_FEATURES = [
  "Everything in Local Self-Hosted, up to 50 seats included",
  "Managed sovereign cloud / dedicated VPC hosting (Future)",
  "Hosted LORE Connect Cloud relay with SLA & 24/7 monitoring",
  "Signed automatic security & governance rule updates",
  "Dedicated enterprise onboarding, SLA & vendor accountability",
  "Optional compliance, sovereign OCR & connector expansion packs",
]

export function EnterprisePricingPage() {
  const { currency } = usePricingCurrency()
  const mp = MARKET_PRICING[currency]
  const zeroPrice = mp.zero
  const enterpriseFloorText = mp.enterpriseFloor
  const targetAcvText = mp.enterpriseAcv
  const addOns = [
    {
      icon: Languages,
      badge: "Built & Ready",
      badgeTone: "sage" as const,
      title: "Regional Sovereign OCR & Language Packs",
      price: mp.addonOcr,
      desc: "Managed enterprise pack including built-in Bengali Bijoy / SutonnyMJ → Unicode repair for banks, telcos, and ministries.",
    },
    {
      icon: Lock,
      badge: "Future Cloud Add-On",
      badgeTone: "lavender" as const,
      title: "Regulatory Compliance Packs",
      price: mp.addonCompliance,
      desc: "Pre-mapped rulesets and tamper-evident audit exports for SOC 2, ISO 27001, HIPAA, GDPR, and EU AI Act.",
    },
    {
      icon: Wrench,
      badge: "Services",
      badgeTone: "neutral" as const,
      title: "Air-Gap Onboarding & Custom Connectors",
      price: mp.addonOnboarding,
      desc: "Turnkey on-prem/VPC deployment, legacy PDF corpus backfill, and bespoke enterprise connector engineering.",
    },
    {
      icon: Store,
      badge: "Phase 2+ Roadmap",
      badgeTone: "neutral" as const,
      title: "Verified Skill / Rule Pack Marketplace",
      price: "15–20% platform fee",
      desc: "Curated partner-published security and compliance rule packs distributed to Enterprise workspaces.",
    },
  ]

  return (
    <div className="min-h-screen flex flex-col">
      <SiteHeader />

      <main className="flex-1 py-16 md:py-24">
        <div className="container">
          <PricingSubnav active="enterprise" />

          <Reveal as="div" className="mx-auto max-w-3xl text-center mb-12" delay={30}>
            <div
              className="inline-flex items-center gap-2 rounded-full px-4 py-1.5 text-xs font-semibold tracking-wide uppercase mb-5"
              style={{
                background: "var(--muted)",
                color: "var(--foreground)",
                border: "1px solid var(--border-strong)",
              }}
            >
              <Building2 size={14} aria-hidden="true" />
              Free Self-Hosted · Future Managed Cloud &amp; SLA
            </div>

            <h1 className="text-4xl md:text-5xl font-extrabold tracking-tight leading-[1.08] mb-4">
              LORE Enterprise Pricing
            </h1>
            <p className="text-base md:text-lg leading-relaxed m-0" style={{ color: "var(--muted-foreground)" }}>
              Configure and run the full LORE Enterprise governance grid <strong>locally for free</strong>.
              When we add managed cloud infrastructure &amp; sovereign SLAs, enterprise plans start at{" "}
              <strong>{enterpriseFloorText}/yr</strong> (~30–50% under Glean&apos;s median ACV).
            </p>
          </Reveal>

          {/* Two Deployment Options */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 max-w-5xl mx-auto mb-12 items-stretch">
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
                  Deploy the full enterprise stack on your own servers, air-gapped enclave, or private cloud.
                </p>

                <div className="flex items-baseline gap-2 mb-1">
                  <span className="text-5xl font-extrabold tracking-tight">{zeroPrice}</span>
                  <span className="text-sm font-medium" style={{ color: "var(--muted-foreground)" }}>
                    / forever
                  </span>
                </div>
                <p className="text-xs font-mono mb-7" style={{ color: "var(--muted-foreground)" }}>
                  MIT License · Self-configured · Zero license fees
                </p>

                <Link href="/branches/enterprise" className="btn btn-outline w-full justify-center mb-7">
                  Self-Host Enterprise <ArrowRight size={15} aria-hidden="true" />
                </Link>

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

            {/* Future Managed Cloud & SLA */}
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
                  Future Cloud &amp; SLA
                </div>

                <div className="flex items-center justify-between mb-4 mt-1">
                  <span className="inline-flex items-center gap-2 text-base font-bold">
                    <Cloud size={18} style={{ color: "var(--lore-lavender-active)" }} aria-hidden="true" />
                    Managed Cloud &amp; Sovereign SLA
                  </span>
                  <span
                    className="rounded-full px-2.5 py-0.5 text-xs font-bold"
                    style={{ background: "var(--lore-lavender-soft)", color: "var(--lore-lavender-active)" }}
                  >
                    Coming Soon
                  </span>
                </div>

                <p className="text-sm mb-6" style={{ color: "var(--muted-foreground)" }}>
                  Turnkey managed cloud/VPC infrastructure, enterprise SLAs, and compliance assurance.
                </p>

                <div className="flex items-baseline gap-2 mb-1">
                  <span className="text-4xl md:text-5xl font-extrabold tracking-tight">{enterpriseFloorText}</span>
                  <span className="text-sm font-medium" style={{ color: "var(--muted-foreground)" }}>
                    / year
                  </span>
                </div>
                <p className="text-xs font-mono mb-7" style={{ color: "var(--muted-foreground)" }}>
                  Up to 50 seats · Target ACV {targetAcvText}
                </p>

                <Link href="/enterprise/docs" className="btn btn-lavender w-full justify-center mb-7">
                  Enterprise Docs &amp; Deck <ArrowRight size={15} aria-hidden="true" />
                </Link>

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

          {/* BD Pilot Banner */}
          <Reveal as="div" delay={160} className="max-w-5xl mx-auto mb-14">
            <div
              className="rounded-[20px] p-5 md:p-6 flex items-start gap-3"
              style={{
                background: "var(--lore-sage-soft)",
                border: "1px solid var(--border)",
              }}
            >
              <Globe
                size={20}
                className="shrink-0 mt-0.5"
                style={{ color: "var(--lore-sage-deep)" }}
                aria-hidden="true"
              />
              <div>
                <p className="text-sm font-bold mb-0.5">
                  Bangladesh &amp; Emerging-Market Pilot Program (PPP Pricing)
                </p>
                <p className="text-sm m-0" style={{ opacity: 0.85 }}>
                  Up to <strong>50% off Year 1</strong> managed cloud &amp; enterprise pilots for Bangladeshi
                  banks, telcos, and public agencies adopting the built-in Bengali OCR pack.
                </p>
              </div>
            </div>
          </Reveal>

          {/* Add-Ons */}
          <Reveal as="div" className="text-center max-w-2xl mx-auto mb-8">
            <h2 className="text-2xl md:text-3xl font-extrabold tracking-tight mb-2">
              Optional enterprise add-on packs
            </h2>
            <p className="text-sm m-0" style={{ color: "var(--muted-foreground)" }}>
              Modular packs available alongside future managed cloud &amp; SLA contracts.
            </p>
          </Reveal>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5 max-w-5xl mx-auto">
            {addOns.map((addon, idx) => {
              const Icon = addon.icon
              const badgeStyle =
                addon.badgeTone === "sage"
                  ? { background: "var(--lore-sage-soft)", color: "var(--lore-sage-deep)" }
                  : addon.badgeTone === "lavender"
                    ? { background: "var(--lore-lavender-soft)", color: "var(--lore-lavender-active)" }
                    : { background: "var(--muted)", color: "var(--muted-foreground)" }

              return (
                <Reveal key={addon.title} as="div" delay={idx * 60}>
                  <div
                    className="rounded-[20px] p-6 h-full"
                    style={{
                      background: "var(--card)",
                      border: "1px solid var(--border)",
                      boxShadow: "var(--lore-card-shadow)",
                    }}
                  >
                    <div className="flex items-start justify-between gap-3 mb-3">
                      <div className="flex items-center gap-3">
                        <div
                          className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0"
                          style={{ background: "var(--muted)", color: "var(--foreground)" }}
                        >
                          <Icon size={18} aria-hidden="true" />
                        </div>
                        <div>
                          <h3 className="text-base font-bold leading-snug m-0">{addon.title}</h3>
                          <p
                            className="text-sm font-mono font-semibold mt-0.5 mb-0"
                            style={{ color: "var(--lore-lavender-active)" }}
                          >
                            {addon.price}
                          </p>
                        </div>
                      </div>
                      <span
                        className="shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-semibold"
                        style={badgeStyle}
                      >
                        {addon.badge}
                      </span>
                    </div>
                    <p className="text-sm leading-relaxed m-0" style={{ color: "var(--muted-foreground)" }}>
                      {addon.desc}
                    </p>
                  </div>
                </Reveal>
              )
            })}
          </div>

          <p className="text-center text-xs mt-8 font-mono" style={{ color: "var(--muted-foreground)" }}>
            {mp.marketNote}
          </p>
        </div>
      </main>

      <SiteFooter />
    </div>
  )
}
