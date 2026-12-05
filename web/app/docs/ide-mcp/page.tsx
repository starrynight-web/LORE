import type { Metadata } from "next"
import Link from "next/link"

import { DocShell } from "@/components/doc-shell"

export const metadata: Metadata = {
  title: "IDE & Agent Setup — LORE",
  description: "Connect Lore Solo (100% CLI-first) or LORE Enterprise (stdio MCP) to Cursor, VS Code, Claude, Antigravity, Codex, and more.",
}

export default function IdeMcpPage() {
  return (
    <DocShell
      eyebrow="Documentation"
      title="IDE & Agent Setup"
      description="Lore Solo v1.0.1 is 100% CLI-first (standing rules + SKILL.md). LORE Enterprise runs as a local MCP server over stdio (lore-enterprise-mcp)."
      githubHref="https://github.com/starrynight-web/LORE/blob/main/docs/ide/README.md"
    >
      <div className="doc-meta">
        <span className="icon-box lime">CLI-first (Solo)</span>
        <span className="icon-box">stdio MCP (Enterprise)</span>
        <span className="icon-box lime">9+ IDEs</span>
      </div>
      <h2>Lore Solo (100% CLI-First)</h2>
      <ul>
        <li>
          Install: <code>uvx --managed-python --python 3.12 --no-build lore-solo==1.0.1 install</code>
        </li>
        <li>
          Auto-connect: <code>lore-solo connect</code> (installs always-on standing rules &amp; <code>SKILL.md</code> — no MCP server needed)
        </li>
        <li>
          Agent flow: <code>lore-solo context &quot;&lt;task&gt;&quot; --json</code> → <code>lore-solo skill get &lt;id&gt; --json</code> →{" "}
          <code>lore-solo decision log &lt;decision_id&gt; &quot;&lt;outcome&gt;&quot; --json</code>
        </li>
      </ul>
      <h2>LORE Enterprise</h2>
      <ul>
        <li>
          Clone the <Link href="/branches/enterprise">enterprise</Link> branch and install backend requirements
        </li>
        <li>
          Verify with <code>python mcp_server.py --list-tools</code>
        </li>
        <li>
          Register key <code>lore-enterprise-mcp</code> pointing at <code>mcp_server.py</code>
        </li>
      </ul>
      <h2>Supported harnesses</h2>
      <p>
        Cursor, VS Code Copilot, Google Antigravity, Claude Desktop, Claude Code, OpenAI Codex, Devin Desktop,
        JetBrains, and Zed — each with a guide under <code>docs/ide/</code> on main.
      </p>
      <p>
        Guide index:{" "}
        <a href="https://github.com/starrynight-web/LORE/blob/main/docs/ide/README.md" target="_blank" rel="noreferrer">
          docs/ide/README.md
        </a>
      </p>
    </DocShell>
  )
}
