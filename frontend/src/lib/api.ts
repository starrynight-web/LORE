const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';

export interface User {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
}

export interface Organization {
  id: string;
  name: string;
  slug: string;
  description: string;
  role: string;
}

export interface Workspace {
  id: string;
  organization: string;
  organization_name: string;
  name: string;
  slug: string;
  description: string;
  is_default: boolean;
  role: string;
}

export interface Collection {
  id: string;
  workspace: string;
  name: string;
  description: string;
  color: string;
  icon: string;
  document_count: number;
}

export interface BoundingBox {
  word: string;
  confidence: number;
  x: number;
  y: number;
  w: number;
  h: number;
  normalized_box: [number, number, number, number]; // [ymin, xmin, ymax, xmax] 0-1000
}

export interface DocumentPage {
  id: string;
  page_number: number;
  text: string;
  confidence: number;
  words_count: number;
  width: number;
  height: number;
  extraction_type: string;
  engine: string;
  engine_version: string;
  is_repaired: boolean;
  bounding_boxes: BoundingBox[];
}

export interface SourceDocument {
  id: string;
  organization: string;
  workspace: string;
  workspace_name: string;
  collection: string | null;
  collection_name: string | null;
  owner_username: string;
  title: string;
  description: string;
  original_filename: string;
  mime_type: string;
  file_size: number;
  file_hash: string;
  file_obj: string;
  document_type: string;
  status: string;
  authority_level: number;
  ocr_confidence: number;
  page_count: number;
  pages?: DocumentPage[];
  created_at: string;
  updated_at: string;
}

export interface PipelineRun {
  id: string;
  stage: 'run_1_ingestion' | 'run_2_quality' | 'run_3_retrieval' | 'run_4_decision' | string;
  status: 'pending' | 'running' | 'passed' | 'failed' | 'skipped' | 'blocked' | 'needs_review' | string;
  attempt_count: number;
  started_at: string | null;
  completed_at: string | null;
  diagnostics: Record<string, any>;
  error_message: string;
  created_at: string;
  updated_at: string;
}

export interface RetrievalConfiguration {
  id: string;
  name: string;
  version: number;
  description: string;
  is_active: boolean;
  limit: number;
  rrf_k: number;
  min_relevance_threshold: number;
  context_budget_tokens: number;
  enable_graph_expansion: boolean;
  graph_max_depth: number;
  graph_max_nodes: number;
  created_at: string;
  updated_at: string;
}

export interface RetrievalMetrics {
  total_cases: number;
  passed_cases: number;
  precision_k: number;
  recall_k: number;
  mrr: number;
  ndcg_k: number;
  correct_source_rate: number;
  evidence_coverage: number;
  citation_source_accuracy: number;
  avg_latency_ms: number;
  leakage_rate: number;
  failure_rate: number;
  category_breakdown?: Record<string, any>;
}

export interface RetrievalOptimizationRun {
  id: string;
  workspace: string;
  document?: string;
  status: string;
  decision: string;
  decision_reason: string;
  eval_cases_count: number;
  baseline_metrics: RetrievalMetrics;
  candidate_metrics: RetrievalMetrics;
  category_breakdown: Record<string, any>;
  is_promoted: boolean;
  promoted_at: string | null;
  proposed_config?: RetrievalConfiguration;
  rollback_config?: RetrievalConfiguration;
  created_at: string;
}

export interface EndToEndEvaluationRun {
  id: string;
  workspace: string;
  workspace_name?: string;
  document?: string | null;
  document_title?: string;
  job?: string | null;
  retrieval_config?: string | null;
  baseline_run?: string | null;
  evaluation_dataset_version: string;
  embedding_model_identity: string;
  vector_index_identity: string;
  app_version: string;
  status: string;
  decision: 'PASS' | 'PASS_WITH_LIMITATIONS' | 'IMPROVEMENT_DEMONSTRATED' | 'NO_CHANGE_JUSTIFIED' | 'REGRESSION_DETECTED' | 'BLOCKED' | 'FAILED' | string;
  decision_reason: string;
  is_approved_for_promotion: boolean;
  is_active_baseline: boolean;
  promoted_at?: string | null;
  eval_cases_total: number;
  eval_cases_passed: number;
  eval_cases_unverified: number;
  retrieval_metrics: Record<string, any>;
  answer_metrics: Record<string, any>;
  governance_metrics: Record<string, any>;
  category_metrics: Record<string, any>;
  baseline_comparison: Record<string, any>;
  regressions_detected: Array<{
    metric: string;
    baseline: number;
    candidate: number;
    max_allowed_regression: number;
    regression: number;
  }>;
  proposed_actions: string[];
  duration_ms: number;
  started_at: string;
  completed_at?: string | null;
  created_at: string;
}

export interface EvaluationFailureRecord {
  id: string;
  case_id: string;
  query: string;
  category: string;
  root_cause_group: 'extraction' | 'chunking' | 'metadata' | 'retrieval' | 'governance' | 'generation' | 'unverified_ground_truth' | string;
  failure_detail: string;
  expected_behavior: Record<string, any>;
  actual_behavior: Record<string, any>;
  proposed_remedy: string;
  created_at: string;
}

export interface IngestionJob {
  id: string;
  batch?: string | null;
  document: string;
  document_title: string;
  document_type: string;
  document_status?: string;
  original_filename?: string;
  file_size?: number;
  ocr_confidence: number;
  status: string;
  current_stage: string;
  progress_stage?: string;
  workload_class?: string;
  queue_name?: string;
  worker_id?: string;
  heartbeat_at?: string | null;
  heartbeat_age_seconds?: number | null;
  is_stalled?: boolean;
  elapsed_seconds?: number;
  trace_id?: string;
  dispatch_status?: string;
  processed_pages?: number;
  total_pages?: number;
  is_cancellation_requested?: boolean;
  cancelled_at?: string | null;
  stage_timings: Record<string, any>;
  pipeline_summary?: Record<string, any>;
  pipeline_runs?: PipelineRun[];
  error_message: string;
  error_category: string;
  attempt_count: number;
  max_retries: number;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ZipImportEntry {
  id: string;
  entry_path: string;
  sanitized_filename: string;
  file_size: number;
  compressed_size: number;
  file_hash: string;
  mime_type: string;
  document_type: string;
  is_supported: boolean;
  is_nested_archive: boolean;
  is_private?: boolean;
  skip_reason: string;
  status: 'pending' | 'imported' | 'failed' | 'skipped' | 'cancelled';
  document_id: string | null;
  ingestion_job_id: string | null;
  error_message: string;
  created_at: string;
  updated_at: string;
}

export interface ZipImportJob {
  id: string;
  organization: string;
  workspace: string;
  workspace_name: string;
  collection: string | null;
  collection_name: string | null;
  owner: number | null;
  owner_username: string;
  archive_filename: string;
  archive_size: number;
  archive_hash: string;
  is_slack_export?: boolean;
  status: 'pending' | 'previewed' | 'processing' | 'completed' | 'partial_success' | 'failed' | 'cancelled';
  total_entries: number;
  supported_entries: number;
  unsupported_entries: number;
  success_count: number;
  failed_count: number;
  skipped_count: number;
  authority_level: number;
  description: string;
  error_message: string;
  entries: ZipImportEntry[];
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface EmailAccountConnection {
  id: string;
  organization: string;
  workspace: string;
  workspace_name: string;
  user: number;
  user_username: string;
  provider: 'gmail' | 'outlook';
  email_address: string;
  account_name: string;
  status: 'connected' | 'syncing' | 'error' | 'disconnected';
  scopes: string[];
  last_sync_at: string | null;
  last_sync_status: string;
  last_error: string;
  total_messages_synced: number;
  created_at: string;
  updated_at: string;
}

export interface EmailSyncJob {
  id: string;
  connection: string;
  workspace: string;
  status: 'queued' | 'running' | 'completed' | 'partial_success' | 'failed' | 'cancelled';
  messages_detected: number;
  messages_imported: number;
  attachments_imported: number;
  errors: string[];
  duration_ms: number;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface Citation {
  citation_id?: string;
  document_id: string;
  document_title: string;
  document_version?: number;
  page_number?: number | null;
  section?: string | null;
  heading_path?: string;
  heading?: string;
  snippet?: string;
  passage?: string;
  shortest_passage?: string;
  authority_level: number;
  document_status?: 'approved' | 'draft' | 'archived' | 'superseded' | 'future-effective' | 'unknown';
  effective_date?: string | null;
  supersession_details?: string | null;
  applicability_explanation?: string;
  evidence_type?: 'direct' | 'inference' | 'contextual';
  limitation?: string | null;
  supported_claim?: string | null;
  claim_supported?: string | null;
  score?: number;
  graph_expanded?: boolean;
  graph_depth?: number;
  traversed_relationship?: string;
  edge_provenance?: string;
  graph_path?: any[];
}

export interface ScopedExceptionResult {
  id?: string;
  name: string;
  rule_code: string;
  scope_type: string;
  scope_value: string;
  action: string;
  override_state?: string;
  justification: string;
  approved_by?: string;
}

export interface LayerBreakdown {
  l7_permission: {
    status: 'passed' | 'denied';
    denials: string[];
  };
  l1_decision_intelligence: {
    decision_type: string;
    escalation: string;
    risk: string;
  };
  l6_authority: {
    conflicts_count: number;
    unresolved_tie: boolean;
  };
  l5_temporal: {
    stale_data: boolean;
    temporal_notes: string[];
  };
  l4_exceptions: {
    applied_count: number;
    exceptions: ScopedExceptionResult[];
  };
  l3_sufficiency: {
    is_sufficient: boolean;
    missing_count: number;
  };
  l2_answer_state: {
    final_state: string;
    directive: string;
  };
  l0_observability: {
    trace_id: string;
    timings_ms: Record<string, number>;
  };
}

export interface GovernanceLayerDef {
  layer: string;
  name: string;
  decides: string;
  status: string;
  mechanism: string;
  capabilities?: string[];
  catalog?: Record<string, any>;
  precedence_ladder?: Array<{ state: string; directive: string; precedence: number }>;
  active_exceptions_count?: number;
  configured_rules_count?: number;
}

export interface GovernanceLayersStatus {
  status: string;
  total_layers: number;
  layers_built: number;
  compliance: string;
  specification: string;
  layers: GovernanceLayerDef[];
  timestamp: string;
}

export interface GovernedResult {
  schema: string;
  state: 'denied' | 'violation' | 'conflicting' | 'insufficient' | 'abstain' | 'human_review' | 'qualified' | 'supported' | 'no_knowledge';
  directive: 'stop' | 'ask_user' | 'escalate' | 'proceed_and_cite' | 'proceed';
  answer: string;
  decision_type: string;
  escalation_target?: string;
  risk_level?: string;
  evidence_found: Array<{
    document_id: string;
    document_title: string;
    authority_level: number;
    page_number: number;
    score: number;
    heading: string;
    snippet: string;
  }>;
  evidence_missing: Array<{
    requirement: string;
    mandatory: boolean;
    status: string;
    description: string;
  }>;
  conflicts_resolved: Array<{
    informal_claim?: string;
    authoritative_source?: string;
    resolution?: string;
    note?: string;
  }>;
  exceptions_applied?: ScopedExceptionResult[];
  citations: Citation[];
  notes: string[];
  decision_id: string;
  trace_id: string;
  token_count: number;
  llm_provider?: string;
  llm_model?: string;
  anti_hallucination_active?: boolean;
  layers_breakdown?: LayerBreakdown;
  validation_signals?: {
    source_provenance: boolean;
    relevance: boolean;
    entailment: boolean;
    authority: boolean;
    conflict: boolean;
    audit_provenance_verified: boolean;
    zero_hallucination: boolean;
  };
  audit_id?: string;
}

export interface AuditEvent {
  id: string;
  username: string;
  event_type: string;
  target_type: string;
  target_id: string;
  details: Record<string, any>;
  created_at: string;
}

export interface ChatMessage {
  id: string;
  conversation: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  sequence_number: number;
  status: 'pending' | 'completed' | 'failed' | 'retrying';
  error_message?: string;
  client_message_id?: string;
  governance_state?: string;
  governance_directive?: string;
  decision_type?: string;
  zk_attestation?: ZkAttestationEnvelope | null;
  trace_id?: string;
  citations?: Citation[];
  revalidated_citations?: Citation[];
  evidence_missing?: Array<{ requirement: string; mandatory?: boolean; status?: string; explanation?: string }>;
  conflicts_resolved?: any[];
  layers_breakdown?: LayerBreakdown;
  latency_ms?: number;
  latency_breakdown_ms?: Record<string, number>;
  retrieval_config?: {
    document_id?: string | null;
    collection_id?: string | null;
    latency_ms?: number;
    attached_document?: {
      filename: string;
      file_size: number;
      doc_type: string;
      pages_count: number;
      word_count: number;
      summary: string;
    };
    [key: string]: any;
  };
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  document_id?: string | null;
  collection_id?: string | null;
  message_count: number;
  last_query_snippet?: string;
  last_activity_at: string;
  created_at: string;
  updated_at: string;
  is_archived: boolean;
}

export interface ConversationDetail {
  id: string;
  title: string;
  document_id?: string | null;
  collection_id?: string | null;
  message_count: number;
  last_activity_at: string;
  created_at: string;
  updated_at: string;
  is_archived: boolean;
  messages: ChatMessage[];
}

class ApiClient {
  private token: string | null = null;

  constructor() {
    if (typeof window !== 'undefined') {
      this.token = localStorage.getItem('lore_token');
    }
  }

  setToken(token: string) {
    this.token = token;
    if (typeof window !== 'undefined') {
      localStorage.setItem('lore_token', token);
    }
  }

  clearToken() {
    this.token = null;
    if (typeof window !== 'undefined') {
      localStorage.removeItem('lore_token');
    }
  }

  private async request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
    if (process.env.NEXT_PUBLIC_DEMO_MODE === "true") {
      const { demoEnterpriseRequest } = await import("@/lib/demo/router")
      return demoEnterpriseRequest<T>(endpoint, options)
    }
    const url = `${API_BASE}${endpoint}`;
    const headers = new Headers(options.headers || {});

    const isPublicAuthEndpoint = endpoint.includes('/identity/login') || endpoint.includes('/identity/register');
    if (this.token && !isPublicAuthEndpoint) {
      headers.set('Authorization', `Token ${this.token}`);
    }

    if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }

    const response = await fetch(url, { ...options, headers });
    if (!response.ok) {
      if (response.status === 401) {
        this.clearToken();
      }
      let errDetail = response.statusText;
      try {
        const errJson = await response.json();
        errDetail = errJson.error || errJson.detail || JSON.stringify(errJson);
      } catch (e) {
        // ignore
      }
      throw new Error(`API Error [${response.status}]: ${errDetail}`);
    }

    return response.json();
  }

  // Auth
  async login(username: string, password: string) {
    this.clearToken();
    const res = await this.request<{ token: string; user: User; organizations: Organization[] }>('/identity/login/', {
      method: 'POST',
      body: JSON.stringify({ username, password })
    });
    this.setToken(res.token);
    return res;
  }

  async me() {
    return this.request<{ user: User; organizations: Organization[] }>('/identity/me/');
  }

  async getOnboarding() {
    return this.request<EnterpriseOnboardingState>('/onboarding/');
  }

  async saveOnboarding(payload: { step: string; completed?: boolean }) {
    return this.request<EnterpriseOnboardingState>('/onboarding/', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async getReadiness() {
    if (process.env.NEXT_PUBLIC_DEMO_MODE === "true") {
      return this.request<EnterpriseReadiness>('/health/ready/');
    }
    const headers = new Headers();
    if (this.token) headers.set('Authorization', `Token ${this.token}`);
    const response = await fetch(`${API_BASE}/health/ready/`, { headers, cache: 'no-store' });
    const payload = (await response.json().catch(() => ({}))) as EnterpriseReadiness;
    if (!payload || typeof payload !== 'object') {
      throw new Error(`API Error [${response.status}]: readiness probe failed`);
    }
    return payload;
  }

  // Workspaces & Collections
  async getWorkspaces(orgId?: string) {
    const query = orgId ? `?organization_id=${orgId}` : '';
    const res = await this.request<any>(`/workspaces/workspaces/${query}`);
    return Array.isArray(res) ? res : res.results || [];
  }

  async createWorkspace(data: { organization: string; name: string; slug?: string; description?: string }): Promise<Workspace> {
    return this.request<Workspace>('/workspaces/workspaces/', {
      method: 'POST',
      body: JSON.stringify(data)
    });
  }

  async purgeWorkspaceDatabase(workspaceId: string): Promise<{
    status: string;
    message: string;
    deleted_documents_count: number;
    deleted_entities_count: number;
  }> {
    return this.request<{
      status: string;
      message: string;
      deleted_documents_count: number;
      deleted_entities_count: number;
    }>(`/workspaces/workspaces/${workspaceId}/purge-data/`, {
      method: 'POST'
    });
  }

  async getCollections(workspaceId?: string) {
    const query = workspaceId ? `?workspace_id=${workspaceId}` : '';
    const res = await this.request<any>(`/workspaces/collections/${query}`);
    return Array.isArray(res) ? res : res.results || [];
  }

  // Documents
  async getDocuments(workspaceId: string, status?: string, collectionId?: string) {
    let query = `?workspace_id=${workspaceId}`;
    if (status) query += `&status=${status}`;
    if (collectionId) query += `&collection_id=${collectionId}`;
    const res = await this.request<any>(`/sources/documents/${query}`);
    return Array.isArray(res) ? res : res.results || [];
  }

  async getDocument(id: string) {
    return this.request<SourceDocument>(`/sources/documents/${id}/`);
  }

  async getDocumentPages(id: string) {
    return this.request<DocumentPage[]>(`/sources/documents/${id}/pages/`);
  }

  async uploadDocument(formData: FormData) {
    const extraHeaders = this.attachIngestionLLMConfig(formData);
    return this.request<{
      document?: SourceDocument;
      job_id?: string;
      status?: string;
      documents?: SourceDocument[];
      job_ids?: string[];
      jobs?: Array<{ document_id: string; job_id: string; status: string }>;
      count?: number;
      errors?: Array<{ filename: string; error: string }>;
    }>('/sources/documents/', {
      method: 'POST',
      body: formData,
      headers: Object.keys(extraHeaders).length > 0 ? extraHeaders : undefined
    });
  }

  async bulkUploadDocuments(formData: FormData) {
    const extraHeaders = this.attachIngestionLLMConfig(formData);
    return this.request<{
      status: string;
      batch_id?: string;
      batch_status?: string;
      dispatch_status?: string;
      dispatch_errors?: Array<{ job_id: string; error?: string; queue_name?: string }>;
      total_count: number;
      success_count: number;
      failed_count: number;
      successful: Array<{
        document: SourceDocument;
        job_id: string;
        status: string;
        job_status?: string;
        current_stage?: string;
        queue_name?: string;
        trace_id?: string;
        dispatch_status?: string;
        dispatch_error?: string;
        deduplicated?: boolean;
        duplicate_of?: string | null;
      }>;
      failed: Array<{ filename: string; error: string }>;
      documents: SourceDocument[];
      job_ids: string[];
      document?: SourceDocument;
      job_id?: string;
      doc_status?: string;
      trace_id?: string;
    }>('/sources/documents/bulk-upload/', {
      method: 'POST',
      body: formData,
      headers: Object.keys(extraHeaders).length > 0 ? extraHeaders : undefined
    });
  }

  bulkUploadDocumentsWithProgress(
    formData: FormData,
    onProgress?: (info: { loaded: number; total: number; percent: number }) => void
  ): Promise<{
    status: string;
    batch_id?: string;
    batch_status?: string;
    dispatch_status?: string;
    dispatch_errors?: Array<{ job_id: string; error?: string; queue_name?: string }>;
    total_count: number;
    success_count: number;
    failed_count: number;
    successful: Array<{
      document: SourceDocument;
      job_id: string;
      status: string;
      job_status?: string;
      current_stage?: string;
      queue_name?: string;
      trace_id?: string;
      dispatch_status?: string;
      dispatch_error?: string;
      deduplicated?: boolean;
      duplicate_of?: string | null;
    }>;
    failed: Array<{ filename: string; error: string }>;
    documents: SourceDocument[];
    job_ids: string[];
    document?: SourceDocument;
    job_id?: string;
    doc_status?: string;
    trace_id?: string;
  }> {
    if (process.env.NEXT_PUBLIC_DEMO_MODE === "true") {
      return (async () => {
        const total = 100000;
        for (const pct of [22, 58, 86, 100]) {
          onProgress?.({ loaded: Math.round((total * pct) / 100), total, percent: pct });
          await new Promise((resolve) => window.setTimeout(resolve, 140));
        }
        return this.bulkUploadDocuments(formData);
      })();
    }
    const extraHeaders = this.attachIngestionLLMConfig(formData);
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', `${API_BASE}/sources/documents/bulk-upload/`, true);
      if (this.token) {
        xhr.setRequestHeader('Authorization', `Token ${this.token}`);
      }
      Object.entries(extraHeaders).forEach(([k, v]) => {
        xhr.setRequestHeader(k, v);
      });
      xhr.upload.onprogress = (evt) => {
        if (evt.lengthComputable && onProgress) {
          const pct = Math.min(100, Math.round((evt.loaded / Math.max(1, evt.total)) * 100));
          onProgress({ loaded: evt.loaded, total: evt.total, percent: pct });
        }
      };
      xhr.onload = () => {
        let parsed: any = null;
        try {
          parsed = JSON.parse(xhr.responseText || '{}');
        } catch {
          parsed = null;
        }
        if (xhr.status >= 200 && xhr.status < 300 && parsed) {
          resolve(parsed);
        } else {
          if (xhr.status === 401) {
            this.clearToken();
          }
          const detail = parsed?.error || parsed?.detail || xhr.statusText || 'Upload failed';
          reject(new Error(`API Error [${xhr.status}]: ${detail}`));
        }
      };
      xhr.onerror = () => {
        reject(new Error('Network error while uploading documents.'));
      };
      xhr.ontimeout = () => {
        reject(new Error('Upload transfer timed out.'));
      };
      xhr.send(formData);
    });
  }

  private attachIngestionLLMConfig(formData: FormData): Record<string, string> {
    const headers: Record<string, string> = {};
    if (typeof window === 'undefined') return headers;
    try {
      const raw = localStorage.getItem('lore_ingestion_llm_config');
      if (raw) {
        const cfg = JSON.parse(raw);
        if (cfg && cfg.enabled) {
          if (!formData.has('ingestion_llm_enabled')) formData.append('ingestion_llm_enabled', 'true');
          if (cfg.provider && !formData.has('ingestion_llm_provider')) formData.append('ingestion_llm_provider', cfg.provider);
          if (cfg.model && !formData.has('ingestion_llm_model')) formData.append('ingestion_llm_model', cfg.model);
          if (cfg.grader_model && !formData.has('ingestion_grader_model')) formData.append('ingestion_grader_model', cfg.grader_model);
          if (cfg.ollama_url && !formData.has('ingestion_ollama_url')) formData.append('ingestion_ollama_url', cfg.ollama_url);
          if (cfg.force_llm_extraction && !formData.has('force_llm_extraction')) formData.append('force_llm_extraction', 'true');
          if (cfg.api_key && !formData.has('ingestion_llm_api_key')) {
            formData.append('ingestion_llm_api_key', cfg.api_key);
            headers['X-Ingestion-LLM-Key'] = cfg.api_key;
          }
        }
      }
    } catch (e) {
      // ignore
    }
    return headers;
  }

  // ZIP Archive Ingestion Engine
  async previewZipArchive(formData: FormData): Promise<ZipImportJob> {
    return this.request<ZipImportJob>('/sources/zip-imports/preview/', {
      method: 'POST',
      body: formData
    });
  }

  async startZipImport(jobId: string): Promise<ZipImportJob> {
    return this.request<ZipImportJob>(`/sources/zip-imports/${jobId}/start/`, {
      method: 'POST'
    });
  }

  async getZipImportJob(jobId: string): Promise<ZipImportJob> {
    return this.request<ZipImportJob>(`/sources/zip-imports/${jobId}/`);
  }

  async cancelZipImport(jobId: string): Promise<ZipImportJob> {
    return this.request<ZipImportJob>(`/sources/zip-imports/${jobId}/cancel/`, {
      method: 'POST'
    });
  }

  async retryZipImport(jobId: string): Promise<ZipImportJob> {
    return this.request<ZipImportJob>(`/sources/zip-imports/${jobId}/retry/`, {
      method: 'POST'
    });
  }

  async getZipImportSummary(jobId: string): Promise<any> {
    return this.request<any>(`/sources/zip-imports/${jobId}/summary/`);
  }

  getZipImportSummaryCsvUrl(jobId: string): string {
    return `${API_BASE}/sources/zip-imports/${jobId}/summary/?export=csv`;
  }

  async reprocessDocument(id: string) {
    return this.request<{ message: string; job_id: string }>(`/sources/documents/${id}/reprocess/`, {
      method: 'POST'
    });
  }

  async liveOCR(formData: FormData) {
    return this.request<{
      status: string;
      filename: string;
      file_hash: string;
      document_type: string;
      pages: DocumentPage[];
      page_count: number;
      ocr_confidence: number;
      total_words: number;
      timings_ms: number;
      document_id: string | null;
    }>('/sources/documents/live-ocr/', {
      method: 'POST',
      body: formData
    });
  }

  // Ingestion Jobs
  async getJobs(workspaceId: string) {
    const res = await this.request<any>(`/ingestion/jobs/?workspace_id=${workspaceId}`);
    return Array.isArray(res) ? res : res.results || [];
  }

  async getJob(id: string) {
    return this.request<IngestionJob>(`/ingestion/jobs/${id}/`);
  }

  async retryJob(id: string) {
    return this.request<IngestionJob>(`/ingestion/jobs/${id}/retry/`, {
      method: 'POST'
    });
  }

  async cancelJob(id: string) {
    return this.request<{ job: IngestionJob; cancelled: boolean; action?: string; status: string }>(`/ingestion/jobs/${id}/cancel/`, {
      method: 'POST'
    });
  }

  async recoverStalledJobs(workspaceId: string, timeoutSeconds?: number) {
    return this.request<{
      recovered_count: number;
      recovered_job_ids: string[];
      cancelled_count: number;
      exhausted_count: number;
    }>('/ingestion/jobs/recover-stalled/', {
      method: 'POST',
      body: JSON.stringify({
        workspace_id: workspaceId,
        ...(timeoutSeconds !== undefined ? { timeout_seconds: timeoutSeconds } : {}),
      }),
    });
  }

  // Retrieval & Governed RAG
  async governedQuery(
    workspaceId: string, 
    query: string, 
    collectionId?: string,
    documentId?: string,
    groqApiKey?: string,
    llmModel?: string,
    conversationId?: string,
    clientMessageId?: string,
    file?: File
  ) {
    const activeGroqKey = groqApiKey || (typeof window !== 'undefined' ? localStorage.getItem('lore_groq_api_key') : null) || undefined;
    const activeModel = llmModel || (typeof window !== 'undefined' ? localStorage.getItem('lore_llm_model') : null) || 'gpt-oss-120B';
    const executionMode = (typeof window !== 'undefined' ? localStorage.getItem('lore_execution_mode') : null) || undefined;
    const synthesisMode = (activeGroqKey && executionMode !== 'local_only') ? 'generative' : undefined;

    if (file) {
      const formData = new FormData();
      formData.append('workspace', workspaceId);
      formData.append('query', query);
      formData.append('file', file);
      if (collectionId) formData.append('collection', collectionId);
      if (documentId) formData.append('document_id', documentId);
      if (activeGroqKey) formData.append('groq_api_key', activeGroqKey);
      if (activeModel) formData.append('llm_model', activeModel);
      if (executionMode) formData.append('execution_mode', executionMode);
      if (synthesisMode) formData.append('synthesis_mode', synthesisMode);
      if (conversationId) formData.append('conversation_id', conversationId);
      formData.append('save_conversation', 'true');
      if (clientMessageId) formData.append('client_message_id', clientMessageId);

      return this.request<GovernedResult & { conversation_id?: string; conversation_title?: string; user_message_id?: string; assistant_message_id?: string }>('/retrieval/query/', {
        method: 'POST',
        body: formData
      });
    }

    return this.request<GovernedResult & { conversation_id?: string; conversation_title?: string; user_message_id?: string; assistant_message_id?: string }>('/retrieval/query/', {
      method: 'POST',
      body: JSON.stringify({ 
        workspace: workspaceId, 
        query, 
        collection: collectionId,
        document_id: documentId,
        groq_api_key: activeGroqKey,
        llm_model: activeModel,
        execution_mode: executionMode,
        synthesis_mode: synthesisMode,
        conversation_id: conversationId,
        save_conversation: true,
        client_message_id: clientMessageId
      })
    });
  }

  /**
   * Canonical Playground Governed Query (`lore.result/2`).
   * Routes through `demoEnterpriseRequest` when NEXT_PUBLIC_DEMO_MODE==="true",
   * or hits Django's `POST /api/v1/retrieval/governed-query/` in live mode.
   */
  async runGovernedPlayground(payload: {
    query: string;
    workspace: string;
    as_of?: string | null;
    deep_context?: boolean;
    role?: 'admin' | 'reviewer' | 'viewer';
  }) {
    return this.request<Record<string, unknown>>('/retrieval/governed-query/', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  /** Append an audit event via the single `api()` boundary. */
  async logAuditEvent(payload: {
    event_type: string;
    target_type: string;
    target_id: string;
    details: Record<string, unknown>;
  }) {
    return this.request<Record<string, unknown>>('/audit/events/', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  // Persistent Chat History & Conversations
  async getConversations(workspaceId: string, search?: string, archived?: boolean): Promise<ConversationSummary[]> {
    let url = `/decisions/conversations/?workspace=${workspaceId}`;
    if (search && search.trim()) {
      url += `&search=${encodeURIComponent(search.trim())}`;
    }
    if (archived !== undefined) {
      url += `&archived=${archived}`;
    }
    const res = await this.request<{ count: number; results: ConversationSummary[] } | ConversationSummary[]>(url);
    return Array.isArray(res) ? res : res.results || [];
  }

  async getConversation(id: string): Promise<ConversationDetail> {
    return this.request<ConversationDetail>(`/decisions/conversations/${id}/`);
  }

  async createConversation(workspaceId: string, title?: string, documentId?: string, collectionId?: string): Promise<ConversationDetail> {
    return this.request<ConversationDetail>('/decisions/conversations/', {
      method: 'POST',
      body: JSON.stringify({
        workspace: workspaceId,
        title: title || 'New Conversation',
        document_id: documentId,
        collection_id: collectionId
      })
    });
  }

  async renameConversation(id: string, title: string): Promise<{ id: string; title: string }> {
    return this.request<{ id: string; title: string }>(`/decisions/conversations/${id}/`, {
      method: 'PATCH',
      body: JSON.stringify({ title })
    });
  }

  async deleteConversation(id: string): Promise<{ status: string; id: string }> {
    return this.request<{ status: string; id: string }>(`/decisions/conversations/${id}/`, {
      method: 'DELETE'
    });
  }

  async exportConversation(
    id: string,
    format: 'json' | 'markdown' = 'json',
    download: boolean = false
  ): Promise<any> {
    const downloadParam = download ? '&download=true' : '';
    const url = `/decisions/conversations/${id}/export/?export_format=${format}${downloadParam}`;
    return this.request<any>(url);
  }

  async sendConversationMessage(
    conversationId: string,
    query: string,
    options?: {
      clientMessageId?: string;
      documentId?: string;
      collectionId?: string;
      groqApiKey?: string;
      llmModel?: string;
      executionMode?: string;
      synthesisMode?: string;
      file?: File;
    }
  ): Promise<{
    conversation_id: string;
    conversation_title?: string;
    user_message: ChatMessage;
    assistant_message: ChatMessage;
    result: GovernedResult;
  }> {
    const activeGroqKey = options?.groqApiKey || (typeof window !== 'undefined' ? localStorage.getItem('lore_groq_api_key') : null) || undefined;
    const activeModel = options?.llmModel || (typeof window !== 'undefined' ? localStorage.getItem('lore_llm_model') : null) || 'gpt-oss-120B';
    const executionMode = options?.executionMode || (typeof window !== 'undefined' ? localStorage.getItem('lore_execution_mode') : null) || undefined;
    const synthesisMode = options?.synthesisMode || ((activeGroqKey && executionMode !== 'local_only') ? 'generative' : undefined);
    const clientMessageId = options?.clientMessageId || `msg_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`;

    if (options?.file) {
      const formData = new FormData();
      formData.append('query', query);
      formData.append('client_message_id', clientMessageId);
      formData.append('file', options.file);
      if (options.documentId) formData.append('document_id', options.documentId);
      if (options.collectionId) formData.append('collection_id', options.collectionId);
      if (activeGroqKey) formData.append('groq_api_key', activeGroqKey);
      if (activeModel) formData.append('llm_model', activeModel);
      if (executionMode) formData.append('execution_mode', executionMode);
      if (synthesisMode) formData.append('synthesis_mode', synthesisMode);

      return this.request(`/decisions/conversations/${conversationId}/messages/`, {
        method: 'POST',
        body: formData
      });
    }

    return this.request(`/decisions/conversations/${conversationId}/messages/`, {
      method: 'POST',
      body: JSON.stringify({
        query,
        client_message_id: clientMessageId,
        document_id: options?.documentId,
        collection_id: options?.collectionId,
        groq_api_key: activeGroqKey,
        llm_model: activeModel,
        execution_mode: executionMode,
        synthesis_mode: synthesisMode
      })
    });
  }

  async testGroqConnection(apiKey: string, model: string = 'gpt-oss-120B') {
    return this.request<{
      status: string;
      provider: string;
      requested_model: string;
      model_available: boolean;
      models_count: number;
      latency_ms: number;
      anti_hallucination: string;
      default_temperature: number;
      message: string;
    }>('/retrieval/test-groq/', {
      method: 'POST',
      body: JSON.stringify({ api_key: apiKey, model })
    });
  }

  async testExtractorLLM(config: {
    provider: string;
    api_key?: string;
    model?: string;
    grader_model?: string;
    ollama_url?: string;
  }) {
    return this.request<{
      status: string;
      provider: string;
      message: string;
      models?: string[];
      latency_ms?: number;
      model?: string;
      grader_model?: string;
    }>('/ingestion/test-extractor-llm/', {
      method: 'POST',
      body: JSON.stringify(config),
      headers: config.api_key ? { 'X-Ingestion-LLM-Key': config.api_key } : undefined
    });
  }

  async search(workspaceId: string, query: string, limit: number = 8) {
    return this.request<{ results: any[] }>('/retrieval/search/', {
      method: 'POST',
      body: JSON.stringify({ workspace: workspaceId, query, limit })
    });
  }

  // Review Queue
  async getReviewQueue(workspaceId: string) {
    const res = await this.request<any>(`/governance/review/?workspace_id=${workspaceId}`);
    return Array.isArray(res) ? res : res.results || [];
  }

  async batchReviewAction(payload: BatchReviewPayload) {
    return this.request<{
      status: string;
      action: string;
      processed_documents_count: number;
      processed_conflicts_count: number;
      message: string;
    }>('/governance/review-queue/batch/', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  }

  async getConflicts(workspaceId: string): Promise<ConflictRecordItem[]> {
    const res = await this.request<any>(`/governance/conflicts/?workspace_id=${workspaceId}`);
    return Array.isArray(res) ? res : res.results || [];
  }

  async getCompliancePacks(): Promise<CompliancePack[]> {
    const res = await this.request<{ packs: CompliancePack[] }>('/governance/compliance-packs/');
    return res.packs || [];
  }

  async applyCompliancePack(packId: string, workspaceId: string) {
    return this.request<{
      status: string;
      pack_id: string;
      workspace_id: string;
      result: any;
      message: string;
    }>('/governance/compliance-packs/apply/', {
      method: 'POST',
      body: JSON.stringify({ pack_id: packId, workspace_id: workspaceId })
    });
  }

  async getConnectorsStatus(workspaceId?: string): Promise<EnterpriseConnectorStatus[]> {
    const q = workspaceId ? `?workspace_id=${workspaceId}` : '';
    const res = await this.request<{ connectors: EnterpriseConnectorStatus[] }>(`/sources/connectors/status/${q}`);
    return res.connectors || [];
  }

  async triggerConnectorSync(connectorId?: string, workspaceId?: string) {
    return this.request<{ status: string; message: string; results: any[] }>('/sources/connectors/trigger-sync/', {
      method: 'POST',
      body: JSON.stringify({ connector_id: connectorId, workspace_id: workspaceId })
    });
  }

  async submitWebScraper(data: {
    url: string;
    crawl_depth?: number;
    authority_level?: number;
    sovereignty_region?: string;
    access_level?: string;
    workspace_id: string;
  }) {
    return this.request<{
      status: string;
      target_url: string;
      crawl_depth: number;
      authority_level: number;
      sovereignty_region: string;
      access_level: string;
      scraped_pages: number;
      message: string;
    }>('/sources/scraper/crawl/', {
      method: 'POST',
      body: JSON.stringify(data)
    });
  }

  async getGraphOverview(workspaceId?: string): Promise<GraphOverviewData> {
    const qs = workspaceId ? `?workspace_id=${encodeURIComponent(workspaceId)}` : '';
    return this.request<GraphOverviewData>(`/knowledge/graph-overview/${qs}`);
  }

  async getNodeLineage(nodeId: string, workspaceId?: string): Promise<NodeLineageData> {
    const qs = workspaceId ? `?workspace_id=${encodeURIComponent(workspaceId)}` : '';
    return this.request<NodeLineageData>(`/knowledge/node/${encodeURIComponent(nodeId)}/lineage/${qs}`);
  }

  async generateZkAttestation(payload: ZkAttestPayload): Promise<ZkAttestationEnvelope> {
    return this.request<ZkAttestationEnvelope>('/governance/zk-attest/', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  }

  async verifyZkAttestation(envelope: ZkAttestationEnvelope): Promise<ZkVerifyResponse> {
    return this.request<ZkVerifyResponse>('/governance/zk-verify/', {
      method: 'POST',
      body: JSON.stringify({ attestation_envelope: envelope })
    });
  }

  async approveDocument(id: string) {
    return this.request<{ message: string; status: string }>(`/governance/review/${id}/approve/`, {
      method: 'POST'
    });
  }

  async rejectDocument(id: string) {
    return this.request<{ message: string; status: string }>(`/governance/review/${id}/reject/`, {
      method: 'POST'
    });
  }

  // Audit
  async getAuditEvents(workspaceId: string) {
    const res = await this.request<any>(`/audit/events/?workspace_id=${workspaceId}`);
    return Array.isArray(res) ? res : res.results || [];
  }

  // 9-Layer Governance Stack (LORE Architecture v2.0.0-enterprise §3, §4, §10)
  async getGovernanceLayersStatus(): Promise<GovernanceLayersStatus> {
    return this.request<GovernanceLayersStatus>('/governance/layers/');
  }

  async getScopedExceptions(workspaceId?: string) {
    const q = workspaceId ? `?workspace_id=${workspaceId}` : '';
    const res = await this.request<any>(`/governance/exceptions/${q}`);
    return Array.isArray(res) ? res : res.results || [];
  }

  async createScopedException(data: {
    workspace_id: string;
    name: string;
    rule_code: string;
    scope_type: string;
    scope_value: string;
    action?: string;
    override_state?: string;
    justification: string;
    valid_from?: string;
    valid_until?: string;
  }) {
    return this.request<any>('/governance/exceptions/', {
      method: 'POST',
      body: JSON.stringify(data)
    });
  }

  async getEvidenceRequirements(workspaceId?: string) {
    const q = workspaceId ? `?workspace_id=${workspaceId}` : '';
    const res = await this.request<any>(`/governance/requirements/${q}`);
    return Array.isArray(res) ? res : res.results || [];
  }

  // SaaS Subscriptions & Quotas
  async getPlans(): Promise<Plan[]> {
    return this.request<Plan[]>('/subscriptions/plans/');
  }

  async getSubscription(orgId?: string): Promise<SubscriptionData> {
    const query = orgId ? `?organization_id=${orgId}` : '';
    return this.request<SubscriptionData>(`/subscriptions/subscription/${query}`);
  }

  async changePlan(orgId: string, planSlug: string): Promise<{ checkout_url: string }> {
    return this.request<{ checkout_url: string }>('/subscriptions/subscription/', {
      method: 'POST',
      body: JSON.stringify({ organization_id: orgId, plan_slug: planSlug })
    });
  }

  // Organization Management & Invitations
  async getOrgMembers(orgId: string): Promise<OrganizationMember[]> {
    const res = await this.request<any>(`/identity/organizations/${orgId}/members/`);
    return Array.isArray(res) ? res : res.results || [];
  }

  async removeOrgMember(orgId: string, membershipId: string): Promise<{ message: string }> {
    return this.request<{ message: string }>(`/identity/organizations/${orgId}/members/${membershipId}/`, {
      method: 'DELETE'
    });
  }

  async getOrgInvitations(orgId: string): Promise<OrganizationInvitation[]> {
    const res = await this.request<any>(`/identity/organizations/${orgId}/invitations/`);
    return Array.isArray(res) ? res : res.results || [];
  }

  async createOrgInvitation(orgId: string, email: string, role: string): Promise<OrganizationInvitation> {
    return this.request<OrganizationInvitation>(`/identity/organizations/${orgId}/invitations/`, {
      method: 'POST',
      body: JSON.stringify({ email, role })
    });
  }

  async acceptInvitation(token: string): Promise<{ message: string }> {
    return this.request<{ message: string }>('/identity/invitations/accept/', {
      method: 'POST',
      body: JSON.stringify({ token })
    });
  }

  // Email Connectors & OAuth API
  async getEmailConnections(workspaceId: string): Promise<EmailAccountConnection[]> {
    const res = await this.request<any>(`/sources/email/connections/?workspace=${workspaceId}`);
    return Array.isArray(res) ? res : res.results || [];
  }

  async getEmailOAuthAuthorizeUrl(workspaceId: string, provider: string = 'gmail'): Promise<{
    provider: string;
    authorization_url: string;
    state: string;
    scope: string;
    redirect_uri: string;
  }> {
    return this.request(`/sources/email/oauth/authorize/?workspace=${workspaceId}&provider=${provider}`);
  }

  async triggerEmailSync(connectionId: string, fullSync: boolean = false, maxMessages: number = 50): Promise<any> {
    return this.request(`/sources/email/connections/${connectionId}/sync/`, {
      method: 'POST',
      body: JSON.stringify({ full_sync: fullSync, max_messages: maxMessages })
    });
  }

  async disconnectEmailConnection(connectionId: string, retainContent: boolean = true): Promise<any> {
    return this.request(`/sources/email/connections/${connectionId}/disconnect/`, {
      method: 'POST',
      body: JSON.stringify({ retain_content: retainContent })
    });
  }

  async getEmailConnectionJobs(connectionId: string): Promise<EmailSyncJob[]> {
    const res = await this.request<any>(`/sources/email/connections/${connectionId}/jobs/`);
    return Array.isArray(res) ? res : res.results || [];
  }

  async logout(): Promise<void> {
    try {
      await this.request('/identity/logout/', { method: 'POST' });
    } catch (e) {
      // Continue clearing local token even if request fails
    }
    this.clearToken();
  }

  async register(username: string, email: string, password: string, organizationName?: string) {
    const res = await this.request<{ token: string; user: User; organization: Organization }>('/identity/register/', {
      method: 'POST',
      body: JSON.stringify({
        username,
        email,
        password,
        organization_name: organizationName
      })
    });
    this.setToken(res.token);
    return res;
  }

  // Evidence-Driven Retrieval Optimization (Run 3)
  async getRetrievalConfigurations(workspaceId: string) {
    return this.request<{
      workspace_id: string;
      active_configuration: RetrievalConfiguration;
      configurations: RetrievalConfiguration[];
    }>(`/retrieval/configurations/?workspace=${workspaceId}`);
  }

  async runRetrievalOptimization(workspaceId: string, customCases?: any[]) {
    return this.request<{
      status: string;
      optimization_run_id: string;
      decision: string;
      decision_reason: string;
      eval_cases_count: number;
      baseline_metrics: RetrievalMetrics;
      candidate_metrics: RetrievalMetrics;
      category_breakdown: Record<string, any>;
      proposed_config?: RetrievalConfiguration;
    }>('/retrieval/configurations/', {
      method: 'POST',
      body: JSON.stringify({ workspace: workspaceId, custom_cases: customCases })
    });
  }

  async promoteRetrievalConfiguration(optimizationRunId: string) {
    return this.request<{
      status: string;
      promoted_configuration: RetrievalConfiguration;
      message: string;
    }>('/retrieval/configurations/promote/', {
      method: 'POST',
      body: JSON.stringify({ optimization_run_id: optimizationRunId })
    });
  }

  async rollbackRetrievalConfiguration(workspaceId: string, targetConfigId?: string) {
    return this.request<{
      status: string;
      active_configuration: RetrievalConfiguration;
      message: string;
    }>('/retrieval/configurations/rollback/', {
      method: 'POST',
      body: JSON.stringify({ workspace: workspaceId, target_config_id: targetConfigId })
    });
  }

  async getRetrievalOptimizationRuns(workspaceId: string) {
    return this.request<{
      workspace_id: string;
      runs: RetrievalOptimizationRun[];
    }>(`/retrieval/optimizations/?workspace=${workspaceId}`);
  }

  // End-to-End Final Evaluation, Regression Testing & Continuous Improvement (Run 4)
  async getEvaluations(workspaceId: string) {
    return this.request<{
      workspace_id: string;
      active_baseline: EndToEndEvaluationRun | null;
      evaluations: EndToEndEvaluationRun[];
    }>(`/governance/evaluations/?workspace=${workspaceId}`);
  }

  async getEvaluationDetail(runId: string) {
    return this.request<EndToEndEvaluationRun>(`/governance/evaluations/${runId}/`);
  }

  async getEvaluationCategories(runId: string) {
    return this.request<{
      evaluation_run_id: string;
      decision: string;
      category_metrics: Record<string, any>;
    }>(`/governance/evaluations/${runId}/categories/`);
  }

  async getEvaluationFailures(runId: string) {
    return this.request<{
      evaluation_run_id: string;
      total_failures: number;
      grouped_by_root_cause: Record<string, EvaluationFailureRecord[]>;
    }>(`/governance/evaluations/${runId}/failures/`);
  }

  async compareEvaluations(runAId: string, runBId: string) {
    return this.request<any>(`/governance/evaluations/compare/?run_a=${runAId}&run_b=${runBId}`);
  }

  async getEvaluationBaseline(workspaceId: string) {
    return this.request<{
      workspace_id: string;
      active_baseline: EndToEndEvaluationRun | null;
    }>(`/governance/evaluations/baseline/?workspace=${workspaceId}`);
  }

  async promoteEvaluationBaseline(runId: string) {
    return this.request<{
      status: string;
      promoted_run_id: string;
      message: string;
    }>(`/governance/evaluations/${runId}/promote/`, {
      method: 'POST'
    });
  }

  async rollbackEvaluationBaseline(workspaceId: string, targetRunId?: string) {
    return this.request<{
      status: string;
      active_baseline_id: string;
      message: string;
    }>('/governance/evaluations/rollback/', {
      method: 'POST',
      body: JSON.stringify({ workspace: workspaceId, target_run_id: targetRunId })
    });
  }

  async runEvaluation(workspaceId: string, customCases?: any[], datasetVersion?: string) {
    return this.request<EndToEndEvaluationRun>('/governance/evaluations/', {
      method: 'POST',
      body: JSON.stringify({ workspace: workspaceId, custom_cases: customCases, dataset_version: datasetVersion })
    });
  }

  async getDocsManifest(passkey?: string, adminKey?: string): Promise<DocsManifestResponse> {
    const params = new URLSearchParams();
    if (passkey) params.set('passkey', passkey);
    if (adminKey) params.set('admin_key', adminKey);
    const qs = params.toString() ? `?${params.toString()}` : '';
    const headers: Record<string, string> = {};
    if (passkey) headers['X-Judge-Passkey'] = passkey;
    if (adminKey) headers['X-Admin-Key'] = adminKey;
    return this.request<DocsManifestResponse>(`/docs/${qs}`, { headers });
  }

  async updateDocsSettings(settings: Partial<DocsConfig>, adminKey?: string): Promise<{ status: string; message: string; config: DocsConfig }> {
    const headers: Record<string, string> = {};
    if (adminKey) headers['X-Admin-Key'] = adminKey;
    return this.request<{ status: string; message: string; config: DocsConfig }>('/docs/settings/', {
      method: 'POST',
      headers,
      body: JSON.stringify(settings),
    });
  }

  async updateDocsContent(section_key: string, content_json: any, title?: string, adminKey?: string): Promise<{ status: string; message: string; revision: any }> {
    const headers: Record<string, string> = {};
    if (adminKey) headers['X-Admin-Key'] = adminKey;
    return this.request<{ status: string; message: string; revision: any }>('/docs/content/', {
      method: 'POST',
      headers,
      body: JSON.stringify({ section_key, content_json, title }),
    });
  }

  async getDocsTelemetry(): Promise<any> {
    return this.request<any>('/docs/telemetry/');
  }

  getDocsExportUrl(format: 'markdown' | 'json' = 'markdown'): string {
    return `${API_BASE}/docs/export/?format=${format}`;
  }

  // LORE Connect Zero-Config Remote MCP API
  async getConnectStatus(workspaceId?: string): Promise<ConnectStatusResponse> {
    const query = workspaceId ? `?workspace=${encodeURIComponent(workspaceId)}` : '';
    return this.request<ConnectStatusResponse>(`/connect/status/${query}`);
  }

  async setConnectMode(mode: 'lore_connect' | 'cloudflare_tunnel' | 'local_only', workspaceId?: string) {
    return this.request<{ mode: string; status: string }>('/connect/mode/', {
      method: 'POST',
      body: JSON.stringify({ mode, workspace_id: workspaceId }),
    });
  }

  async enrollConnect(payload: { workspace_id?: string; cloud_url?: string; force_re_enroll?: boolean }) {
    return this.request<{ installation_id: string; public_mcp_url: string; state: any }>('/connect/enroll/', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async disconnectConnect(workspaceId?: string) {
    return this.request<{ status: string; state: any }>('/connect/disconnect/', {
      method: 'POST',
      body: JSON.stringify({ workspace_id: workspaceId }),
    });
  }

  async revokeConnect(workspaceId?: string) {
    return this.request<{ installation_id?: string; status: string }>('/connect/revoke/', {
      method: 'POST',
      body: JSON.stringify({ workspace_id: workspaceId }),
    });
  }

  async approveConnectConsent(payload: {
    consent_id: string;
    workspace_id: string;
    allowed_tools?: string[];
    scopes?: string[];
  }) {
    return this.request<any>('/connect/consent/approve/', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async denyConnectConsent(payload: { consent_id: string; workspace_id?: string }) {
    return this.request<any>('/connect/consent/deny/', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }
}

export interface DocsConfig {
  id: string;
  is_public_accessible: boolean;
  enforce_schedule: boolean;
  schedule_start: string;
  schedule_end: string;
  admin_override: boolean;
  closed_message: string;
  allow_judge_passkey: boolean;
  judge_passkey: string;
  is_currently_open: boolean;
  updated_at: string;
}

export interface DocsTeamMember {
  id: string;
  full_name: string;
  role: string;
  email: string;
  avatar_url: string;
  bio: string;
  skills?: string[];
  github?: string;
  linkedin?: string;
}

export interface DocsPitchSlide {
  number: number;
  id: string;
  title: string;
  subtitle: string;
  badge: string;
  points: string[];
  stats?: { value: string; label: string }[];
}

export interface DocsManifestResponse {
  is_open: boolean;
  status: 'active' | 'restricted' | string;
  is_admin?: boolean;
  reason?: 'SCHEDULE_LOCKED' | 'VISIBILITY_OFF' | string;
  message?: string;
  config?: DocsConfig;
  schedule_window?: {
    start: string;
    end: string;
    is_active_now: boolean;
  };
  team?: {
    team_name: string;
    charter: string;
    members: DocsTeamMember[];
  };
  pitch_deck?: {
    title: string;
    tagline: string;
    slides: DocsPitchSlide[];
  };
  whitepaper?: {
    title: string;
    version: string;
    sections: Record<string, any>;
  };
  live_telemetry?: {
    timestamp: string;
    database: {
      total_documents: number;
      total_pages: number;
      total_chunks: number;
      total_canonical_entities: number;
      total_knowledge_relationships: number;
      total_conversations: number;
      total_ingestion_jobs: number;
    };
    verified_benchmarks: {
      benchmark_suites_passed: string;
      measured_hallucination_rate: string;
      baseline_rag_hallucination_rate: string;
      factual_precision: string;
      max_memory_under_large_book: string;
      average_retrieval_latency_ms: number;
      nli_conflict_scan_latency_ms: number;
      core_governance_cost: string;
    };
    zero_llm_models: {
      model_name: string;
      role: string;
      device: string;
      status: string;
    }[];
    mcp_manifest: {
      server_name: string;
      protocol_version: string;
      transports: string[];
      total_tools: number;
      canonical_tools_count: number;
      alias_tools_count: number;
      deep_research_endpoints: number;
    };
    system_health: Record<string, string>;
  };
  system_meta?: {
    app_name: string;
    version: string;
    docs_route: string;
    environment: string;
    license: string;
  };
}

export interface Plan {
  id: string;
  name: string;
  slug: string;
  description: string;
  price_monthly: number;
  max_storage_mb: number;
  max_documents: number;
  max_monthly_queries: number;
  max_workspaces: number;
  max_members: number;
  allow_custom_models: boolean;
  allow_ocr_bengali: boolean;
  allow_audit_export: boolean;
}

export interface SubscriptionData {
  subscription: {
    id: string;
    organization: string;
    plan: Plan | null;
    status: string;
    stripe_customer_id: string;
    stripe_subscription_id: string;
    cancel_at_period_end: boolean;
  };
  usage: {
    period_key: string;
    storage_bytes: number;
    storage_mb: number;
    documents_count: number;
    queries_count: number;
    tokens_used: number;
  };
  quotas: {
    max_storage_mb: number;
    max_documents: number;
    max_monthly_queries: number;
  };
}

export interface OrganizationMember {
  id: string;
  organization: string;
  user: User;
  role: string;
  joined_at: string;
}

export interface OrganizationInvitation {
  id: string;
  organization: string;
  organization_name: string;
  email: string;
  role: string;
  invited_by_username: string;
  token: string;
  expires_at: string;
  is_accepted: boolean;
  is_expired: boolean;
  created_at: string;
}

export interface BatchReviewPayload {
  action: 'approve' | 'reject' | 'accept_authority_resolution';
  document_ids?: string[];
  conflict_ids?: string[];
  notes?: string;
  workspace_id?: string;
}

export interface CompliancePack {
  id: string;
  name: string;
  regulation?: string;
  description?: string;
  authority_level?: number;
  authority_tier?: string;
  evidence_types_required?: string[];
  rules_count?: number;
  evidence_status?: Record<string, 'SATISFIED' | 'PENDING' | 'MISSING'>;
  evidence_requirements?: Array<{
    decision_type: string;
    evidence_type: string;
    is_mandatory: boolean;
    min_authority_level: number;
    description: string;
    status?: 'SATISFIED' | 'PENDING' | 'MISSING';
  }>;
  rules?: Array<{
    code: string;
    statement: string;
    authority_level: number;
    component: string;
  }>;
}

export interface EnterpriseConnectorStatus {
  id: string;
  name: string;
  category: string;
  status: 'ONLINE' | 'CONNECTED' | 'OFFLINE';
  last_sync: string;
  freshness: 'FRESH' | 'ACTIVE' | 'SYNCED' | 'STALE';
  items_count: number;
}

export interface DomainSummaryCommunity {
  id: string;
  level: number;
  domain_name?: string;
  domain?: string;
  summary_text: string;
  token_count: number;
  within_token_budget?: boolean;
  verified_token_bound?: boolean;
  entity_count?: number;
  rule_count?: number;
  member_rule_count?: number;
  authority_tier?: string;
  created_at?: string;
}

export interface CanonicalEntitySummary {
  id?: string;
  name: string;
  canonical_name?: string;
  entity_type: string;
  aliases: string[];
  description?: string;
  mention_count?: number;
  properties?: Record<string, any>;
}

export interface GraphVisualNode {
  id: string;
  label: string;
  type: string;
  authority?: number;
  status?: string;
  severity?: string;
  phase?: string;
  statement?: string;
  level?: number;
  token_count?: number;
}

export interface GraphVisualEdge {
  id: string;
  source: string;
  target: string;
  relation_type?: string;
  relationship_type?: string;
  relation?: string;
  confidence?: number;
  provenance?: string;
  status?: string;
}

export interface RaptorHierarchyData {
  root?: DomainSummaryCommunity;
  communities: DomainSummaryCommunity[];
  total_communities: number;
  token_bound_ceiling: number;
  all_within_bound: boolean;
}

export interface NodeLineageData {
  status: string;
  node_id: string;
  node: {
    id: string;
    label: string;
    code?: string;
    node_type: string;
    authority_level: number;
    status: string;
    component?: string;
    statement?: string;
    confidence?: number;
    aliases?: string[];
    created_at?: string;
  };
  from_source?: {
    document_id: string;
    title: string;
    document_code?: string;
    version_number?: number;
    authority_level?: number;
    governance_status?: string;
    effective_date?: string | null;
    expiration_date?: string | null;
    file_hash?: string;
  };
  supersedes_timeline: Array<{
    id?: string;
    relation_type?: string;
    source_id?: string;
    target_id?: string;
    version?: string;
    note?: string;
  }>;
  conflicts: Array<{
    conflict_id?: string;
    claim_a?: string;
    claim_b?: string;
    resolution_status?: string;
    resolution_notes?: string;
    created_at?: string;
  }>;
  overrides: Array<{
    exception_id?: string;
    scope_type?: string;
    scope_value?: string;
    justification?: string;
    approved_by?: string;
    window_start?: string | null;
    window_end?: string | null;
    status?: string;
  }>;
  governed_by: Array<{
    decision_id?: string;
    query?: string;
    state?: string;
    directive?: string;
    created_at?: string;
    relation_type?: string;
  }>;
  upstream_nodes: Array<{
    source_id: string;
    relationship: Record<string, any>;
  }>;
  downstream_nodes: Array<{
    target_id: string;
    relationship: Record<string, any>;
  }>;
  traversal_depth: number;
}

export interface GraphOverviewData {
  status?: string;
  workspace_id: string;
  workspace_name?: string;
  raptor_hierarchy?: RaptorHierarchyData;
  domain_summaries?: DomainSummaryCommunity[];
  communities?: DomainSummaryCommunity[];
  domain_summaries_count?: number;
  canonical_entities: CanonicalEntitySummary[];
  canonical_entities_count?: number;
  entities_by_type?: Record<string, number>;
  edge_metrics?: Record<string, number>;
  edge_types?: Record<string, number>;
  edge_counts?: Record<string, number>;
  total_edges?: number;
  active_rules_count?: number;
  relationships_count?: number;
  recent_edges?: Array<{
    id: string;
    relationship_type: string;
    source_id: string;
    target_id: string;
    confidence: number;
    provenance: string;
    approval_status: string;
  }>;
  nodes?: GraphVisualNode[];
  edges?: GraphVisualEdge[];
  subgraph?: {
    nodes: GraphVisualNode[];
    edges: GraphVisualEdge[];
  };
}

export interface ConflictRecordItem {
  id: string;
  workspace: string;
  source_a: string;
  source_a_title: string;
  source_b: string;
  source_b_title: string;
  claim_a: string;
  claim_b: string;
  resolution_status: string;
  resolution_notes: string;
  nli_contradiction_confidence?: number;
  authority_delta?: number;
  is_unresolved_tie?: boolean;
  created_at: string;
  updated_at: string;
}

export interface ZkAttestationEnvelope {
  proof_system: string;
  workspace_state_root: string;
  public_inputs: Record<string, any>;
  proof_b64: string;
  verified: boolean;
  generated_at: string;
}

export interface ZkAttestPayload {
  workspace_id: string;
  decision_type?: string;
  rule_id?: string;
  required_authority_floor?: number;
  evidence_status?: string;
  user_role?: string;
  backend?: string;
}

export interface ZkVerifyResponse {
  verified: boolean;
  proof_system: string;
  workspace_state_root: string;
  public_inputs: Record<string, any>;
  message: string;
}

export type EnterpriseOnboardingStep =
  | 'welcome'
  | 'grid'
  | 'ingest'
  | 'governance'
  | 'connect'
  | 'done';

export interface EnterpriseOnboardingState {
  completed: boolean;
  step: EnterpriseOnboardingStep | string;
}

export interface EnterpriseReadiness {
  status: string;
  enterprise_ready?: boolean;
  index_ready_reason?: string;
  service?: string;
  dependencies?: {
    postgresql_database?: string;
    qdrant_vector_store?: string;
    embedding_service?: string;
    tesseract_ocr?: string;
  };
}

export interface ConnectStatusResponse {
  mode: 'lore_connect' | 'cloudflare_tunnel' | 'local_only';
  status: string;
  local_mcp_status: string;
  cloud_relay_status: string;
  installation_id: string;
  public_mcp_url: string;
  public_base_url: string;
  cloud_relay_url: string;
  auth_status: string;
  secret_backend: string;
  last_connected_at?: string | null;
  last_probe_at?: string | null;
  last_error?: string;
  reconnect_attempts?: number;
  connected_clients: Array<{
    client_id: string;
    client_name: string;
    username?: string;
    workspace_id?: string;
    scopes?: string[];
    last_authorized_at?: number;
  }>;
  pending_consents: Array<{
    consent_id: string;
    client_id: string;
    client_name: string;
    scopes: string[];
    redirect_uri: string;
    expires_at?: number;
  }>;
  audit_events?: Array<{
    id: string;
    event_type: string;
    workspace_id?: string | null;
    username?: string | null;
    details: Record<string, any>;
    created_at: string;
  }>;
  instructions?: {
    ready: boolean;
    mode: string;
    public_mcp_url: string;
    chatgpt?: {
      title: string;
      steps: string[];
      limitations: string;
    };
    gemini?: {
      title: string;
      steps: string[];
      config_snippet: Record<string, any>;
      limitations: string;
    };
  };
}

export const api = new ApiClient();

// Explicit bindings to guarantee prototype availability across Turbopack HMR sessions
api.getConversations = api.getConversations.bind(api);
api.getConversation = api.getConversation.bind(api);
api.createConversation = api.createConversation.bind(api);
api.renameConversation = api.renameConversation.bind(api);
api.deleteConversation = api.deleteConversation.bind(api);
api.sendConversationMessage = api.sendConversationMessage.bind(api);
api.batchReviewAction = api.batchReviewAction.bind(api);
api.getConflicts = api.getConflicts.bind(api);
api.getCompliancePacks = api.getCompliancePacks.bind(api);
api.applyCompliancePack = api.applyCompliancePack.bind(api);
api.getConnectorsStatus = api.getConnectorsStatus.bind(api);
api.triggerConnectorSync = api.triggerConnectorSync.bind(api);
api.submitWebScraper = api.submitWebScraper.bind(api);
api.getGraphOverview = api.getGraphOverview.bind(api);
api.getNodeLineage = api.getNodeLineage.bind(api);
api.generateZkAttestation = api.generateZkAttestation.bind(api);
api.verifyZkAttestation = api.verifyZkAttestation.bind(api);
api.getDocsManifest = api.getDocsManifest.bind(api);
api.updateDocsSettings = api.updateDocsSettings.bind(api);
api.updateDocsContent = api.updateDocsContent.bind(api);
api.getDocsTelemetry = api.getDocsTelemetry.bind(api);
api.getDocsExportUrl = api.getDocsExportUrl.bind(api);
api.getOnboarding = api.getOnboarding.bind(api);
api.saveOnboarding = api.saveOnboarding.bind(api);
api.getReadiness = api.getReadiness.bind(api);
api.getConnectStatus = api.getConnectStatus.bind(api);
api.setConnectMode = api.setConnectMode.bind(api);
api.enrollConnect = api.enrollConnect.bind(api);
api.disconnectConnect = api.disconnectConnect.bind(api);
api.revokeConnect = api.revokeConnect.bind(api);
api.approveConnectConsent = api.approveConnectConsent.bind(api);
api.denyConnectConsent = api.denyConnectConsent.bind(api);

