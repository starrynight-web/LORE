"""LORE Connect Cloud — Zero-Configuration Managed MCP Relay & OAuth 2.1 Auth Service.

Does not import Django ORM or store/index user documents. Handles only:
- Cryptographic installation enrollment & revocation
- OAuth 2.1 + PKCE + refresh token rotation for remote MCP clients
- Bidirectional WebSocket relay to authenticated LORE Local Agents
- Structured metadata audit logs, Prometheus metrics, and rate/quota enforcement
"""

__version__ = "1.0.0"
