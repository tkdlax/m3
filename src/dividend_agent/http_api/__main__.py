"""``python -m dividend_agent.http_api`` entrypoint."""

from __future__ import annotations

from dividend_agent.http_api.app import run_server


def main() -> None:
    run_server()


if __name__ == "__main__":
    main()
