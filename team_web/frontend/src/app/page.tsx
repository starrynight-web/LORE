import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CheckSquare,
  FolderKanban,
  Users,
} from "lucide-react";

const CARDS = [
  {
    href: "/admin/amendments",
    title: "Pending Amendments",
    description:
      "Approve or reject agent contract amendments and trigger the state bridge to .lore/team/contracts/api_schema.yaml.",
    icon: AlertTriangle,
    bg: "var(--well-amber-bg)",
    fg: "var(--well-amber-fg)",
  },
  {
    href: "/admin/tasks",
    title: "Task Assignments",
    description:
      "Inspect distributed tasks, assigned team members, allowed_paths boundaries, and current execution status.",
    icon: CheckSquare,
    bg: "var(--well-sky-bg)",
    fg: "var(--well-sky-fg)",
  },
  {
    href: "/admin/projects",
    title: "Projects & Contracts",
    description:
      "View TeamProject master plans, live api_schema contracts, and manually trigger sync_team_state.",
    icon: FolderKanban,
    bg: "var(--well-lavender-bg)",
    fg: "var(--well-lavender-fg)",
  },
  {
    href: "/admin/members",
    title: "Team Members",
    description:
      "Manage team member roles and repository glob boundaries (allowed_paths).",
    icon: Users,
    bg: "var(--well-sage-bg)",
    fg: "var(--well-sage-fg)",
  },
];

export default function ControlPlaneHomePage() {
  return (
    <div className="space-y-6">
      <header className="space-y-1.5">
        <span
          className="inline-block text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full"
          style={{
            backgroundColor: "var(--well-lavender-bg)",
            color: "var(--well-lavender-fg)",
          }}
        >
          LORE Phase 2 · Control Plane
        </span>
        <h1 className="text-3xl font-bold tracking-tight text-[var(--text-primary)]">
          Team Orchestration Dashboard
        </h1>
        <p className="text-sm text-[var(--text-secondary)] max-w-2xl">
          Distribute scoped tasks across multi-agent IDEs, govern path
          boundaries, and synchronize approved contract amendments to the local
          CLI execution plane.
        </p>
      </header>

      <div className="grid gap-4 md:grid-cols-2">
        {CARDS.map((card) => {
          const Icon = card.icon;
          return (
            <Link
              key={card.href}
              href={card.href}
              className="group p-5 rounded-2xl border bg-[var(--bg-card)] flex flex-col justify-between gap-4 transition-all hover:-translate-y-0.5"
              style={{
                borderColor: "var(--border)",
                boxShadow: "var(--shadow-card)",
              }}
            >
              <div className="space-y-3">
                <span
                  className="w-9 h-9 rounded-xl flex items-center justify-center"
                  style={{ backgroundColor: card.bg, color: card.fg }}
                >
                  <Icon className="w-4 h-4" />
                </span>
                <div>
                  <h2 className="text-base font-bold text-[var(--text-primary)]">
                    {card.title}
                  </h2>
                  <p className="text-sm text-[var(--text-secondary)] mt-1">
                    {card.description}
                  </p>
                </div>
              </div>
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--lavender-deep)] group-hover:translate-x-0.5 transition-transform">
                <span>Open view</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </span>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
