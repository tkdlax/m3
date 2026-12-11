"""Thin HTTP control plane for Playbook UI ↔ dividend-agent (P2)."""

from __future__ import annotations

from typing import Any

__all__ = ["create_app", "run_server"]


def __getattr__(name: str) -> Any:
    if name in {"create_app", "run_server"}:
        from dividend_agent.http_api.app import create_app, run_server

        return {"create_app": create_app, "run_server": run_server}[name]
    raise AttributeError(name)
