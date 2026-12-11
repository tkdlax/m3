"""HTTP control plane: fail-closed routes, no secrets in responses."""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from dividend_agent.http_api.config import ApiConfig
from dividend_agent.http_api.server import make_handler, serve
from dividend_agent.http_api.service import (
    ApiServiceError,
    integrations_alpaca,
    packs_activate,
    packs_active,
)
from dividend_agent.storage.db import open_migrated

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "config" / "strategy.example.yaml"


@pytest.fixture()
def api_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ApiConfig:
    db = tmp_path / "agent.sqlite3"
    open_migrated(db).close()
    monkeypatch.setenv("TRADING_PAUSED", "true")
    monkeypatch.delenv("ALPACA_PAPER_API_KEY", raising=False)
    monkeypatch.delenv("ALPACA_PAPER_API_SECRET", raising=False)
    return ApiConfig(
        host="127.0.0.1",
        port=0,
        auth_token="",
        config_path=EXAMPLE,
        db_path=db,
        reports_dir=tmp_path / "reports",
        pack_state_path=tmp_path / "ui_pack_state.json",
    )


def test_integrations_alpaca_never_returns_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALPACA_PAPER_API_KEY", "PK_SECRET_VALUE_SHOULD_NOT_LEAK")
    monkeypatch.setenv("ALPACA_PAPER_API_SECRET", "SK_SECRET_VALUE_SHOULD_NOT_LEAK")
    monkeypatch.setenv("TRADING_PAUSED", "true")
    payload = integrations_alpaca()
    blob = json.dumps(payload)
    assert "PK_SECRET" not in blob
    assert "SK_SECRET" not in blob
    assert payload["key_present"] is True
    assert payload["secret_present"] is True
    assert payload["trading_paused"] is True


def test_packs_activate_refuses_unpause(api_env: ApiConfig) -> None:
    with pytest.raises(ApiServiceError, match="unpause"):
        packs_activate(
            {
                "pack_id": "dividend-covered-call",
                "cash_budget_usd": 10000,
                "trading_paused": False,
            },
            config=api_env,
        )


def test_packs_activate_refuses_paper_auto(api_env: ApiConfig) -> None:
    with pytest.raises(ApiServiceError, match="paper_auto"):
        packs_activate(
            {
                "pack_id": "dividend-covered-call",
                "cash_budget_usd": 10000,
                "mode": "paper_auto",
            },
            config=api_env,
        )


def test_packs_activate_writes_state(api_env: ApiConfig) -> None:
    result = packs_activate(
        {
            "pack_id": "dividend-covered-call",
            "cash_budget_usd": 10000,
            "mode": "paper_dry_run",
            "auto_paper_orders_enabled": False,
            "trading_paused": True,
        },
        config=api_env,
    )
    assert result["ok"] is True
    assert result["auto_paper_orders_enabled"] is False
    assert api_env.pack_state_path.is_file()
    state = json.loads(api_env.pack_state_path.read_text(encoding="utf-8"))
    assert state["pack_id"] == "dividend-covered-call"
    assert state["cash_budget_usd"] == 10000


def test_packs_active_empty_then_after_activate(api_env: ApiConfig) -> None:
    empty = packs_active(config=api_env)
    assert empty["active"] is False
    assert empty["pack_id"] is None

    packs_activate(
        {
            "pack_id": "dividend-covered-call",
            "cash_budget_usd": 100000,
            "mode": "paper_dry_run",
        },
        config=api_env,
    )
    active = packs_active(config=api_env)
    assert active["active"] is True
    assert active["pack_id"] == "dividend-covered-call"
    assert active["cash_budget_usd"] == 100000
    assert active["trading_paused"] is True
    assert active["auto_paper_orders_enabled"] is False


@pytest.fixture()
def live_server(api_env: ApiConfig) -> Iterator[str]:
    from http.server import ThreadingHTTPServer

    handler = make_handler(api_env)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        httpd.shutdown()
        thread.join(timeout=5)


def test_http_health_and_approvals_empty(live_server: str) -> None:
    with httpx.Client(timeout=5.0) as client:
        health = client.get(f"{live_server}/health")
        assert health.status_code == 200
        body = health.json()
        assert body.get("paper_only") is True
        assert body.get("trading_paused") is True

        alpaca = client.get(f"{live_server}/integrations/alpaca")
        assert alpaca.status_code == 200
        assert "api_key" not in alpaca.text.lower() or "key_present" in alpaca.text
        assert "PK_" not in alpaca.text

        approvals = client.get(f"{live_server}/approvals")
        assert approvals.status_code == 200
        assert approvals.json() == []


def test_http_jobs_run_refuses_unpause(live_server: str) -> None:
    with httpx.Client(timeout=5.0) as client:
        res = client.post(
            f"{live_server}/jobs/run",
            json={
                "jobs": ["startup"],
                "trading_paused": False,
                "auto_paper_orders_enabled": False,
            },
        )
        assert res.status_code == 400
        assert "unpause" in res.json()["error"].lower() or "paused" in res.json()["error"].lower()


def test_http_bearer_required_when_configured(
    api_env: ApiConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    from http.server import ThreadingHTTPServer

    cfg = ApiConfig(
        host=api_env.host,
        port=0,
        auth_token="test-token",
        config_path=api_env.config_path,
        db_path=api_env.db_path,
        reports_dir=api_env.reports_dir,
        pack_state_path=api_env.pack_state_path,
    )
    handler = make_handler(cfg)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with httpx.Client(timeout=5.0) as client:
            denied = client.get(f"{base}/health")
            assert denied.status_code == 401
            ok = client.get(
                f"{base}/health",
                headers={"Authorization": "Bearer test-token"},
            )
            assert ok.status_code == 200
    finally:
        httpd.shutdown()
        thread.join(timeout=5)


def test_non_loopback_requires_token() -> None:
    cfg = ApiConfig(host="0.0.0.0", port=8787, auth_token="")
    with pytest.raises(SystemExit, match="AGENT_API_TOKEN"):
        cfg.assert_bind_allowed()


def test_http_packs_active_after_activate(live_server: str) -> None:
    with httpx.Client(timeout=5.0) as client:
        empty = client.get(f"{live_server}/packs/active")
        assert empty.status_code == 200
        assert empty.json()["active"] is False

        activated = client.post(
            f"{live_server}/packs/activate",
            json={
                "pack_id": "dividend-covered-call",
                "cash_budget_usd": 100000,
                "mode": "paper_dry_run",
            },
        )
        assert activated.status_code == 200
        assert activated.json()["ok"] is True

        active = client.get(f"{live_server}/packs/active")
        assert active.status_code == 200
        body = active.json()
        assert body["active"] is True
        assert body["pack_id"] == "dividend-covered-call"
        assert body["cash_budget_usd"] == 100000


def test_cross_site_post_refused(live_server: str) -> None:
    with httpx.Client(timeout=5.0) as client:
        res = client.post(
            f"{live_server}/packs/activate",
            headers={"Sec-Fetch-Site": "cross-site"},
            json={"pack_id": "x", "cash_budget_usd": 1},
        )
        assert res.status_code == 403


def test_serve_importable() -> None:
    assert callable(serve)
    assert os.environ.get("AGENT_API_HOST", "127.0.0.1")
