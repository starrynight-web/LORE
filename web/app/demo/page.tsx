import Link from "next/link"

import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"

import "./demo.css"

const TIERS = [
  {
    href: "/demo/solo/playground",
    tone: "solo",
    mark: "Solo",
    title: "Agent playground",
    body: "Run lore-solo context on seeded personas and skills. Drafts stay out. A SkillSpector finding blocks approval until you accept the risk.",
  },
  {
    href: "/demo/team",
    tone: "team",
    mark: "Team",
    title: "Control plane",
    body: "Assign scoped work, enforce allowed paths, and approve a contract amendment. Each browser keeps its own sandbox.",
  },
  {
    href: "/demo/enterprise",
    tone: "enterprise",
    mark: "Enterprise",
    title: "Governed console",
    body: "Open a pre-seeded workspace, ask a policy question, and watch rank 7 supersede an older rank 5 rule.",
  },
]

export default function DemoHubPage() {
  return (
    <>
      <SiteHeader />
      <main className="demo-stage">
        <div className="container">
          <p className="demo-kicker">Live interactive demo</p>
          <h1>Try all three tiers in the browser.</h1>
          <p className="demo-lead">
            These are the real Solo, Team, and Enterprise screens, filled with demo data. Nothing is installed on your machine.
          </p>
          <div className="demo-grid">
            {TIERS.map((tier) => (
              <a key={tier.href} href={tier.href} className={`demo-card ${tier.tone}`}>
                <span className="demo-mark">{tier.mark}</span>
                <h2>{tier.title}</h2>
                <p>{tier.body}</p>
                <span className="demo-open">Open {tier.mark} →</span>
              </a>
            ))}
          </div>
          <Link href="/" className="demo-back">
            ← Back to the landing page
          </Link>
        </div>
      </main>
      <SiteFooter />
    </>
  )
}
