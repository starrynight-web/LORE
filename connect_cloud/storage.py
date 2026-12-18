"""Persistence store for LORE Connect Cloud relay state, OAuth tokens, and audit metadata.

Never stores or indexes user documents, PDF bytes, chunks, or embeddings.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional


class RelayStore:
    """SQLite-backed relational store for relay metadata (schema parity with Postgres)."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA busy_timeout=15000;")
            self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS installations (
                installation_id TEXT PRIMARY KEY,
                public_key_b64 TEXT NOT NULL,
                device_name TEXT NOT NULL DEFAULT '',
                os_platform TEXT NOT NULL DEFAULT '',
                lore_version TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'active',
                relay_pod_id TEXT NOT NULL DEFAULT '',
                last_seen_at REAL,
                revoked_at REAL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS enrollment_challenges (
                challenge_id TEXT PRIMARY KEY,
                challenge TEXT NOT NULL,
                client_ip TEXT NOT NULL DEFAULT '',
                expires_at REAL NOT NULL,
                used INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS oauth_clients (
                client_id TEXT PRIMARY KEY,
                client_name TEXT NOT NULL,
                redirect_uris_json TEXT NOT NULL,
                token_endpoint_auth_method TEXT NOT NULL DEFAULT 'none',
                client_secret_hash TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS oauth_consents (
                consent_id TEXT PRIMARY KEY,
                installation_id TEXT NOT NULL,
                client_id TEXT NOT NULL,
                redirect_uri TEXT NOT NULL,
                state TEXT NOT NULL DEFAULT '',
                code_challenge TEXT NOT NULL,
                code_challenge_method TEXT NOT NULL DEFAULT 'S256',
                scopes_json TEXT NOT NULL,
                allowed_tools_json TEXT NOT NULL DEFAULT '[]',
                user_id TEXT NOT NULL DEFAULT '',
                username TEXT NOT NULL DEFAULT '',
                organization_id TEXT NOT NULL DEFAULT '',
                workspace_id TEXT NOT NULL DEFAULT '',
                user_role TEXT NOT NULL DEFAULT 'member',
                status TEXT NOT NULL DEFAULT 'pending',
                auth_code_hash TEXT NOT NULL DEFAULT '',
                code_used INTEGER NOT NULL DEFAULT 0,
                expires_at REAL NOT NULL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS refresh_tokens (
                token_hash TEXT PRIMARY KEY,
                family_id TEXT NOT NULL,
                token_kind TEXT NOT NULL,
                installation_id TEXT NOT NULL,
                client_id TEXT NOT NULL DEFAULT '',
                user_id TEXT NOT NULL DEFAULT '',
                username TEXT NOT NULL DEFAULT '',
                organization_id TEXT NOT NULL DEFAULT '',
                workspace_id TEXT NOT NULL DEFAULT '',
                user_role TEXT NOT NULL DEFAULT 'member',
                allowed_tools_json TEXT NOT NULL DEFAULT '[]',
                scopes_json TEXT NOT NULL DEFAULT '[]',
                rotated INTEGER NOT NULL DEFAULT 0,
                revoked INTEGER NOT NULL DEFAULT 0,
                expires_at REAL NOT NULL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS revoked_jtis (
                jti TEXT PRIMARY KEY,
                expires_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS relay_audit_logs (
                id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                installation_id TEXT NOT NULL DEFAULT '',
                client_id TEXT NOT NULL DEFAULT '',
                user_id TEXT NOT NULL DEFAULT '',
                workspace_id TEXT NOT NULL DEFAULT '',
                ip_address TEXT NOT NULL DEFAULT '',
                status_code INTEGER NOT NULL DEFAULT 200,
                trace_id TEXT NOT NULL DEFAULT '',
                details_json TEXT NOT NULL DEFAULT '{}',
                created_at REAL NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_audit_inst_created
                ON relay_audit_logs (installation_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_refresh_family
                ON refresh_tokens (family_id);
            CREATE INDEX IF NOT EXISTS idx_consent_inst_status
                ON oauth_consents (installation_id, status);
            """
        )
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------------
    # Challenges & Installations
    # ------------------------------------------------------------------
    def create_challenge(self, challenge_id: str, challenge: str, client_ip: str, ttl_seconds: int = 180) -> None:
        now = time.time()
        with self._lock:
            self._conn.execute("DELETE FROM enrollment_challenges WHERE expires_at < ?", (now - 300,))
            self._conn.execute(
                """
                INSERT INTO enrollment_challenges (challenge_id, challenge, client_ip, expires_at, used, created_at)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (challenge_id, challenge, client_ip, now + ttl_seconds, now),
            )
            self._conn.commit()

    def consume_challenge(self, challenge_id: str, expected_challenge: str) -> bool:
        now = time.time()
        with self._lock:
            row = self._conn.execute(
                "SELECT challenge, expires_at, used FROM enrollment_challenges WHERE challenge_id = ?",
                (challenge_id,),
            ).fetchone()
            if not row or row["used"] or row["expires_at"] < now:
                return False
            if row["challenge"] != expected_challenge:
                return False
            self._conn.execute(
                "UPDATE enrollment_challenges SET used = 1 WHERE challenge_id = ?",
                (challenge_id,),
            )
            self._conn.commit()
            return True

    def register_installation(
        self,
        *,
        installation_id: str,
        public_key_b64: str,
        device_name: str = "",
        os_platform: str = "",
        lore_version: str = "",
    ) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM installations WHERE installation_id = ?",
                (installation_id,),
            ).fetchone()
            if existing:
                if existing["status"] == "revoked":
                    raise PermissionError("Installation has been permanently revoked")
                if existing["public_key_b64"] != public_key_b64:
                    raise PermissionError("Installation ID is bound to a different public key")
                self._conn.execute(
                    """
                    UPDATE installations
                    SET device_name = ?, os_platform = ?, lore_version = ?, last_seen_at = ?
                    WHERE installation_id = ?
                    """,
                    (device_name, os_platform, lore_version, now, installation_id),
                )
            else:
                self._conn.execute(
                    """
                    INSERT INTO installations (
                        installation_id, public_key_b64, device_name, os_platform,
                        lore_version, status, last_seen_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?)
                    """,
                    (installation_id, public_key_b64, device_name, os_platform, lore_version, now, now),
                )
            self._conn.commit()
            return self.get_installation(installation_id)  # type: ignore[return-value]

    def get_installation(self, installation_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM installations WHERE installation_id = ?",
                (installation_id,),
            ).fetchone()
            return dict(row) if row else None

    def mark_installation_seen(self, installation_id: str, relay_pod_id: str = "") -> None:
        now = time.time()
        with self._lock:
            self._conn.execute(
                "UPDATE installations SET last_seen_at = ?, relay_pod_id = ? WHERE installation_id = ?",
                (now, relay_pod_id, installation_id),
            )
            self._conn.commit()

    def revoke_installation(self, installation_id: str) -> bool:
        now = time.time()
        with self._lock:
            cur = self._conn.execute(
                "UPDATE installations SET status = 'revoked', revoked_at = ? WHERE installation_id = ?",
                (now, installation_id),
            )
            self._conn.execute(
                "UPDATE refresh_tokens SET revoked = 1 WHERE installation_id = ?",
                (installation_id,),
            )
            self._conn.execute(
                "UPDATE oauth_consents SET status = 'denied' WHERE installation_id = ? AND status = 'pending'",
                (installation_id,),
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # OAuth 2.1 Dynamic Client Registration & Consents
    # ------------------------------------------------------------------
    def register_oauth_client(
        self,
        *,
        client_id: str,
        client_name: str,
        redirect_uris: List[str],
        auth_method: str = "none",
        client_secret_hash: str = "",
    ) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO oauth_clients (
                    client_id, client_name, redirect_uris_json,
                    token_endpoint_auth_method, client_secret_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (client_id, client_name, json.dumps(redirect_uris), auth_method, client_secret_hash, now),
            )
            self._conn.commit()
        return {
            "client_id": client_id,
            "client_name": client_name,
            "redirect_uris": redirect_uris,
            "token_endpoint_auth_method": auth_method,
            "created_at": now,
        }

    def get_oauth_client(self, client_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM oauth_clients WHERE client_id = ?",
                (client_id,),
            ).fetchone()
            if not row:
                return None
            out = dict(row)
            out["redirect_uris"] = json.loads(out.pop("redirect_uris_json") or "[]")
            return out

    def create_consent(
        self,
        *,
        consent_id: str,
        installation_id: str,
        client_id: str,
        redirect_uri: str,
        state: str,
        code_challenge: str,
        scopes: List[str],
        ttl_seconds: int = 600,
    ) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO oauth_consents (
                    consent_id, installation_id, client_id, redirect_uri, state,
                    code_challenge, code_challenge_method, scopes_json,
                    status, expires_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'S256', ?, 'pending', ?, ?)
                """,
                (
                    consent_id,
                    installation_id,
                    client_id,
                    redirect_uri,
                    state,
                    code_challenge,
                    json.dumps(scopes),
                    now + ttl_seconds,
                    now,
                ),
            )
            self._conn.commit()
        return self.get_consent(consent_id)  # type: ignore[return-value]

    def get_consent(self, consent_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM oauth_consents WHERE consent_id = ?",
                (consent_id,),
            ).fetchone()
            if not row:
                return None
            out = dict(row)
            out["scopes"] = json.loads(out.pop("scopes_json") or "[]")
            out["allowed_tools"] = json.loads(out.pop("allowed_tools_json") or "[]")
            return out

    def approve_consent(
        self,
        *,
        consent_id: str,
        user_id: str,
        username: str,
        organization_id: str,
        workspace_id: str,
        user_role: str,
        allowed_tools: List[str],
        scopes: Optional[List[str]],
        auth_code_hash: str,
    ) -> Optional[Dict[str, Any]]:
        now = time.time()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM oauth_consents WHERE consent_id = ?",
                (consent_id,),
            ).fetchone()
            if not row or row["status"] != "pending" or row["expires_at"] < now:
                return None
            eff_scopes = scopes if scopes is not None else json.loads(row["scopes_json"] or "[]")
            self._conn.execute(
                """
                UPDATE oauth_consents
                SET user_id = ?, username = ?, organization_id = ?, workspace_id = ?,
                    user_role = ?, allowed_tools_json = ?, scopes_json = ?,
                    status = 'approved', auth_code_hash = ?
                WHERE consent_id = ?
                """,
                (
                    user_id,
                    username,
                    organization_id,
                    workspace_id,
                    user_role,
                    json.dumps(allowed_tools),
                    json.dumps(eff_scopes),
                    auth_code_hash,
                    consent_id,
                ),
            )
            self._conn.commit()
        return self.get_consent(consent_id)

    def deny_consent(self, consent_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE oauth_consents SET status = 'denied' WHERE consent_id = ? AND status = 'pending'",
                (consent_id,),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def consume_auth_code(self, auth_code_hash: str, client_id: str, redirect_uri: str) -> Optional[Dict[str, Any]]:
        now = time.time()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM oauth_consents WHERE auth_code_hash = ?",
                (auth_code_hash,),
            ).fetchone()
            if not row:
                return None
            if row["status"] != "approved" or row["code_used"] or row["expires_at"] < now:
                return None
            if row["client_id"] != client_id or row["redirect_uri"] != redirect_uri:
                return None
            self._conn.execute(
                "UPDATE oauth_consents SET code_used = 1 WHERE consent_id = ?",
                (row["consent_id"],),
            )
            self._conn.commit()
            out = dict(row)
            out["scopes"] = json.loads(out.pop("scopes_json") or "[]")
            out["allowed_tools"] = json.loads(out.pop("allowed_tools_json") or "[]")
            return out

    # ------------------------------------------------------------------
    # Refresh Tokens & JTI Revocation
    # ------------------------------------------------------------------
    def store_refresh_token(
        self,
        *,
        token_hash: str,
        family_id: str,
        token_kind: str,
        installation_id: str,
        client_id: str = "",
        user_id: str = "",
        username: str = "",
        organization_id: str = "",
        workspace_id: str = "",
        user_role: str = "member",
        allowed_tools: Optional[List[str]] = None,
        scopes: Optional[List[str]] = None,
        ttl_seconds: int = 86400 * 30,
    ) -> None:
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO refresh_tokens (
                    token_hash, family_id, token_kind, installation_id, client_id,
                    user_id, username, organization_id, workspace_id, user_role,
                    allowed_tools_json, scopes_json, rotated, revoked, expires_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
                """,
                (
                    token_hash,
                    family_id,
                    token_kind,
                    installation_id,
                    client_id,
                    user_id,
                    username,
                    organization_id,
                    workspace_id,
                    user_role,
                    json.dumps(allowed_tools or []),
                    json.dumps(scopes or []),
                    now + ttl_seconds,
                    now,
                ),
            )
            self._conn.commit()

    def rotate_refresh_token(
        self,
        *,
        old_token_hash: str,
        new_token_hash: str,
        expected_kind: str,
        ttl_seconds: int = 86400 * 30,
    ) -> Optional[Dict[str, Any]]:
        """Single-use refresh rotation with replay reuse detection revoking entire family."""
        now = time.time()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM refresh_tokens WHERE token_hash = ?",
                (old_token_hash,),
            ).fetchone()
            if not row:
                return None
            if row["token_kind"] != expected_kind:
                return None
            if row["rotated"] or row["revoked"]:
                # Reuse of already-rotated or revoked refresh token -> revoke entire family!
                self._conn.execute(
                    "UPDATE refresh_tokens SET revoked = 1 WHERE family_id = ?",
                    (row["family_id"],),
                )
                self._conn.commit()
                return None
            if row["expires_at"] < now:
                return None

            inst = self._conn.execute(
                "SELECT status FROM installations WHERE installation_id = ?",
                (row["installation_id"],),
            ).fetchone()
            if not inst or inst["status"] == "revoked":
                return None

            self._conn.execute(
                "UPDATE refresh_tokens SET rotated = 1 WHERE token_hash = ?",
                (old_token_hash,),
            )
            self._conn.execute(
                """
                INSERT INTO refresh_tokens (
                    token_hash, family_id, token_kind, installation_id, client_id,
                    user_id, username, organization_id, workspace_id, user_role,
                    allowed_tools_json, scopes_json, rotated, revoked, expires_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
                """,
                (
                    new_token_hash,
                    row["family_id"],
                    row["token_kind"],
                    row["installation_id"],
                    row["client_id"],
                    row["user_id"],
                    row["username"],
                    row["organization_id"],
                    row["workspace_id"],
                    row["user_role"],
                    row["allowed_tools_json"],
                    row["scopes_json"],
                    now + ttl_seconds,
                    now,
                ),
            )
            self._conn.commit()
            out = dict(row)
            out["allowed_tools"] = json.loads(out.pop("allowed_tools_json") or "[]")
            out["scopes"] = json.loads(out.pop("scopes_json") or "[]")
            return out

    def revoke_token_hash(self, token_hash: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT family_id FROM refresh_tokens WHERE token_hash = ?",
                (token_hash,),
            ).fetchone()
            if not row:
                return False
            self._conn.execute(
                "UPDATE refresh_tokens SET revoked = 1 WHERE family_id = ?",
                (row["family_id"],),
            )
            self._conn.commit()
            return True

    def revoke_jti(self, jti: str, expires_at: float) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO revoked_jtis (jti, expires_at) VALUES (?, ?)",
                (jti, expires_at),
            )
            self._conn.commit()

    def is_jti_revoked(self, jti: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM revoked_jtis WHERE jti = ?",
                (jti,),
            ).fetchone()
            return row is not None

    def list_connected_clients(self, installation_id: str) -> List[Dict[str, Any]]:
        now = time.time()
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT DISTINCT rt.client_id, COALESCE(oc.client_name, rt.client_id) AS client_name,
                       rt.username, rt.workspace_id, rt.scopes_json, MAX(rt.created_at) AS last_authorized_at
                FROM refresh_tokens rt
                LEFT JOIN oauth_clients oc ON oc.client_id = rt.client_id
                WHERE rt.installation_id = ? AND rt.token_kind = 'oauth'
                  AND rt.revoked = 0 AND rt.expires_at > ?
                GROUP BY rt.client_id, rt.username, rt.workspace_id
                ORDER BY last_authorized_at DESC
                """,
                (installation_id, now),
            ).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                d["scopes"] = json.loads(d.pop("scopes_json") or "[]")
                out.append(d)
            return out

    def log_audit(
        self,
        *,
        event_type: str,
        installation_id: str = "",
        client_id: str = "",
        user_id: str = "",
        workspace_id: str = "",
        ip_address: str = "",
        status_code: int = 200,
        trace_id: str = "",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO relay_audit_logs (
                    id, event_type, installation_id, client_id, user_id, workspace_id,
                    ip_address, status_code, trace_id, details_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    event_type,
                    installation_id,
                    client_id,
                    user_id,
                    workspace_id,
                    ip_address,
                    int(status_code),
                    trace_id,
                    json.dumps(details or {}),
                    now,
                ),
            )
            self._conn.commit()

    def get_audit_logs(self, installation_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM relay_audit_logs
                WHERE installation_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (installation_id, max(1, min(200, limit))),
            ).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                d["details"] = json.loads(d.pop("details_json") or "{}")
                out.append(d)
            return out
