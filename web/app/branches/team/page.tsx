import type { Metadata } from "next"

import { DocShell } from "@/components/doc-shell"

export const metadata: Metadata = {
  title: "team branch — Lore Team",
  description: "Lore Team control plane: scoped tasks, path boundaries, MCP enforcement, and contract amendments.",
}

export default function TeamBranchPage() {
  return (
    <DocShell
      eyebrow="Branches · team"
      title="team — Lore Team"
      description="A control plane for engineering teams: assign tasks, enforce allowed_paths, and approve contract amendments before they reach the local CLI."
      githubHref="https://github.com/starrynight-web/LORE/tree/team"
    >
      <h2>What you get</h2>
      <ul>
        <li>Django control plane for projects, members, tasks, and amendments</li>
        <li>MCP boundary tools: <code>lore_get_task_context</code>, <code>lore_check_boundary</code>, <code>lore_request_amendment</code></li>
        <li>
          <code>lore-solo team join</code>, <code>serve</code>, <code>connect</code>, and a schema-backed mock server
        </li>
        <li>
          Browser demo at <a href="/demo/team">lore.unleft.space/demo/team</a>
        </li>
      </ul>
    </DocShell>
  )
}
