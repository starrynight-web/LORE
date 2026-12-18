"""Cross-platform secure credential storage for LORE Connect (Windows DPAPI, macOS Keychain, Linux Secret Service).

Falls back cleanly to OS-permission-restricted encrypted storage (`0600`) when a desktop keyring
is unavailable (e.g., headless servers or isolated test sandboxes). Never stores plaintexts
inside Git-tracked directories or logs.
"""

from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import os
import platform
import secrets
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


def default_connect_runtime_dir() -> Path:
    override = os.environ.get("LORE_CONNECT_RUNTIME_DIR", "").strip()
    if override:
        return Path(override)
    system = platform.system().lower()
    if system == "windows":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "LORE" / "connect"
    if system == "darwin":
        return Path.home() / "Library" / "Application Support" / "LORE" / "connect"
    xdg = os.environ.get("XDG_STATE_HOME") or os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / "lore" / "connect"


# ----------------------------------------------------------------------
# Windows DPAPI bindings
# ----------------------------------------------------------------------
class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _win_dpapi_protect(raw: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
    in_blob = _DATA_BLOB(len(raw), buf)
    out_blob = _DATA_BLOB()
    if not crypt32.CryptProtectData(ctypes.byref(in_blob), "LORE-Connect", None, None, None, 0x01, ctypes.byref(out_blob)):
        raise OSError("Windows DPAPI CryptProtectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _win_dpapi_unprotect(cipher: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    buf = (ctypes.c_ubyte * len(cipher)).from_buffer_copy(cipher)
    in_blob = _DATA_BLOB(len(cipher), buf)
    out_blob = _DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0x01, ctypes.byref(out_blob)):
        raise OSError("Windows DPAPI CryptUnprotectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


class SecretStore:
    """Platform-aware encrypted storage for installation keys and short-lived relay credentials."""

    SERVICE_NAME = "com.lore.enterprise.connect"
    ACCOUNT_NAME = "installation_credentials"

    def __init__(self, runtime_dir: Optional[Path] = None) -> None:
        self.runtime_dir = Path(runtime_dir) if runtime_dir else default_connect_runtime_dir()
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        self._vault_path = self.runtime_dir / "credentials.enc"
        self._key_seed_path = self.runtime_dir / ".vault_seed"
        self._use_os_keyring = (
            os.environ.get("LORE_CONNECT_USE_OS_KEYRING", "True").lower() in ("1", "true", "yes")
            and not os.environ.get("LORE_CONNECT_RUNTIME_DIR")
        )

    @property
    def backend_name(self) -> str:
        system = platform.system().lower()
        if system == "windows":
            return "windows_dpapi"
        if system == "darwin" and self._use_os_keyring and shutil.which("security"):
            return "macos_keychain"
        if system == "linux" and self._use_os_keyring and shutil.which("secret-tool"):
            return "linux_secret_service"
        return "encrypted_file_0600"

    def _get_fallback_fernet(self) -> Fernet:
        if self._key_seed_path.exists():
            seed = self._key_seed_path.read_bytes()
        else:
            seed = secrets.token_bytes(32)
            self._key_seed_path.write_bytes(seed)
            try:
                os.chmod(self._key_seed_path, 0o600)
            except OSError:
                pass
        machine_context = f"{platform.node()}:{os.getlogin() if hasattr(os, 'getlogin') else 'lore'}".encode("utf-8")
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=hashlib.sha256(machine_context).digest()[:16],
            iterations=100_000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(seed))
        return Fernet(key)

    def save(self, data: Dict[str, Any]) -> None:
        raw = json.dumps(data, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        backend = self.backend_name
        if backend == "windows_dpapi":
            try:
                enc = _win_dpapi_protect(raw)
                self._vault_path.write_bytes(b"DPAPI:" + base64.b64encode(enc))
                return
            except Exception:
                pass
        elif backend == "macos_keychain":
            try:
                encoded = base64.b64encode(raw).decode("ascii")
                res = subprocess.run(
                    [
                        "security",
                        "add-generic-password",
                        "-U",
                        "-a",
                        self.ACCOUNT_NAME,
                        "-s",
                        self.SERVICE_NAME,
                        "-w",
                        encoded,
                    ],
                    capture_output=True,
                    timeout=5,
                )
                if res.returncode == 0:
                    return
            except Exception:
                pass
        elif backend == "linux_secret_service":
            try:
                encoded = base64.b64encode(raw).decode("ascii")
                res = subprocess.run(
                    [
                        "secret-tool",
                        "store",
                        "--label=LORE Connect Credentials",
                        "service",
                        self.SERVICE_NAME,
                        "account",
                        self.ACCOUNT_NAME,
                    ],
                    input=encoded.encode("utf-8"),
                    capture_output=True,
                    timeout=5,
                )
                if res.returncode == 0:
                    return
            except Exception:
                pass

        token = self._get_fallback_fernet().encrypt(raw)
        self._vault_path.write_bytes(b"FERNET:" + token)
        try:
            os.chmod(self._vault_path, 0o600)
        except OSError:
            pass

    def load(self) -> Dict[str, Any]:
        backend = self.backend_name
        if backend == "macos_keychain":
            try:
                res = subprocess.run(
                    ["security", "find-generic-password", "-a", self.ACCOUNT_NAME, "-s", self.SERVICE_NAME, "-w"],
                    capture_output=True,
                    timeout=5,
                )
                if res.returncode == 0 and res.stdout.strip():
                    return json.loads(base64.b64decode(res.stdout.strip()).decode("utf-8"))
            except Exception:
                pass
        elif backend == "linux_secret_service":
            try:
                res = subprocess.run(
                    ["secret-tool", "lookup", "service", self.SERVICE_NAME, "account", self.ACCOUNT_NAME],
                    capture_output=True,
                    timeout=5,
                )
                if res.returncode == 0 and res.stdout.strip():
                    return json.loads(base64.b64decode(res.stdout.strip()).decode("utf-8"))
            except Exception:
                pass

        if not self._vault_path.exists():
            return {}
        blob = self._vault_path.read_bytes()
        if blob.startswith(b"DPAPI:"):
            raw = _win_dpapi_unprotect(base64.b64decode(blob[6:]))
            return json.loads(raw.decode("utf-8"))
        if blob.startswith(b"FERNET:"):
            raw = self._get_fallback_fernet().decrypt(blob[7:])
            return json.loads(raw.decode("utf-8"))
        return {}

    def clear(self) -> None:
        if self._vault_path.exists():
            try:
                self._vault_path.unlink()
            except OSError:
                pass
        if self.backend_name == "macos_keychain":
            try:
                subprocess.run(
                    ["security", "delete-generic-password", "-a", self.ACCOUNT_NAME, "-s", self.SERVICE_NAME],
                    capture_output=True,
                    timeout=5,
                )
            except Exception:
                pass
        elif self.backend_name == "linux_secret_service":
            try:
                subprocess.run(
                    ["secret-tool", "clear", "service", self.SERVICE_NAME, "account", self.ACCOUNT_NAME],
                    capture_output=True,
                    timeout=5,
                )
            except Exception:
                pass


def generate_installation_identity() -> str:
    """Generate a cryptographically random DNS-safe installation ID (18 chars)."""
    return f"inst-{secrets.token_hex(6)}"
