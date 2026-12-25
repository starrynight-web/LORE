'use client';

import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Cloud,
  Copy,
  KeyRound,
  Link2,
  Lock,
  PowerOff,
  RefreshCw,
  Server,
  Shield,
  ShieldAlert,
  Terminal,
  WifiOff,
  XCircle,
} from 'lucide-react';
import { ConnectStatusResponse, api } from '@/lib/api';

interface ConnectLoreViewProps {
  workspaceId?: string;
}

const STATUS_BADGE: Record<string, { label: string; color: string; bg: string }> = {
  LOCAL_READY: { label: 'LOCAL_READY', color: 'var(--ag-status-success-fg)', bg: 'color-mix(in srgb, var(--ag-status-success-fg) 12%, transparent)' },
  ENROLLMENT_REQUIRED: { label: 'ENROLLMENT_REQUIRED', color: 'var(--ag-status-warning-fg)', bg: 'color-mix(in srgb, var(--ag-status-warning-fg) 12%, transparent)' },
  CONNECTING: { label: 'CONNECTING', color: 'var(--ag-text-link)', bg: 'color-mix(in srgb, var(--ag-text-link) 12%, transparent)' },
  RELAY_CONNECTED: { label: 'RELAY_CONNECTED', color: 'var(--ag-text-link)', bg: 'color-mix(in srgb, var(--ag-text-link) 12%, transparent)' },
  PUBLIC_HTTPS_READY: { label: 'PUBLIC_HTTPS_READY', color: 'var(--ag-status-success-fg)', bg: 'color-mix(in srgb, var(--ag-status-success-fg) 14%, transparent)' },
  MCP_READY: { label: 'MCP_READY', color: 'var(--ag-status-success-fg)', bg: 'color-mix(in srgb, var(--ag-status-success-fg) 16%, transparent)' },
  AUTHORIZATION_REQUIRED: { label: 'AUTHORIZATION_REQUIRED', color: 'var(--ag-status-warning-fg)', bg: 'color-mix(in srgb, var(--ag-status-warning-fg) 14%, transparent)' },
  RECONNECTING: { label: 'RECONNECTING', color: 'var(--ag-status-warning-fg)', bg: 'color-mix(in srgb, var(--ag-status-warning-fg) 14%, transparent)' },
  OFFLINE: { label: 'OFFLINE', color: 'var(--ag-status-error-fg)', bg: 'color-mix(in srgb, var(--ag-status-error-fg) 12%, transparent)' },
  REVOKED: { label: 'REVOKED', color: 'var(--ag-status-error-fg)', bg: 'color-mix(in srgb, var(--ag-status-error-fg) 14%, transparent)' },
};

function getErrorMessage(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

export const ConnectLoreView: React.FC<ConnectLoreViewProps> = ({ workspaceId }) => {
  const [data, setData] = useState<ConnectStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copiedUrl, setCopiedUrl] = useState(false);
  const [copiedGemini, setCopiedGemini] = useState(false);
  const [clientTab, setClientTab] = useState<'chatgpt' | 'gemini'>('chatgpt');

  const fetchStatus = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const res = await api.getConnectStatus(workspaceId);
      setData(res);
      setError(null);
    } catch (err: unknown) {
      setError(getErrorMessage(err, 'Unable to load LORE Connect status.'));
    } finally {
      if (!silent) setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const res = await api.getConnectStatus(workspaceId);
        if (active) {
          setData(res);
          setError(null);
        }
      } catch (err: unknown) {
        if (active) setError(getErrorMessage(err, 'Unable to load LORE Connect status.'));
      } finally {
        if (active) setLoading(false);
      }
    })();
    const timer = setInterval(() => {
      if (active) void fetchStatus(true);
    }, 5000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [workspaceId, fetchStatus]);

  const handleCopyEndpoint = () => {
    if (!data?.public_mcp_url) return;
    navigator.clipboard.writeText(data.public_mcp_url);
    setCopiedUrl(true);
    setTimeout(() => setCopiedUrl(false), 2000);
  };

  const handleCopyGeminiSnippet = () => {
    const snippet = JSON.stringify(data?.instructions?.gemini?.config_snippet || {}, null, 2);
    navigator.clipboard.writeText(snippet);
    setCopiedGemini(true);
    setTimeout(() => setCopiedGemini(false), 2000);
  };

  const handleModeChange = async (mode: 'lore_connect' | 'cloudflare_tunnel' | 'local_only') => {
    setBusyAction(`mode:${mode}`);
    setError(null);
    try {
      await api.setConnectMode(mode, workspaceId);
      await fetchStatus(true);
    } catch (err: unknown) {
      setError(getErrorMessage(err, 'Failed to update remote MCP mode.'));
    } finally {
      setBusyAction(null);
    }
  };

  const handleEnroll = async (force = false) => {
    setBusyAction('enroll');
    setError(null);
    try {
      await api.enrollConnect({ workspace_id: workspaceId, force_re_enroll: force });
      await fetchStatus(true);
    } catch (err: unknown) {
      setError(getErrorMessage(err, 'Enrollment request failed.'));
    } finally {
      setBusyAction(null);
    }
  };

  const handleDisconnect = async () => {
    setBusyAction('disconnect');
    setError(null);
    try {
      await api.disconnectConnect(workspaceId);
      await fetchStatus(true);
    } catch (err: unknown) {
      setError(getErrorMessage(err, 'Failed to disconnect.'));
    } finally {
      setBusyAction(null);
    }
  };

  const handleRevoke = async () => {
    setBusyAction('revoke');
    setError(null);
    try {
      await api.revokeConnect(workspaceId);
      await fetchStatus(true);
    } catch (err: unknown) {
      setError(getErrorMessage(err, 'Failed to revoke installation.'));
    } finally {
      setBusyAction(null);
    }
  };

  const handleConsentDecision = async (consentId: string, decision: 'approve' | 'deny') => {
    if (!workspaceId && decision === 'approve') {
      setError('Select an active workspace before approving AI client access.');
      return;
    }
    setBusyAction(`${decision}:${consentId}`);
    setError(null);
    try {
      if (decision === 'approve') {
        await api.approveConnectConsent({
          consent_id: consentId,
          workspace_id: workspaceId!,
          scopes: ['mcp:read', 'mcp:tools'],
        });
      } else {
        await api.denyConnectConsent({ consent_id: consentId, workspace_id: workspaceId });
      }
      await fetchStatus(true);
    } catch (err: unknown) {
      setError(getErrorMessage(err, `Failed to ${decision} authorization request.`));
    } finally {
      setBusyAction(null);
    }
  };

  const st = data?.status || 'LOCAL_READY';
  const badge = STATUS_BADGE[st] || STATUS_BADGE.LOCAL_READY;

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <Cloud className="w-6 h-6 text-[var(--ag-text-link)]" />
            <h1 className="text-[18px] font-semibold tracking-tight text-[var(--ag-text-primary)]">
              Connect LORE
            </h1>
            <span
              className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold border"
              style={{ color: badge.color, backgroundColor: badge.bg, borderColor: badge.color }}
            >
              {badge.label}
            </span>
          </div>
          <p className="text-sm text-[var(--ag-text-secondary)] mt-1">
            Zero-configuration outbound HTTPS MCP connectivity for ChatGPT and Gemini, with Cloudflare Tunnel and Local-Only modes retained.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => fetchStatus(false)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] text-[var(--ag-text-primary)] hover:bg-[var(--ag-bg-control-subtle)]"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          <button
            onClick={() => handleEnroll(st === 'REVOKED')}
            disabled={Boolean(busyAction)}
            className="ag-cta-primary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold hover:opacity-90 disabled:opacity-50"
          >
            <Link2 className="w-3.5 h-3.5" />
            {st === 'REVOKED' ? 'Re-Enroll Installation' : 'Enroll / Verify'}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl border border-[var(--ag-status-error-fg)] bg-[var(--ag-status-error-fg)]/10 text-xs text-[var(--ag-status-error-fg)] flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {data?.last_error && (
        <div className="p-3 rounded-xl border border-[var(--ag-status-warning-fg)] bg-[var(--ag-status-warning-fg)]/10 text-xs text-[var(--ag-text-primary)] flex items-center gap-2">
          <WifiOff className="w-4 h-4 text-[var(--ag-status-warning-fg)] shrink-0" />
          <span className="font-mono">{data.last_error}</span>
        </div>
      )}

      {/* Connectivity Mode Selector (3 Modes) */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {[
          {
            id: 'lore_connect' as const,
            title: 'LORE Connect Cloud (Default)',
            desc: 'Managed outbound WebSocket relay + OAuth 2.1. Zero Cloudflare/DNS/token setup.',
            icon: Cloud,
          },
          {
            id: 'cloudflare_tunnel' as const,
            title: 'Self-Hosted Cloudflare Tunnel',
            desc: 'Advanced self-managed named Cloudflare Tunnel using your own domain & token.',
            icon: Server,
          },
          {
            id: 'local_only' as const,
            title: 'Local-Only MCP',
            desc: 'Private localhost MCP endpoint only (`127.0.0.1:8001`). Zero external relay.',
            icon: Lock,
          },
        ].map((opt) => {
          const active = data?.mode === opt.id;
          const Icon = opt.icon;
          return (
            <button
              key={opt.id}
              onClick={() => handleModeChange(opt.id)}
              disabled={Boolean(busyAction)}
              className="text-left p-4 rounded-xl border transition-all"
              style={{
                backgroundColor: active ? 'color-mix(in srgb, var(--ag-text-link) 8%, var(--ag-bg-surface))' : 'var(--ag-bg-surface)',
                borderColor: active ? 'var(--ag-text-link)' : 'var(--ag-border-default)',
              }}
            >
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-2 font-semibold text-sm text-[var(--ag-text-primary)]">
                  <Icon className="w-4 h-4 text-[var(--ag-text-link)]" />
                  {opt.title}
                </span>
                {active && <CheckCircle2 className="w-4 h-4 text-[var(--ag-text-link)]" />}
              </div>
              <p className="text-xs text-[var(--ag-text-secondary)] mt-1.5">{opt.desc}</p>
            </button>
          );
        })}
      </div>

      {/* Live Status Telemetry Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="p-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)]">
          <div className="text-[11px] uppercase tracking-wider text-[var(--ag-text-muted)] font-semibold">Local MCP Status</div>
          <div className="mt-1.5 text-base font-bold font-mono text-[var(--ag-text-primary)]">
            {data?.local_mcp_status || 'UNKNOWN'}
          </div>
          <div className="text-[11px] text-[var(--ag-text-muted)] mt-1 font-mono">127.0.0.1:8001/mcp</div>
        </div>

        <div className="p-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)]">
          <div className="text-[11px] uppercase tracking-wider text-[var(--ag-text-muted)] font-semibold">Cloud Relay Status</div>
          <div className="mt-1.5 text-base font-bold font-mono text-[var(--ag-text-primary)]">
            {data?.cloud_relay_status || 'DISCONNECTED'}
          </div>
          <div className="text-[11px] text-[var(--ag-text-muted)] mt-1 truncate" title={data?.cloud_relay_url}>
            {data?.cloud_relay_url || '—'}
          </div>
        </div>

        <div className="p-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)]">
          <div className="text-[11px] uppercase tracking-wider text-[var(--ag-text-muted)] font-semibold">Installation Identity</div>
          <div className="mt-1.5 text-sm font-bold font-mono text-[var(--ag-text-primary)] truncate">
            {data?.installation_id || 'Not enrolled yet'}
          </div>
          <div className="text-[11px] text-[var(--ag-text-muted)] mt-1">
            Vault: {data?.secret_backend || 'encrypted'}
          </div>
        </div>

        <div className="p-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)]">
          <div className="text-[11px] uppercase tracking-wider text-[var(--ag-text-muted)] font-semibold">Authentication Status</div>
          <div className="mt-1.5 text-base font-bold font-mono text-[var(--ag-text-primary)]">
            {data?.auth_status || 'UNENROLLED'}
          </div>
          <div className="text-[11px] text-[var(--ag-text-muted)] mt-1 truncate">
            Last connected: {data?.last_connected_at ? new Date(data.last_connected_at).toLocaleString() : 'Never'}
          </div>
        </div>
      </div>

      {/* Stable Public Endpoint + Revoke Controls */}
      <div className="p-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-xs font-semibold text-[var(--ag-text-secondary)]">Stable Public HTTPS MCP Endpoint</div>
            <div className="text-sm font-mono font-bold text-[var(--ag-text-primary)] mt-1 break-all">
              {data?.public_mcp_url || 'No public endpoint active yet (local MCP remains available).'}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={handleCopyEndpoint}
              disabled={!data?.public_mcp_url}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border border-[var(--ag-border-default)] bg-[var(--ag-bg-control-subtle)] text-[var(--ag-text-primary)] disabled:opacity-40"
            >
              {copiedUrl ? <Check className="w-3.5 h-3.5 text-[var(--ag-status-success-fg)]" /> : <Copy className="w-3.5 h-3.5" />}
              {copiedUrl ? 'Copied Endpoint' : 'Copy Endpoint'}
            </button>
            <button
              onClick={handleDisconnect}
              disabled={Boolean(busyAction)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border border-[var(--ag-border-default)] text-[var(--ag-text-primary)] hover:bg-[var(--ag-bg-control-subtle)]"
            >
              <PowerOff className="w-3.5 h-3.5" />
              Disconnect
            </button>
            <button
              onClick={handleRevoke}
              disabled={Boolean(busyAction) || st === 'REVOKED'}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border border-[var(--ag-status-error-fg)] text-[var(--ag-status-error-fg)] hover:bg-[var(--ag-status-error-fg)]/10 disabled:opacity-40"
            >
              <ShieldAlert className="w-3.5 h-3.5" />
              Revoke Installation
            </button>
          </div>
        </div>
      </div>

      {/* Pending OAuth 2.1 Consent Approvals & Connected AI Clients */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="p-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] space-y-3">
          <div className="flex items-center gap-2 text-sm font-bold text-[var(--ag-text-primary)]">
            <KeyRound className="w-4 h-4 text-[var(--ag-status-warning-fg)]" />
            Pending AI Client Authorizations ({data?.pending_consents?.length || 0})
          </div>
          {!data?.pending_consents?.length ? (
            <p className="text-xs text-[var(--ag-text-muted)]">
              No pending OAuth 2.1 consent requests. When ChatGPT or Gemini begins OAuth authorization, the approval prompt will appear here.
            </p>
          ) : (
            <div className="space-y-2.5">
              {data.pending_consents.map((pc) => (
                <div key={pc.consent_id} className="p-3 rounded-lg border border-[var(--ag-status-warning-fg)]/60 bg-[var(--ag-status-warning-fg)]/5 space-y-2 text-xs">
                  <div className="flex items-center justify-between font-semibold text-[var(--ag-text-primary)]">
                    <span>{pc.client_name}</span>
                    <span className="font-mono text-[10px] text-[var(--ag-text-muted)]">{pc.consent_id}</span>
                  </div>
                  <div className="text-[var(--ag-text-secondary)]">
                    Scopes: <code className="font-mono">{(pc.scopes || []).join(' ')}</code>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => handleConsentDecision(pc.consent_id, 'approve')}
                      disabled={Boolean(busyAction)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[var(--ag-status-success-fg)] text-white font-semibold"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" /> Approve Workspace Access
                    </button>
                    <button
                      onClick={() => handleConsentDecision(pc.consent_id, 'deny')}
                      disabled={Boolean(busyAction)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-[var(--ag-status-error-fg)] text-[var(--ag-status-error-fg)] font-semibold"
                    >
                      <XCircle className="w-3.5 h-3.5" /> Deny
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="p-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] space-y-3">
          <div className="flex items-center gap-2 text-sm font-bold text-[var(--ag-text-primary)]">
            <Shield className="w-4 h-4 text-[var(--ag-status-success-fg)]" />
            Authorized AI Clients ({data?.connected_clients?.length || 0})
          </div>
          {!data?.connected_clients?.length ? (
            <p className="text-xs text-[var(--ag-text-muted)]">
              No AI clients currently hold active OAuth refresh sessions for this installation.
            </p>
          ) : (
            <div className="space-y-2 text-xs">
              {data.connected_clients.map((c, idx) => (
                <div key={`${c.client_id}-${idx}`} className="p-2.5 rounded-lg border border-[var(--ag-border-default)] flex items-center justify-between">
                  <div>
                    <div className="font-semibold text-[var(--ag-text-primary)]">{c.client_name}</div>
                    <div className="text-[11px] font-mono text-[var(--ag-text-muted)]">
                      User: {c.username || '—'} · WS: {c.workspace_id ? c.workspace_id.slice(0, 8) : '—'}
                    </div>
                  </div>
                  <div className="text-[11px] font-mono text-[var(--ag-text-secondary)]">
                    {(c.scopes || []).join(' ')}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* ChatGPT & Gemini Setup Instructions */}
      <div className="p-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-bold text-[var(--ag-text-primary)]">
            <Terminal className="w-4 h-4 text-[var(--ag-text-link)]" />
            Client Connection Instructions
          </div>
          <div className="flex gap-1.5">
            {(['chatgpt', 'gemini'] as const).map((tab) => (
              <button
                key={tab}
                onClick={() => setClientTab(tab)}
                className={`px-3 py-1 rounded-lg text-xs font-semibold border ${
                  clientTab === tab
                    ? 'bg-[var(--ag-text-link)] text-white border-[var(--ag-text-link)]'
                    : 'border-[var(--ag-border-default)] text-[var(--ag-text-secondary)]'
                }`}
              >
                {tab === 'chatgpt' ? 'ChatGPT MCP' : 'Gemini CLI / MCP'}
              </button>
            ))}
          </div>
        </div>

        {clientTab === 'chatgpt' ? (
          <div className="space-y-2 text-xs text-[var(--ag-text-secondary)]">
            <div className="font-semibold text-[var(--ag-text-primary)]">
              {data?.instructions?.chatgpt?.title || 'ChatGPT Custom MCP / Developer Mode Connector'}
            </div>
            <ol className="list-decimal list-inside space-y-1">
              {(data?.instructions?.chatgpt?.steps || []).map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ol>
            <div className="text-[11px] text-[var(--ag-text-muted)] pt-1">
              Note: {data?.instructions?.chatgpt?.limitations}
            </div>
          </div>
        ) : (
          <div className="space-y-2 text-xs text-[var(--ag-text-secondary)]">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-[var(--ag-text-primary)]">
                {data?.instructions?.gemini?.title || 'Gemini CLI & Supported Gemini MCP Clients'}
              </span>
              <button
                onClick={handleCopyGeminiSnippet}
                className="inline-flex items-center gap-1 px-2 py-1 rounded border border-[var(--ag-border-default)] text-[11px]"
              >
                {copiedGemini ? <Check className="w-3 h-3 text-[var(--ag-status-success-fg)]" /> : <Copy className="w-3 h-3" />}
                {copiedGemini ? 'Copied' : 'Copy JSON'}
              </button>
            </div>
            <ol className="list-decimal list-inside space-y-1">
              {(data?.instructions?.gemini?.steps || []).map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ol>
            <pre className="p-3 rounded-lg bg-black/80 text-emerald-300 font-mono text-[11px] overflow-x-auto">
              {JSON.stringify(data?.instructions?.gemini?.config_snippet || {}, null, 2)}
            </pre>
            <div className="text-[11px] text-[var(--ag-text-muted)]">
              Note: {data?.instructions?.gemini?.limitations}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
