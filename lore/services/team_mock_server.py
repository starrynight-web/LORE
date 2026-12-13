"""Zero-dependency HTTP Auto-Mock Server backed by `.lore/team/contracts/api_schema.yaml`."""

from __future__ import annotations

import http.server
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

API_SCHEMA_REL = Path(".lore") / "team" / "contracts" / "api_schema.yaml"


def _load_schema_paths(schema_path: Path) -> dict[str, Any]:
    if not schema_path.is_file():
        return {}
    try:
        parsed = yaml.safe_load(schema_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return {}
    if not isinstance(parsed, dict):
        return {}
    paths = parsed.get("paths")
    return {str(k): v for k, v in paths.items()} if isinstance(paths, dict) else {}


class LoreMockServer(http.server.BaseHTTPRequestHandler):
    """HTTP request handler that serves mock JSON responses from api_schema.yaml."""

    def _send_json(self, status_code: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_request(self, method: str) -> None:
        request_path = urlsplit(self.path).path
        schema_path = Path.cwd() / API_SCHEMA_REL
        paths = _load_schema_paths(schema_path)

        if request_path in paths:
            self._send_json(
                200,
                {
                    "mock": True,
                    "path": request_path,
                    "method": method,
                    "message": "This is a LORE Team mock response based on the approved schema.",
                },
            )
            return

        self._send_json(
            404,
            {"error": "Endpoint not defined in approved api_schema.yaml"},
        )

    def do_GET(self) -> None:
        """Handle GET requests against approved OpenAPI paths."""
        self._handle_request("GET")

    def do_POST(self) -> None:
        """Handle POST requests against approved OpenAPI paths."""
        self._handle_request("POST")


def start_mock_server(port: int = 8080, *, host: str = "127.0.0.1") -> None:
    """Start the ThreadingHTTPServer on ``host:port`` until interrupted."""
    server = http.server.ThreadingHTTPServer((host, port), LoreMockServer)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
