import time
import json
import urllib.request
import urllib.error
from django.conf import settings
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.utils import timezone
import logging

from apps.workspaces.models import Workspace
from apps.decisions.models import DecisionRecord
from .services import HybridRetrievalService
from apps.decisions.engine import AnswerStateMachine
from apps.governance.layers import EnterpriseGovernanceEngine

logger = logging.getLogger(__name__)

def _resolve_workspace_and_role(user, workspace_id):
    """
    Verifies that the authenticated user belongs to the target workspace or its organization,
    and resolves the caller's effective governance role without fallback impersonation.
    """
    from django.db.models import Q
    from apps.workspaces.models import WorkspaceMembership
    from apps.identity.models import OrganizationMembership

    if not user or not getattr(user, 'is_authenticated', False):
        return None, 'anonymous'

    workspace = Workspace.objects.filter(id=workspace_id).filter(
        Q(memberships__user=user) | Q(organization__memberships__user=user)
    ).distinct().first()
    if not workspace:
        return None, 'anonymous'

    if getattr(user, 'is_superuser', False) or getattr(user, 'is_staff', False):
        return workspace, 'workspace_admin'

    ws_role = WorkspaceMembership.objects.filter(
        workspace=workspace, user=user
    ).values_list('role', flat=True).first()
    org_role = OrganizationMembership.objects.filter(
        organization=workspace.organization, user=user
    ).values_list('role', flat=True).first()

    raw_role = (ws_role or org_role or 'member').lower()
    if raw_role in ('workspace_admin', 'admin', 'owner'):
        return workspace, 'workspace_admin'
    if raw_role in ('viewer', 'guest', 'anonymous', 'compliance_auditor', 'auditor', 'legal_counsel', 'compliance_officer', 'analyst'):
        return workspace, raw_role
    return workspace, 'member'


def _get_cache_context_signature(workspace):
    """Returns compact (retrieval_config_sig, index_version) tuple for cache key isolation."""
    cfg_sig = f"rr={getattr(settings, 'RERANKER_BACKEND', 'heuristic')}:{getattr(settings, 'RERANKER_MODEL_NAME', '')}"
    try:
        from apps.retrieval.models import RetrievalConfiguration
        cfg = (
            RetrievalConfiguration.objects.filter(workspace=workspace, is_active=True).first()
            or RetrievalConfiguration.objects.filter(workspace=None, is_active=True).first()
        )
        if cfg:
            cfg_sig = f"{cfg_sig}|rc={cfg.id}:v{cfg.version}:{getattr(cfg, 'search_mode', 'hybrid_rrf')}:{cfg.limit}"
    except Exception:
        pass

    idx_ver = ""
    try:
        from apps.retrieval.embeddings import get_embedding_adapter
        emb = get_embedding_adapter()
        if hasattr(emb, 'get_fingerprint'):
            idx_ver = emb.get_fingerprint().fingerprint_id
    except Exception:
        pass
    return cfg_sig, idx_ver


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def search_view(request):
    """Hybrid lexical + vector search across authorized workspace chunks."""
    workspace_id = request.data.get('workspace')
    query = request.data.get('query', '')
    collection_id = request.data.get('collection')
    document_id = request.data.get('document_id') or request.data.get('document')
    as_of = request.data.get('as_of') or request.query_params.get('as_of')
    raw_filters = request.data.get('filters')
    filters = raw_filters if isinstance(raw_filters, dict) else None
    limit = int(request.data.get('limit', 8))

    if not workspace_id:
        return Response({'error': 'workspace ID is required.'}, status=status.HTTP_400_BAD_REQUEST)
    if not query.strip():
        return Response({'results': []})

    workspace, user_role = _resolve_workspace_and_role(request.user, workspace_id)
    if not workspace:
        return Response({'error': 'Workspace not found or access denied.'}, status=status.HTTP_404_NOT_FOUND)

    retrieval_service = HybridRetrievalService()
    enable_multi_hop = request.data.get('enable_multi_hop', True)
    results = retrieval_service.multi_hop_search(
        query=query,
        workspace_id=str(workspace.id),
        organization_id=str(workspace.organization.id),
        collection_id=collection_id,
        document_id=document_id,
        limit=limit,
        user=request.user,
        user_role=user_role,
        as_of=as_of,
        filters=filters,
        enable_multi_hop=enable_multi_hop
    )

    return Response({
        'query': query,
        'workspace': str(workspace.id),
        'results_count': len(results),
        'results': results,
        'diagnostics': retrieval_service.last_diagnostics
    })

@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def governed_query_view(request):
    """
    Governed RAG Query Endpoint:
    Executes hybrid retrieval, evaluates through 9-state governance machine,
    resolves authority, checks sufficiency, and returns lore.result/1 envelope.
    Supports ephemeral document attachments (PDF, DOCX, XLSX, images) for policy review.
    """
    workspace_id = request.data.get('workspace')
    query = request.data.get('query', '')
    collection_id = request.data.get('collection')

    uploaded_file = request.FILES.get('file') or request.FILES.get('attachment')
    ephemeral_doc = None
    if uploaded_file:
        from apps.ingestion.pipeline.ephemeral import extract_ephemeral_document
        try:
            ephemeral_doc = extract_ephemeral_document(uploaded_file)
        except Exception as e:
            return Response({'error': f"Invalid attachment: {e}"}, status=status.HTTP_400_BAD_REQUEST)
        if not query.strip():
            query = f"Review uploaded proposal '{ephemeral_doc['filename']}' against company policy."

    if not workspace_id:
        return Response({'error': 'workspace ID is required.'}, status=status.HTTP_400_BAD_REQUEST)
    if not query.strip() and not uploaded_file:
        return Response({'error': 'Query text or file attachment is required.'}, status=status.HTTP_400_BAD_REQUEST)

    workspace, user_role = _resolve_workspace_and_role(request.user, workspace_id)
    if not workspace:
        return Response({'error': 'Workspace not found or access denied.'}, status=status.HTTP_404_NOT_FOUND)
    effective_user = request.user

    # Check SaaS Monthly Query Quotas
    from apps.subscriptions.services import QuotaEnforcementService
    try:
        QuotaEnforcementService.check_query_quota(workspace.organization)
    except Exception as e:
        return Response({'error': str(e), 'quota_exceeded': True}, status=status.HTTP_429_TOO_MANY_REQUESTS)

    # Extract dynamic user Groq API configurations
    groq_api_key = (
        request.data.get('groq_api_key') or 
        request.headers.get('X-Groq-Api-Key') or 
        getattr(settings, 'GROQ_API_KEY', '')
    )
    llm_model = (
        request.data.get('llm_model') or 
        request.headers.get('X-LLM-Model') or 
        getattr(settings, 'GROQ_MODEL', 'gpt-oss-120B')
    )

    document_id = request.data.get('document_id') or request.data.get('document')
    as_of = request.data.get('as_of') or request.query_params.get('as_of')
    raw_filters = request.data.get('filters')
    filters = raw_filters if isinstance(raw_filters, dict) else None

    execution_mode = (
        request.data.get('execution_mode') or 
        request.headers.get('X-Execution-Mode') or 
        None
    )
    synthesis_mode = (
        request.data.get('synthesis_mode') or 
        request.headers.get('X-Synthesis-Mode') or 
        None
    )
    schema_version = (
        request.data.get('schema_version') or 
        request.headers.get('X-Schema-Version') or 
        'lore.result/1'
    )

    bypass_cache = request.data.get('bypass_cache', False) or request.headers.get('Cache-Control') == 'no-cache'
    if ephemeral_doc:
        bypass_cache = True

    cfg_sig, index_version = _get_cache_context_signature(workspace)

    from apps.retrieval.cache import TenantSafeCacheService
    if not bypass_cache and not document_id:
        cached_envelope = TenantSafeCacheService.get(
            organization_id=str(workspace.organization.id),
            workspace_id=str(workspace.id),
            user_role=user_role,
            query=query,
            as_of=as_of,
            user=effective_user,
            user_id=str(effective_user.id),
            collection_id=collection_id,
            document_id=document_id,
            filters=filters,
            retrieval_config=cfg_sig,
            index_version=index_version,
            schema_version=schema_version,
            execution_mode=execution_mode,
            synthesis_mode=synthesis_mode,
        )
        if cached_envelope:
            cached_envelope['cached'] = True
            return Response(cached_envelope)

    # 1. Retrieve Candidate Chunks (Scoped to Tenant, Collection, or specific PDF Document)
    retrieval_service = HybridRetrievalService()
    search_query = query
    if ephemeral_doc:
        summary_hint = (ephemeral_doc.get('summary') or '')[:300]
        search_query = f"{query} {summary_hint}".strip()

    candidate_chunks = retrieval_service.multi_hop_search(
        query=search_query,
        workspace_id=str(workspace.id),
        organization_id=str(workspace.organization.id),
        collection_id=collection_id,
        document_id=document_id,
        limit=12,
        user=effective_user,
        user_role=user_role,
        as_of=as_of,
        filters=filters,
        enable_multi_hop=True
    )

    # 2. Evaluate via Complete 9-Layer Enterprise Governance Engine (L7 -> L0)
    policy_context = {
        **({'ephemeral_document': ephemeral_doc} if ephemeral_doc else {}),
        'retrieval_diagnostics': dict(getattr(retrieval_service, 'last_diagnostics', None) or {}),
    }
    envelope = EnterpriseGovernanceEngine.evaluate(
        query=query,
        retrieved_chunks=candidate_chunks,
        workspace=workspace,
        user=effective_user,
        user_role=user_role,
        as_of=as_of,
        schema_version=schema_version,
        groq_api_key=groq_api_key,
        llm_model=llm_model,
        execution_mode=execution_mode,
        synthesis_mode=synthesis_mode,
        policy_context=policy_context
    )

    if ephemeral_doc:
        envelope['attached_document'] = {
            'filename': ephemeral_doc['filename'],
            'file_size': ephemeral_doc['file_size'],
            'doc_type': ephemeral_doc['doc_type'],
            'pages_count': ephemeral_doc['pages_count'],
            'word_count': ephemeral_doc['word_count'],
            'summary': ephemeral_doc['summary'],
        }

    if not bypass_cache and not document_id:
        candidate_doc_ids = [str(c.get('document_id')) for c in (candidate_chunks or []) if isinstance(c, dict) and c.get('document_id')]
        TenantSafeCacheService.set(
            organization_id=str(workspace.organization.id),
            workspace_id=str(workspace.id),
            user_role=user_role,
            query=query,
            envelope=envelope,
            as_of=as_of,
            user=effective_user,
            user_id=str(effective_user.id),
            collection_id=collection_id,
            document_id=document_id,
            filters=filters,
            retrieval_config=cfg_sig,
            index_version=index_version,
            schema_version=schema_version,
            execution_mode=execution_mode,
            synthesis_mode=synthesis_mode,
            extra_doc_ids=candidate_doc_ids,
        )

    # 3. Record Metered Query Usage
    try:
        from apps.subscriptions.services import QuotaEnforcementService
        QuotaEnforcementService.record_query(workspace.organization, workspace, envelope.get('token_count', 0))
    except Exception:
        pass

    # 4. Optional Persistent Chat Turn Recording
    conversation_id = request.data.get('conversation_id')
    save_conversation = request.data.get('save_conversation', False) or bool(conversation_id)

    if save_conversation and effective_user:
        try:
            from apps.decisions.models import Conversation, ChatMessage
            from apps.decisions.title_generator import generate_conversation_title

            conv = None
            if conversation_id:
                conv = Conversation.objects.filter(
                    id=conversation_id,
                    workspace=workspace,
                    is_deleted=False
                ).first()

            if not conv:
                conv_title = generate_conversation_title(query)
                conv = Conversation.objects.create(
                    organization=workspace.organization,
                    workspace=workspace,
                    user=effective_user,
                    title=conv_title,
                    document_id=document_id if document_id else None,
                    collection_id=collection_id if collection_id else None
                )

            last_msg = conv.messages.order_by('-sequence_number').first()
            seq = (last_msg.sequence_number + 1) if last_msg else 1

            client_msg_id = request.data.get('client_message_id', '')
            user_retrieval_config = {}
            if ephemeral_doc:
                user_retrieval_config['attached_document'] = {
                    'filename': ephemeral_doc['filename'],
                    'file_size': ephemeral_doc['file_size'],
                    'doc_type': ephemeral_doc['doc_type'],
                    'pages_count': ephemeral_doc['pages_count'],
                    'word_count': ephemeral_doc['word_count'],
                    'summary': ephemeral_doc['summary'],
                }

            user_msg = ChatMessage.objects.create(
                conversation=conv,
                role='user',
                content=query,
                sequence_number=seq,
                client_message_id=client_msg_id or '',
                status='completed',
                retrieval_config=user_retrieval_config
            )

            query_lat_ms = None
            if isinstance(envelope, dict):
                query_lat_ms = envelope.get('layers_breakdown', {}).get('l0_observability', {}).get('timings_ms', {}).get('total_ms')

            assistant_msg = ChatMessage.objects.create(
                conversation=conv,
                role='assistant',
                content=envelope.get('answer', ''),
                sequence_number=seq + 1,
                status='completed',
                governance_state=envelope.get('state', ''),
                governance_directive=envelope.get('directive', ''),
                trace_id=envelope.get('trace_id', ''),
                citations=envelope.get('citations', []),
                evidence_missing=envelope.get('evidence_missing', []),
                conflicts_resolved=envelope.get('conflicts_resolved', []),
                layers_breakdown=envelope.get('layers_breakdown', {}),
                retrieval_config={
                    'document_id': document_id,
                    'collection_id': collection_id,
                    'latency_ms': query_lat_ms,
                    'validation_signals': envelope.get('validation_signals', {}) if isinstance(envelope, dict) else {}
                }
            )

            conv.last_activity_at = timezone.now()
            conv.save(update_fields=['last_activity_at', 'updated_at'])

            envelope['conversation_id'] = str(conv.id)
            envelope['conversation_title'] = conv.title
            envelope['user_message_id'] = str(user_msg.id)
            envelope['assistant_message_id'] = str(assistant_msg.id)
        except Exception as persist_err:
            logger.warning(f"Failed to persist conversation turn: {persist_err}")

    return Response(envelope)


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def test_groq_api_view(request):
    """
    Validates user-supplied Groq API key and model connectivity.
    Default target model: gpt-oss-120B.
    """
    api_key = request.data.get('api_key', '').strip()
    model = request.data.get('model', 'gpt-oss-120B').strip()

    if not api_key:
        return Response({'error': 'Groq API key is required.'}, status=status.HTTP_400_BAD_REQUEST)

    t0 = time.time()
    try:
        # First verify authorization against models endpoint or test chat completion
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/models",
            headers={
                "Authorization": f"Bearer {api_key}",
                "User-Agent": "LORE-Enterprise/2.0"
            }
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            models_list = [m.get('id') for m in data.get('data', [])]

        latency_ms = int((time.time() - t0) * 1000)
        has_exact_model = model in models_list

        return Response({
            'status': 'connected',
            'provider': 'groq',
            'requested_model': model,
            'model_available': has_exact_model,
            'models_count': len(models_list),
            'latency_ms': latency_ms,
            'anti_hallucination': 'active',
            'default_temperature': 0.0,
            'message': f"Successfully verified Groq connection in {latency_ms}ms. Ready for anti-hallucination inference."
        })
    except urllib.error.HTTPError as he:
        err_msg = f"Groq API error ({he.code}): {he.reason}"
        try:
            body = json.loads(he.read().decode('utf-8'))
            if 'error' in body and 'message' in body['error']:
                err_msg = body['error']['message']
        except Exception:
            pass
        return Response({'status': 'error', 'error': err_msg}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        return Response({'status': 'error', 'error': f"Connection failed: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET', 'POST'])
@permission_classes([permissions.AllowAny])
def configurations_view(request):
    """
    GET: Returns active and historic retrieval configurations for workspace.
    POST: Triggers evidence-driven optimization evaluation run for the workspace.
    """
    from apps.retrieval.models import RetrievalConfiguration
    from apps.retrieval.optimization import EvidenceDrivenOptimizationService

    workspace_id = request.query_params.get('workspace') or request.data.get('workspace')
    if not workspace_id:
        return Response({'error': 'workspace ID is required.'}, status=status.HTTP_400_BAD_REQUEST)

    workspace = get_object_or_404(Workspace, id=workspace_id)

    if request.method == 'GET':
        configs = RetrievalConfiguration.objects.filter(workspace=workspace).order_by('-is_active', '-version')
        active_cfg = EvidenceDrivenOptimizationService.get_or_create_active_config(workspace)
        return Response({
            'workspace_id': str(workspace.id),
            'active_configuration': active_cfg.to_dict(),
            'configurations': [c.to_dict() for c in configs]
        })

    elif request.method == 'POST':
        # Trigger explicit retrieval optimization evaluation
        custom_cases = request.data.get('custom_cases')
        opt_run = EvidenceDrivenOptimizationService.run_optimization(
            workspace=workspace,
            custom_cases=custom_cases
        )
        return Response({
            'status': opt_run.status,
            'optimization_run_id': str(opt_run.id),
            'decision': opt_run.decision,
            'decision_reason': opt_run.decision_reason,
            'eval_cases_count': opt_run.eval_cases_count,
            'baseline_metrics': opt_run.baseline_metrics,
            'candidate_metrics': opt_run.candidate_metrics,
            'category_breakdown': opt_run.category_breakdown,
            'proposed_config': opt_run.proposed_config.to_dict() if opt_run.proposed_config else None
        })


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def promote_configuration_view(request):
    """Promotes a proposed configuration to active production status with rollback checkpoint."""
    from apps.retrieval.optimization import EvidenceDrivenOptimizationService

    run_id = request.data.get('optimization_run_id')
    if not run_id:
        return Response({'error': 'optimization_run_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

    user = request.user if request.user.is_authenticated else None
    try:
        promoted_cfg = EvidenceDrivenOptimizationService.promote_configuration(run_id, user=user)
        return Response({
            'status': 'promoted',
            'promoted_configuration': promoted_cfg.to_dict(),
            'message': f"Successfully promoted configuration '{promoted_cfg.name}' v{promoted_cfg.version} to active production."
        })
    except Exception as e:
        logger.error(f"Promotion failed for run {run_id}: {e}")
        return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def rollback_configuration_view(request):
    """Rolls back the active retrieval configuration to the previous known-good state."""
    from apps.retrieval.optimization import EvidenceDrivenOptimizationService

    workspace_id = request.data.get('workspace')
    target_config_id = request.data.get('target_config_id')
    if not workspace_id:
        return Response({'error': 'workspace ID is required.'}, status=status.HTTP_400_BAD_REQUEST)

    workspace = get_object_or_404(Workspace, id=workspace_id)
    user = request.user if request.user.is_authenticated else None

    try:
        restored_cfg = EvidenceDrivenOptimizationService.rollback_configuration(
            workspace=workspace,
            target_config_id=target_config_id,
            user=user
        )
        return Response({
            'status': 'rolled_back',
            'active_configuration': restored_cfg.to_dict(),
            'message': f"Successfully rolled back active configuration to v{restored_cfg.version} ('{restored_cfg.name}')."
        })
    except Exception as e:
        logger.error(f"Rollback failed for workspace {workspace_id}: {e}")
        return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def optimization_runs_view(request):
    """Lists retrieval optimization audit runs with baseline vs candidate metrics."""
    from apps.retrieval.models import RetrievalOptimizationRun

    workspace_id = request.query_params.get('workspace')
    if not workspace_id:
        return Response({'error': 'workspace ID is required.'}, status=status.HTTP_400_BAD_REQUEST)

    runs = RetrievalOptimizationRun.objects.filter(workspace_id=workspace_id).select_related(
        'baseline_config', 'proposed_config', 'rollback_config'
    ).order_by('-created_at')[:20]

    output = []
    for r in runs:
        output.append({
            'id': str(r.id),
            'status': r.status,
            'decision': r.decision,
            'decision_reason': r.decision_reason,
            'eval_cases_count': r.eval_cases_count,
            'eval_dataset_version': r.eval_dataset_version,
            'is_promoted': r.is_promoted,
            'baseline_metrics': r.baseline_metrics,
            'candidate_metrics': r.candidate_metrics,
            'category_breakdown': r.category_breakdown,
            'baseline_config': r.baseline_config.to_dict() if r.baseline_config else None,
            'proposed_config': r.proposed_config.to_dict() if r.proposed_config else None,
            'created_at': r.created_at.isoformat(),
        })

    return Response({'runs': output})


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def reranker_health_view(request):
    """Returns active reranker readiness, model calibration profile, and circuit breaker telemetry."""
    from apps.retrieval.reranking import RerankerFactory, MODEL_CALIBRATION_PROFILES
    from apps.retrieval.resilience import reranker_circuit_breaker

    reranker = RerankerFactory.get_reranker()
    return Response({
        'reranker': reranker.check_health(),
        'circuit_breaker': reranker_circuit_breaker.get_metrics(),
        'candidate_budget_default_8': RerankerFactory.get_candidate_budget(limit=8),
        'configured_backend': getattr(settings, 'RERANKER_BACKEND', 'heuristic'),
        'shadow_mode': getattr(settings, 'RERANKER_SHADOW_MODE', False),
        'supported_profiles': list(MODEL_CALIBRATION_PROFILES.keys()),
    })


