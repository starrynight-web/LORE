"""REST endpoints for LORE Connect status, mode switching, consent approval, revocation, and audit logs."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from django.conf import settings
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.audit.models import AuditEvent
from apps.identity.models import OrganizationMembership
from apps.workspaces.models import Workspace, WorkspaceMembership
from lore_connect.credentials import SecretStore, default_connect_runtime_dir
from lore_connect.local_agent import (
    AgentConfig,
    LoreConnectAgent,
    approve_or_deny_consent_via_cloud,
    resolve_remote_mcp_mode,
)


def _runtime_dir() -> Path:
    return default_connect_runtime_dir()


def _mode_override_file(runtime_dir: Path) -> Path:
    return runtime_dir / "mode_override.json"


def _effective_mode(runtime_dir: Path) -> str:
    env = dict(os.environ)
    ovr = _mode_override_file(runtime_dir)
    if ovr.exists() and not env.get("LORE_REMOTE_MCP_MODE"):
        try:
            data = json.loads(ovr.read_text(encoding="utf-8"))
            if data.get("mode") in ("lore_connect", "cloudflare_tunnel", "local_only"):
                return str(data["mode"])
        except Exception:
            pass
    return resolve_remote_mcp_mode(env)


def _resolve_authorized_workspace(user: Any, workspace_id: Optional[str]) -> Optional[Workspace]:
    if not workspace_id:
        return None
    ws = Workspace.objects.select_related("organization").filter(id=workspace_id).first()
    if not ws:
        return None
    if WorkspaceMembership.objects.filter(workspace=ws, user=user).exists():
        return ws
    if ws.organization_id and OrganizationMembership.objects.filter(
        organization_id=ws.organization_id, user=user, role__in=("owner", "admin")
    ).exists():
        return ws
    return None


def _is_workspace_admin(user: Any, ws: Optional[Workspace]) -> bool:
    if getattr(user, "is_superuser", False):
        return True
    if ws is None:
        return OrganizationMembership.objects.filter(user=user, role__in=("owner", "admin")).exists()
    m = WorkspaceMembership.objects.filter(workspace=ws, user=user).first()
    if m and m.role in ("workspace_admin", "admin", "owner"):
        return True
    if ws.organization_id and OrganizationMembership.objects.filter(
        organization_id=ws.organization_id, user=user, role__in=("owner", "admin")
    ).exists():
        return True
    return False


def _user_role_for_workspace(user: Any, ws: Workspace) -> str:
    m = WorkspaceMembership.objects.filter(workspace=ws, user=user).first()
    if m:
        return str(m.role or "member")
    if ws.organization_id:
        om = OrganizationMembership.objects.filter(organization_id=ws.organization_id, user=user).first()
        if om:
            return str(om.role or "member")
    return "member"


def _build_client_instructions(public_mcp_url: str, mode: str, status_str: str) -> Dict[str, Any]:
    ready = bool(public_mcp_url) and status_str in ("PUBLIC_HTTPS_READY", "AUTHORIZATION_REQUIRED", "MCP_READY")
    return {
        "ready": ready,
        "mode": mode,
        "public_mcp_url": public_mcp_url,
        "chatgpt": {
            "title": "ChatGPT Custom MCP / Developer Mode Connector",
            "supported_flows": [
                "ChatGPT Custom MCP Connector (OAuth 2.1 + Dynamic Client Registration)",
                "OpenAI Secure MCP Tunnel / Enterprise Connectors",
            ],
            "server_url": public_mcp_url or "Pending LORE Connect public URL",
            "transport": "Streamable HTTP",
            "auth_type": "OAuth 2.1 (PKCE S256)",
            "steps": [
                "Ensure LORE Connect shows PUBLIC_HTTPS_READY, AUTHORIZATION_REQUIRED, or MCP_READY.",
                f"Copy the stable MCP URL: {public_mcp_url or '<waiting for connection>'}",
                "In ChatGPT -> Settings / Connectors -> Add Custom MCP Server, paste the URL with Streamable HTTP.",
                "Complete the OAuth consent prompt and approve the workspace request right here in LORE.",
            ],
            "limitations": "Requires a ChatGPT plan with Custom MCP / Developer Mode enabled and live public HTTPS relay connectivity.",
        },
        "gemini": {
            "title": "Gemini CLI & Supported Gemini MCP Clients",
            "supported_flows": [
                "Gemini CLI (~/.gemini/settings.json httpUrl with OAuth/Bearer)",
                "Gemini Code Assist / Google AI Studio / Agent SDKs supporting Streamable HTTP MCP",
            ],
            "server_url": public_mcp_url or "Pending LORE Connect public URL",
            "transport": "Streamable HTTP",
            "config_snippet": {
                "mcpServers": {
                    "lore-enterprise": {
                        "httpUrl": public_mcp_url or "https://<installation-id>.connect.lore.dev/mcp",
                        "headers": {
                            "Authorization": "Bearer <OAUTH_ACCESS_TOKEN>"
                        },
                    }
                }
            },
            "steps": [
                "Ensure LORE Connect shows an active public HTTPS endpoint.",
                "Add the httpUrl server block to ~/.gemini/settings.json (or trigger OAuth consent when using an OAuth-enabled Gemini MCP client).",
                "Run `/mcp` inside Gemini CLI to confirm live `tools/list` discovery before running queries.",
            ],
            "limitations": "Consumer gemini.google.com third-party MCP support depends on Google account rollout; Gemini CLI supports httpUrl Streamable HTTP directly.",
        },
    }


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def connect_status_view(request):
    rdir = _runtime_dir()
    ws_id = request.query_params.get("workspace") or request.headers.get("X-Workspace-ID")
    ws = None
    if ws_id:
        ws = _resolve_authorized_workspace(request.user, ws_id)
        if ws is None:
            return Response({"error": "Not authorized for workspace."}, status=status.HTTP_403_FORBIDDEN)

    mode = _effective_mode(rdir)
    cfg = AgentConfig.from_env(runtime_dir=rdir)
    cfg.mode = mode
    agent = LoreConnectAgent(cfg)
    local_ok = asyncio.run(agent.probe_local_mcp())
    state = agent.get_state()

    cf_status = None
    if mode == "cloudflare_tunnel":
        try:
            import mcp_tunnel_manager as tm
            tm_cfg = tm.load_tunnel_config()
            cf_status = tm.get_status(tm_cfg, check_public=False)
            state["local_mcp_status"] = "READY" if local_ok else "DOWN"
            if cf_status.get("mcp_public_https") == "READY":
                state["status"] = "PUBLIC_HTTPS_READY"
                state["public_mcp_url"] = cf_status.get("public_mcp_url", "")
            elif local_ok:
                state["status"] = "LOCAL_READY"
        except Exception as exc:
            state["last_error"] = str(exc)

    audit_qs = AuditEvent.objects.filter(details__has_key="mcp_tool").order_by("-created_at")
    if ws is not None:
        audit_qs = audit_qs.filter(workspace=ws)
    else:
        allowed_ws_ids = list(
            WorkspaceMembership.objects.filter(user=request.user).values_list("workspace_id", flat=True)
        )
        audit_qs = audit_qs.filter(workspace_id__in=allowed_ws_ids)

    audit_events = [
        {
            "id": str(ev.id),
            "event_type": ev.event_type,
            "workspace_id": str(ev.workspace_id) if ev.workspace_id else None,
            "username": getattr(ev.user, "username", None),
            "details": ev.details,
            "created_at": ev.created_at.isoformat(),
        }
        for ev in audit_qs[:25]
    ]

    public_url = state.get("public_mcp_url") or ""
    effective_status = state.get("status") or ("LOCAL_READY" if local_ok else "OFFLINE")

    return Response(
        {
            "mode": mode,
            "status": effective_status,
            "local_mcp_status": state.get("local_mcp_status") or ("READY" if local_ok else "DOWN"),
            "cloud_relay_status": state.get("cloud_relay_status") or "DISCONNECTED",
            "installation_id": state.get("installation_id") or "",
            "public_mcp_url": public_url,
            "public_base_url": state.get("public_base_url") or "",
            "cloud_relay_url": state.get("cloud_relay_url") or cfg.cloud_url,
            "auth_status": state.get("auth_status") or "UNENROLLED",
            "secret_backend": state.get("secret_backend") or "encrypted_file_0600",
            "last_connected_at": state.get("last_connected_at"),
            "last_probe_at": state.get("last_probe_at"),
            "last_error": state.get("last_error") or "",
            "reconnect_attempts": state.get("reconnect_attempts") or 0,
            "connected_clients": state.get("connected_clients") or [],
            "pending_consents": list((state.get("pending_consents") or {}).values()),
            "cloudflare_status": cf_status,
            "audit_events": audit_events,
            "instructions": _build_client_instructions(public_url, mode, effective_status),
        }
    )


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def connect_mode_view(request):
    rdir = _runtime_dir()
    ws_id = request.data.get("workspace_id") or request.headers.get("X-Workspace-ID")
    ws = _resolve_authorized_workspace(request.user, ws_id) if ws_id else None
    if ws_id and ws is None:
        return Response({"error": "Not authorized for workspace."}, status=status.HTTP_403_FORBIDDEN)
    if not _is_workspace_admin(request.user, ws):
        return Response({"error": "Admin role required to change remote connectivity mode."}, status=status.HTTP_403_FORBIDDEN)

    mode = str(request.data.get("mode") or "").strip().lower()
    if mode not in ("lore_connect", "cloudflare_tunnel", "local_only"):
        return Response(
            {"error": "Mode must be one of: lore_connect, cloudflare_tunnel, local_only."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    rdir.mkdir(parents=True, exist_ok=True)
    _mode_override_file(rdir).write_text(json.dumps({"mode": mode}), encoding="utf-8")
    os.environ["LORE_REMOTE_MCP_MODE"] = mode
    return Response({"mode": mode, "status": "updated"})


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def connect_enroll_view(request):
    rdir = _runtime_dir()
    ws_id = request.data.get("workspace_id") or request.headers.get("X-Workspace-ID")
    ws = _resolve_authorized_workspace(request.user, ws_id) if ws_id else None
    if ws_id and ws is None:
        return Response({"error": "Not authorized for workspace."}, status=status.HTTP_403_FORBIDDEN)
    if not _is_workspace_admin(request.user, ws):
        return Response({"error": "Admin role required."}, status=status.HTTP_403_FORBIDDEN)

    cfg = AgentConfig.from_env(runtime_dir=rdir)
    if request.data.get("cloud_url"):
        cfg.cloud_url = str(request.data["cloud_url"]).strip().rstrip("/")
    agent = LoreConnectAgent(cfg)
    force = bool(request.data.get("force_re_enroll", False))
    try:
        creds = asyncio.run(agent.ensure_enrolled(force_re_enroll=force))
    except Exception as exc:
        return Response({"error": str(exc), "state": agent.get_state()}, status=status.HTTP_502_BAD_GATEWAY)
    return Response(
        {
            "installation_id": creds["installation_id"],
            "public_mcp_url": creds.get("public_mcp_url", ""),
            "state": agent.get_state(),
        }
    )


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def connect_disconnect_view(request):
    rdir = _runtime_dir()
    ws_id = request.data.get("workspace_id") or request.headers.get("X-Workspace-ID")
    ws = _resolve_authorized_workspace(request.user, ws_id) if ws_id else None
    if ws_id and ws is None:
        return Response({"error": "Not authorized for workspace."}, status=status.HTTP_403_FORBIDDEN)
    if not _is_workspace_admin(request.user, ws):
        return Response({"error": "Admin role required."}, status=status.HTTP_403_FORBIDDEN)

    cfg = AgentConfig.from_env(runtime_dir=rdir)
    agent = LoreConnectAgent(cfg)
    agent.stop()
    return Response({"status": "disconnect_requested", "state": agent.get_state()})


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def connect_revoke_view(request):
    rdir = _runtime_dir()
    ws_id = request.data.get("workspace_id") or request.headers.get("X-Workspace-ID")
    ws = _resolve_authorized_workspace(request.user, ws_id) if ws_id else None
    if ws_id and ws is None:
        return Response({"error": "Not authorized for workspace."}, status=status.HTTP_403_FORBIDDEN)
    if not _is_workspace_admin(request.user, ws):
        return Response({"error": "Admin role required to revoke installation."}, status=status.HTTP_403_FORBIDDEN)

    cfg = AgentConfig.from_env(runtime_dir=rdir)
    agent = LoreConnectAgent(cfg)
    res = asyncio.run(agent.revoke_remote())
    AuditEvent.objects.create(
        organization=ws.organization if ws else None,
        workspace=ws,
        user=request.user,
        event_type="item_quarantined",
        target_type="lore_connect_installation",
        target_id=str(res.get("installation_id") or ""),
        details={"action": "installation_revoked"},
    )
    return Response(res)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def connect_consent_approve_view(request):
    consent_id = str(request.data.get("consent_id") or "").strip()
    ws_id = str(request.data.get("workspace_id") or request.headers.get("X-Workspace-ID") or "").strip()
    if not consent_id or not ws_id:
        return Response({"error": "consent_id and workspace_id are required."}, status=status.HTTP_400_BAD_REQUEST)

    ws = _resolve_authorized_workspace(request.user, ws_id)
    if ws is None:
        return Response({"error": "You are not authorized for the target workspace."}, status=status.HTTP_403_FORBIDDEN)

    allowed_tools = request.data.get("allowed_tools") or []
    scopes = request.data.get("scopes")
    user_role = _user_role_for_workspace(request.user, ws)
    rdir = _runtime_dir()

    try:
        res = approve_or_deny_consent_via_cloud(
            runtime_dir=rdir,
            cloud_url=request.data.get("cloud_url"),
            consent_id=consent_id,
            decision="approve",
            user_id=str(request.user.id),
            username=request.user.username,
            organization_id=str(ws.organization_id) if ws.organization_id else "",
            workspace_id=str(ws.id),
            user_role=user_role,
            allowed_tools=list(allowed_tools) if isinstance(allowed_tools, list) else [],
            scopes=list(scopes) if isinstance(scopes, list) else None,
        )
    except Exception as exc:
        return Response({"error": f"Failed approving OAuth consent: {exc}"}, status=status.HTTP_502_BAD_GATEWAY)

    AuditEvent.objects.create(
        organization=ws.organization,
        workspace=ws,
        user=request.user,
        event_type="decision_recorded",
        target_type="oauth_consent",
        target_id=consent_id,
        details={"decision": "approved", "allowed_tools": allowed_tools, "scopes": scopes},
    )
    return Response(res)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def connect_consent_deny_view(request):
    consent_id = str(request.data.get("consent_id") or "").strip()
    ws_id = str(request.data.get("workspace_id") or request.headers.get("X-Workspace-ID") or "").strip()
    if not consent_id:
        return Response({"error": "consent_id is required."}, status=status.HTTP_400_BAD_REQUEST)
    ws = _resolve_authorized_workspace(request.user, ws_id) if ws_id else None
    if ws_id and ws is None:
        return Response({"error": "Not authorized for workspace."}, status=status.HTTP_403_FORBIDDEN)

    rdir = _runtime_dir()
    try:
        res = approve_or_deny_consent_via_cloud(
            runtime_dir=rdir,
            cloud_url=request.data.get("cloud_url"),
            consent_id=consent_id,
            decision="deny",
        )
    except Exception as exc:
        return Response({"error": f"Failed denying OAuth consent: {exc}"}, status=status.HTTP_502_BAD_GATEWAY)
    return Response(res)
