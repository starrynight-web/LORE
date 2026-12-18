"""
LORE Enterprise — Loopback Multi-Process Bridge for Embedded Qdrant Storage.

In Native Host Mode (without Docker Qdrant), Django (port 8000), MCP (port 8001),
and Celery ingestion workers run as separate OS processes. Embedded Qdrant
(`QdrantClient(path=...)`) acquires an exclusive OS file lock on `qdrant_storage`.
This loopback-only bridge allows one process to own the embedded Qdrant instance
while Django, MCP, and Celery workers perform consistent reads/writes over
localhost HTTP with shared-token verification.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_BRIDGE_METHODS = frozenset({
    "upsert_chunks",
    "upsert_canonical_chunks",
    "replace_document_chunks_safely",
    "search",
    "search_lexical",
    "search_hybrid",
    "delete_document_chunks",
    "delete_workspace_vectors",
    "count_document_chunks",
    "list_indexed_document_ids",
    "enumerate_collection_points",
    "delete_verified",
    "plan_purge",
    "execute_purge",
    "get_collection_fingerprint",
    "clear_collection_fingerprint",
    "recreate_collection_for_reindex",
    "verify_collection_compatibility",
    "is_healthy",
})


class LocalQdrantBridgeClient:
    """HTTP RPC client forwarding BaseVectorStore operations to the loopback Qdrant owner."""

    def __init__(self, base_url: str, token: str = "", timeout: Optional[float] = None):
        self.base_url = base_url.rstrip("/")
        self.token = token or ""
        if timeout is None:
            try:
                timeout = float(os.environ.get("LORE_LOCAL_QDRANT_BRIDGE_TIMEOUT", "180.0"))
            except ValueError:
                timeout = 180.0
        self.timeout = max(5.0, float(timeout))

    def call(self, method: str, kwargs: Optional[Dict[str, Any]] = None) -> Any:
        if method not in _BRIDGE_METHODS:
            raise ValueError(f"Unsupported local Qdrant bridge method: {method}")
        payload = json.dumps({"method": method, "kwargs": kwargs or {}}, default=str).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["X-LORE-Vector-Token"] = self.token
        req = urllib.request.Request(
            f"{self.base_url}/rpc",
            data=payload,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as he:
            err_body = he.read().decode("utf-8", errors="ignore")
            try:
                parsed = json.loads(err_body)
                msg = parsed.get("error") or err_body
                err_type = parsed.get("error_type") or ""
            except Exception:
                msg = err_body
                err_type = ""
            if err_type == "EmbeddingCompatibilityError":
                from apps.retrieval.embeddings import EmbeddingCompatibilityError
                raise EmbeddingCompatibilityError(msg)
            if err_type == "EmbeddingIntegrityError":
                from apps.retrieval.embeddings import EmbeddingIntegrityError
                raise EmbeddingIntegrityError(msg)
            if err_type == "VectorIdentityError":
                from apps.retrieval.vector_store import VectorIdentityError
                raise VectorIdentityError(msg)
            raise RuntimeError(f"Local Qdrant bridge HTTP {he.code}: {msg}") from he

        data = json.loads(raw)
        if not data.get("ok"):
            raise RuntimeError(data.get("error") or "Local Qdrant bridge error")
        res = data.get("result")
        if method == "list_indexed_document_ids" and isinstance(res, list):
            return set(res)
        return res


def _serialize_chunk_for_bridge(chunk: Any) -> Dict[str, Any]:
    return {
        "id": str(getattr(chunk, "id", "")),
        "vector_id": str(getattr(chunk, "vector_id", "") or ""),
        "chunk_level": str(getattr(chunk, "chunk_level", "standard") or "standard"),
        "document_id": str(getattr(chunk, "document_id", "")),
        "workspace_id": str(getattr(chunk, "workspace_id", "")),
    }


def _make_bridge_handler(store: Any, token: str, lock: threading.RLock):
    class _BridgeHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _send_json(self, code: int, obj: Dict[str, Any]) -> None:
            body = json.dumps(obj, default=str).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            clean = self.path.split("?")[0]
            if clean in ("/health", "/healthz"):
                with lock:
                    healthy = bool(getattr(store, "client", None) is not None)
                self._send_json(200 if healthy else 503, {"status": "ready" if healthy else "unavailable"})
                return
            self._send_json(404, {"error": "Not found"})

        def do_POST(self):
            clean = self.path.split("?")[0]
            if clean != "/rpc":
                self._send_json(404, {"error": "Not found"})
                return
            if token:
                provided = self.headers.get("X-LORE-Vector-Token", "")
                if not hmac.compare_digest(provided, token):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length <= 0 or length > 64 * 1024 * 1024:
                self._send_json(400, {"ok": False, "error": "Invalid Content-Length"})
                return
            raw = self.rfile.read(length).decode("utf-8")
            try:
                req = json.loads(raw)
                method = str(req.get("method") or "")
                kwargs = dict(req.get("kwargs") or {})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
                return

            if method not in _BRIDGE_METHODS:
                self._send_json(400, {"ok": False, "error": f"Unsupported method: {method}"})
                return

            try:
                with lock:
                    if method == "is_healthy":
                        res = bool(getattr(store, "client", None) is not None)
                    else:
                        if "chunks" in kwargs and isinstance(kwargs["chunks"], list):
                            from types import SimpleNamespace
                            kwargs["chunks"] = [SimpleNamespace(**c) if isinstance(c, dict) else c for c in kwargs["chunks"]]
                        fn = getattr(store, method)
                        res = fn(**kwargs)
                        if isinstance(res, set):
                            res = sorted(res)
                self._send_json(200, {"ok": True, "result": res})
            except Exception as exc:
                self._send_json(500, {
                    "ok": False,
                    "error": str(exc),
                    "error_type": type(exc).__name__,
                })

        def log_message(self, format, *args):
            logger.debug("[QdrantBridge] " + format, *args)

    return _BridgeHandler


def run_bridge_server(host: str = "127.0.0.1", port: int = 6335, token: str = "") -> None:
    os.environ["LORE_LOCAL_QDRANT_BRIDGE_OWNED"] = "1"
    os.environ["LORE_DISABLE_PREWARM"] = "True"
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "lore_enterprise.settings")
    backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    import django
    django.setup()
    from apps.retrieval.vector_store import QdrantVectorStore

    store = QdrantVectorStore()
    lock = threading.RLock()
    handler_cls = _make_bridge_handler(store, token=token, lock=lock)
    server = ThreadingHTTPServer((host, port), handler_cls)
    logger.info("LORE Local Qdrant Bridge listening on http://%s:%s (path=%s)", host, port, store._storage_path)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            if getattr(store, "client", None) and hasattr(store.client, "close"):
                store.client.close()
        except Exception:
            pass
        server.server_close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="LORE Local Qdrant Multi-Process Bridge")
    parser.add_argument("--host", default=os.environ.get("LORE_LOCAL_QDRANT_BRIDGE_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("LORE_LOCAL_QDRANT_BRIDGE_PORT", "6335")))
    parser.add_argument("--token", default=os.environ.get("LORE_LOCAL_QDRANT_BRIDGE_TOKEN", ""))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="[LORE-QDRANT-BRIDGE] %(levelname)s: %(message)s")
    run_bridge_server(host=args.host, port=args.port, token=args.token)
