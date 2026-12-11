"""Environment configuration for the HTTP control plane."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ApiConfig:
    host: str = "127.0.0.1"
    port: int = 8787
    auth_token: str = ""
    config_path: Path = Path("config/strategy.example.yaml")
    db_path: Path = Path("./data/agent.sqlite3")
    reports_dir: Path = Path("./reports")
    pack_state_path: Path = Path("./data/ui_pack_state.json")

    @property
    def loopback(self) -> bool:
        return self.host in {"127.0.0.1", "localhost", "::1"}

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> ApiConfig:
        e = os.environ if env is None else env
        host = (e.get("AGENT_API_HOST") or e.get("HTTP_API_HOST") or "127.0.0.1").strip()
        port_raw = (e.get("AGENT_API_PORT") or e.get("HTTP_API_PORT") or "8787").strip()
        try:
            port = int(port_raw)
        except ValueError as exc:
            raise SystemExit(f"invalid AGENT_API_PORT={port_raw!r}") from exc
        token = (e.get("AGENT_API_TOKEN") or e.get("MCP_AUTH_TOKEN") or "").strip()
        config_path = Path(
            e.get("DIVIDEND_AGENT_CONFIG_PATH")
            or e.get("CONFIG_PATH")
            or "config/strategy.example.yaml"
        )
        db_path = Path(
            e.get("DIVIDEND_AGENT_DB_PATH") or e.get("DB_PATH") or "./data/agent.sqlite3"
        )
        reports_dir = Path(
            e.get("DIVIDEND_AGENT_REPORTS_DIR") or e.get("REPORTS_DIR") or "./reports"
        )
        pack_state = Path(
            e.get("DIVIDEND_AGENT_PACK_STATE_PATH") or (db_path.parent / "ui_pack_state.json")
        )
        return cls(
            host=host,
            port=port,
            auth_token=token,
            config_path=config_path,
            db_path=db_path,
            reports_dir=reports_dir,
            pack_state_path=pack_state,
        )

    def assert_bind_allowed(self) -> None:
        """Refuse non-loopback bind without a bearer token."""
        if not self.auth_token and not self.loopback:
            raise SystemExit(
                "AGENT_API_HOST is not loopback and AGENT_API_TOKEN is empty — "
                "refusing to start. Bind to 127.0.0.1 or set AGENT_API_TOKEN."
            )
