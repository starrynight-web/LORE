import Link from "next/link"

import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"

const TIERS = [
  {
    href: "/demo/solo/playground",
    title: "Solo",
    body: "Run lore-solo context in the browser. Approve a flagged draft skill and watch the envelope change.",
  },
  {
    href: "/demo/team",
    title: "Team",
    body: "Assign tasks, enforce path boundaries, and approve a contract amendment in an isolated sandbox.",
  },
  {
    href: "/demo/enterprise",
    title: "Enterprise",
    body: "Ask a governed question, inspect the 9-layer trace, and review a low-confidence OCR document.",
  },
]

export default function DemoHubPage() {
  return (
    <>
      <SiteHeader />
      <main className="container" style={{ padding: "48px 0 72px" }}>
        <p className="eyebrow">Live interactive demo</p>
        <h1>Try LORE in the browser</h1>
        <p style={{ maxWidth: 640 }}>
          These sandboxes use demo architecture and pre-seeded data. Nothing is installed on your machine, and each visitor gets an isolated browser store.
        </p>
        <div className="tier-grid" style={{ marginTop: 28 }}>
          {TIERS.map((tier) => (
            <a key={tier.href} href={tier.href} className="tier-card">
              <h2>{tier.title}</h2>
              <p>{tier.body}</p>
              <span>Open {tier.title} demo →</span>
            </a>
          ))}
        </div>
        <p style={{ marginTop: 24 }}>
          <Link href="/">Back to the landing page</Link>
        </p>
      </main>
      <SiteFooter />
    </>
  )
}
