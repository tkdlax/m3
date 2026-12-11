"""HTTP control plane: routes, fail-closed guards, no secret echo."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("starlette")

from decimal import Decimal

from starlette.testclient import TestClient

from dividend_agent.brokers.fake_paper import FakePaperBroker
from dividend_agent.brokers.types import PositionSnapshot
from dividend_agent.execution.order_manager import OrderManager
from dividend_agent.http_api.app import create_app
from dividend_agent.proposals import ingest_proposal
from dividend_agent.proposals.schema import ExternalProposal
from dividend_agent.storage import ExecutionRepository, open_migrated


@pytest.fixture()
def api_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db = tmp_path / "agent.sqlite3"
    open_migrated(db).close()
    monkeypatch.setenv("DIVIDEND_AGENT_DB_PATH", str(db))
    monkeypatch.setenv("DIVIDEND_AGENT_CONFIG_PATH", str(Path("config/strategy.example.yaml")))
    monkeypatch.setenv("DIVIDEND_AGENT_REPORTS_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("TRADING_PAUSED", "true")
    monkeypatch.delenv("ALPACA_PAPER_API_KEY", raising=False)
    monkeypatch.delenv("ALPACA_PAPER_API_SECRET", raising=False)
    monkeypatch.delenv("AGENT_API_TOKEN", raising=False)
    monkeypatch.delenv("MCP_AUTH_TOKEN", raising=False)
    return db


def test_integrations_alpaca_presence_only(api_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALPACA_PAPER_API_KEY", "PKTESTSECRETKEYVALUE")
    monkeypatch.setenv("ALPACA_PAPER_API_SECRET", "SKTESTSECRETSECRETVALUE")
    client = TestClient(create_app())
    res = client.get("/integrations/alpaca")
    assert res.status_code == 200
    body = res.json()
    assert body["key_present"] is True
    assert body["secret_present"] is True
    assert body["trading_paused"] is True
    dumped = json.dumps(body)
    assert "PKTESTSECRETKEYVALUE" not in dumped
    assert "SKTESTSECRETSECRETVALUE" not in dumped


def test_packs_activate_refuses_unpause(api_env: Path) -> None:
    client = TestClient(create_app())
    res = client.post(
        "/packs/activate",
        json={
            "pack_id": "dividend-covered-call",
            "cash_budget_usd": 10000,
            "mode": "paper_auto",
            "auto_paper_orders_enabled": True,
            "trading_paused": False,
        },
    )
    assert res.status_code == 403


def test_packs_activate_writes_record(api_env: Path) -> None:
    client = TestClient(create_app())
    res = client.post(
        "/packs/activate",
        json={
            "pack_id": "dividend-covered-call",
            "cash_budget_usd": 10000,
            "mode": "paper_dry_run",
            "auto_paper_orders_enabled": False,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    path = Path(body["path"])
    assert path.is_file()
    record = json.loads(path.read_text(encoding="utf-8"))
    assert record["trading_paused"] is True
    assert record["auto_paper_orders_enabled"] is False


def test_jobs_run_refuses_unpause(api_env: Path) -> None:
    client = TestClient(create_app())
    res = client.post(
        "/jobs/run",
        json={"jobs": ["startup"], "trading_paused": False, "mode": "paper_dry_run"},
    )
    assert res.status_code == 403


def test_approvals_list_approve_no_submit(
    api_env: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from dividend_agent.config import AppConfig

    broker = FakePaperBroker(
        positions=[
            PositionSnapshot(
                symbol="GIS",
                qty=Decimal("100"),
                qty_available=Decimal("100"),
                avg_entry_price=Decimal("40"),
                market_value=Decimal("4000"),
                side="long",
            )
        ]
    )
    monkeypatch.setattr(
        "dividend_agent.http_api.services.create_broker_adapter",
        lambda environ=None: broker,
    )
    conn = open_migrated(api_env)
    mgr = OrderManager(config=AppConfig(), broker=broker, repo=ExecutionRepository(conn))
    proposal = ExternalProposal.model_validate(
        {
            "playbook_id": "dividend-covered-call",
            "account_id": "paper-fake-001",
            "symbol": "GIS260401C00045000",
            "side": "sell",
            "quantity": "1",
            "order_type": "limit",
            "limit_price": "0.55",
            "strike": "45",
            "deliverable_shares": 100,
            "rule_config_version": "v1",
            "require_approval": True,
            "extras": {"underlying": "GIS"},
        }
    )
    result = ingest_proposal(proposal, manager=mgr, force_dry_run=True)
    assert result.approval_id
    conn.close()

    client = TestClient(create_app())
    listed = client.get("/approvals?status=pending")
    assert listed.status_code == 200
    rows = listed.json()
    assert any(r["approval_id"] == result.approval_id for r in rows)

    approved = client.post(f"/approvals/{result.approval_id}/approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert broker.submit_count == 0


def test_bearer_required_when_token_set(api_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_API_TOKEN", "secret-token")
    client = TestClient(create_app())
    assert client.get("/health").status_code == 401
    ok = client.get("/health", headers={"Authorization": "Bearer secret-token"})
    assert ok.status_code == 200


def test_cross_site_post_refused(api_env: Path) -> None:
    client = TestClient(create_app())
    res = client.post(
        "/packs/activate",
        json={"pack_id": "x", "cash_budget_usd": 1, "mode": "paper_dry_run"},
        headers={"Sec-Fetch-Site": "cross-site"},
    )
    assert res.status_code == 403
