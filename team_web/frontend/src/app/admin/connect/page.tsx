"use client";

import React, { useMemo, useState } from "react";
import { Check, CheckCircle2, Copy, Plug, RefreshCw } from "lucide-react";

interface HealthResponse {
  status: string;
  service: string;
}

export default function AdminConnectPage() {
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [verifying, setVerifying] = useState<boolean>(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [verifyError, setVerifyError] = useState<string | null>(null);

  const apiBase = useMemo(() => {
    const raw = process.env.NEXT_PUBLIC_API_URL?.trim();
    if (raw) {
      return raw.replace(/\/+$/, "");
    }
    if (typeof window !== "undefined") {
      return `http://${window.location.hostname}:8000/api/v1`;
    }
    return "http://localhost:8000/api/v1";
  }, []);

  const brainOrigin = useMemo(
    () => apiBase.replace(/\/api\/v1$/, ""),
    [apiBase]
  );

  const joinCommand = `lore-solo team join ${brainOrigin}`;

  const mcpSnippet = useMemo(
    () =>
      JSON.stringify(
        {
          mcpServers: {
            "lore-team": {
              command: "python",
              args: ["-m", "team_mcp.server"],
              cwd: "<PROJECT_ROOT>",
              env: {
                PYTHONPATH: "<PROJECT_ROOT>",
              },
            },
          },
        },
        null,
        2
      ),
    []
  );

  const handleCopy = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 1800);
    } catch {
      // Clipboard unavailable in non-HTTPS contexts.
    }
  };

  const handleVerify = async () => {
    setVerifying(true);
    setVerifyError(null);
    setHealth(null);
    if (process.env.NEXT_PUBLIC_DEMO_MODE === "true") {
      await new Promise((resolve) => window.setTimeout(resolve, 550));
      setHealth({ status: "healthy (4 MCP tools · 16ms)", service: "lore-team-demo" });
      setVerifying(false);
      return;
    }
    try {
      const res = await fetch(`${apiBase}/health/`, { cache: "no-store" });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status} ${res.statusText}`);
      }
      const data = (await res.json()) as HealthResponse;
      setHealth(data);
    } catch (err) {
      setVerifyError(
        err instanceof Error ? err.message : "Failed to reach Control Plane."
      );
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <span
              className="w-8 h-8 rounded-xl flex items-center justify-center"
              style={{
                backgroundColor: "var(--well-sage-bg)",
                color: "var(--well-sage-fg)",
              }}
            >
              <Plug className="w-4 h-4" />
            </span>
            <h1 className="text-2xl font-bold tracking-tight text-[var(--text-primary)]">
              Connect IDE
            </h1>
          </div>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            Wire Cursor, VS Code, Claude, or Codex to the LORE Team MCP server.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void handleVerify()}
          disabled={verifying}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold cursor-pointer disabled:opacity-60"
          style={{
            backgroundColor: "var(--lavender-deep)",
            color: "#ffffff",
          }}
        >
          <RefreshCw
            className={`w-3.5 h-3.5 ${verifying ? "animate-spin" : ""}`}
          />
          <span>{verifying ? "Verifying..." : "Verify Backend"}</span>
        </button>
      </header>

      {health && (
        <div
          className="p-4 rounded-2xl border flex items-start gap-3 text-sm"
          style={{
            backgroundColor: "var(--green-tint)",
            borderColor: "var(--sage)",
            color: "var(--green-text)",
          }}
        >
          <CheckCircle2 className="w-4 h-4 mt-0.5 shrink-0" />
          <div>
            Connected to <strong>{health.service}</strong> (status:{" "}
            <code className="font-mono text-xs">{health.status}</code>) at{" "}
            <code className="font-mono text-xs">{apiBase}</code>.
          </div>
        </div>
      )}

      {verifyError && (
        <div
          className="p-4 rounded-2xl border text-sm font-medium"
          style={{
            backgroundColor: "var(--red-tint)",
            borderColor: "var(--red-text)",
            color: "var(--red-text)",
          }}
        >
          Verification failed ({apiBase}/health/): {verifyError}
        </div>
      )}

      <section
        className="p-5 rounded-2xl border bg-[var(--bg-card)] space-y-3"
        style={{
          borderColor: "var(--border)",
          boxShadow: "var(--shadow-card)",
        }}
      >
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-base font-bold text-[var(--text-primary)]">
            1. Join the Team Workspace
          </h2>
          <button
            type="button"
            onClick={() => void handleCopy("join", joinCommand)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border bg-[var(--bg-muted)] hover:opacity-80 cursor-pointer"
            style={{ borderColor: "var(--border)" }}
          >
            {copiedKey === "join" ? (
              <Check className="w-3.5 h-3.5" />
            ) : (
              <Copy className="w-3.5 h-3.5" />
            )}
            <span>{copiedKey === "join" ? "Copied" : "Copy"}</span>
          </button>
        </div>
        <p className="text-sm text-[var(--text-secondary)]">
          Run this in your repository root. It writes{" "}
          <code className="font-mono text-xs">.lore/team/member_config.yaml</code>,
          creates your task branch, installs the pre-commit hook, and auto-wires
          detected editor MCP configs.
        </p>
        <pre className="p-3.5 rounded-xl bg-[var(--bg-muted)] text-xs font-mono overflow-x-auto text-[var(--text-primary)]">
          {joinCommand}
        </pre>
      </section>

      <section
        className="p-5 rounded-2xl border bg-[var(--bg-card)] space-y-3"
        style={{
          borderColor: "var(--border)",
          boxShadow: "var(--shadow-card)",
        }}
      >
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-base font-bold text-[var(--text-primary)]">
            2. Editor MCP Configuration (mcp.json)
          </h2>
          <button
            type="button"
            onClick={() => void handleCopy("mcp", mcpSnippet)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border bg-[var(--bg-muted)] hover:opacity-80 cursor-pointer"
            style={{ borderColor: "var(--border)" }}
          >
            {copiedKey === "mcp" ? (
              <Check className="w-3.5 h-3.5" />
            ) : (
              <Copy className="w-3.5 h-3.5" />
            )}
            <span>{copiedKey === "mcp" ? "Copied" : "Copy"}</span>
          </button>
        </div>
        <p className="text-sm text-[var(--text-secondary)]">
          Or run <code className="font-mono text-xs">lore-solo team connect</code>{" "}
          to write this automatically. Note:{" "}
          <code className="font-mono text-xs">cwd</code> MUST point to the
          project root so{" "}
          <code className="font-mono text-xs">team_mcp</code> finds{" "}
          <code className="font-mono text-xs">.lore/team/member_config.yaml</code>.
        </p>
        <pre className="p-3.5 rounded-xl bg-[var(--bg-muted)] text-xs font-mono overflow-x-auto text-[var(--text-primary)]">
          {mcpSnippet}
        </pre>
      </section>
    </div>
  );
}
