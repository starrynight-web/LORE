'use client';

import { useEffect, useId, useRef, useState } from 'react';
import {
  ArrowRight,
  Check,
  Copy,
  Moon,
  Sun,
} from 'lucide-react';
import {
  api,
  type ConnectStatusResponse,
  type EnterpriseOnboardingState,
  type EnterpriseReadiness,
  type GovernedResult,
  type IngestionJob,
  type Organization,
  type SourceDocument,
  type Workspace,
} from '@/lib/api';
import { useTheme } from '@/lib/theme';

const ORDER = ['welcome', 'grid', 'ingest', 'governance', 'connect'] as const;
type Step = (typeof ORDER)[number];

const PREVIEW = [
  { n: '1', title: 'Grid & Workspace', text: 'Confirm readiness and pick a workspace.' },
  { n: '2', title: 'Ingest & Govern', text: 'Upload a policy and review quarantine.' },
  { n: '3', title: 'Verify & Connect', text: 'Run a 9-layer Ask check and wire MCP.' },
];

const SAMPLE_POLICY = `# POL-WALK-01 Sample Governance Policy

Section 1 — Purpose
This sample policy seeds the governed knowledge grid during first-run setup.

Section 2 — Cloud procurement
Any cloud infrastructure commitment exceeding USD $25,000 annually requires dual sign-off from the VP of Finance and the CISO.

Section 3 — Evidence
A current SOC 2 Type II report is mandatory before vendor onboarding.
`;

const MCP_SNIPPET = `python backend/mcp_server.py
# Streamable HTTP:
python backend/mcp_server.py --transport http --port 8001`;

function startStep(initial: string): Step {
  if (
    initial === 'grid' ||
    initial === 'ingest' ||
    initial === 'governance' ||
    initial === 'connect' ||
    initial === 'welcome'
  ) {
    return initial;
  }
  return 'welcome';
}

function badgeTone(ok: boolean) {
  return ok
    ? { background: 'var(--ag-status-success-bg, var(--green-tint))', color: 'var(--ag-status-success-fg, var(--green-text))' }
    : { background: 'var(--ag-status-warning-bg, var(--orange-tint))', color: 'var(--ag-status-warning-fg, var(--orange-text))' };
}

export function EnterpriseWalkthrough({
  initial,
  currentWorkspace,
  currentOrg,
  workspaces,
  onWorkspaceCreated,
  onDone,
}: {
  initial: EnterpriseOnboardingState;
  currentWorkspace: Workspace | null;
  currentOrg: Organization | null;
  workspaces: Workspace[];
  onWorkspaceCreated: (ws: Workspace) => void;
  onDone: () => void;
}) {
  const titleId = useId();
  const panelRef = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const { theme, toggleTheme } = useTheme();
  const [step, setStep] = useState<Step>(startStep(String(initial.step)));
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [readiness, setReadiness] = useState<EnterpriseReadiness | null>(null);
  const [workspaceName, setWorkspaceName] = useState('Governance Workspace');
  const [ingestLabel, setIngestLabel] = useState('');
  const [ingestStage, setIngestStage] = useState('');
  const [reviewDocs, setReviewDocs] = useState<SourceDocument[]>([]);
  const [askResult, setAskResult] = useState<GovernedResult | null>(null);
  const [connectTab, setConnectTab] = useState<'mcp' | 'lore'>('mcp');
  const [connectStatus, setConnectStatus] = useState<ConnectStatusResponse | null>(null);
  const [copied, setCopied] = useState(false);

  const index = Math.max(0, ORDER.indexOf(step));
  const previous = index > 0 ? ORDER[index - 1] : null;
  const workspaceId = currentWorkspace?.id || workspaces[0]?.id || '';
  const isDark = theme === 'dark';

  useEffect(() => {
    const node = panelRef.current;
    const focusable = node?.querySelector<HTMLElement>('button, input, textarea, select, [href]');
    focusable?.focus();
  }, [step]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key !== 'Tab' || !panelRef.current) return;
      const items = [
        ...panelRef.current.querySelectorAll<HTMLElement>(
          "button, input, textarea, select, a[href], [tabindex='0']"
        ),
      ].filter((item) => !item.hasAttribute('disabled'));
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    document.addEventListener('keydown', onKey, true);
    return () => document.removeEventListener('keydown', onKey, true);
  }, []);

  useEffect(() => {
    if (step !== 'grid') return;
    api.getReadiness().then(setReadiness).catch((exc: Error) => setError(exc.message));
  }, [step]);

  useEffect(() => {
    if (step !== 'governance' || !workspaceId) return;
    api.getReviewQueue(workspaceId).then(setReviewDocs).catch((exc: Error) => setError(exc.message));
  }, [step, workspaceId]);

  useEffect(() => {
    if (step !== 'connect') return;
    api.getConnectStatus(workspaceId || undefined).then(setConnectStatus).catch(() => undefined);
  }, [step, workspaceId]);

  async function persist(next: Step | 'done', completed = false) {
    await api.saveOnboarding({
      step: completed ? 'done' : next,
      completed,
    });
    if (completed) onDone();
    else if (next !== 'done') setStep(next);
  }

  async function go(next: Step) {
    setError('');
    setBusy(true);
    try {
      await persist(next);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : 'That step could not be saved.');
    } finally {
      setBusy(false);
    }
  }

  async function createWorkspace() {
    if (!currentOrg) {
      setError('Sign in to an organization before creating a workspace.');
      return;
    }
    setError('');
    setBusy(true);
    try {
      const created = await api.createWorkspace({
        organization: currentOrg.id,
        name: workspaceName.trim() || 'Governance Workspace',
      });
      onWorkspaceCreated(created);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : 'The workspace could not be created.');
    } finally {
      setBusy(false);
    }
  }

  async function pollJob(jobId: string) {
    for (let attempt = 0; attempt < 12; attempt += 1) {
      const job = await api.getJob(jobId).catch(() => null as IngestionJob | null);
      if (job) {
        setIngestStage(job.current_stage || job.status);
        if (['ready', 'completed', 'needs_review', 'failed', 'quarantined'].includes(job.status)) {
          return job;
        }
      } else if (workspaceId) {
        const jobs = await api.getJobs(workspaceId);
        const match = jobs.find((row: IngestionJob) => row.id === jobId) || jobs[0];
        if (match) {
          setIngestStage(match.current_stage || match.status);
          if (['ready', 'completed', 'needs_review', 'failed', 'quarantined'].includes(match.status)) {
            return match;
          }
        }
      }
      await new Promise((resolve) => window.setTimeout(resolve, 700));
    }
    return null;
  }

  async function ingestFile(file: File) {
    if (!workspaceId) {
      setError('Create or select a workspace before ingesting a document.');
      return;
    }
    setError('');
    setBusy(true);
    setIngestLabel(file.name);
    setIngestStage('queued');
    try {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('workspace', workspaceId);
      formData.append('authority_level', '7');
      formData.append('description', 'Uploaded during the Enterprise setup walkthrough.');
      const result = await api.uploadDocument(formData);
      const jobId = result.job_id || result.job_ids?.[0];
      if (jobId) await pollJob(jobId);
      setIngestStage((current) => current || 'accepted');
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : 'The document could not be ingested.');
    } finally {
      setBusy(false);
    }
  }

  async function loadSamplePolicy() {
    const file = new File([SAMPLE_POLICY], 'POL-WALK-01-sample-policy.md', { type: 'text/markdown' });
    await ingestFile(file);
  }

  async function approveDoc(id: string) {
    setError('');
    setBusy(true);
    try {
      await api.approveDocument(id);
      if (workspaceId) setReviewDocs(await api.getReviewQueue(workspaceId));
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : 'The document could not be approved.');
    } finally {
      setBusy(false);
    }
  }

  async function runAskCheck() {
    if (!workspaceId) {
      setError('Select a workspace before running the Ask check.');
      return;
    }
    setError('');
    setBusy(true);
    try {
      const result = await api.governedQuery(
        workspaceId,
        'Who must approve cloud procurement above $25,000?'
      );
      setAskResult(result);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : 'The governed Ask check failed.');
    } finally {
      setBusy(false);
    }
  }

  async function enrollConnect() {
    setError('');
    setBusy(true);
    try {
      await api.enrollConnect({ workspace_id: workspaceId || undefined });
      setConnectStatus(await api.getConnectStatus(workspaceId || undefined));
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : 'LORE Connect enrollment failed.');
    } finally {
      setBusy(false);
    }
  }

  const deps = readiness?.dependencies || {};
  const checks = [
    { label: 'Database', value: deps.postgresql_database || readiness?.status || 'unknown' },
    { label: 'Qdrant', value: deps.qdrant_vector_store || 'unknown' },
    { label: 'Embeddings', value: deps.embedding_service || 'unknown' },
    { label: 'Tesseract OCR', value: deps.tesseract_ocr || 'unknown' },
  ];

  const stepContent = (
    <>
      {error ? (
        <p className="rounded-xl px-3 py-2 text-[13px]" style={{ background: 'var(--red-tint)', color: 'var(--red-text)' }}>
          {error}
        </p>
      ) : null}

      {step === 'grid' ? (
        <div className="flex flex-col gap-4">
          <div>
            <h2 id={titleId} className="text-xl font-semibold tracking-[-0.02em]">Confirm the knowledge grid</h2>
            <p className="mt-1 text-[13px] leading-5 text-[var(--text-muted)]">
              Readiness covers the database, vector store, embeddings, and OCR before you ingest policy.
            </p>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            {checks.map((item) => {
              const ok = /connected|available|ready|healthy/i.test(item.value);
              return (
                <div key={item.label} className="rounded-xl border px-3 py-2" style={{ borderColor: 'var(--ag-border-default)' }}>
                  <div className="text-[12px] text-[var(--text-muted)]">{item.label}</div>
                  <span className="mt-1 inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold" style={badgeTone(ok)}>
                    {item.value}
                  </span>
                </div>
              );
            })}
          </div>
          {workspaces.length > 0 ? (
            <p className="text-[13px] text-[var(--text-secondary)]">
              Active workspace: <strong>{currentWorkspace?.name || workspaces[0].name}</strong>
            </p>
          ) : (
            <div className="flex flex-col gap-2">
              <label className="text-[13px] font-medium">Create a workspace</label>
              <input
                className="h-10 rounded-xl border px-3"
                style={{ borderColor: 'var(--ag-border-control)', background: 'var(--ag-bg-surface)' }}
                value={workspaceName}
                onChange={(event) => setWorkspaceName(event.target.value)}
              />
              <button
                type="button"
                disabled={busy}
                onClick={() => void createWorkspace()}
                className="h-10 rounded-full text-[13px] font-medium"
                style={{ background: 'var(--ag-bg-cta-primary)', color: 'var(--ag-text-on-cta)' }}
              >
                Create workspace
              </button>
            </div>
          )}
        </div>
      ) : null}

      {step === 'ingest' ? (
        <div className="flex flex-col gap-4">
          <div>
            <h2 id={titleId} className="text-xl font-semibold tracking-[-0.02em]">Ingest the first policy</h2>
            <p className="mt-1 text-[13px] leading-5 text-[var(--text-muted)]">
              Upload a PDF or Markdown file, or load the sample policy. Ingestion stays quarantined until review.
            </p>
          </div>
          <input
            ref={fileRef}
            type="file"
            accept=".pdf,.md,.txt,text/markdown,application/pdf"
            className="sr-only"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void ingestFile(file);
              event.target.value = '';
            }}
          />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => fileRef.current?.click()}
              className="rounded-full border px-4 py-2 text-[13px]"
              style={{ borderColor: 'var(--ag-border-control)' }}
            >
              Upload file
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void loadSamplePolicy()}
              className="rounded-full px-4 py-2 text-[13px] font-medium"
              style={{ background: 'var(--ag-bg-cta-primary)', color: 'var(--ag-text-on-cta)' }}
            >
              Load sample policy
            </button>
          </div>
          {ingestLabel ? (
            <div className="rounded-xl border px-3 py-3 text-[13px]" style={{ borderColor: 'var(--ag-border-default)' }}>
              <div className="font-medium">{ingestLabel}</div>
              <div className="mt-1 text-[12px] text-[var(--text-muted)]">
                Pipeline: {ingestStage || (busy ? 'working…' : 'idle')}
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      {step === 'governance' ? (
        <div className="flex flex-col gap-4">
          <div>
            <h2 id={titleId} className="text-xl font-semibold tracking-[-0.02em]">Review and verify governance</h2>
            <p className="mt-1 text-[13px] leading-5 text-[var(--text-muted)]">
              Approve quarantined documents, then run a 9-layer Ask check against the workspace.
            </p>
          </div>
          {reviewDocs.length === 0 ? (
            <p className="text-[13px] text-[var(--text-muted)]">No documents are waiting in the review queue.</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {reviewDocs.map((doc) => (
                <li key={doc.id} className="flex items-center justify-between gap-3 rounded-xl border px-3 py-2" style={{ borderColor: 'var(--ag-border-default)' }}>
                  <div className="min-w-0">
                    <div className="truncate text-[13px] font-medium">{doc.title}</div>
                    <div className="text-[12px] text-[var(--text-muted)]">{doc.status}</div>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void approveDoc(doc.id)}
                    className="rounded-full px-3 py-1 text-[12px] font-medium"
                    style={{ background: 'var(--ag-bg-cta-primary)', color: 'var(--ag-text-on-cta)' }}
                  >
                    Approve
                  </button>
                </li>
              ))}
            </ul>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={() => void runAskCheck()}
            className="h-10 rounded-full text-[13px] font-medium"
            style={{ background: 'var(--ag-bg-cta-primary)', color: 'var(--ag-text-on-cta)' }}
          >
            {busy ? 'Running 9-layer check…' : 'Run 9-layer Ask check'}
          </button>
          {askResult ? (
            <div className="rounded-xl border px-3 py-3 text-[13px]" style={{ borderColor: 'var(--ag-border-default)' }}>
              <div className="flex flex-wrap gap-2">
                <span className="rounded-full px-2 py-0.5 text-[11px] font-semibold" style={badgeTone(askResult.state === 'supported' || askResult.state === 'qualified')}>
                  {askResult.state}
                </span>
                <span className="text-[12px] text-[var(--text-muted)]">{askResult.directive}</span>
              </div>
              <p className="mt-2 text-[12px] text-[var(--text-secondary)]">{askResult.answer}</p>
              <p className="mt-2 font-mono text-[11px] text-[var(--ag-text-code)]">
                Rank {askResult.citations?.[0]?.authority_level ?? '—'} · {askResult.trace_id}
              </p>
            </div>
          ) : null}
        </div>
      ) : null}

      {step === 'connect' ? (
        <div className="flex flex-col gap-4">
          <div>
            <h2 id={titleId} className="text-xl font-semibold tracking-[-0.02em]">Connect IDE and remote MCP</h2>
            <p className="mt-1 text-[13px] leading-5 text-[var(--text-muted)]">
              Wire local stdio/HTTP MCP, or enroll LORE Connect for remote clients.
            </p>
          </div>
          <div className="inline-flex w-fit rounded-lg border p-0.5" style={{ borderColor: 'var(--ag-border-subtle)' }}>
            <button
              type="button"
              onClick={() => setConnectTab('mcp')}
              className="rounded-md px-3 py-1 text-[12px] font-medium"
              style={{
                background: connectTab === 'mcp' ? 'var(--ag-bg-surface)' : 'transparent',
              }}
            >
              Local IDE MCP
            </button>
            <button
              type="button"
              onClick={() => setConnectTab('lore')}
              className="rounded-md px-3 py-1 text-[12px] font-medium"
              style={{
                background: connectTab === 'lore' ? 'var(--ag-bg-surface)' : 'transparent',
              }}
            >
              LORE Connect
            </button>
          </div>
          {connectTab === 'mcp' ? (
            <div className="rounded-xl border px-3 py-3" style={{ borderColor: 'var(--ag-border-default)' }}>
              <div className="mb-2 flex items-center justify-between">
                <span className="text-[12px] font-semibold">mcp_server.py</span>
                <button
                  type="button"
                  className="inline-flex items-center gap-1 text-[12px]"
                  onClick={() => {
                    navigator.clipboard.writeText(MCP_SNIPPET).then(() => {
                      setCopied(true);
                      window.setTimeout(() => setCopied(false), 1600);
                    });
                  }}
                >
                  {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
                  {copied ? 'Copied' : 'Copy'}
                </button>
              </div>
              <pre className="overflow-x-auto rounded-lg bg-[var(--ag-bg-code)] p-2 font-mono text-[11px]">{MCP_SNIPPET}</pre>
            </div>
          ) : (
            <div className="rounded-xl border px-3 py-3" style={{ borderColor: 'var(--ag-border-default)' }}>
              <div className="text-[13px] font-medium">Status: {connectStatus?.status || 'unknown'}</div>
              <p className="mt-1 text-[12px] text-[var(--text-muted)]">
                {connectStatus?.public_mcp_url || 'Enroll to publish a remote MCP endpoint.'}
              </p>
              <button
                type="button"
                disabled={busy}
                onClick={() => void enrollConnect()}
                className="mt-3 rounded-full px-4 py-2 text-[13px] font-medium"
                style={{ background: 'var(--ag-bg-cta-primary)', color: 'var(--ag-text-on-cta)' }}
              >
                Enroll LORE Connect
              </button>
            </div>
          )}
        </div>
      ) : null}
    </>
  );

  const nextAfterSkip: Record<Step, Step | 'done'> = {
    welcome: 'grid',
    grid: 'ingest',
    ingest: 'governance',
    governance: 'connect',
    connect: 'done',
  };

  return (
    <div
      ref={panelRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      className="fixed inset-0 z-50 flex flex-col overflow-hidden bg-[var(--ag-bg-shell)] text-[var(--ag-text-primary)]"
    >
      <div aria-hidden="true" className="lore-horizon-rise pointer-events-none absolute inset-x-0 bottom-0 h-[72vh] origin-bottom">
        <div
          className="absolute inset-0 dark:hidden"
          style={{
            background:
              'radial-gradient(ellipse 90% 68% at 52% 106%, rgba(124, 111, 214, 0.46) 0%, rgba(165, 155, 243, 0.24) 42%, transparent 74%), radial-gradient(ellipse 68% 52% at 14% 108%, rgba(143, 188, 143, 0.4) 0%, transparent 66%), radial-gradient(ellipse 62% 48% at 88% 106%, rgba(165, 155, 243, 0.34) 0%, transparent 66%)',
          }}
        />
        <div
          className="absolute inset-0 hidden dark:block"
          style={{
            background:
              'radial-gradient(ellipse 90% 68% at 52% 106%, rgba(124, 108, 210, 0.48) 0%, rgba(95, 82, 196, 0.22) 42%, transparent 74%), radial-gradient(ellipse 68% 52% at 14% 108%, rgba(95, 143, 106, 0.34) 0%, transparent 66%), radial-gradient(ellipse 62% 48% at 88% 106%, rgba(180, 170, 247, 0.26) 0%, transparent 66%)',
          }}
        />
        <div className="lore-welcome-dots absolute inset-0" />
      </div>

      <header className="relative z-20 flex shrink-0 items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
        <div className="flex items-center gap-2">
          <span className="grid size-6 place-items-center rounded-md text-[11px] font-bold text-white" style={{ backgroundColor: '#5f52c4' }}>
            L
          </span>
          <span className="text-[13px] font-semibold tracking-tight">LORE Enterprise</span>
        </div>
        {step !== 'welcome' ? (
          <div className="hidden flex-wrap items-center justify-center gap-1.5 sm:flex">
            {ORDER.map((item, idx) => {
              const active = item === step;
              const done = idx < index;
              const label =
                item === 'welcome'
                  ? 'Welcome'
                  : item === 'grid'
                    ? '1. Grid'
                    : item === 'ingest'
                      ? '2. Ingest'
                      : item === 'governance'
                        ? '3. Govern'
                        : '4. Connect';
              return (
                <span
                  key={item}
                  className={
                    active
                      ? 'rounded-full bg-[var(--ag-bg-cta-primary)] px-3 py-1 text-[11px] font-semibold text-[var(--ag-text-on-cta)]'
                      : done
                        ? 'rounded-full px-3 py-1 text-[11px] font-semibold'
                        : 'rounded-full bg-[var(--ag-bg-surface)] px-3 py-1 text-[11px] font-medium text-[var(--ag-text-muted)]'
                  }
                  style={done ? badgeTone(true) : undefined}
                >
                  {label}
                </span>
              );
            })}
          </div>
        ) : null}
        <button
          type="button"
          onClick={() => toggleTheme()}
          title={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
          aria-label={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
          className="grid size-9 shrink-0 place-items-center rounded-full border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)]"
        >
          {isDark ? <Sun className="size-4" /> : <Moon className="size-4" />}
        </button>
      </header>

      <div className="relative z-10 flex min-h-0 flex-1 flex-col items-center overflow-y-auto px-4 pb-6 sm:px-6">
        {step === 'welcome' ? (
          <div className="my-auto flex w-full max-w-xl flex-col items-center py-6 text-center">
            <div className="lore-rise-in mb-5 grid size-14 place-items-center rounded-2xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)]">
              <span className="grid size-9 place-items-center rounded-lg text-sm font-bold text-white" style={{ backgroundColor: '#5f52c4' }}>
                L
              </span>
            </div>
            <h1 id={titleId} className="lore-rise-in text-[30px] leading-[1.15] font-semibold tracking-[-0.03em] sm:text-[34px]">
              Welcome to LORE Enterprise
            </h1>
            <p className="lore-rise-in mt-2.5 max-w-md text-[14px] leading-6 text-[var(--ag-text-secondary)]">
              Confirm the governed grid, ingest a policy, verify 9-layer Ask, and connect MCP.
            </p>
            {error ? <p className="mt-3 text-[13px]" style={{ color: 'var(--red-text)' }}>{error}</p> : null}
            <div className="lore-rise-in mt-7 flex w-full max-w-[380px] flex-col gap-2.5 rounded-[20px] border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4">
              <button
                type="button"
                disabled={busy}
                onClick={() => void go('grid')}
                className="flex h-10 w-full items-center justify-center gap-2 rounded-full bg-[var(--ag-bg-cta-primary)] px-4 text-[13.5px] font-medium text-[var(--ag-text-on-cta)]"
              >
                <span>Get started</span>
                <ArrowRight className="size-3.5" />
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  setBusy(true);
                  persist('done', true)
                    .catch((exc: Error) => setError(exc.message))
                    .finally(() => setBusy(false));
                }}
                className="flex h-10 w-full items-center justify-center rounded-full border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] px-4 text-[13px] font-medium"
              >
                Skip setup for now
              </button>
            </div>
            <ol className="lore-rise-in mt-6 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-[12px] text-[var(--ag-text-muted)]">
              {PREVIEW.map((item) => (
                <li key={item.n} className="inline-flex items-center gap-1.5">
                  <span className="grid size-4 place-items-center rounded-full bg-[var(--ag-bg-code)] text-[10px] font-semibold text-[var(--ag-text-code)]">
                    {item.n}
                  </span>
                  <span>{item.title}</span>
                </li>
              ))}
            </ol>
          </div>
        ) : (
          <div className="lore-rise-in my-auto flex max-h-full w-full max-w-2xl flex-col overflow-hidden rounded-[24px] border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)]">
            <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-6 py-5">{stepContent}</div>
            <div className="flex flex-wrap items-center justify-between gap-2 border-t px-6 py-4" style={{ borderColor: 'var(--ag-border-subtle)' }}>
              <div>
                {previous ? (
                  <button type="button" disabled={busy} onClick={() => void go(previous)} className="rounded-full px-3 py-1.5 text-[13px]">
                    Back
                  </button>
                ) : null}
              </div>
              <div className="flex flex-wrap items-center justify-end gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    const next = nextAfterSkip[step];
                    if (next === 'done') {
                      setBusy(true);
                      persist('done', true)
                        .catch((exc: Error) => setError(exc.message))
                        .finally(() => setBusy(false));
                    } else {
                      void go(next);
                    }
                  }}
                  className="rounded-full border px-3 py-1.5 text-[13px]"
                  style={{ borderColor: 'var(--ag-border-control)' }}
                >
                  Skip for now
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    if (step === 'connect') {
                      setBusy(true);
                      persist('done', true)
                        .catch((exc: Error) => setError(exc.message))
                        .finally(() => setBusy(false));
                      return;
                    }
                    void go(nextAfterSkip[step] as Step);
                  }}
                  className="rounded-full px-4 py-1.5 text-[13px] font-medium"
                  style={{ background: 'var(--ag-bg-cta-primary)', color: 'var(--ag-text-on-cta)' }}
                >
                  {step === 'connect' ? 'Finish & open console' : 'Continue'}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
