import { IngestionJob } from './api';

export const ACTIVE_INGESTION_STATUSES = new Set([
  'queued',
  'extracting',
  'normalizing',
  'chunking',
  'embedding',
  'indexing',
]);

export const TERMINAL_INGESTION_STATUSES = new Set([
  'ready',
  'failed',
  'cancelled',
  'needs_review',
  'quarantined',
]);

export const PIPELINE_STAGE_SEQUENCE: Array<{ key: string; label: string }> = [
  { key: 'uploading_bytes', label: 'Uploading bytes' },
  { key: 'accepted', label: 'File accepted' },
  { key: 'queued', label: 'Queued' },
  { key: 'inspection', label: 'Inspection' },
  { key: 'extraction', label: 'Extraction / OCR' },
  { key: 'normalization', label: 'Normalization' },
  { key: 'chunking', label: 'Chunking' },
  { key: 'embedding', label: 'Embedding' },
  { key: 'vector_indexing', label: 'Vector indexing' },
  { key: 'lexical_indexing', label: 'Lexical indexing' },
  { key: 'quality_validation', label: 'Quality validation' },
  { key: 'settlement', label: 'Settlement' },
  { key: 'ready', label: 'Ready' },
];

export interface TrackedUploadRecord {
  id: string;
  workspaceId: string;
  filename: string;
  title: string;
  sizeBytes: number;
  docId: string;
  jobId: string;
  traceId?: string;
  acceptedAt: string;
  dispatchStatus?: string;
  dispatchError?: string;
}

export function isActiveJobStatus(status?: string | null): boolean {
  return Boolean(status && ACTIVE_INGESTION_STATUSES.has(status));
}

export function isTerminalJobStatus(status?: string | null): boolean {
  return Boolean(status && TERMINAL_INGESTION_STATUSES.has(status));
}

export function resolveJobStageKey(job?: IngestionJob | null, localState?: string): string {
  if (localState === 'uploading_bytes' || localState === 'accepted') {
    return localState;
  }
  if (!job) return localState || 'queued';
  if (job.status === 'ready' || job.status === 'failed' || job.status === 'cancelled' || job.status === 'needs_review' || job.status === 'quarantined') {
    return job.status;
  }
  if (job.progress_stage) {
    return job.progress_stage;
  }
  if (job.status === 'queued') {
    return job.dispatch_status === 'dispatch_failed' ? 'dispatch_failed' : 'queued';
  }
  return job.current_stage || job.status || 'queued';
}

export function getStageDisplayLabel(stageKey: string): string {
  const labels: Record<string, string> = {
    pending: 'Pending upload',
    uploading_bytes: 'Uploading bytes',
    accepted: 'File accepted',
    queued: 'Queued for worker',
    dispatch_failed: 'Queue dispatch failed',
    inspection: 'Inspection & security screen',
    extraction: 'Extraction / OCR',
    normalization: 'Normalization & dedup',
    chunking: 'Chunking',
    embedding: 'Embedding',
    vector_indexing: 'Vector indexing',
    lexical_indexing: 'Lexical indexing',
    indexing: 'Indexing',
    quality_validation: 'Quality validation',
    settlement: 'Settlement & smoke test',
    completed: 'Ready',
    ready: 'Ready',
    failed: 'Failed',
    cancelled: 'Cancelled',
    needs_review: 'Needs review',
    quarantined: 'Quarantined',
  };
  return labels[stageKey] || stageKey.replace(/_/g, ' ');
}

export function formatDurationSeconds(sec?: number | null): string {
  if (sec === undefined || sec === null || Number.isNaN(sec)) return '—';
  const s = Math.max(0, Math.floor(sec));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  const rem = s % 60;
  if (m < 60) return `${m}m ${rem}s`;
  const h = Math.floor(m / 60);
  return `${h}h ${m % 60}m`;
}

const storageKey = (workspaceId: string) => `lore_tracked_uploads_${workspaceId}`;

export function loadTrackedUploads(workspaceId: string): TrackedUploadRecord[] {
  if (typeof window === 'undefined' || !workspaceId) return [];
  try {
    const raw = localStorage.getItem(storageKey(workspaceId));
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveTrackedUploads(workspaceId: string, records: TrackedUploadRecord[]): void {
  if (typeof window === 'undefined' || !workspaceId) return;
  try {
    // Keep the most recent 40 tracked jobs per workspace
    localStorage.setItem(storageKey(workspaceId), JSON.stringify(records.slice(0, 40)));
  } catch {
    // ignore quota errors
  }
}

export function upsertTrackedUploads(workspaceId: string, incoming: TrackedUploadRecord[]): TrackedUploadRecord[] {
  const existing = loadTrackedUploads(workspaceId);
  const byJobId = new Map<string, TrackedUploadRecord>();
  for (const rec of incoming) {
    byJobId.set(rec.jobId || rec.docId || rec.id, rec);
  }
  for (const rec of existing) {
    const k = rec.jobId || rec.docId || rec.id;
    if (!byJobId.has(k)) {
      byJobId.set(k, rec);
    }
  }
  const merged = Array.from(byJobId.values()).slice(0, 40);
  saveTrackedUploads(workspaceId, merged);
  return merged;
}

export function removeTrackedUploadRecord(workspaceId: string, jobOrId: string): TrackedUploadRecord[] {
  const existing = loadTrackedUploads(workspaceId);
  const filtered = existing.filter((r) => r.jobId !== jobOrId && r.id !== jobOrId);
  saveTrackedUploads(workspaceId, filtered);
  return filtered;
}
