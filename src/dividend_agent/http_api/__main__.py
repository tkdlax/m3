"""Console entry: ``python -m dividend_agent.http_api`` / ``dividend-agent-api``."""

from __future__ import annotations

from dividend_agent.http_api.server import serve


def main() -> None:
    serve()


if __name__ == "__main__":
    main()
