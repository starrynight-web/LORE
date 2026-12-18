"""Entrypoint for `python -m lore_connect`."""

from .local_agent import main

if __name__ == "__main__":
    raise SystemExit(main())
