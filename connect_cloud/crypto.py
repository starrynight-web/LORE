"""Cryptographic primitives, Ed25519 JWT/JWKS signing, PKCE S256, and rate limiting."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

import jwt
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


def b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def verify_pkce_s256(code_verifier: str, expected_challenge: str) -> bool:
    if not code_verifier or not expected_challenge:
        return False
    if len(code_verifier) < 43 or len(code_verifier) > 128:
        return False
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    computed = b64url_encode(digest)
    return hmac.compare_digest(computed, expected_challenge)


def generate_ed25519_keypair() -> Tuple[bytes, str]:
    """Generate a new Ed25519 private key (PKCS8 PEM bytes) and base64url raw public key."""
    priv = Ed25519PrivateKey.generate()
    priv_pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_raw = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return priv_pem, b64url_encode(pub_raw)


def sign_with_private_key(priv_pem: bytes, payload: bytes) -> str:
    priv = serialization.load_pem_private_key(priv_pem, password=None)
    if not isinstance(priv, Ed25519PrivateKey):
        raise ValueError("Expected Ed25519 private key")
    return b64url_encode(priv.sign(payload))


def verify_installation_signature(pub_b64: str, message: bytes, signature_b64: str) -> bool:
    try:
        pub_raw = b64url_decode(pub_b64)
        sig_raw = b64url_decode(signature_b64)
        pub = Ed25519PublicKey.from_public_bytes(pub_raw)
        pub.verify(sig_raw, message)
        return True
    except (InvalidSignature, Exception):
        return False


class RelayKeyManager:
    """Manages Ed25519 signing keys and JWKS export for LORE Connect Cloud."""

    def __init__(self, key_path: Optional[Path] = None, kid: Optional[str] = None) -> None:
        self._key_path = Path(key_path) if key_path else None
        self._private_key: Ed25519PrivateKey
        if self._key_path and self._key_path.exists():
            loaded = serialization.load_pem_private_key(self._key_path.read_bytes(), password=None)
            if not isinstance(loaded, Ed25519PrivateKey):
                raise ValueError("Connect cloud signing key must be Ed25519")
            self._private_key = loaded
        else:
            env_pem = os.environ.get("LORE_CONNECT_SIGNING_KEY_PEM", "").strip()
            if env_pem:
                loaded = serialization.load_pem_private_key(env_pem.encode("utf-8"), password=None)
                if not isinstance(loaded, Ed25519PrivateKey):
                    raise ValueError("LORE_CONNECT_SIGNING_KEY_PEM must be Ed25519")
                self._private_key = loaded
            else:
                self._private_key = Ed25519PrivateKey.generate()
                if self._key_path:
                    self._key_path.parent.mkdir(parents=True, exist_ok=True)
                    pem_bytes = self._private_key.private_bytes(
                        encoding=serialization.Encoding.PEM,
                        format=serialization.PrivateFormat.PKCS8,
                        encryption_algorithm=serialization.NoEncryption(),
                    )
                    self._key_path.write_bytes(pem_bytes)
                    try:
                        os.chmod(self._key_path, 0o600)
                    except OSError:
                        pass

        self._public_key = self._private_key.public_key()
        self._pub_raw = self._public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        self.kid = kid or hashlib.sha256(self._pub_raw).hexdigest()[:16]

    def public_jwk(self) -> Dict[str, Any]:
        return {
            "kty": "OKP",
            "crv": "Ed25519",
            "alg": "EdDSA",
            "use": "sig",
            "kid": self.kid,
            "x": b64url_encode(self._pub_raw),
        }

    def jwks_payload(self) -> Dict[str, Any]:
        return {"keys": [self.public_jwk()]}

    def sign_jwt(self, claims: Dict[str, Any], ttl_seconds: int = 900) -> str:
        now = int(time.time())
        body = dict(claims)
        body.setdefault("iat", now)
        body.setdefault("nbf", now - 5)
        body["exp"] = now + max(30, int(ttl_seconds))
        body.setdefault("jti", secrets.token_urlsafe(18))
        return jwt.encode(
            body,
            self._private_key,
            algorithm="EdDSA",
            headers={"kid": self.kid, "typ": "JWT"},
        )

    def verify_jwt(
        self,
        token: str,
        *,
        expected_issuer: Optional[str] = None,
        expected_audience: Optional[str] = None,
    ) -> Dict[str, Any]:
        options = {"require": ["exp", "iat", "sub", "jti"]}
        kwargs: Dict[str, Any] = {
            "algorithms": ["EdDSA"],
            "options": options,
            "leeway": 10,
        }
        if expected_issuer:
            kwargs["issuer"] = expected_issuer
        if expected_audience:
            kwargs["audience"] = expected_audience
        else:
            options["verify_aud"] = False
        return jwt.decode(token, self._public_key, **kwargs)


class SlidingWindowLimiter:
    """Thread-safe in-memory sliding-window limiter for enrollment, OAuth, and MCP calls."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: Dict[str, Deque[float]] = {}

    def allow(self, key: str, limit: int, window_seconds: float = 60.0) -> Tuple[bool, int]:
        if limit <= 0:
            return True, 0
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets.get(key)
            if q is None:
                q = deque()
                self._buckets[key] = q
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0
