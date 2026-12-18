"""CLI entrypoint for LORE Connect Cloud Relay."""

from __future__ import annotations

import argparse
import os

from .relay import run_server


def main() -> None:
    parser = argparse.ArgumentParser(description="LORE Connect Cloud Relay Service")
    parser.add_argument("--host", default=os.environ.get("LORE_CONNECT_CLOUD_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("LORE_CONNECT_CLOUD_PORT", "8443")))
    args = parser.parse_args()
    run_server(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
