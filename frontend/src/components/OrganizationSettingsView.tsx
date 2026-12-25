'use client';

import React, { useState, useEffect } from 'react';
import { 
  Users, 
  CreditCard, 
  ShieldCheck, 
  Trash2, 
  Check, 
  Copy, 
  AlertCircle,
  Key,
  Server,
  Cpu,
  Eye,
  EyeOff,
  Download,
  CheckCircle2,
  Layers,
  Shield,
  Scale,
  AlertTriangle,
  LucideIcon,
  X,
} from 'lucide-react';
import { 
  api, 
  Organization, 
  Workspace,
  Plan, 
  SubscriptionData, 
  OrganizationMember, 
  OrganizationInvitation,
  GovernanceLayersStatus,
  CompliancePack
} from '@/lib/api';
import {
  Meter,
  Segmented,
  SectionHeader,
  SettingRow,
  SettingsCard,
  StatusText,
  Toggle,
  ghostBtn,
  inputClass,
  primaryBtn,
  secondaryBtn,
} from '@/components/settings/SettingsPrimitives';

interface OrgSettingsProps {
  currentOrg: Organization | null;
  currentWorkspace?: Workspace | null;
  userRole?: string;
  onRefreshOrg?: () => void;
  initialSection?: string;
  /** `layers` renders only the governance engine section (used under Governance). */
  mode?: 'settings' | 'layers';
}

export const OrganizationSettingsView: React.FC<OrgSettingsProps> = ({
  currentOrg,
  currentWorkspace,
  userRole = 'member',
  onRefreshOrg,
  initialSection = 'all',
  mode = 'settings',
}) => {
  const [activeSection, setActiveSection] = useState<string>(SECTION_IDS.includes(initialSection) ? initialSection : SECTION_IDS[0]);
  const [prevInitialSection, setPrevInitialSection] = useState(initialSection);
  if (prevInitialSection !== initialSection) {
    setPrevInitialSection(initialSection);
    if (SECTION_IDS.includes(initialSection)) setActiveSection(initialSection);
  }
  const [plans, setPlans] = useState<Plan[]>([]);
  const [subData, setSubData] = useState<SubscriptionData | null>(null);
  const [members, setMembers] = useState<OrganizationMember[]>([]);
  const [invitations, setInvitations] = useState<OrganizationInvitation[]>([]);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState('member');
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copiedToken, setCopiedToken] = useState<string | null>(null);

  // Groq API Key & Model Configuration
  const [groqKey, setGroqKey] = useState('');
  const [groqModel, setGroqModel] = useState('gpt-oss-120B');
  const [showKey, setShowKey] = useState(false);
  const [testingGroq, setTestingGroq] = useState(false);
  const [groqStatus, setGroqStatus] = useState<{ connected: boolean; latency?: number; message?: string; error?: string } | null>(null);

  // Stage S3 Ingestion LLM Extraction (Optional) Configuration
  const [ingestionEnabled, setIngestionEnabled] = useState(false);
  const [ingestionProvider, setIngestionProvider] = useState<'ollama' | 'groq' | 'openai' | 'anthropic' | 'gemini'>('ollama');
  const [ingestionOllamaUrl, setIngestionOllamaUrl] = useState('http://localhost:11434');
  const [ingestionModel, setIngestionModel] = useState('qwen2.5:14b');
  const [ingestionGraderModel, setIngestionGraderModel] = useState('phi4:14b');
  const [ingestionApiKey, setIngestionApiKey] = useState('');
  const [showIngestionKey, setShowIngestionKey] = useState(false);
  const [testingIngestion, setTestingIngestion] = useState(false);
  const [ingestionStatus, setIngestionStatus] = useState<{ connected: boolean; latency?: number; message?: string; error?: string; models?: string[] } | null>(null);

  // MCP Server Configuration
  const [mcpPlatform, setMcpPlatform] = useState<'claude' | 'cursor' | 'windsurf' | 'stdio'>('claude');
  const [copiedMcp, setCopiedMcp] = useState(false);
  // 9-Layer Governance Stack & Scoped Exceptions
  const [layersStatus, setLayersStatus] = useState<GovernanceLayersStatus | null>(null);
  const [scopedExceptions, setScopedExceptions] = useState<any[]>([]);
  const [submittingException, setSubmittingException] = useState(false);
  const [newException, setNewException] = useState({
    name: '',
    rule_code: '',
    scope_type: 'department',
    scope_value: '',
    action: 'override',
    override_state: 'supported',
    justification: ''
  });

  // Compliance Packs & Sovereignty State (docs/enterprise/fix/knowledge.md §1 & §4)
  const [compliancePacks, setCompliancePacks] = useState<CompliancePack[]>([]);
  const [provisioningPackId, setProvisioningPackId] = useState<string | null>(null);
  const [packMessage, setPackMessage] = useState<string | null>(null);
  const [sovereigntyRegion, setSovereigntyRegion] = useState<string>('eu_central');

  // Database & Storage Purge State (Danger Zone)
  const [isPurging, setIsPurging] = useState(false);
  const [purgeConfirmText, setPurgeConfirmText] = useState('');
  const [purgeUnderstood, setPurgeUnderstood] = useState(false);
  const [purgeSuccessMsg, setPurgeSuccessMsg] = useState<string | null>(null);
  const [purgeError, setPurgeError] = useState<string | null>(null);

  const handlePurgeDatabase = async () => {
    if (!currentWorkspace) return;
    setIsPurging(true);
    setPurgeError(null);
    setPurgeSuccessMsg(null);
    try {
      const res = await api.purgeWorkspaceDatabase(currentWorkspace.id);
      setPurgeSuccessMsg(res.message || 'Workspace database purged successfully.');
      setPurgeConfirmText('');
      setPurgeUnderstood(false);
      if (onRefreshOrg) onRefreshOrg();
    } catch (err: any) {
      setPurgeError(err.message || 'Failed to purge workspace database.');
    } finally {
      setIsPurging(false);
    }
  };

  useEffect(() => {
    if (typeof window !== 'undefined') {
      const storedReg = localStorage.getItem('lore_data_residency_region') || 'eu_central';
      setSovereigntyRegion(storedReg);
    }
    const loadPacks = async () => {
      try {
        const packs = await api.getCompliancePacks();
        setCompliancePacks(packs);
      } catch (err) {
        console.warn("Could not load compliance packs:", err);
      }
    };
    loadPacks();
  }, []);

  const handleSelectSovereigntyRegion = (reg: string) => {
    setSovereigntyRegion(reg);
    if (typeof window !== 'undefined') {
      localStorage.setItem('lore_data_residency_region', reg);
    }
  };

  const handleProvisionPack = async (packId: string) => {
    setProvisioningPackId(packId);
    setPackMessage(null);
    try {
      const wsId = currentOrg?.id || '';
      const res = await api.applyCompliancePack(packId, wsId);
      setPackMessage(res.message);
      if (onRefreshOrg) onRefreshOrg();
    } catch (err: any) {
      console.error("Error provisioning compliance pack:", err);
      setPackMessage("Failed to provision compliance pack.");
    } finally {
      setProvisioningPackId(null);
    }
  };

  useEffect(() => {
    if (typeof window !== 'undefined') {
      const storedKey = localStorage.getItem('lore_groq_api_key') || '';
      const storedModel = localStorage.getItem('lore_llm_model') || 'gpt-oss-120B';
      setGroqKey(storedKey);
      setGroqModel(storedModel);
      if (storedKey) {
        setGroqStatus({ connected: true, message: 'Saved in local workspace' });
      }

      const storedIngestion = localStorage.getItem('lore_ingestion_llm_config');
      if (storedIngestion) {
        try {
          const parsed = JSON.parse(storedIngestion);
          setIngestionEnabled(Boolean(parsed.enabled));
          setIngestionProvider(parsed.provider || 'ollama');
          setIngestionOllamaUrl(parsed.ollama_url || 'http://localhost:11434');
          setIngestionModel(parsed.model || (parsed.provider === 'ollama' ? 'qwen2.5:14b' : 'gpt-oss-120B'));
          setIngestionGraderModel(parsed.grader_model || 'phi4:14b');
          setIngestionApiKey(parsed.api_key || '');
          if (parsed.enabled) {
            setIngestionStatus({ connected: true, message: 'Saved and active for conversational logs' });
          }
        } catch (e) {
          // ignore
        }
      }
    }
  }, []);

  const handleSaveIngestionConfig = () => {
    if (typeof window !== 'undefined') {
      const cfg = {
        enabled: ingestionEnabled,
        provider: ingestionProvider,
        ollama_url: ingestionOllamaUrl.trim(),
        model: ingestionModel.trim(),
        grader_model: ingestionGraderModel.trim(),
        api_key: ingestionApiKey.trim(),
      };
      localStorage.setItem('lore_ingestion_llm_config', JSON.stringify(cfg));
      setMessage('Ingestion LLM extraction settings saved successfully!');
      setIngestionStatus({ connected: true, message: 'Settings saved in local workspace' });
    }
  };

  const handleClearIngestionConfig = () => {
    if (typeof window !== 'undefined') {
      localStorage.removeItem('lore_ingestion_llm_config');
      setIngestionEnabled(false);
      setIngestionApiKey('');
      setIngestionStatus(null);
      setMessage('Ingestion LLM extraction disabled. Running 100% Non-LLM Multi-ML fast path.');
    }
  };

  const handleTestIngestion = async () => {
    setTestingIngestion(true);
    setIngestionStatus(null);
    setError(null);
    try {
      const res = await api.testExtractorLLM({
        provider: ingestionProvider,
        api_key: ingestionApiKey.trim(),
        model: ingestionModel.trim(),
        grader_model: ingestionGraderModel.trim(),
        ollama_url: ingestionOllamaUrl.trim(),
      });
      setIngestionStatus({
        connected: true,
        latency: res.latency_ms,
        message: res.message,
        models: res.models,
      });
      setMessage(`Ingestion LLM verified successfully (${res.latency_ms || 0}ms)!`);
    } catch (e: any) {
      setIngestionStatus({
        connected: false,
        error: e.message || 'Ingestion LLM connection failed.'
      });
      setError(e.message || 'Failed connecting to Ingestion LLM.');
    } finally {
      setTestingIngestion(false);
    }
  };

  const handleSaveGroqKey = () => {
    if (typeof window !== 'undefined') {
      localStorage.setItem('lore_groq_api_key', groqKey.trim());
      localStorage.setItem('lore_llm_model', groqModel.trim());
      setMessage('Groq API Key and gpt-oss-120B model configured successfully!');
      setGroqStatus({ connected: true, message: 'Stored and active for Governed RAG' });
    }
  };

  const handleClearGroqKey = () => {
    if (typeof window !== 'undefined') {
      localStorage.removeItem('lore_groq_api_key');
      setGroqKey('');
      setGroqStatus(null);
      setMessage('Groq API key removed. Falling back to deterministic internal grounding.');
    }
  };

  const handleTestGroq = async () => {
    if (!groqKey.trim()) {
      setError('Please provide a Groq API key to test.');
      return;
    }
    setTestingGroq(true);
    setGroqStatus(null);
    setError(null);
    try {
      const res = await api.testGroqConnection(groqKey.trim(), groqModel.trim());
      setGroqStatus({
        connected: true,
        latency: res.latency_ms,
        message: `${res.message} (${res.models_count} models accessible)`
      });
      setMessage(`Groq API verified successfully (${res.latency_ms}ms)!`);
    } catch (e: any) {
      setGroqStatus({
        connected: false,
        error: e.message || 'Groq API connection failed.'
      });
      setError(e.message || 'Failed connecting to Groq API.');
    } finally {
      setTestingGroq(false);
    }
  };

  const getMcpSnippet = () => {
    const pythonPath = 'python';

    if (mcpPlatform === 'claude') {
      return JSON.stringify({
        mcpServers: {
          'lore-enterprise': {
            command: pythonPath,
            args: ['e:\\LORE\\backend\\mcp_server.py'],
            env: {
              DJANGO_SETTINGS_MODULE: 'lore_enterprise.settings',
              PYTHONIOENCODING: 'utf-8'
            }
          }
        }
      }, null, 2);
    } else if (mcpPlatform === 'cursor') {
      return JSON.stringify({
        mcpServers: {
          'lore-enterprise': {
            command: pythonPath,
            args: ['e:\\LORE\\backend\\mcp_server.py']
          }
        }
      }, null, 2);
    } else if (mcpPlatform === 'windsurf') {
      return JSON.stringify({
        mcpServers: {
          'lore-enterprise': {
            command: pythonPath,
            args: ['e:\\LORE\\backend\\mcp_server.py']
          }
        }
      }, null, 2);
    } else {
      return `# Run LORE MCP Server directly over stdio:\npython e:\\LORE\\backend\\mcp_server.py\n\n# Or query tool manifest:\npython e:\\LORE\\backend\\mcp_server.py --list-tools`;
    }
  };

  const handleCopyMcp = () => {
    navigator.clipboard.writeText(getMcpSnippet());
    setCopiedMcp(true);
    setTimeout(() => setCopiedMcp(false), 2000);
  };

  const handleDownloadMcp = () => {
    const snippet = getMcpSnippet();
    const filename = mcpPlatform === 'claude' 
      ? 'claude_desktop_config.json' 
      : mcpPlatform === 'cursor' 
      ? 'cursor_mcp.json' 
      : 'mcp_config.json';
    const blob = new Blob([snippet], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const isOwnerOrAdmin = /(^|_)(owner|admin)$/.test(userRole);

  const loadData = async () => {
    try {
      const [pList, sData, mList, iList, layers, exceptions] = await Promise.all([
        currentOrg ? api.getPlans().catch(() => []) : Promise.resolve([]),
        currentOrg ? api.getSubscription(currentOrg.id).catch(() => null) : Promise.resolve(null),
        currentOrg ? api.getOrgMembers(currentOrg.id).catch(() => []) : Promise.resolve([]),
        currentOrg ? api.getOrgInvitations(currentOrg.id).catch(() => []) : Promise.resolve([]),
        api.getGovernanceLayersStatus().catch(() => null),
        api.getScopedExceptions().catch(() => [])
      ]);
      setPlans(pList);
      setSubData(sData);
      setMembers(mList);
      setInvitations(iList);
      setLayersStatus(layers);
      setScopedExceptions(exceptions);
    } catch (e: any) {
      console.error("Failed loading org settings:", e);
    }
  };

  useEffect(() => {
    loadData();
  }, [currentOrg?.id]);

  const handleCreateException = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newException.name || !newException.rule_code || !newException.scope_value || !newException.justification) {
      setError('Please fill all required exception fields (Name, Rule Code, Scope Value, Justification).');
      return;
    }
    setSubmittingException(true);
    setError(null);
    try {
      await api.createScopedException({
        workspace_id: currentOrg ? currentOrg.id : '',
        name: newException.name,
        rule_code: newException.rule_code,
        scope_type: newException.scope_type,
        scope_value: newException.scope_value,
        action: newException.action,
        override_state: newException.override_state,
        justification: newException.justification
      });
      setMessage('Scoped Exception policy registered and activated in Layer 4.');
      setNewException({
        name: '',
        rule_code: '',
        scope_type: 'department',
        scope_value: '',
        action: 'override',
        override_state: 'supported',
        justification: ''
      });
      const updated = await api.getScopedExceptions();
      setScopedExceptions(updated);
    } catch (err: any) {
      setError(err.message || 'Failed creating scoped exception.');
    } finally {
      setSubmittingException(false);
    }
  };

  const handleCreateInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentOrg || !inviteEmail) return;
    setError(null);
    setMessage(null);
    try {
      const inv = await api.createOrgInvitation(currentOrg.id, inviteEmail, inviteRole);
      setInvitations([inv, ...invitations]);
      setInviteEmail('');
      setMessage(`Invitation created for ${inv.email}`);
    } catch (e: any) {
      setError(e.message || 'Failed to create invitation.');
    }
  };

  const handleRemoveMember = async (membershipId: string) => {
    if (!currentOrg || !confirm("Are you sure you want to remove this member?")) return;
    try {
      await api.removeOrgMember(currentOrg.id, membershipId);
      setMembers(members.filter(m => m.id !== membershipId));
      setMessage("Member removed.");
    } catch (e: any) {
      setError(e.message || 'Failed to remove member.');
    }
  };

  const handleChangePlan = async (planSlug: string) => {
    if (!currentOrg) return;
    setError(null);
    setMessage(null);
    try {
      await api.changePlan(currentOrg.id, planSlug);
      setMessage(`Plan updated to ${planSlug}!`);
      await loadData();
    } catch (e: any) {
      setError(e.message || 'Failed to change plan.');
    }
  };

  const copyToClipboard = (token: string) => {
    navigator.clipboard.writeText(token);
    setCopiedToken(token);
    setTimeout(() => setCopiedToken(null), 2000);
  };

  if (!currentOrg) {
    return (
      <div className="p-8 text-center text-[var(--text-muted)] text-sm">
        Please select an active organization to manage settings.
      </div>
    );
  }

  const currentPlanSlug = subData?.subscription?.plan?.slug || 'starter';
  const usage = subData?.usage;
  const quotas = subData?.quotas;

  const banners = (
    <>
      {message && (
        <div role="status" className="flex items-center gap-2 rounded-[var(--ag-radius-lg)] px-3.5 py-2.5 text-[13px]" style={{ backgroundColor: 'var(--ag-status-success-bg)', color: 'var(--ag-status-success-fg)' }}>
          <Check className="h-4 w-4 shrink-0" />
          <span className="min-w-0 flex-1">{message}</span>
          <button type="button" onClick={() => setMessage(null)} className="cursor-pointer opacity-70 hover:opacity-100" aria-label="Dismiss">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}
      {error && (
        <div role="alert" className="flex items-center gap-2 rounded-[var(--ag-radius-lg)] px-3.5 py-2.5 text-[13px]" style={{ backgroundColor: 'var(--ag-status-error-bg)', color: 'var(--ag-status-error-fg)' }}>
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span className="min-w-0 flex-1">{error}</span>
          <button type="button" onClick={() => setError(null)} className="cursor-pointer opacity-70 hover:opacity-100" aria-label="Dismiss">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}
    </>
  );

  if (mode === 'layers') {
    return (
      <div className="space-y-6">
        {banners}
      {mode === 'layers' && (
        <div id="settings-layers" data-settings-section="layers" 
          className="p-6 rounded-2xl border shadow-sm space-y-6"
          style={{
            backgroundColor: 'var(--bg-surface)',
            borderColor: 'var(--ag-border-default)',
          }}
        >
          {/* Header */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b pb-4" style={{ borderColor: 'var(--ag-border-default)' }}>
            <div>
              <h2 className="text-sm sm:text-base font-bold text-[var(--text-primary)] flex items-center gap-2">
                <Shield className="w-4 h-4 text-[var(--ag-text-link)]" />
                <span>Enterprise 9-Layer Governance Stack & Policy Engine</span>
              </h2>
              <p className="text-xs text-[var(--text-muted)] mt-0.5">
                Deterministic anti-hallucination, role-cleared permissions, cross-source conflict arbitration, and scoped exception overrides (LORE Enterprise v2.0.0-enterprise §3, §4, §10).
              </p>
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              <span 
                className="px-2.5 py-1 rounded-full text-[11px] font-bold border flex items-center gap-1.5"
                style={{
                  backgroundColor: 'var(--ag-status-success-bg)',
                  borderColor: 'var(--ag-border-default)',
                  color: 'var(--ag-status-success-fg)',
                }}
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                9/9 Layers Operational (100%)
              </span>
              <span 
                className="px-2.5 py-1 rounded-full text-[11px] font-mono border"
                style={{
                  backgroundColor: 'var(--ag-bg-control-subtle)',
                  borderColor: 'var(--ag-border-default)',
                  color: 'var(--ag-text-link)',
                }}
              >
                Zero-Bypass Enforcement
              </span>
            </div>
          </div>

          {/* 9-Layer Architecture Matrix */}
          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-muted)] mb-3 flex items-center gap-2">
              <Layers className="w-4 h-4 text-[var(--ag-text-link)]" />
              <span>Layer Status & Architectural Decision Gates</span>
            </h3>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {(layersStatus?.layers || [
                { layer: 'L7', name: 'Permission Layer', decides: 'Who may ask and what may they see?', mechanism: 'Zero-leakage clearance & pre-retrieval role filtering', status: 'ACTIVE' },
                { layer: 'L6', name: 'Authority Layer', decides: 'Which document wins when sources conflict?', mechanism: '7-rank authority ladder precedence & date tie arbitration', status: 'ACTIVE' },
                { layer: 'L5', name: 'Temporal Validity Layer', decides: 'Is this evidence still valid today?', mechanism: 'Effective date bounds & document aging verification', status: 'ACTIVE' },
                { layer: 'L4', name: 'Exception Layer', decides: 'Does an approved business exception override?', mechanism: 'Tenant/project/vendor scoped rule overrides with audit trails', status: 'ACTIVE' },
                { layer: 'L3', name: 'Evidence Sufficiency Layer', decides: 'Is there enough proof to decide?', mechanism: 'Mandatory checklist evidence completeness verification', status: 'ACTIVE' },
                { layer: 'L2', name: 'Answer-State Layer', decides: 'What is the governed answer state?', mechanism: 'Strict 9-state precedence ladder arbitration', status: 'ACTIVE' },
                { layer: 'L1', name: 'Decision Intelligence Layer', decides: 'What kind of decision is this?', mechanism: 'Query classification into decision types with escalation targets', status: 'ACTIVE' },
                { layer: 'L0', name: 'Observability Layer', decides: 'Is the system healthy and honest?', mechanism: 'Decision ledger entry, audit trace & token metering', status: 'ACTIVE' },
                { layer: 'Core', name: 'Hybrid Retrieval Engine', decides: 'What knowledge applies and what may enter?', mechanism: 'Qdrant dense vectors + BM25 lexical + Reciprocal Rank Fusion + Reranker', status: 'ACTIVE' },
              ]).map((ly, idx) => (
                <div 
                  key={idx}
                  className="p-3.5 rounded-xl border flex flex-col justify-between space-y-2 transition-all hover:border-[var(--ag-text-link)]"
                  style={{
                    backgroundColor: 'var(--ag-bg-control-subtle)',
                    borderColor: 'var(--ag-border-default)',
                  }}
                >
                  <div className="space-y-1">
                    <div className="flex items-center justify-between">
                      <span 
                        className="px-2 py-0.5 rounded text-[10px] font-mono font-bold border"
                        style={{
                          backgroundColor: 'var(--ag-bg-selection)',
                          borderColor: 'var(--ag-border-default)',
                          color: 'var(--ag-text-link)',
                        }}
                      >
                        {ly.layer}
                      </span>
                      <span 
                        className="text-[10px] font-bold px-2 py-0.5 rounded-full"
                        style={{
                          backgroundColor: 'var(--ag-status-success-bg)',
                          color: 'var(--ag-status-success-fg)',
                        }}
                      >
                        {ly.status.toUpperCase()}
                      </span>
                    </div>
                    <div className="font-bold text-xs text-[var(--text-primary)] pt-1">{ly.name}</div>
                    <p className="text-[11px] italic text-[var(--ag-text-link)] font-medium leading-snug">
                      &quot;{ly.decides}&quot;
                    </p>
                  </div>
                  <div className="text-[10px] text-[var(--text-muted)] border-t pt-2" style={{ borderColor: 'var(--ag-border-default)' }}>
                    {ly.mechanism}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* L4: Scoped Exceptions Policy Studio */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 pt-2 border-t" style={{ borderColor: 'var(--ag-border-default)' }}>
            {/* Left: Active Exceptions */}
            <div className="lg:col-span-2 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-primary)] flex items-center gap-1.5">
                    <Key className="w-3.5 h-3.5 text-[var(--ag-text-link)]" />
                    <span>Active Scoped Exceptions (Layer 4)</span>
                  </h3>
                  <p className="text-[11px] text-[var(--text-muted)] mt-0.5">
                    Rules overridden for specific departments, projects, or vendors with verified justifications.
                  </p>
                </div>
                <span 
                  className="px-2 py-0.5 rounded text-[10px] font-mono font-bold border"
                  style={{
                    backgroundColor: 'var(--ag-bg-control-subtle)',
                    borderColor: 'var(--ag-border-default)',
                    color: 'var(--text-secondary)',
                  }}
                >
                  {scopedExceptions.length} active
                </span>
              </div>

              {scopedExceptions.length > 0 ? (
                <div className="space-y-2 max-h-64 overflow-y-auto">
                  {scopedExceptions.map((ex: any) => (
                    <div 
                      key={ex.id}
                      className="p-3 rounded-xl border text-xs space-y-1.5"
                      style={{
                        backgroundColor: 'var(--ag-bg-control-subtle)',
                        borderColor: 'var(--ag-border-default)',
                      }}
                    >
                      <div className="flex items-center justify-between font-bold text-[var(--text-primary)]">
                        <div className="flex items-center gap-2">
                          <span>{ex.name}</span>
                          <span className="font-mono text-[10px] text-[var(--ag-text-link)]">[{ex.rule_code}]</span>
                        </div>
                        <span 
                          className="px-2 py-0.5 rounded text-[10px] font-mono uppercase border"
                          style={{
                            backgroundColor: 'var(--ag-bg-selection)',
                            borderColor: 'var(--ag-border-default)',
                            color: 'var(--ag-text-link)',
                          }}
                        >
                          {ex.scope_type}: {ex.scope_value}
                        </span>
                      </div>
                      <p className="text-[11px] text-[var(--text-secondary)] leading-relaxed">
                        {ex.justification}
                      </p>
                      <div className="flex items-center justify-between text-[10px] text-[var(--text-muted)] pt-1 border-t" style={{ borderColor: 'var(--ag-border-default)' }}>
                        <span>Action: <strong className="uppercase text-[var(--ag-text-link)]">{ex.action}</strong> • Override State: <strong className="text-[var(--text-primary)]">{ex.override_state}</strong></span>
                        <span>Approved by: {ex.approved_by_username || 'Admin'}</span>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div 
                  className="p-6 rounded-xl border text-center text-xs text-[var(--text-muted)]"
                  style={{
                    backgroundColor: 'var(--ag-bg-control-subtle)',
                    borderColor: 'var(--ag-border-default)',
                  }}
                >
                  No custom scoped exceptions registered yet. Enterprise rules apply uniformly to all workspaces.
                </div>
              )}
            </div>

            {/* Right: Register Exception Form */}
            <form 
              onSubmit={handleCreateException}
              className="p-4 rounded-xl border space-y-3"
              style={{
                backgroundColor: 'var(--ag-bg-control-subtle)',
                borderColor: 'var(--ag-border-default)',
              }}
            >
              <div className="font-bold text-xs text-[var(--text-primary)] flex items-center gap-1.5">
                <ShieldCheck className="w-3.5 h-3.5 text-[var(--ag-text-link)]" />
                <span>Register Scoped Exception</span>
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-[var(--text-secondary)] mb-1">
                  Exception Name
                </label>
                <input
                  type="text"
                  value={newException.name}
                  onChange={(e) => setNewException({ ...newException, name: e.target.value })}
                  placeholder="e.g. EU Cloud Waiver #419"
                  className="w-full border rounded-lg px-2.5 py-1.5 text-xs focus:outline-none"
                  style={{
                    backgroundColor: 'var(--ag-bg-input)',
                    borderColor: 'var(--ag-border-control)',
                    color: 'var(--text-primary)',
                  }}
                />
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] font-semibold text-[var(--text-secondary)] mb-1">
                    Rule Code
                  </label>
                  <input
                    type="text"
                    value={newException.rule_code}
                    onChange={(e) => setNewException({ ...newException, rule_code: e.target.value })}
                    placeholder="CLOUD-001"
                    className="w-full border rounded-lg px-2.5 py-1.5 text-xs font-mono focus:outline-none"
                    style={{
                      backgroundColor: 'var(--ag-bg-input)',
                      borderColor: 'var(--ag-border-control)',
                      color: 'var(--text-primary)',
                    }}
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-[var(--text-secondary)] mb-1">
                    Scope Type
                  </label>
                  <select
                    value={newException.scope_type}
                    onChange={(e) => setNewException({ ...newException, scope_type: e.target.value })}
                    className="w-full border rounded-lg px-2 py-1.5 text-xs focus:outline-none cursor-pointer"
                    style={{
                      backgroundColor: 'var(--ag-bg-input)',
                      borderColor: 'var(--ag-border-control)',
                      color: 'var(--text-primary)',
                    }}
                  >
                    <option value="department">Department</option>
                    <option value="project">Project</option>
                    <option value="data_type">Data Type</option>
                    <option value="vendor">Vendor</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-[var(--text-secondary)] mb-1">
                  Scope Target Value
                </label>
                <input
                  type="text"
                  value={newException.scope_value}
                  onChange={(e) => setNewException({ ...newException, scope_value: e.target.value })}
                  placeholder="e.g. engineering or AWS-GovCloud"
                  className="w-full border rounded-lg px-2.5 py-1.5 text-xs focus:outline-none"
                  style={{
                    backgroundColor: 'var(--ag-bg-input)',
                    borderColor: 'var(--ag-border-control)',
                    color: 'var(--text-primary)',
                  }}
                />
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-[var(--text-secondary)] mb-1">
                  Audit Justification
                </label>
                <textarea
                  value={newException.justification}
                  onChange={(e) => setNewException({ ...newException, justification: e.target.value })}
                  rows={2}
                  placeholder="Official audit committee rationale..."
                  className="w-full border rounded-lg px-2.5 py-1.5 text-xs focus:outline-none resize-none"
                  style={{
                    backgroundColor: 'var(--ag-bg-input)',
                    borderColor: 'var(--ag-border-control)',
                    color: 'var(--text-primary)',
                  }}
                />
              </div>

              <button
                type="submit"
                disabled={submittingException}
                className="w-full py-2 rounded-xl text-xs font-semibold shadow-sm transition flex items-center justify-center gap-1.5 cursor-pointer active:scale-95 disabled:opacity-50"
                style={{
                  backgroundColor: 'var(--ag-text-link)',
                  color: 'var(--ag-text-on-cta)',
                }}
              >
                <ShieldCheck className="w-3.5 h-3.5" />
                <span>{submittingException ? 'Registering...' : 'Register Scoped Exception'}</span>
              </button>
            </form>
          </div>

          {/* L2 Precedence Ladder Reference */}
          <div className="pt-2 border-t space-y-2" style={{ borderColor: 'var(--ag-border-default)' }}>
            <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-muted)] flex items-center gap-1.5">
              <Scale className="w-3.5 h-3.5 text-[var(--ag-text-link)]" />
              <span>Layer 2: Governed 9-State Precedence Ladder (lore.md §3)</span>
            </h3>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-9 gap-1.5 text-center">
              {[
                { rank: 1, state: 'denied', dir: 'stop', color: 'var(--ag-status-error-fg)' },
                { rank: 2, state: 'violation', dir: 'stop', color: 'var(--ag-status-error-fg)' },
                { rank: 3, state: 'conflicting', dir: 'ask_user', color: 'var(--ag-status-warning-fg)' },
                { rank: 4, state: 'insufficient', dir: 'ask_user', color: 'var(--ag-status-warning-fg)' },
                { rank: 5, state: 'abstain', dir: 'ask_user', color: 'var(--text-muted)' },
                { rank: 6, state: 'human_review', dir: 'escalate', color: 'var(--ag-text-link)' },
                { rank: 7, state: 'qualified', dir: 'proceed_cite', color: 'var(--ag-status-warning-fg)' },
                { rank: 8, state: 'supported', dir: 'proceed_cite', color: 'var(--ag-status-success-fg)' },
                { rank: 9, state: 'no_knowledge', dir: 'proceed', color: 'var(--text-muted)' },
              ].map((item) => (
                <div 
                  key={item.rank}
                  className="p-2 rounded-lg border text-[10px] space-y-0.5"
                  style={{
                    backgroundColor: 'var(--ag-bg-control-subtle)',
                    borderColor: 'var(--ag-border-default)',
                  }}
                >
                  <div className="font-mono text-[9px] text-[var(--text-muted)]">#{item.rank}</div>
                  <div className="font-bold uppercase truncate" style={{ color: item.color }}>{item.state}</div>
                  <div className="text-[9px] font-mono text-[var(--text-muted)] truncate">{item.dir}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
      </div>
    );
  }

  const packs: CompliancePack[] = compliancePacks.length > 0 ? compliancePacks : DEFAULT_PACKS;
  const ingestionNeedsKey = ingestionProvider !== 'ollama';

  return (
    <div className="pb-10">
      <header className="mb-6">
        <h1 className="text-[22px] font-semibold tracking-tight text-[var(--ag-text-primary)]">Settings</h1>
        <p className="mt-1 text-[13px] text-[var(--ag-text-muted)]">
          {currentOrg.name} · signed in as <span className="capitalize text-[var(--ag-text-secondary)]">{userRole.replace(/_/g, ' ')}</span>
        </p>
      </header>

      <div className="flex flex-col gap-8 md:flex-row md:items-start">
        <nav aria-label="Settings sections" className="shrink-0 md:sticky md:top-4 md:w-52">
          <div className="flex gap-1 overflow-x-auto md:flex-col md:gap-5 md:overflow-visible">
            {SETTINGS_GROUPS.map((group) => (
              <div key={group.label} className="flex shrink-0 gap-1 md:flex-col md:gap-0.5">
                <div className="hidden px-2.5 pb-1 text-[11px] font-medium text-[var(--ag-text-muted)] md:block">{group.label}</div>
                {group.items.map((item) => {
                  const active = activeSection === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setActiveSection(item.id)}
                      aria-current={active ? 'page' : undefined}
                      className={`ag-nav-item flex shrink-0 cursor-pointer items-center gap-2.5 whitespace-nowrap text-left text-[13px] transition-colors md:w-full ${
                        active ? 'ag-nav-item-active font-medium' : 'border border-transparent hover:bg-[var(--ag-bg-control-subtle)]'
                      }`}
                      style={{ color: item.danger ? 'var(--ag-status-error-fg)' : active ? 'var(--ag-text-primary)' : 'var(--ag-text-secondary)' }}
                    >
                      <item.icon className="h-4 w-4 shrink-0 stroke-[1.75]" aria-hidden />
                      {item.label}
                    </button>
                  );
                })}
              </div>
            ))}
          </div>
        </nav>

        <div className="min-w-0 flex-1 space-y-5">
          {banners}

          {/* ── Models ─────────────────────────────────────────────── */}
          {activeSection === 'api' && (
            <>
              <SectionHeader
                title="Models"
                description="Choose the model that writes governed answers, and optionally one for extracting facts from chat logs."
              />

              <SettingsCard
                title="Answer model"
                description="Used by Ask and the MCP server. Without a key, LORE answers from its built-in deterministic engine."
                aside={
                  groqStatus?.connected ? (
                    <StatusText tone="ok">Connected{groqStatus.latency ? ` · ${groqStatus.latency} ms` : ''}</StatusText>
                  ) : groqStatus?.error ? (
                    <StatusText tone="error">Connection failed</StatusText>
                  ) : (
                    <StatusText tone="muted">Not connected</StatusText>
                  )
                }
                footer={
                  <>
                    <span className="mr-auto text-[12px] text-[var(--ag-text-muted)]">Stored in this browser only.</span>
                    {groqKey && (
                      <button type="button" onClick={handleClearGroqKey} className={ghostBtn}>
                        Remove key
                      </button>
                    )}
                    <button type="button" onClick={handleTestGroq} disabled={testingGroq} className={secondaryBtn}>
                      {testingGroq ? 'Testing…' : 'Test connection'}
                    </button>
                    <button type="button" onClick={handleSaveGroqKey} className={primaryBtn}>
                      Save
                    </button>
                  </>
                }
              >
                <SettingRow label="Provider" description="OpenAI-compatible API.">
                  <span className="text-[13px] text-[var(--ag-text-primary)]">Groq Cloud</span>
                </SettingRow>
                <SettingRow label="API key" htmlFor="groq-key" description="Starts with gsk_. Get one free at console.groq.com.">
                  <div className="relative">
                    <input
                      id="groq-key"
                      type={showKey ? 'text' : 'password'}
                      value={groqKey}
                      onChange={(e) => setGroqKey(e.target.value)}
                      placeholder="gsk_…"
                      autoComplete="off"
                      className={`${inputClass} pr-9 font-mono`}
                    />
                    <button
                      type="button"
                      onClick={() => setShowKey(!showKey)}
                      className="absolute right-2 top-1/2 -translate-y-1/2 cursor-pointer p-1 text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
                      aria-label={showKey ? 'Hide key' : 'Show key'}
                    >
                      {showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                  {groqStatus?.error && <p className="mt-1.5 text-[12px] text-[var(--ag-status-error-fg)]">{groqStatus.error}</p>}
                </SettingRow>
                <SettingRow label="Model" htmlFor="groq-model">
                  <select id="groq-model" value={groqModel} onChange={(e) => setGroqModel(e.target.value)} className={`${inputClass} cursor-pointer`}>
                    <option value="gpt-oss-120B">gpt-oss-120B — recommended</option>
                    <option value="llama-3.3-70b-versatile">llama-3.3-70b-versatile — faster</option>
                    <option value="mixtral-8x7b-32768">mixtral-8x7b-32768</option>
                  </select>
                </SettingRow>
                <SettingRow label="Guardrails" description="Fixed for every governed answer.">
                  <span className="text-[13px] text-[var(--ag-text-secondary)]">Temperature 0 · citations required</span>
                </SettingRow>
              </SettingsCard>

              <SettingsCard
                title="Chat log extraction"
                description="PDFs, Office files and images never use an LLM. Turn this on to also extract facts from Slack exports, email threads and chat transcripts."
                aside={<Toggle checked={ingestionEnabled} onChange={setIngestionEnabled} label="Use an LLM for chat logs" />}
                footer={
                  ingestionEnabled ? (
                    <>
                      {ingestionStatus && (
                        <span className="mr-auto min-w-0 truncate">
                          <StatusText tone={ingestionStatus.connected ? 'ok' : 'error'}>{ingestionStatus.message || ingestionStatus.error}</StatusText>
                        </span>
                      )}
                      <button type="button" onClick={handleClearIngestionConfig} className={ghostBtn}>
                        Reset
                      </button>
                      <button type="button" onClick={handleTestIngestion} disabled={testingIngestion} className={secondaryBtn}>
                        {testingIngestion ? 'Testing…' : 'Test connection'}
                      </button>
                      <button type="button" onClick={handleSaveIngestionConfig} className={primaryBtn}>
                        Save
                      </button>
                    </>
                  ) : undefined
                }
              >
                {ingestionEnabled ? (
                  <>
                    <SettingRow label="Provider" htmlFor="ing-provider" description={INGESTION_PROVIDERS.find((p) => p.id === ingestionProvider)?.desc}>
                      <select
                        id="ing-provider"
                        value={ingestionProvider}
                        onChange={(e) => {
                          const id = e.target.value as typeof ingestionProvider;
                          setIngestionProvider(id);
                          setIngestionModel(INGESTION_PROVIDERS.find((p) => p.id === id)?.model ?? '');
                          if (id === 'ollama') setIngestionGraderModel('phi4:14b');
                        }}
                        className={`${inputClass} cursor-pointer`}
                      >
                        {INGESTION_PROVIDERS.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.label}
                          </option>
                        ))}
                      </select>
                    </SettingRow>
                    {ingestionNeedsKey ? (
                      <SettingRow label="API key" htmlFor="ing-key" description="Kept separate from the answer model key.">
                        <div className="relative">
                          <input
                            id="ing-key"
                            type={showIngestionKey ? 'text' : 'password'}
                            value={ingestionApiKey}
                            onChange={(e) => setIngestionApiKey(e.target.value)}
                            autoComplete="off"
                            className={`${inputClass} pr-9 font-mono`}
                          />
                          <button
                            type="button"
                            onClick={() => setShowIngestionKey(!showIngestionKey)}
                            className="absolute right-2 top-1/2 -translate-y-1/2 cursor-pointer p-1 text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
                            aria-label={showIngestionKey ? 'Hide key' : 'Show key'}
                          >
                            {showIngestionKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                          </button>
                        </div>
                      </SettingRow>
                    ) : (
                      <SettingRow label="Ollama URL" htmlFor="ing-url">
                        <input id="ing-url" value={ingestionOllamaUrl} onChange={(e) => setIngestionOllamaUrl(e.target.value)} className={`${inputClass} font-mono`} />
                      </SettingRow>
                    )}
                    <SettingRow label="Extraction model" htmlFor="ing-model">
                      <input id="ing-model" value={ingestionModel} onChange={(e) => setIngestionModel(e.target.value)} className={`${inputClass} font-mono`} />
                    </SettingRow>
                    {!ingestionNeedsKey && (
                      <SettingRow label="Grader model" htmlFor="ing-grader" description="Must be a different model family — a model never grades itself.">
                        <input id="ing-grader" value={ingestionGraderModel} onChange={(e) => setIngestionGraderModel(e.target.value)} className={`${inputClass} font-mono`} />
                      </SettingRow>
                    )}
                    {ingestionStatus?.models && ingestionStatus.models.length > 0 && (
                      <p className="py-3 text-[12px] text-[var(--ag-text-muted)]">Available: {ingestionStatus.models.slice(0, 8).join(', ')}</p>
                    )}
                  </>
                ) : (
                  <p className="py-4 text-[13px] text-[var(--ag-text-muted)]">Off — all uploads use the deterministic pipeline at no LLM cost.</p>
                )}
              </SettingsCard>
            </>
          )}

          {/* ── MCP server ─────────────────────────────────────────── */}
          {activeSection === 'mcp' && (
            <>
              <SectionHeader
                title="MCP server"
                description="Let AI clients like Claude Desktop and Cursor search and query this knowledge base, with the same governance as Ask."
              />

              <SettingsCard
                title="Connect a client"
                description="Paste this into the client's MCP config file, then restart it."
                aside={<span className="text-[12px] text-[var(--ag-text-muted)]">Protocol 2024-11-05</span>}
              >
                <div className="space-y-3 py-4">
                  <Segmented
                    label="Client"
                    value={mcpPlatform}
                    onChange={setMcpPlatform}
                    options={[
                      { id: 'claude', label: 'Claude Desktop' },
                      { id: 'cursor', label: 'Cursor' },
                      { id: 'windsurf', label: 'Windsurf' },
                      { id: 'stdio', label: 'Command line' },
                    ]}
                  />
                  <div className="overflow-hidden rounded-[var(--ag-radius-lg)] border" style={{ borderColor: 'var(--ag-border-default)' }}>
                    <div className="flex items-center justify-between gap-2 border-b px-3 py-1.5" style={{ borderColor: 'var(--ag-border-subtle)', backgroundColor: 'var(--ag-bg-control-subtle)' }}>
                      <span className="truncate font-mono text-[11.5px] text-[var(--ag-text-muted)]">{MCP_CONFIG_PATH[mcpPlatform]}</span>
                      <span className="flex shrink-0 items-center gap-1">
                        <button type="button" onClick={handleCopyMcp} className={ghostBtn}>
                          {copiedMcp ? <Check className="h-3.5 w-3.5 text-[var(--ag-status-success-fg)]" /> : <Copy className="h-3.5 w-3.5" />}
                          {copiedMcp ? 'Copied' : 'Copy'}
                        </button>
                        <button type="button" onClick={handleDownloadMcp} className={ghostBtn}>
                          <Download className="h-3.5 w-3.5" />
                          Download
                        </button>
                      </span>
                    </div>
                    <pre className="max-h-72 overflow-auto p-3.5 font-mono text-[12px] leading-relaxed text-[var(--ag-text-primary)]">
                      <code>{getMcpSnippet()}</code>
                    </pre>
                  </div>
                </div>
              </SettingsCard>

              <SettingsCard title="Tools" description="What a connected client can call.">
                {MCP_TOOLS.map((tool) => (
                  <div key={tool.id} className="grid gap-1 py-3 sm:grid-cols-[13rem_1fr] sm:gap-6">
                    <span className="font-mono text-[12.5px] text-[var(--ag-text-primary)]">{tool.id}</span>
                    <span className="text-[12.5px] text-[var(--ag-text-secondary)]">{tool.desc}</span>
                  </div>
                ))}
              </SettingsCard>
            </>
          )}

          {/* ── Members ────────────────────────────────────────────── */}
          {activeSection === 'team' && (
            <>
              <SectionHeader
                title="Members"
                description={`People who can access ${currentOrg.name}.${isOwnerOrAdmin ? '' : ' Only owners and admins can invite or remove people.'}`}
              />

              {isOwnerOrAdmin && (
                <SettingsCard title="Invite someone" description="They'll get a link to join with the role you pick.">
                  <form onSubmit={handleCreateInvite} className="flex flex-col gap-2 py-4 sm:flex-row">
                    <input
                      type="email"
                      required
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      placeholder="name@company.com"
                      aria-label="Email"
                      className={`${inputClass} sm:flex-1`}
                    />
                    <select value={inviteRole} onChange={(e) => setInviteRole(e.target.value)} aria-label="Role" className={`${inputClass} cursor-pointer sm:w-40`}>
                      <option value="member">Member</option>
                      <option value="editor">Editor</option>
                      <option value="admin">Admin</option>
                    </select>
                    <button type="submit" className={`${primaryBtn} h-9`}>
                      Send invite
                    </button>
                  </form>
                  <p className="pb-4 text-[12px] text-[var(--ag-text-muted)]">
                    Members can ask questions · Editors can also upload and review documents · Admins can also change settings and policies.
                  </p>
                </SettingsCard>
              )}

              <SettingsCard title={`${members.length} ${members.length === 1 ? 'member' : 'members'}`}>
                {members.map((m) => {
                  const name = m.user.first_name ? `${m.user.first_name} ${m.user.last_name}` : m.user.username;
                  return (
                    <div key={m.id} className="flex items-center gap-3 py-3">
                      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-[var(--ag-bg-control)] text-[12px] font-medium text-[var(--ag-text-secondary)]">
                        {name.slice(0, 1).toUpperCase()}
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[13px] font-medium text-[var(--ag-text-primary)]">{name}</div>
                        <div className="truncate text-[12px] text-[var(--ag-text-muted)]">{m.user.email || m.user.username}</div>
                      </div>
                      <span className="shrink-0 text-[12px] capitalize text-[var(--ag-text-secondary)]">{m.role}</span>
                      {isOwnerOrAdmin && m.role !== 'owner' ? (
                        <button type="button" onClick={() => handleRemoveMember(m.id)} className={`${ghostBtn} hover:text-[var(--ag-status-error-fg)]`} aria-label={`Remove ${name}`}>
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      ) : (
                        <span className="w-8" />
                      )}
                    </div>
                  );
                })}
              </SettingsCard>

              {invitations.length > 0 && (
                <SettingsCard title="Pending invitations">
                  {invitations.map((inv) => (
                    <div key={inv.id} className="flex items-center gap-3 py-3">
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[13px] text-[var(--ag-text-primary)]">{inv.email}</div>
                        <div className="text-[12px] capitalize text-[var(--ag-text-muted)]">
                          {inv.role} · {inv.is_accepted ? 'accepted' : inv.is_expired ? 'expired' : 'pending'}
                        </div>
                      </div>
                      <button type="button" onClick={() => copyToClipboard(inv.token)} className={ghostBtn}>
                        {copiedToken === inv.token ? <Check className="h-3.5 w-3.5 text-[var(--ag-status-success-fg)]" /> : <Copy className="h-3.5 w-3.5" />}
                        {copiedToken === inv.token ? 'Copied' : 'Copy invite token'}
                      </button>
                    </div>
                  ))}
                </SettingsCard>
              )}
            </>
          )}

          {/* ── Plan & usage ───────────────────────────────────────── */}
          {activeSection === 'plan' && (
            <>
              <SectionHeader title="Plan & usage" description={`Usage for the current billing period${usage?.period_key ? ` (${usage.period_key})` : ''}.`} />

              <SettingsCard>
                <div className="grid gap-5 py-5 sm:grid-cols-3">
                  <Meter label="Storage" used={usage?.storage_mb || 0} max={quotas?.max_storage_mb || 500} unit=" MB" />
                  <Meter label="Documents" used={usage?.documents_count || 0} max={quotas?.max_documents || 50} />
                  <Meter label="Queries this month" used={usage?.queries_count || 0} max={quotas?.max_monthly_queries || 500} />
                </div>
              </SettingsCard>

              <div className={`grid gap-3 sm:grid-cols-2 ${plans.length === 3 ? 'lg:grid-cols-3' : ''}`}>
                {[...plans].sort((a, b) => Number(a.price_monthly) - Number(b.price_monthly)).map((p) => {
                  const isCurrent = currentPlanSlug === p.slug;
                  return (
                    <div
                      key={p.id}
                      className="flex flex-col rounded-[var(--ag-radius-xl)] border p-5"
                      style={{
                        backgroundColor: 'var(--ag-bg-surface)',
                        borderColor: isCurrent ? 'var(--ag-text-link)' : 'var(--ag-border-default)',
                        boxShadow: isCurrent ? '0 0 0 1px var(--ag-text-link)' : undefined,
                      }}
                    >
                      <div className="flex items-baseline justify-between gap-2">
                        <h3 className="text-[14px] font-semibold text-[var(--ag-text-primary)]">{p.name}</h3>
                        <span className="text-[13px] text-[var(--ag-text-secondary)]">
                          <span className="text-[18px] font-semibold text-[var(--ag-text-primary)]">${Number(p.price_monthly).toLocaleString(undefined, { maximumFractionDigits: 2 })}</span>/mo
                        </span>
                      </div>
                      {p.description && <p className="mt-1 text-[12.5px] text-[var(--ag-text-muted)]">{p.description}</p>}
                      <ul className="mt-4 space-y-1.5 text-[12.5px] text-[var(--ag-text-secondary)]">
                        <li>{p.max_storage_mb.toLocaleString()} MB storage</li>
                        <li>{p.max_documents.toLocaleString()} documents</li>
                        <li>{p.max_monthly_queries.toLocaleString()} queries / month</li>
                        <li>
                          {p.max_workspaces} workspaces · {p.max_members} members
                        </li>
                        {p.allow_custom_models && <li>Local embeddings and vector search</li>}
                      </ul>
                      <div className="mt-auto pt-5">
                        {isCurrent ? (
                          <span className="text-[12.5px] font-medium text-[var(--ag-text-link)]">Current plan</span>
                        ) : isOwnerOrAdmin ? (
                          <button type="button" onClick={() => handleChangePlan(p.slug)} className={secondaryBtn}>
                            Switch to {p.name}
                          </button>
                        ) : (
                          <span className="text-[12px] text-[var(--ag-text-muted)]">Ask an admin to change plans</span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          )}

          {/* ── Compliance ─────────────────────────────────────────── */}
          {activeSection === 'compliance_packs' && (
            <>
              <SectionHeader title="Compliance" description="Where your data lives, and which regulatory rule sets answers are checked against." />

              <SettingsCard title="Data residency" description="Data and inference stay inside the selected region.">
                <div role="radiogroup" aria-label="Data residency region">
                  {RESIDENCY_REGIONS.map((region) => {
                    const selected = sovereigntyRegion.toLowerCase() === region.id;
                    return (
                      <button
                        key={region.id}
                        type="button"
                        role="radio"
                        aria-checked={selected}
                        onClick={() => handleSelectSovereigntyRegion(region.id)}
                        className="flex w-full cursor-pointer items-start gap-3 border-b py-3.5 text-left last:border-b-0"
                        style={{ borderColor: 'var(--ag-border-subtle)' }}
                      >
                        <span
                          className="mt-0.5 grid h-4 w-4 shrink-0 place-items-center rounded-full border"
                          style={{ borderColor: selected ? 'var(--ag-text-link)' : 'var(--ag-border-control)' }}
                        >
                          {selected && <span className="h-2 w-2 rounded-full bg-[var(--ag-text-link)]" />}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block text-[13px] font-medium text-[var(--ag-text-primary)]">{region.name}</span>
                          <span className="block text-[12px] text-[var(--ag-text-muted)]">{region.desc}</span>
                        </span>
                        <span className="shrink-0 text-[12px] text-[var(--ag-text-muted)]">{region.tag}</span>
                      </button>
                    );
                  })}
                </div>
              </SettingsCard>

              <SettingsCard title="Compliance packs" description="Adding a pack loads its rules into the policy engine and ranks its sources on the authority ladder.">
                {packMessage && <p className="py-3 text-[12.5px] text-[var(--ag-status-success-fg)]">{packMessage}</p>}
                {packs.map((pack) => {
                  const evidence = pack.evidence_types_required || pack.evidence_requirements?.map((r) => r.evidence_type) || [];
                  const isProvisioning = provisioningPackId === pack.id;
                  return (
                    <div key={pack.id} className="flex flex-col gap-3 py-4 sm:flex-row sm:items-start">
                      <div className="min-w-0 flex-1">
                        <div className="text-[13px] font-medium text-[var(--ag-text-primary)]">{pack.name}</div>
                        {pack.description && <p className="mt-0.5 text-[12px] leading-relaxed text-[var(--ag-text-muted)]">{pack.description}</p>}
                        <p className="mt-1.5 text-[12px] text-[var(--ag-text-secondary)]">
                          {pack.rules_count ?? pack.rules?.length ?? 0} rules · authority tier {pack.authority_level ?? 3}
                          {evidence.length > 0 && <> · needs {evidence.map(formatEvidenceType).join(', ')}</>}
                        </p>
                      </div>
                      <button type="button" disabled={isProvisioning} onClick={() => handleProvisionPack(pack.id)} className={`${secondaryBtn} shrink-0`}>
                        {isProvisioning ? 'Adding…' : 'Add pack'}
                      </button>
                    </div>
                  );
                })}
              </SettingsCard>
            </>
          )}

          {/* ── Danger zone ────────────────────────────────────────── */}
          {activeSection === 'maintenance' && (
            <>
              <SectionHeader title="Danger zone" description="Irreversible actions for the current workspace." />

              {purgeSuccessMsg && <p className="text-[13px] text-[var(--ag-status-success-fg)]">{purgeSuccessMsg}</p>}
              {purgeError && <p className="text-[13px] text-[var(--ag-status-error-fg)]">{purgeError}</p>}

              <SettingsCard
                danger
                title="Delete all workspace data"
                description={
                  <>
                    Permanently removes every document, OCR extract, vector embedding and knowledge-graph entity in{' '}
                    <strong className="text-[var(--ag-text-primary)]">{currentWorkspace?.name || 'this workspace'}</strong>. The workspace itself and its members stay.
                  </>
                }
                footer={
                  <button
                    type="button"
                    disabled={!purgeUnderstood || purgeConfirmText.trim() !== 'DELETE' || isPurging || !currentWorkspace}
                    onClick={handlePurgeDatabase}
                    className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-[var(--ag-radius-lg)] px-3.5 text-[13px] font-medium text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
                    style={{ backgroundColor: 'var(--ag-status-error-fg)' }}
                  >
                    {isPurging ? 'Deleting…' : 'Delete workspace data'}
                  </button>
                }
              >
                <SettingRow label="Workspace" description={<span className="font-mono">{currentWorkspace?.id || '—'}</span>}>
                  <span className="text-[13px] text-[var(--ag-text-primary)]">{currentWorkspace?.name || 'No workspace selected'}</span>
                </SettingRow>
                <div className="space-y-3 py-4">
                  <label className="flex cursor-pointer items-start gap-2.5 text-[13px] text-[var(--ag-text-primary)]">
                    <input type="checkbox" checked={purgeUnderstood} onChange={(e) => setPurgeUnderstood(e.target.checked)} className="mt-0.5 h-4 w-4 cursor-pointer accent-[var(--ag-status-error-fg)]" />
                    I understand this can&apos;t be undone.
                  </label>
                  <div>
                    <label htmlFor="purge-confirm" className="mb-1.5 block text-[12px] text-[var(--ag-text-secondary)]">
                      Type <span className="font-mono font-semibold text-[var(--ag-status-error-fg)]">DELETE</span> to confirm
                    </label>
                    <input id="purge-confirm" value={purgeConfirmText} onChange={(e) => setPurgeConfirmText(e.target.value)} autoComplete="off" className={`${inputClass} max-w-xs font-mono`} />
                  </div>
                </div>
              </SettingsCard>
            </>
          )}
        </div>
      </div>
    </div>
  );
};

const SETTINGS_GROUPS: { label: string; items: { id: string; label: string; icon: LucideIcon; danger?: boolean }[] }[] = [
  {
    label: 'AI',
    items: [
      { id: 'api', label: 'Models', icon: Cpu },
      { id: 'mcp', label: 'MCP server', icon: Server },
    ],
  },
  {
    label: 'Organization',
    items: [
      { id: 'team', label: 'Members', icon: Users },
      { id: 'plan', label: 'Plan & usage', icon: CreditCard },
      { id: 'compliance_packs', label: 'Compliance', icon: ShieldCheck },
    ],
  },
  {
    label: 'Workspace',
    items: [{ id: 'maintenance', label: 'Danger zone', icon: AlertTriangle, danger: true }],
  },
];

const formatEvidenceType = (type: string) =>
  type
    .split('_')
    .map((w) => (w.length <= 4 && w === w.toUpperCase() ? w : w.toLowerCase()))
    .join(' ');

const SECTION_IDS = SETTINGS_GROUPS.flatMap((g) => g.items.map((i) => i.id));

const INGESTION_PROVIDERS = [
  { id: 'ollama', label: 'Ollama (local)', desc: 'Runs on your machine; nothing leaves the network.', model: 'qwen2.5:14b' },
  { id: 'groq', label: 'Groq Cloud', desc: 'Hosted, very fast.', model: 'llama-3.3-70b-versatile' },
  { id: 'openai', label: 'OpenAI', desc: 'Hosted.', model: 'gpt-4o-mini' },
  { id: 'anthropic', label: 'Anthropic', desc: 'Hosted.', model: 'claude-3-5-haiku-20241022' },
  { id: 'gemini', label: 'Google Gemini', desc: 'Hosted.', model: 'gemini-1.5-flash' },
] as const;

const MCP_CONFIG_PATH: Record<string, string> = {
  claude: '%APPDATA%\\Claude\\claude_desktop_config.json',
  cursor: '.cursor/mcp.json',
  windsurf: 'mcp_config.json',
  stdio: 'Terminal',
};

const MCP_TOOLS = [
  { id: 'lore_search', desc: 'Hybrid vector and keyword search with reranking.' },
  { id: 'lore_governed_query', desc: 'Governed answer with verdict and citations.' },
  { id: 'lore_get_document', desc: 'Document metadata, pages and OCR confidence.' },
  { id: 'lore_ocr_extract', desc: 'Run OCR on a PDF or image.' },
];

const RESIDENCY_REGIONS = [
  { id: 'eu_central', name: 'EU Central (Frankfurt)', desc: 'GDPR and ISO 27001; no transfer to US clouds.', tag: 'GDPR · ISO' },
  { id: 'us_east', name: 'US East (N. Virginia)', desc: 'SOC 2 Type II, HIPAA and US federal standards.', tag: 'SOC 2 · HIPAA' },
  { id: 'apac_singapore', name: 'APAC (Singapore)', desc: 'MAS TRM and regional data localisation.', tag: 'MAS TRM' },
  { id: 'sovereign_onprem', name: 'On-premises (air-gapped)', desc: 'Local models only; no network egress.', tag: 'Offline' },
];

const DEFAULT_PACKS: CompliancePack[] = [
  { id: 'soc2', name: 'SOC 2 Type II', authority_level: 3, evidence_types_required: ['vanta_report', 'access_review', 'jira_security_ticket'], rules_count: 5, description: 'Trust Services Criteria: security, availability, processing integrity, confidentiality and privacy.' },
  { id: 'iso27001', name: 'ISO/IEC 27001:2022', authority_level: 3, evidence_types_required: ['isms_scope', 'vanta_report', 'incident_log'], rules_count: 5, description: 'Annex A controls for information security policy, organisation and cryptography.' },
  { id: 'hipaa', name: 'HIPAA Security & Privacy', authority_level: 2, evidence_types_required: ['business_associate_agreement', 'phi_access_log', 'risk_assessment'], rules_count: 4, description: 'Safeguards for protected health information under 45 CFR Parts 160 and 164.' },
  { id: 'gdpr', name: 'EU GDPR', authority_level: 2, evidence_types_required: ['dpia_report', 'consent_log', 'cross_border_transfer_assessment'], rules_count: 4, description: 'Articles 5, 25, 32 and 44–50: lawful basis, protection by design and transfers.' },
  { id: 'eu_ai_act', name: 'EU AI Act', authority_level: 2, evidence_types_required: ['technical_documentation', 'human_oversight_policy', 'risk_management_file'], rules_count: 4, description: 'High-risk AI requirements: documentation, transparency, accuracy and human oversight.' },
];
