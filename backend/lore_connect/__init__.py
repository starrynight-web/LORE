"""LORE Connect Local Agent & Cross-Platform Credential Management."""

from __future__ import annotations

CONNECT_STATUSES = (
    "LOCAL_READY",
    "ENROLLMENT_REQUIRED",
    "CONNECTING",
    "RELAY_CONNECTED",
    "PUBLIC_HTTPS_READY",
    "MCP_READY",
    "AUTHORIZATION_REQUIRED",
    "RECONNECTING",
    "OFFLINE",
    "REVOKED",
)

REMOTE_MCP_MODES = (
    "lore_connect",
    "cloudflare_tunnel",
    "local_only",
)

__all__ = ["CONNECT_STATUSES", "REMOTE_MCP_MODES"]
