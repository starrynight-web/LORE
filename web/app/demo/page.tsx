import { Reveal } from "@/components/reveal"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import { cn } from "@/lib/utils"

import "./demo.css"

const TIERS = [
  {
    href: "/demo/solo/playground",
    badge: "SOLO",
    sage: true,
    title: "Agent playground",
    body: "Run lore-solo context on seeded personas and skills. Drafts stay out. A SkillSpector finding blocks approval until you accept the risk.",
    cta: "Open Solo →",
  },
  {
    href: "/demo/team",
    badge: "TEAM",
    sage: false,
    title: "Control plane",
    body: "Assign scoped work, enforce allowed paths, and approve a contract amendment. Each browser keeps its own sandbox.",
    cta: "Open Team →",
  },
  {
    href: "/demo/enterprise",
    badge: "ENT",
    sage: true,
    title: "Governed console",
    body: "Open a pre-seeded workspace, ask a policy question, and watch rank 7 supersede an older rank 5 rule.",
    cta: "Open Enterprise →",
  },
] as const

const NOTES = [
  {
    badge: "01",
    sage: true,
    title: "Real product screens",
    body: "These are the Solo, Team, and Enterprise apps, filled with demo data. Nothing is installed on your machine.",
  },
  {
    badge: "02",
    sage: false,
    title: "A sandbox per browser",
    body: "Approvals, tasks, and receipts stay in this browser. Configure the demo on first open, skip for the default seed, or reset from the bar inside each app.",
  },
  {
    badge: "03",
    sage: true,
    title: "Interactive Zero-Install Sandbox (Seeded Data)",
    body: "Because LORE is local-first and air-gap-ready by design, this web demo runs on seeded in-browser data for instant judging. Full runnable local stacks live on the solo, team, and enterprise branches on GitHub.",
  },
] as const

export default function DemoHubPage() {
  const banner = (
    <div className="announcement-bar">
      <span>
        <strong>Live interactive demo:</strong> Try Solo, Team, and Enterprise in the browser. No install, no API key.
      </span>
    </div>
  )

  return (
    <>
      <SiteHeader banner={banner} />
      <main>
        <Reveal className="hero container" delay={0} immediate>
          <h1>
            Try all three tiers
            <br />
            in the browser.
          </h1>
          <p className="hero-sub">
            The real Solo, Team, and Enterprise screens. Configure the sandbox to match the story you want to try, or skip
            and keep the default seed. Every change stays inside this browser.
          </p>

          <div className="dot-matrix-stage">
            <div className="bento-grid-3">
              {TIERS.map((tier) => (
                <a key={tier.href} href={tier.href} className="bento-card demo-tier-card">
                  <div className={cn("icon-box", tier.sage && "lime")}>{tier.badge}</div>
                  <h3>{tier.title}</h3>
                  <p>{tier.body}</p>
                  <span className={cn("btn", tier.sage ? "btn-lime" : "btn-lavender")}>{tier.cta}</span>
                </a>
              ))}
            </div>
          </div>
        </Reveal>

        <Reveal className="section container" delay={0} immediate>
          <div className="section-head">
            <h2>
              Built for a walkthrough, <span className="dotted-accent">seeded like the product</span>
            </h2>
            <p>Each demo keeps the same tokens, verdicts, and receipts as the installed apps.</p>
          </div>
          <div className="bento-grid-3">
            {NOTES.map((note) => (
              <div key={note.badge} className="bento-card">
                <div className={cn("icon-box", note.sage && "lime")}>{note.badge}</div>
                <h3>{note.title}</h3>
                <p>{note.body}</p>
              </div>
            ))}
          </div>
        </Reveal>

        <Reveal className="closing-cta container" delay={60}>
          <h2>
            Give your AI <span className="dotted-accent">structure</span> and proof
          </h2>
          <div className="hero-ctas" style={{ marginBottom: 0 }}>
            <a href="/" className="btn btn-outline">
              Back to the landing page
            </a>
          </div>
        </Reveal>
      </main>
      <SiteFooter />
    </>
  )
}
