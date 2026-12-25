'use client';

import React, { useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  Check,
  ChevronDown,
  Copy,
  Key,
  Paperclip,
  RotateCcw,
  ShieldCheck,
  X,
} from 'lucide-react';
import { ChatMessage, Citation, api, ZkAttestationEnvelope } from '@/lib/api';
import { LayerCheckList, LayerDots, VerdictLine, summarizeLayers } from './GovernanceVisuals';
import { RichText } from './RichText';

interface GovernedMessageCardProps {
  message: ChatMessage;
  onRetry?: (query: string) => void;
  language?: 'en' | 'bn';
  activeScopeTitle?: string;
  totalSourcesCount?: number;
  /** Opens the shared sources panel for this answer, focused on one citation. */
  onOpenSources?: (citations: Citation[], focusIndex: number | null) => void;
}

interface SourceGroup {
  key: string;
  title: string;
  rank: number;
  firstIndex: number;
  count: number;
  direct: boolean;
}

function groupSources(citations: Citation[]): SourceGroup[] {
  const groups = new Map<string, SourceGroup>();
  citations.forEach((cit, index) => {
    const key = cit.document_id || cit.document_title || String(index);
    const existing = groups.get(key);
    if (existing) {
      existing.count += 1;
      existing.direct ||= cit.evidence_type === 'direct';
      existing.rank = Math.max(existing.rank, cit.authority_level || 0);
    } else {
      groups.set(key, {
        key,
        title: cit.document_title,
        rank: cit.authority_level || 0,
        firstIndex: index,
        count: 1,
        direct: cit.evidence_type === 'direct',
      });
    }
  });
  return [...groups.values()].sort((a, b) => b.rank - a.rank);
}

const formatTime = (isoString?: string) => {
  if (!isoString) return '';
  try {
    return new Date(isoString).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
};

const formatLatency = (ms: number) => (ms < 1000 ? `${ms.toFixed(0)} ms` : `${(ms / 1000).toFixed(1)} s`);

export const GovernedMessageCard: React.FC<GovernedMessageCardProps> = ({
  message,
  onRetry,
  activeScopeTitle,
  totalSourcesCount,
  onOpenSources,
}) => {
  const [showLayers, setShowLayers] = useState(false);
  const [zkEnvelope, setZkEnvelope] = useState<ZkAttestationEnvelope | null>(
    (message as ChatMessage & { zk_attestation?: ZkAttestationEnvelope }).zk_attestation || null
  );
  const [isGeneratingZk, setIsGeneratingZk] = useState(false);
  const [showZkModal, setShowZkModal] = useState(false);
  const [zkCopied, setZkCopied] = useState(false);
  const [answerCopied, setAnswerCopied] = useState(false);

  const effectiveCitations: Citation[] = useMemo(
    () => message.revalidated_citations || message.citations || [],
    [message.revalidated_citations, message.citations]
  );
  const sourceGroups = useMemo(() => groupSources(effectiveCitations), [effectiveCitations]);

  const handleExportZkProof = async () => {
    if (zkEnvelope) {
      setShowZkModal(true);
      return;
    }
    try {
      setIsGeneratingZk(true);
      const raw = message as ChatMessage & { workspace_id?: string; workspace?: string };
      const envelope = await api.generateZkAttestation({
        workspace_id: raw.workspace_id || raw.workspace || 'default-workspace',
        decision_type: message.decision_type || 'general_inquiry',
        required_authority_floor: 4,
        evidence_status: (message.governance_state === 'supported' || message.governance_state === 'qualified') ? 'satisfied' : 'unsatisfied'
      });
      setZkEnvelope(envelope);
      setShowZkModal(true);
    } catch (err) {
      console.error('Failed to generate ZK attestation:', err);
    } finally {
      setIsGeneratingZk(false);
    }
  };

  // The question reads as the heading of its answer (answer-engine layout).
  if (message.role === 'user') {
    const attachedDoc = message.retrieval_config?.attached_document;
    return (
      <div className="space-y-2.5 border-t pt-8 first:border-t-0 first:pt-0" style={{ borderColor: 'var(--ag-border-default)' }}>
        <h2 className="text-[22px] font-semibold leading-snug tracking-tight text-[var(--ag-text-primary)] whitespace-pre-wrap">
          {message.content}
        </h2>
        {attachedDoc && (
          <div
            className="inline-flex max-w-full items-center gap-2 rounded-lg border px-2.5 py-1.5 text-[12px]"
            style={{ borderColor: 'var(--ag-border-default)', backgroundColor: 'var(--ag-bg-surface)' }}
          >
            <Paperclip className="h-3.5 w-3.5 shrink-0 text-[var(--ag-text-link)]" />
            <span className="truncate font-medium text-[var(--ag-text-primary)]">{attachedDoc.filename}</span>
            <span className="shrink-0 text-[var(--ag-text-muted)]">
              {[attachedDoc.doc_type, attachedDoc.pages_count > 0 && `${attachedDoc.pages_count} pp`, 'reviewed ephemerally']
                .filter(Boolean)
                .join(' · ')}
            </span>
          </div>
        )}
      </div>
    );
  }

  if (message.status === 'failed') {
    return (
      <div className="flex items-start gap-3 rounded-xl border border-[var(--ag-status-error-fg)]/25 px-4 py-3" style={{ backgroundColor: 'var(--ag-status-error-bg)', color: 'var(--ag-status-error-fg)' }} role="alert">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
        <div className="min-w-0 flex-1 space-y-1">
          <p className="text-[13px] font-semibold">The governed query failed</p>
          <p className="text-[12px] leading-relaxed opacity-90">
            {message.error_message || 'The model or retrieval service encountered an unrecoverable failure.'}
          </p>
        </div>
        {onRetry && (
          <button
            type="button"
            onClick={() => onRetry(message.content)}
            className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] px-2.5 text-[12px] font-medium text-[var(--ag-text-primary)] hover:bg-[var(--ag-bg-control)]"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Retry
          </button>
        )}
      </div>
    );
  }

  const layersBreakdown = message.layers_breakdown;
  const layerSummary = layersBreakdown ? summarizeLayers(layersBreakdown, message.governance_state) : null;
  const canAttest = message.governance_state === 'supported' || message.governance_state === 'qualified' || !!zkEnvelope;

  return (
    <div className="space-y-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-5 shadow-[var(--lore-card-shadow)]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <VerdictLine state={message.governance_state} directive={message.governance_directive} />
        <span
          className="text-[11px] text-[var(--ag-text-muted)]"
          title={[message.trace_id && `Trace ${message.trace_id}`, message.latency_ms != null && `${message.latency_ms.toFixed(1)} ms`]
            .filter(Boolean)
            .join(' · ')}
        >
          {activeScopeTitle ? `Scoped to ${activeScopeTitle}` : `${totalSourcesCount ?? 'All'} sources searched`}
          {message.latency_ms != null && ` · ${formatLatency(message.latency_ms)}`}
        </span>
      </div>

      <RichText text={message.content} className="text-[15px] leading-7 text-[var(--ag-text-primary)]" />

      {message.evidence_missing && message.evidence_missing.length > 0 && (
        <div className="space-y-1.5 rounded-xl border border-[var(--ag-status-warning-fg)]/25 px-4 py-3" style={{ backgroundColor: 'var(--ag-status-warning-bg)' }}>
          <p className="flex items-center gap-1.5 text-[12px] font-semibold" style={{ color: 'var(--ag-status-warning-fg)' }}>
            <AlertTriangle className="h-3.5 w-3.5" />
            Missing mandatory evidence
          </p>
          <ul className="space-y-1 text-[13px] text-[var(--ag-text-primary)]">
            {message.evidence_missing.map((me, idx) => (
              <li key={idx}>
                <span className="font-medium">{me.requirement}</span>
                <span className="text-[var(--ag-text-secondary)]">
                  {' '}— {me.explanation || (me as typeof me & { description?: string }).description || 'Required by the policy checklist'}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {sourceGroups.length > 0 && (
        <div className="flex flex-wrap gap-1.5" aria-label="Sources used">
          {sourceGroups.map((g) => (
            <button
              key={g.key}
              type="button"
              onClick={() => onOpenSources?.(effectiveCitations, g.firstIndex)}
              title={`${g.title} · authority rank ${g.rank}${g.direct ? ' · direct evidence' : ''}`}
              className="inline-flex h-7 max-w-[260px] cursor-pointer items-center gap-1.5 rounded-full border pl-1 pr-2.5 text-[12px] transition-colors hover:border-[var(--ag-border-selection)]"
              style={{ borderColor: 'color-mix(in srgb, var(--ag-status-success-fg) 25%, transparent)', backgroundColor: 'var(--ag-status-success-bg)', color: 'var(--ag-status-success-fg)' }}
            >
              <span
                className="rounded-full px-1.5 py-px font-mono text-[10px] font-semibold tabular-nums"
                style={{
                  backgroundColor: g.direct ? 'var(--ag-chart-1)' : 'var(--ag-bg-control)',
                  color: g.direct ? '#0a0a0c' : 'var(--ag-text-secondary)',
                }}
              >
                R{g.rank}
              </span>
              <span className="truncate">{g.title}</span>
              {g.count > 1 && <span className="shrink-0 tabular-nums text-[var(--ag-text-muted)]">×{g.count}</span>}
            </button>
          ))}
        </div>
      )}

      {layersBreakdown && layerSummary && (
        <div>
          <button
            type="button"
            onClick={() => setShowLayers(!showLayers)}
            aria-expanded={showLayers}
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg py-1 text-[12px] text-[var(--ag-text-secondary)] hover:text-[var(--ag-text-primary)]"
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>
              Checked by {layerSummary.total} governance layers
              <span style={{ color: layerSummary.flagged ? 'var(--ag-status-warning-fg)' : 'var(--ag-status-success-fg)' }}>
                {' '}· {layerSummary.flagged ? `${layerSummary.flagged} flagged` : 'all clear'}
              </span>
            </span>
            <LayerDots breakdown={layersBreakdown} state={message.governance_state} />
            <ChevronDown className={`h-3.5 w-3.5 transition-transform ${showLayers ? 'rotate-180' : ''}`} />
          </button>
          {showLayers && (
            <div className="mt-2">
              <LayerCheckList breakdown={layersBreakdown} state={message.governance_state} />
            </div>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-1 border-t pt-2" style={{ borderColor: 'var(--ag-border-default)' }}>
        <button
          type="button"
          onClick={() => onOpenSources?.(effectiveCitations, null)}
          className="inline-flex h-8 cursor-pointer items-center gap-2 rounded-lg px-2 text-[12px] font-medium text-[var(--ag-text-primary)] hover:bg-[var(--ag-bg-control-subtle)]"
        >
          <span className="flex -space-x-1" aria-hidden>
            {sourceGroups.slice(0, 3).map((g) => (
              <span
                key={g.key}
                className="grid h-5 w-5 place-items-center rounded-full border-2 text-[8px] font-bold"
                style={{ borderColor: 'var(--ag-bg-canvas, var(--ag-bg-surface))', backgroundColor: 'var(--ag-bg-control)', color: 'var(--ag-text-secondary)' }}
              >
                {g.rank}
              </span>
            ))}
          </span>
          {effectiveCitations.length} {effectiveCitations.length === 1 ? 'source' : 'sources'}
        </button>

        <button
          type="button"
          onClick={() => {
            navigator.clipboard.writeText(message.content);
            setAnswerCopied(true);
            setTimeout(() => setAnswerCopied(false), 1500);
          }}
          className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg px-2 text-[12px] text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)]"
        >
          {answerCopied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
          {answerCopied ? 'Copied' : 'Copy'}
        </button>

        {canAttest && (
          <button
            type="button"
            onClick={handleExportZkProof}
            disabled={isGeneratingZk}
            className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg px-2 text-[12px] text-[var(--ag-text-secondary)] hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)]"
          >
            <Key className="h-3.5 w-3.5" />
            {isGeneratingZk
              ? 'Generating proof…'
              : zkEnvelope
                ? zkEnvelope.proof_system.includes('noir') ? 'ZK-SNARK verified' : 'ZKP-Lite proof'
                : 'Export ZK proof'}
          </button>
        )}

        <span className="ml-auto pr-1 text-[11px] text-[var(--ag-text-muted)]">{formatTime(message.created_at)}</span>
      </div>

        {/* Zero-Knowledge Attestation Modal */}
        {showZkModal && zkEnvelope && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm animate-in fade-in duration-200">
            <div 
              className="w-full max-w-xl rounded-2xl border p-6 space-y-4 shadow-2xl relative"
              style={{
                backgroundColor: 'var(--bg-surface)',
                borderColor: 'var(--ag-border-default)',
                color: 'var(--text-primary)'
              }}
            >
              <button 
                onClick={() => setShowZkModal(false)}
                className="absolute top-4 right-4 p-1.5 rounded-lg border hover:bg-[var(--ag-bg-selection)] transition"
                style={{ borderColor: 'var(--ag-border-default)' }}
              >
                <X className="w-4 h-4 text-[var(--text-muted)]" />
              </button>

              <div className="flex items-center gap-2.5">
                <div className="p-2 rounded-xl bg-[var(--ag-bg-selection)] text-[var(--ag-text-link)]">
                  <Key className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-extrabold flex items-center gap-2">
                    <span>Zero-Knowledge Policy & Lineage Attestation</span>
                    <span 
                      className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider border"
                      style={{
                        backgroundColor: zkEnvelope.proof_system.includes('noir') ? 'var(--ag-status-success-bg)' : 'var(--ag-bg-selection)',
                        borderColor: 'var(--ag-border-default)',
                        color: zkEnvelope.proof_system.includes('noir') ? 'var(--ag-status-success-fg)' : 'var(--ag-text-link)',
                      }}
                    >
                      {zkEnvelope.proof_system.includes('noir') ? 'ZK-SNARK Verified (Zero-Leakage)' : 'ZKP-Lite Merkle Proof'}
                    </span>
                  </h3>
                  <p className="text-[11px] text-[var(--text-muted)] mt-0.5">
                    Cryptographic attestation for cross-organization compliance & external audits.
                  </p>
                </div>
              </div>

              {/* Zero-Leakage Notice */}
              <div className="p-3 rounded-xl border bg-[var(--ag-bg-control-subtle)] text-xs space-y-1" style={{ borderColor: 'var(--ag-border-default)' }}>
                <div className="font-bold flex items-center gap-1.5 text-[var(--ag-status-success-fg)]">
                  <ShieldCheck className="w-4 h-4" />
                  <span>Zero-Leakage Cryptographic Assurance</span>
                </div>
                <p className="text-[11px] text-[var(--text-secondary)] leading-relaxed">
                  Proves that the governing rule belongs to the committed workspace state root, has status = stable, satisfies the authority floor, and verifies evidence sufficiency without disclosing confidential policy statements or source paths.
                </p>
              </div>

              {/* Public Inputs */}
              <div className="space-y-2 text-xs">
                <div className="font-bold text-[var(--text-muted)] uppercase tracking-wider text-[10px]">
                  Public Inputs (Safe for External Verification)
                </div>
                <div className="grid grid-cols-2 gap-2 text-[11px] font-mono">
                  <div className="p-2 rounded-lg border bg-[var(--ag-bg-control-subtle)]" style={{ borderColor: 'var(--ag-border-default)' }}>
                    <div className="text-[9px] uppercase text-[var(--text-muted)]">State Root</div>
                    <div className="truncate font-bold text-[var(--ag-text-link)]">{zkEnvelope.workspace_state_root}</div>
                  </div>
                  <div className="p-2 rounded-lg border bg-[var(--ag-bg-control-subtle)]" style={{ borderColor: 'var(--ag-border-default)' }}>
                    <div className="text-[9px] uppercase text-[var(--text-muted)]">Proof System</div>
                    <div className="font-bold">{zkEnvelope.proof_system}</div>
                  </div>
                  <div className="p-2 rounded-lg border bg-[var(--ag-bg-control-subtle)]" style={{ borderColor: 'var(--ag-border-default)' }}>
                    <div className="text-[9px] uppercase text-[var(--text-muted)]">Decision Type</div>
                    <div>{zkEnvelope.public_inputs?.decision_type || 'general_inquiry'}</div>
                  </div>
                  <div className="p-2 rounded-lg border bg-[var(--ag-bg-control-subtle)]" style={{ borderColor: 'var(--ag-border-default)' }}>
                    <div className="text-[9px] uppercase text-[var(--text-muted)]">Authority Floor</div>
                    <div>&gt;= {zkEnvelope.public_inputs?.required_authority_floor || 4}</div>
                  </div>
                </div>
              </div>

              {/* Action Buttons */}
              <div className="flex items-center justify-end gap-2 pt-2 border-t" style={{ borderColor: 'var(--ag-border-default)' }}>
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard.writeText(JSON.stringify(zkEnvelope, null, 2));
                    setZkCopied(true);
                    setTimeout(() => setZkCopied(false), 2000);
                  }}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-semibold hover:bg-[var(--ag-bg-selection)] transition cursor-pointer"
                  style={{ borderColor: 'var(--ag-border-default)' }}
                >
                  {zkCopied ? <Check className="w-3.5 h-3.5 text-[var(--ag-status-success-fg)]" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{zkCopied ? 'Copied JSON' : 'Copy Proof Envelope'}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setShowZkModal(false)}
                  className="px-4 py-1.5 rounded-lg text-xs font-semibold bg-[var(--ag-text-link)] text-white hover:opacity-90 transition cursor-pointer"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        )}
    </div>
  );
};
