'use client';

import React, { useState, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import {
  Search,
  Send,
  AlertTriangle,
  CheckCircle2,
  FileText,
  ChevronDown,
  Plus,
  X,
  Paperclip,
  Download,
  Copy,
  FileCode,
} from 'lucide-react';
import { 
  GovernedResult, 
  api, 
  ConversationSummary, 
  ConversationDetail, 
  ChatMessage,
  Citation,
  AuditEvent,
  SourceDocument,
} from '@/lib/api';
import { useI18n } from '@/lib/i18n';
import { validateCanonicalEnvelope } from '@/lib/contract';
import { ConversationHistoryPanel } from './chat/ConversationHistoryPanel';
import { GovernedMessageCard } from './chat/GovernedMessageCard';
import { SourcesPanel } from './chat/SourcesPanel';

interface GovernedRAGViewProps {
  workspaceId: string;
  documents?: any[];
  initialDocumentId?: string;
  /** Optional leaf navigation for Review / Audit deep links (Dashboard 28:461). */
  onNavigate?: (tab: string) => void;
}

const auditBadge = (eventType: string): { label: string; tone: string } => {
  const t = (eventType || '').toLowerCase();
  if (t.includes('attest') || t.includes('zk')) return { label: 'ZK', tone: 'lavender' };
  if (t.includes('quarantine') || t.includes('hold') || t.includes('review')) return { label: 'Hold', tone: 'amber' };
  if (t.includes('mcp')) return { label: 'MCP', tone: 'muted' };
  if (t.includes('fail') || t.includes('deny') || t.includes('conflict')) return { label: 'Hold', tone: 'amber' };
  if (t.includes('rag') || t.includes('query') || t.includes('search')) return { label: 'OK', tone: 'sage' };
  return { label: 'OK', tone: 'sage' };
};

export const GovernedRAGView: React.FC<GovernedRAGViewProps> = ({
  workspaceId,
  documents = [],
  initialDocumentId,
  onNavigate,
}) => {
  const { t, language } = useI18n();
  const [query, setQuery] = useState('');
  const [selectedDocId, setSelectedDocId] = useState<string>(initialDocumentId || 'all');
  const [isLoading, setIsLoading] = useState(false);
  const [pipelineStage, setPipelineStage] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [activeModel, setActiveModel] = useState('gpt-oss-120B');
  const [hasGroqKey, setHasGroqKey] = useState(false);

  // Dashboard 28:461 density: compact Review + Audit snapshots (sidebar leaves stay deep links)
  const [reviewSnapshot, setReviewSnapshot] = useState<SourceDocument[]>([]);
  const [auditSnapshot, setAuditSnapshot] = useState<AuditEvent[]>([]);
  const [snapshotsLoading, setSnapshotsLoading] = useState(false);

  // Persistent Conversation History State
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [activeConversation, setActiveConversation] = useState<ConversationDetail | null>(null);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const [historySearch, setHistorySearch] = useState('');
  const [historySlot, setHistorySlot] = useState<HTMLElement | null>(null);
  const [sourcesView, setSourcesView] = useState<{ citations: Citation[]; focusIndex: number | null } | null>(null);

  useEffect(() => {
    const frame = requestAnimationFrame(() => setHistorySlot(document.getElementById('ask-history-slot')));
    return () => cancelAnimationFrame(frame);
  }, []);

  // Export Conversation State
  const [isExportMenuOpen, setIsExportMenuOpen] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [exportNotification, setExportNotification] = useState<string | null>(null);
  const exportDropdownRef = useRef<HTMLDivElement>(null);

  // Close export dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (exportDropdownRef.current && !exportDropdownRef.current.contains(event.target as Node)) {
        setIsExportMenuOpen(false);
      }
    };
    if (isExportMenuOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [isExportMenuOpen]);

  // Load compact Review + Audit tails for the density rail (does not replace review/audit tabs)
  useEffect(() => {
    if (!workspaceId) return;
    let cancelled = false;
    const loadSnapshots = async () => {
      setSnapshotsLoading(true);
      try {
        const fromDocs = (documents || []).filter(
          (d: any) => d.status === 'needs_review' || d.status === 'quarantine' || d.status === 'conflict'
        );
        const [reviewRes, auditRes] = await Promise.all([
          api.getReviewQueue(workspaceId).catch(() => []),
          api.getAuditEvents(workspaceId).catch(() => []),
        ]);
        if (cancelled) return;
        const reviewList = Array.isArray(reviewRes) && reviewRes.length > 0 ? reviewRes : fromDocs;
        setReviewSnapshot(reviewList.slice(0, 4));
        setAuditSnapshot((Array.isArray(auditRes) ? auditRes : []).slice(0, 6));
      } finally {
        if (!cancelled) setSnapshotsLoading(false);
      }
    };
    loadSnapshots();
    return () => {
      cancelled = true;
    };
  }, [workspaceId, documents]);

  const handleExport = async (format: 'json' | 'markdown' = 'json', download: boolean = true, targetConvId?: string) => {
    const convId = targetConvId || activeConversationId;
    if (!convId) return;

    setIsExporting(true);
    setIsExportMenuOpen(false);
    try {
      const data = await api.exportConversation(convId, format, false);
      const targetConv = conversations.find(c => c.id === convId) || activeConversation;
      const slugTitle = (targetConv?.title || 'conversation')
        .replace(/[^a-zA-Z0-9_\-]+/g, '_')
        .replace(/^_+|_+$/g, '')
        .slice(0, 30) || 'conversation';
      const ext = format === 'markdown' ? 'md' : 'json';
      const filename = `${slugTitle}_${convId.slice(0, 8)}.${ext}`;
      const content = format === 'markdown' ? (data.markdown || data) : JSON.stringify(data, null, 2);

      if (download) {
        const mimeType = format === 'markdown' ? 'text/markdown;charset=utf-8' : 'application/json;charset=utf-8';
        const blob = new Blob([content], { type: mimeType });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
        setExportNotification(
          language === 'bn'
            ? `${format.toUpperCase()} ফরম্যাটে সফলভাবে এক্সপোর্ট সম্পন্ন হয়েছে!`
            : `Exported ${format.toUpperCase()} conversation audit report!`
        );
      } else {
        await navigator.clipboard.writeText(content);
        setExportNotification(
          language === 'bn'
            ? `${format.toUpperCase()} অডিট ডাটা ক্লিপবোর্ডে কপি করা হয়েছে!`
            : `Copied full ${format.toUpperCase()} conversation audit to clipboard!`
        );
      }
      setTimeout(() => setExportNotification(null), 4000);
    } catch (err: any) {
      console.error('Export failed:', err);
      setError(err.message || 'Failed to export conversation.');
    } finally {
      setIsExporting(false);
    }
  };

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const searchDebounceRef = useRef<NodeJS.Timeout | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [attachedFile, setAttachedFile] = useState<File | null>(null);
  const [deepContext, setDeepContext] = useState(false);
  const [showTelemetry, setShowTelemetry] = useState(false);

  useEffect(() => {
    if (typeof window !== 'undefined') {
      const k = localStorage.getItem('lore_groq_api_key');
      const m = localStorage.getItem('lore_llm_model') || 'gpt-oss-120B';
      setHasGroqKey(Boolean(k));
      setActiveModel(m);
    }
  }, []);

  useEffect(() => {
    if (initialDocumentId) {
      setSelectedDocId(initialDocumentId);
    }
  }, [initialDocumentId]);

  // Load conversations on workspace change
  useEffect(() => {
    if (workspaceId) {
      loadConversations();
    }
  }, [workspaceId]);

  // Auto-resize textarea to fit full paragraphs
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      const scrollH = textareaRef.current.scrollHeight;
      textareaRef.current.style.height = `${Math.min(Math.max(scrollH, 38), 240)}px`;
    }
  }, [query]);

  // Cycle 9-layer governance indicator while query runs in background
  useEffect(() => {
    if (!isLoading) {
      setPipelineStage(0);
      return;
    }
    setPipelineStage(0);
    const timer = window.setInterval(() => {
      setPipelineStage((prev) => Math.min(4, prev + 1));
    }, 240);
    return () => window.clearInterval(timer);
  }, [isLoading]);

  // Scroll to bottom when messages update
  useEffect(() => {
    if (messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [activeConversation?.messages, isLoading]);

  const loadConversations = async (search?: string) => {
    setIsLoadingHistory(true);
    try {
      if (typeof api?.getConversations === 'function') {
        const list = await api.getConversations(workspaceId, search);
        setConversations(list);
      } else {
        const token = typeof window !== 'undefined' ? localStorage.getItem('lore_token') : null;
        let url = `http://localhost:8000/api/v1/decisions/conversations/?workspace=${workspaceId}`;
        if (search && search.trim()) url += `&search=${encodeURIComponent(search.trim())}`;
        const headers: Record<string, string> = { 'Content-Type': 'application/json' };
        if (token) headers['Authorization'] = `Token ${token}`;
        const res = await fetch(url, { headers });
        if (res.ok) {
          const data = await res.json();
          setConversations(Array.isArray(data) ? data : data.results || []);
        }
      }
    } catch (err: any) {
      console.error('Failed to load conversations:', err);
    } finally {
      setIsLoadingHistory(false);
    }
  };

  const handleSearchHistory = (search: string) => {
    setHistorySearch(search);
    if (searchDebounceRef.current) {
      clearTimeout(searchDebounceRef.current);
    }
    searchDebounceRef.current = setTimeout(() => {
      loadConversations(search);
    }, 250);
  };

  const handleSelectConversation = async (id: string) => {
    if (id === activeConversationId && activeConversation) {
      return;
    }
    setIsLoadingHistory(true);
    setError(null);
    try {
      const detail = await api.getConversation(id);
      setActiveConversationId(id);
      setActiveConversation(detail);
      if (detail.document_id) {
        setSelectedDocId(detail.document_id);
      }
    } catch (err: any) {
      setError(err.message || 'Failed to load conversation details.');
    } finally {
      setIsLoadingHistory(false);
    }
  };

  const handleNewConversation = () => {
    setActiveConversationId(null);
    setActiveConversation(null);
    setError(null);
    setQuery('');
  };

  const handleRenameConversation = async (id: string, newTitle: string) => {
    try {
      await api.renameConversation(id, newTitle);
      setConversations(prev => prev.map(c => c.id === id ? { ...c, title: newTitle } : c));
      if (activeConversation && activeConversation.id === id) {
        setActiveConversation(prev => prev ? { ...prev, title: newTitle } : null);
      }
    } catch (err: any) {
      setError(err.message || 'Failed to rename conversation.');
    }
  };

  const handleDeleteConversation = async (id: string) => {
    try {
      await api.deleteConversation(id);
      setConversations(prev => prev.filter(c => c.id !== id));
      if (activeConversationId === id) {
        setActiveConversationId(null);
        setActiveConversation(null);
      }
    } catch (err: any) {
      setError(err.message || 'Failed to delete conversation.');
    }
  };

  const selectedDocObj = documents.find((d: any) => d.id === selectedDocId);

  const sampleQueries = language === 'bn' ? [
    "উক্ত নথিতে নীতিগত শর্ত ও সম্মতি সংক্রান্ত বাধ্যবাধকতা কী কী?",
    "অনুমোদনের দায়িত্বপ্রাপ্ত কর্তৃপক্ষ কারা এবং তাদের নির্ধারিত সীমা কত?",
    "নথিতে কি কোনো ছাড় বা পরস্পরবিরোধী নির্দেশিকা উল্লেখ আছে?",
    "ক্লাউড স্টোরেজ ও তৃতীয় পক্ষের সেবাদাতা ব্যবহারের আইনি শর্ত কী?"
  ] : [
    "What are the key policy conditions and compliance requirements?",
    "Who are the designated authorities and what are their approval thresholds?",
    "What is the SLA uptime requirement and OCR confidence for Vendor_SLA_2026?",
    "What are the compliance requirements for third-party cloud vendors?"
  ];

  // Submit Turn to Governed RAG Pipeline
  const handleExecute = async (textToRun?: string) => {
    const q = textToRun || query;
    const fileToUpload = attachedFile;
    if ((!q.trim() && !fileToUpload) || isLoading) return;

    setIsLoading(true);
    setError(null);
    setQuery('');
    setAttachedFile(null);
    if (fileInputRef.current) fileInputRef.current.value = '';

    const effectiveQuery = q.trim() || (fileToUpload ? `Review uploaded proposal '${fileToUpload.name}' against company policy.` : '');
    const clientMsgId = `client_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`;
    const docId = selectedDocId === 'all' ? undefined : selectedDocId;

    // Read latest credentials and execution mode at send time (not stale React state)
    const activeGroqKey = (typeof window !== 'undefined' ? localStorage.getItem('lore_groq_api_key') : null) || undefined;
    const activeLlmModel = (typeof window !== 'undefined' ? localStorage.getItem('lore_llm_model') : null) || 'gpt-oss-120B';
    const activeExecMode = (typeof window !== 'undefined' ? localStorage.getItem('lore_execution_mode') : null) || undefined;
    const activeSynthMode = (activeGroqKey && activeExecMode !== 'local_only') ? 'generative' : undefined;

    try {
      if (activeConversationId) {
        // Multi-turn continuation on existing conversation
        const optimisticUserMsg: ChatMessage = {
          id: clientMsgId,
          conversation: activeConversationId,
          role: 'user',
          content: effectiveQuery,
          sequence_number: (activeConversation?.messages.length || 0) + 1,
          status: 'completed',
          created_at: new Date().toISOString(),
          retrieval_config: fileToUpload ? {
            attached_document: {
              filename: fileToUpload.name,
              file_size: fileToUpload.size,
              doc_type: fileToUpload.name.split('.').pop() || 'document',
              pages_count: 1,
              word_count: 0,
              summary: 'Document attached for ephemeral compliance review'
            }
          } : undefined
        };

        setActiveConversation(prev => prev ? {
          ...prev,
          messages: [...prev.messages, optimisticUserMsg]
        } : null);

        const res = await api.sendConversationMessage(activeConversationId, effectiveQuery, {
          clientMessageId: clientMsgId,
          documentId: docId,
          file: fileToUpload || undefined,
          groqApiKey: activeGroqKey,
          llmModel: activeLlmModel,
          executionMode: activeExecMode,
          synthesisMode: activeSynthMode
        });

        setActiveConversation(prev => {
          if (!prev) return null;
          // Replace optimistic user msg with canonical backend msg, plus append assistant msg
          const filtered = prev.messages.filter(m => m.id !== clientMsgId);
          return {
            ...prev,
            title: res.conversation_title || prev.title,
            messages: [...filtered, res.user_message, res.assistant_message]
          };
        });

        // Refresh list metadata
        loadConversations(historySearch);

      } else {
        // Turn 1: Auto-creates a new conversation on backend with deterministic title
        const res = await api.governedQuery(
          workspaceId,
          effectiveQuery,
          undefined,
          docId,
          activeGroqKey,
          activeLlmModel,
          undefined,
          clientMsgId,
          fileToUpload || undefined
        );

        validateCanonicalEnvelope(res as unknown as Record<string, unknown>);

        if (res.conversation_id) {
          setActiveConversationId(res.conversation_id);
          // Fetch full conversation with persisted turns
          const detail = await api.getConversation(res.conversation_id);
          setActiveConversation(detail);
          loadConversations();
        }
      }
    } catch (err: any) {
      console.error('Governed turn execution failed:', err);
      setError(err.message || 'Error executing governed query.');

      // If active conversation, append failed turn indicator
      if (activeConversationId) {
        const failedUserMsg: ChatMessage = {
          id: clientMsgId,
          conversation: activeConversationId,
          role: 'user',
          content: effectiveQuery,
          sequence_number: (activeConversation?.messages.length || 0) + 1,
          status: 'completed',
          created_at: new Date().toISOString()
        };
        const failedAsstMsg: ChatMessage = {
          id: `err_${Date.now()}`,
          conversation: activeConversationId,
          role: 'assistant',
          content: 'Governed query execution failed.',
          sequence_number: (activeConversation?.messages.length || 0) + 2,
          status: 'failed',
          error_message: err.message || 'Error communicating with retrieval or governance model.',
          created_at: new Date().toISOString()
        };
        setActiveConversation(prev => prev ? {
          ...prev,
          messages: [...prev.messages.filter(m => m.id !== clientMsgId), failedUserMsg, failedAsstMsg]
        } : null);
      }
    } finally {
      setIsLoading(false);
    }
  };

  const renderComposer = () => (
    <div
      className="rounded-xl border transition-colors focus-within:border-[var(--ag-border-focus)]"
      style={{
        backgroundColor: 'var(--ag-bg-surface)',
        borderColor: 'var(--ag-border-default)',
        boxShadow: 'var(--lore-card-shadow)',
      }}
    >
      <input
        ref={fileInputRef}
        type="file"
        className="hidden"
        accept=".pdf,.docx,.xlsx,.xls,.csv,.pptx,.png,.jpg,.jpeg,.txt,.md"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) {
            setAttachedFile(f);
          }
        }}
      />

      {attachedFile && (
        <div className="px-3 pt-3">
          <div
            className="inline-flex max-w-full items-center gap-2 rounded-lg border py-1.5 pl-2.5 pr-1 text-[12px]"
            style={{ backgroundColor: 'var(--ag-bg-control-subtle)', borderColor: 'var(--ag-border-default)' }}
          >
            <Paperclip className="h-3.5 w-3.5 shrink-0 text-[var(--ag-text-link)]" />
            <span className="truncate font-medium text-[var(--ag-text-primary)]">{attachedFile.name}</span>
            <span className="shrink-0 text-[var(--ag-text-muted)]">{(attachedFile.size / 1024).toFixed(1)} KB · reviewed ephemerally</span>
            <button
              type="button"
              onClick={() => {
                setAttachedFile(null);
                if (fileInputRef.current) fileInputRef.current.value = '';
              }}
              className="grid h-6 w-6 shrink-0 place-items-center rounded-md text-[var(--ag-text-muted)] hover:bg-[var(--ag-bg-control)] hover:text-[var(--ag-text-primary)]"
              aria-label="Remove attachment"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}

      <textarea
        id="lore-chat-query-input"
        ref={textareaRef}
        rows={1}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            if (!isLoading && (query.trim() || attachedFile)) {
              handleExecute();
            }
          }
        }}
        aria-label="Ask a governed question"
        placeholder={
          attachedFile
            ? (language === 'bn' ? `সংযুক্ত ফাইলের (${attachedFile.name}) জন্য প্রশ্ন বা পর্যালোচনার নির্দেশ লিখুন...` : `Ask about '${attachedFile.name}'...`)
            : activeConversation
              ? (language === 'bn' ? 'এই কথোপকথনে সম্পূরক প্রশ্ন করুন...' : 'Ask a follow-up...')
              : (language === 'bn' ? 'নথি বা দলিলের ভিত্তিতে প্রশ্ন জিজ্ঞাসা করুন...' : t('rag.input_placeholder', 'Ask a question across your governed sources...'))
        }
        style={{ outline: 'none', border: 'none', boxShadow: 'none', resize: 'none' }}
        className="block w-full bg-transparent px-4 pt-3.5 pb-1 text-sm leading-relaxed text-[var(--ag-text-primary)] placeholder-[var(--ag-text-muted)] focus:outline-none min-h-[38px] max-h-[240px] overflow-y-auto"
      />

      <div className="flex items-center gap-2 px-2.5 pb-2.5 pt-1">
        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          disabled={isLoading}
          className="grid h-8 w-8 shrink-0 cursor-pointer place-items-center rounded-lg text-[var(--ag-text-secondary)] transition-colors hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)] disabled:opacity-40"
          title="Attach a document for policy review"
          aria-label="Attach document"
        >
          <Paperclip className="h-4 w-4" />
        </button>

        <label className="relative flex h-8 min-w-0 items-center gap-1.5 rounded-lg pl-2.5 pr-1 text-[12px] text-[var(--ag-text-secondary)] transition-colors hover:bg-[var(--ag-bg-control-subtle)]">
          <FileText className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span className="sr-only">Scope</span>
          <select
            id="rag-scope"
            value={selectedDocId}
            onChange={(e) => setSelectedDocId(e.target.value)}
            className="min-w-0 max-w-[240px] cursor-pointer truncate [field-sizing:content] bg-transparent pr-1 text-[12px] font-medium text-[var(--ag-text-primary)] focus:outline-none"
          >
            <option value="all">All sources ({documents?.length || 0})</option>
            {documents && documents.map((doc: any) => (
              <option key={doc.id} value={doc.id}>
                {doc.title || doc.original_filename}
              </option>
            ))}
          </select>
        </label>

        {/* Solo segmented budget toggle (800 / 2400) */}
        <div
          className="hidden h-8 shrink-0 items-center rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] p-0.5 text-[11px] sm:inline-flex"
          role="group"
          aria-label="Context token budget"
        >
          <button
            type="button"
            onClick={() => setDeepContext(false)}
            className={`h-full rounded-md px-2 font-mono font-medium transition-colors ${
              !deepContext
                ? 'bg-[var(--ag-bg-segmented-active)] text-[var(--ag-text-primary)] shadow-xs'
                : 'text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]'
            }`}
          >
            800t
          </button>
          <button
            type="button"
            onClick={() => setDeepContext(true)}
            className={`h-full rounded-md px-2 font-mono font-medium transition-colors ${
              deepContext
                ? 'bg-[var(--ag-bg-segmented-active)] text-[var(--ag-text-primary)] shadow-xs'
                : 'text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]'
            }`}
          >
            2400t
          </button>
        </div>

        <span className="ml-auto hidden text-[11px] text-[var(--ag-text-muted)] lg:inline">
          Enter to send · Shift+Enter for new line
        </span>

        <button
          id="lore-chat-send-btn"
          type="button"
          onClick={() => handleExecute()}
          disabled={isLoading || (!query.trim() && !attachedFile)}
          className="ml-auto grid h-8 w-8 shrink-0 cursor-pointer place-items-center rounded-lg transition active:scale-95 disabled:cursor-not-allowed disabled:opacity-35 md:ml-0"
          style={{ backgroundColor: 'var(--ag-bg-cta-primary)', color: 'var(--ag-text-on-cta)' }}
          aria-label="Send"
          title="Send"
        >
          <Send className="h-4 w-4" />
        </button>
      </div>
    </div>
  );

  const reviewCount = reviewSnapshot.length;
  const hasMessages = !!activeConversation && activeConversation.messages.length > 0;

  const exportMenu = (
    <div className="relative" ref={exportDropdownRef}>
      <button
        id="lore-export-conversation-btn"
        type="button"
        onClick={() => setIsExportMenuOpen(!isExportMenuOpen)}
        disabled={isExporting}
        aria-expanded={isExportMenuOpen}
        className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] px-2.5 text-[12px] font-medium text-[var(--ag-text-primary)] transition-colors hover:bg-[var(--ag-bg-control)]"
        title="Export conversation audit (questions, answers, layers, sources, latency)"
      >
        <Download className="h-3.5 w-3.5" />
        <span className="hidden sm:inline">{isExporting ? 'Exporting…' : 'Export'}</span>
        <ChevronDown className={`h-3 w-3 text-[var(--ag-text-muted)] transition-transform ${isExportMenuOpen ? 'rotate-180' : ''}`} />
      </button>

      {isExportMenuOpen && (
        <div
          className="absolute right-0 top-full z-30 mt-1.5 w-64 rounded-xl border p-1 shadow-xl animate-in fade-in zoom-in-95 duration-150"
          style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
        >
          <div className="px-2.5 pb-1.5 pt-2 text-[11px] text-[var(--ag-text-muted)]">
            Includes answers, governance layers, sources and latency.
          </div>
          {[
            { icon: FileCode, label: 'Download JSON', run: () => handleExport('json', true) },
            { icon: FileText, label: 'Download Markdown', run: () => handleExport('markdown', true) },
            { icon: Copy, label: 'Copy JSON', run: () => handleExport('json', false) },
            { icon: Copy, label: 'Copy Markdown', run: () => handleExport('markdown', false) },
          ].map(({ icon: Icon, label, run }) => (
            <button
              key={label}
              type="button"
              onClick={run}
              className="flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-left text-[13px] text-[var(--ag-text-primary)] transition-colors hover:bg-[var(--ag-bg-control-subtle)]"
            >
              <Icon className="h-3.5 w-3.5 text-[var(--ag-text-secondary)]" />
              {label}
            </button>
          ))}
        </div>
      )}
    </div>
  );

  const openSources = (citations: Citation[], focusIndex: number | null) => {
    setSourcesView({ citations, focusIndex });
  };

  const historyList = (
    <ConversationHistoryPanel
      conversations={conversations}
      activeConversationId={activeConversationId}
      isLoading={isLoadingHistory}
      searchQuery={historySearch}
      onSearchChange={handleSearchHistory}
      onSelectConversation={(id) => {
        setSourcesView(null);
        handleSelectConversation(id);
      }}
      onNewConversation={handleNewConversation}
      onRenameConversation={handleRenameConversation}
      onDeleteConversation={handleDeleteConversation}
      onExportConversation={(id) => handleExport('json', true, id)}
    />
  );

  const suggestions = (
    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
      {sampleQueries.slice(0, 4).map((sq) => (
        <button
          key={sq}
          type="button"
          onClick={() => {
            setQuery(sq);
            handleExecute(sq);
          }}
          className="group flex cursor-pointer items-start gap-2.5 rounded-xl border px-3.5 py-3 text-left text-[13px] leading-snug text-[var(--ag-text-secondary)] shadow-[var(--lore-card-shadow)] transition-colors hover:border-[var(--ag-border-selection)] hover:text-[var(--ag-text-primary)]"
          style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
        >
          <Search className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--ag-text-muted)] group-hover:text-[var(--ag-text-link)]" />
          <span>{sq}</span>
        </button>
      ))}
    </div>
  );

  const errorBanner = error && (
    <div
      className="flex items-center justify-between gap-3 rounded-lg border border-[var(--ag-status-error-fg)]/25 px-3 py-2 text-[12px]"
      style={{ backgroundColor: 'var(--ag-status-error-bg)', color: 'var(--ag-status-error-fg)' }}
      role="alert"
    >
      <span>{error}</span>
      <button type="button" onClick={() => setError(null)} className="p-0.5 hover:opacity-80" aria-label="Dismiss error">
        <X className="h-3.5 w-3.5" />
      </button>
    </div>
  );

  return (
    <div className="flex h-full min-h-[520px] gap-4">
      {historySlot && createPortal(historyList, historySlot)}

      <section className="flex min-w-0 flex-1 flex-col" aria-label="Governed search">
        {/* Toolbar */}
        <div className="mx-auto flex h-10 w-full max-w-[760px] shrink-0 items-center justify-end gap-2">
          <div className="flex shrink-0 items-center gap-1.5">
            {reviewCount > 0 && onNavigate && (
              <button
                type="button"
                onClick={() => onNavigate('review')}
                className="hidden h-8 cursor-pointer items-center gap-1.5 rounded-lg px-2.5 text-[12px] font-medium sm:inline-flex"
                style={{ backgroundColor: 'var(--well-amber-bg)', color: 'var(--well-amber-fg)' }}
                title="Open review queue"
              >
                <AlertTriangle className="h-3.5 w-3.5" />
                {reviewCount} in review
              </button>
            )}
            <button
              type="button"
              onClick={() => setShowTelemetry((v) => !v)}
              aria-expanded={showTelemetry}
              className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] px-2.5 font-mono text-[11px] font-medium text-[var(--ag-text-secondary)] transition-colors hover:bg-[var(--ag-bg-control)] hover:text-[var(--ag-text-primary)]"
            >
              <FileCode className="h-3.5 w-3.5" />
              Telemetry
            </button>
            {hasMessages && exportMenu}
            {(hasMessages || isLoading) && (
              <button
                type="button"
                onClick={() => {
                  setSourcesView(null);
                  handleNewConversation();
                }}
                className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] px-2.5 text-[12px] font-medium text-[var(--ag-text-primary)] transition-colors hover:bg-[var(--ag-bg-control)]"
              >
                <Plus className="h-3.5 w-3.5" />
                New
              </button>
            )}
          </div>
        </div>

        {/* Dark code-style telemetry drawer */}
        {showTelemetry && (
          <div className="mx-auto mt-2 w-full max-w-[760px] shrink-0 overflow-hidden rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-code)]">
            <div className="flex items-center justify-between border-b border-[var(--ag-border-subtle)] px-3 py-1.5 text-[11px] text-[var(--ag-text-muted)]">
              <span className="font-mono font-medium">pipeline.telemetry</span>
              <span className="font-mono text-[10px]">
                budget: {deepContext ? '2400t' : '800t'} · model: {activeModel} · {hasGroqKey ? 'groq-live' : 'deterministic'}
              </span>
            </div>
            <pre className="max-h-40 overflow-auto p-3 font-mono text-[11px] leading-relaxed text-[var(--ag-text-code)] lore-scroll">
              {JSON.stringify(
                {
                  workspace_id: workspaceId,
                  scope: selectedDocId,
                  context_budget_tokens: deepContext ? 2400 : 800,
                  messages_count: activeConversation?.messages.length ?? 0,
                  review_queue_count: reviewCount,
                  recent_audit_events: auditSnapshot.slice(0, 3).map((e) => ({
                    event_type: e.event_type,
                    target_type: e.target_type,
                  })),
                },
                null,
                2
              )}
            </pre>
          </div>
        )}

        {exportNotification && (
          <div
            className="mx-auto mt-2 flex w-full max-w-[760px] shrink-0 items-center justify-between gap-2 rounded-lg border border-[var(--ag-status-success-fg)]/25 px-3 py-2 text-[12px] font-medium"
            style={{ backgroundColor: 'var(--ag-status-success-bg)', color: 'var(--ag-status-success-fg)' }}
            role="status"
          >
            <span className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4" />
              {exportNotification}
            </span>
            <button type="button" onClick={() => setExportNotification(null)} className="p-0.5 hover:opacity-75" aria-label="Dismiss">
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        {!hasMessages && !isLoading ? (
          /* Input-first start: heading, composer and suggestions centred together */
          <div className="flex min-h-0 flex-1 overflow-y-auto">
            <div className="m-auto w-full max-w-[720px] space-y-5 py-10">
              <div className="space-y-1.5 text-center">
                <h1 className="text-[26px] font-semibold tracking-tight text-[var(--ag-text-primary)]">
                  {language === 'bn' ? 'আপনার নথি থেকে প্রশ্ন করুন' : 'What do you need to know?'}
                </h1>
                <p className="text-[13px] text-[var(--ag-text-muted)]">
                  Answers are checked by every governance layer and cite authority-ranked sources.
                </p>
              </div>
              {errorBanner}
              {renderComposer()}
              {suggestions}
            </div>
          </div>
        ) : (
          <>
            <div className="-mx-2 min-h-0 flex-1 overflow-y-auto px-2">
              <div className="mx-auto w-full max-w-[760px] space-y-6 pb-8 pt-4">
                {activeConversation?.messages.map((msg, idx) => (
                  <GovernedMessageCard
                    key={msg.id || idx}
                    message={msg}
                    onRetry={(text) => handleExecute(text)}
                    language={language}
                    activeScopeTitle={selectedDocId !== 'all' ? selectedDocObj?.title : undefined}
                    totalSourcesCount={documents?.length || 0}
                    onOpenSources={openSources}
                  />
                ))}

                {isLoading && (
                  <div
                    className="rounded-xl border p-4 space-y-2.5"
                    style={{ backgroundColor: 'var(--ag-bg-surface)', borderColor: 'var(--ag-border-default)' }}
                    role="status"
                  >
                    <div className="flex items-center gap-2.5">
                      <span
                        className="h-4 w-4 shrink-0 animate-spin rounded-full border-2"
                        style={{ borderColor: 'var(--ag-chart-1)', borderTopColor: 'transparent' }}
                      />
                      <span className="text-[13px] font-medium text-[var(--ag-text-primary)]">
                        Running 9-layer fail-closed governance pipeline…
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {[
                        'L7 Permissions',
                        'L5 Temporal',
                        'L6 Authority Ladder',
                        'L3 Evidence',
                        'L2 Verdict & Audit',
                      ].map((stage, idx) => {
                        const done = pipelineStage > idx;
                        const active = pipelineStage === idx;
                        return (
                          <span
                            key={stage}
                            className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[11px] transition-colors"
                            style={{
                              borderColor: active ? 'var(--ag-border-selection)' : 'var(--ag-border-default)',
                              backgroundColor: done
                                ? 'var(--ag-status-success-bg)'
                                : active
                                  ? 'var(--ag-bg-selection)'
                                  : 'var(--ag-bg-control-subtle)',
                              color: done
                                ? 'var(--ag-status-success-fg)'
                                : active
                                  ? 'var(--ag-text-link)'
                                  : 'var(--ag-text-muted)',
                            }}
                          >
                            {done ? '✓' : active ? '●' : '○'} {stage}
                          </span>
                        );
                      })}
                    </div>
                  </div>
                )}
                <div ref={messagesEndRef} />
              </div>
            </div>

            <div className="mx-auto w-full max-w-[760px] shrink-0 space-y-2 pt-2">
              {errorBanner}
              {renderComposer()}
            </div>
          </>
        )}
      </section>

      {sourcesView && (
        <SourcesPanel
          citations={sourcesView.citations}
          focusIndex={sourcesView.focusIndex}
          onFocus={(i) => setSourcesView((v) => (v ? { ...v, focusIndex: i } : v))}
          onClose={() => setSourcesView(null)}
        />
      )}
    </div>
  );
};
