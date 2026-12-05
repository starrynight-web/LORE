import type { Metadata } from "next"
import Link from "next/link"

import { DocShell } from "@/components/doc-shell"

export const metadata: Metadata = {
  title: "solo branch — Lore Solo",
  description: "Lore Solo v1.0.1: 100% CLI-first, local .lore/ OKF store, Graphify map, and full-screen setup wizard for coding agents.",
}

export default function SoloBranchPage() {
  return (
    <DocShell
      eyebrow="Branches · solo"
      title="solo — Lore Solo"
      description="Personal Grid for one developer: 100% CLI-first (MCP removed), Markdown skills & conventions under .lore/, optional Graphify codebase map, and standing rules + SKILL.md that return task-fit context with receipts."
      githubHref="https://github.com/starrynight-web/LORE/tree/solo"
    >
      <div className="doc-meta">
        <span className="icon-box lime">v1.0.1</span>
        <span className="icon-box">CLI-first</span>
        <span className="icon-box lime">Built</span>
      </div>
      <h2>What you get</h2>
      <ul>
        <li>Python 3.12 CLI via <code>uvx</code> / <code>lore-solo==1.0.1</code> (binary wheels, no compiler needed)</li>
        <li>Project-as-database: plain Markdown &amp; YAML skills, personas, and conventions under <code>.lore/</code></li>
        <li>100% CLI-first agent surface: <code>context</code>, <code>skill</code>, <code>convention</code>, <code>map</code>, <code>decision</code>, <code>govern</code>, and <code>stats</code></li>
        <li><code>lore-solo connect</code> installs standing rules (<code>AGENTS.md</code>, <code>.cursor/rules/lore.mdc</code>, <code>CLAUDE.md</code>, etc.) and <code>SKILL.md</code></li>
        <li>Full-screen Next.js setup wizard with lavender + sage horizon gradient, responsive drawer UI, and optional <code>--target core</code> / <code>full</code> containers</li>
      </ul>
      <h2>Quick start</h2>
      <p>
        Install with managed Python 3.12 wheels, then run <code>lore-solo setup</code> and{" "}
        <code>lore-solo connect</code>. Full IDE &amp; agent wiring is on the{" "}
        <Link href="/docs/ide-mcp">IDE &amp; Agent Setup</Link> page.
      </p>
      <h2>Also see</h2>
      <ul>
        <li>
          <Link href="/branches/enterprise">enterprise branch</Link>
        </li>
        <li>
          <Link href="/congress/team-showcase">Team Event Showcase</Link>
        </li>
      </ul>
    </DocShell>
  )
}
