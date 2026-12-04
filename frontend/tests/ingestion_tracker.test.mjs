/**
 * LORE Enterprise — Truthful Ingestion Tracker Frontend Tests
 * Runs with: node --test frontend/tests/ingestion_tracker.test.mjs
 *
 * Compiles the real TypeScript module `src/lib/ingestionTracker.ts` into a temp
 * CJS module via local TypeScript compiler API and verifies:
 * 1. Explicit separation of uploading_bytes, accepted, queued, processing stages,
 *    dispatch_failed, stalled detection helpers, ready, failed, and cancelled.
 * 2. Never marking HTTP 201 queued jobs as ready prematurely.
 * 3. Independent multi-document tracking & workspace-scoped localStorage persistence
 *    when closing/reopening the upload modal.
 */

import { describe, it, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const FRONTEND_DIR = path.resolve(__dirname, '..');

function loadRealTrackerModule() {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'lore-fe-test-'));
  const tscBin = path.join(FRONTEND_DIR, 'node_modules', 'typescript', 'bin', 'tsc');
  execFileSync(
    process.execPath,
    [
      tscBin,
      path.join(FRONTEND_DIR, 'src', 'lib', 'ingestionTracker.ts'),
      '--outDir',
      tmpDir,
      '--module',
      'commonjs',
      '--target',
      'ES2020',
      '--moduleResolution',
      'node',
      '--esModuleInterop',
      '--skipLibCheck',
    ],
    { cwd: FRONTEND_DIR, stdio: 'pipe' }
  );
  const compiledPath = path.join(tmpDir, 'lib', 'ingestionTracker.js');
  const altPath = path.join(tmpDir, 'ingestionTracker.js');
  const modPath = fs.existsSync(compiledPath) ? compiledPath : altPath;
  const require = createRequire(import.meta.url);
  return require(modPath);
}

const tracker = loadRealTrackerModule();

describe('ingestionTracker (Part A3 Frontend Truthfulness)', () => {
  beforeEach(() => {
    const store = new Map();
    globalThis.window = {};
    globalThis.localStorage = {
      getItem: (k) => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => {
        store.set(k, String(v));
      },
      removeItem: (k) => {
        store.delete(k);
      },
    };
  });

  it('distinguishes all required stages and never collapses queued/extracting into ready', () => {
    const keys = tracker.PIPELINE_STAGE_SEQUENCE.map((s) => s.key);
    for (const expected of [
      'uploading_bytes',
      'accepted',
      'queued',
      'inspection',
      'extraction',
      'normalization',
      'chunking',
      'embedding',
      'vector_indexing',
      'lexical_indexing',
      'quality_validation',
      'settlement',
      'ready',
    ]) {
      assert.ok(keys.includes(expected), `Missing stage key: ${expected}`);
    }

    assert.equal(tracker.resolveJobStageKey(null, 'uploading_bytes'), 'uploading_bytes');
    assert.equal(tracker.resolveJobStageKey(null, 'accepted'), 'accepted');

    assert.equal(
      tracker.resolveJobStageKey({ id: 'j1', status: 'queued', dispatch_status: 'dispatched' }),
      'queued'
    );
    assert.equal(
      tracker.resolveJobStageKey({ id: 'j1', status: 'queued', dispatch_status: 'dispatch_failed' }),
      'dispatch_failed'
    );
    assert.equal(
      tracker.resolveJobStageKey({ id: 'j1', status: 'indexing', progress_stage: 'vector_indexing' }),
      'vector_indexing'
    );
    assert.equal(tracker.resolveJobStageKey({ id: 'j1', status: 'failed' }), 'failed');
    assert.equal(tracker.resolveJobStageKey({ id: 'j1', status: 'cancelled' }), 'cancelled');
    assert.equal(tracker.resolveJobStageKey({ id: 'j1', status: 'ready' }), 'ready');
  });

  it('identifies active vs terminal statuses accurately so failed/stalled/cancelled never spin forever', () => {
    for (const active of ['queued', 'extracting', 'normalizing', 'chunking', 'embedding', 'indexing']) {
      assert.equal(tracker.isActiveJobStatus(active), true);
      assert.equal(tracker.isTerminalJobStatus(active), false);
    }
    for (const terminal of ['ready', 'failed', 'cancelled', 'needs_review', 'quarantined']) {
      assert.equal(tracker.isActiveJobStatus(terminal), false);
      assert.equal(tracker.isTerminalJobStatus(terminal), true);
    }
  });

  it('persists multiple independent document/job IDs per workspace across modal close/reopen', () => {
    const ws1 = 'ws-alpha';
    const ws2 = 'ws-beta';

    tracker.upsertTrackedUploads(ws1, [
      {
        id: 't1',
        workspaceId: ws1,
        filename: 'book1.pdf',
        title: 'Book 1',
        sizeBytes: 34416576,
        docId: 'doc-1',
        jobId: 'job-1',
        traceId: 'ing-111',
        acceptedAt: '2026-12-02T08:00:00Z',
        dispatchStatus: 'dispatched',
      },
      {
        id: 't2',
        workspaceId: ws1,
        filename: 'policy.docx',
        title: 'Policy',
        sizeBytes: 12000,
        docId: 'doc-2',
        jobId: 'job-2',
        traceId: 'ing-222',
        acceptedAt: '2026-12-02T08:00:01Z',
        dispatchStatus: 'dispatched',
      },
    ]);

    const loadedWs1 = tracker.loadTrackedUploads(ws1);
    assert.equal(loadedWs1.length, 2);
    assert.deepEqual(
      loadedWs1.map((r) => r.jobId),
      ['job-1', 'job-2']
    );
    assert.equal(tracker.loadTrackedUploads(ws2).length, 0);

    const remaining = tracker.removeTrackedUploadRecord(ws1, 'job-1');
    assert.equal(remaining.length, 1);
    assert.equal(remaining[0].jobId, 'job-2');
  });

  it('formats elapsed/heartbeat durations clearly', () => {
    assert.equal(tracker.formatDurationSeconds(null), '—');
    assert.equal(tracker.formatDurationSeconds(9), '9s');
    assert.equal(tracker.formatDurationSeconds(125), '2m 5s');
    assert.equal(tracker.formatDurationSeconds(3665), '1h 1m');
  });
});
