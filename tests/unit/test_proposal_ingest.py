"""External proposal ingest: accept → queue / hard-block reject; never submit."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from dividend_agent.brokers.fake_paper import FakePaperBroker
from dividend_agent.brokers.types import PositionSnapshot
from dividend_agent.config import AppConfig
from dividend_agent.execution.order_manager import OrderManager, make_auto_config
from dividend_agent.execution.states import OrderState
from dividend_agent.proposals import ingest_proposal, proposal_from_json
from dividend_agent.proposals.ingest import EXTERNAL_APPROVAL_REASON
from dividend_agent.proposals.schema import ExternalProposal
from dividend_agent.storage import ExecutionRepository, open_migrated


def _gis_position(*, qty: str = "100", cost: str = "40") -> PositionSnapshot:
    return PositionSnapshot(
        symbol="GIS",
        qty=Decimal(qty),
        qty_available=Decimal(qty),
        avg_entry_price=Decimal(cost),
        market_value=Decimal(qty) * Decimal(cost),
        side="long",
    )


def _proposal(**kwargs: object) -> ExternalProposal:
    base: dict[str, object] = {
        "schema_version": "1",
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
        "evidence_refs": ["memo:GIS:test"],
        "require_approval": True,
        "extras": {"underlying": "GIS", "intent_kind": "covered_call"},
    }
    base.update(kwargs)
    return ExternalProposal.model_validate(base)


def _mgr(tmp_path: Path, broker: FakePaperBroker, cfg: AppConfig | None = None) -> OrderManager:
    conn = open_migrated(tmp_path / "proposal.sqlite3")
    repo = ExecutionRepository(conn)
    return OrderManager(
        config=cfg or AppConfig(),
        broker=broker,
        repo=repo,
        environ={"TRADING_PAUSED": "true"},
    )


def test_schema_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        ExternalProposal.model_validate(
            {
                "playbook_id": "x",
                "account_id": "a",
                "symbol": "GIS",
                "side": "buy",
                "quantity": "1",
                "rule_config_version": "v1",
                "mystery_field": True,
            }
        )


def test_schema_rejects_live_markers() -> None:
    with pytest.raises(ValidationError, match="live|environment"):
        _proposal(extras={"underlying": "GIS", "environment": "live"})
    with pytest.raises(ValidationError, match="live"):
        _proposal(extras={"underlying": "GIS", "live": True})


def test_ingest_queues_approval_and_never_submits(tmp_path: Path) -> None:
    broker = FakePaperBroker(positions=[_gis_position()])
    mgr = _mgr(tmp_path, broker)
    result = ingest_proposal(_proposal(), manager=mgr, force_dry_run=True)
    assert result.state == OrderState.AWAITING_APPROVAL.value
    assert result.approval_id is not None
    assert result.approval_id.startswith("apr-")
    assert result.force_dry_run is True
    assert EXTERNAL_APPROVAL_REASON in (result.order.get("rejection_reasons_json") or "")
    assert broker.submit_count == 0
    assert result.as_dict()["submission"] == "never_from_proposal_ingest"


def test_ingest_hard_block_strike_below_wac(tmp_path: Path) -> None:
    broker = FakePaperBroker(positions=[_gis_position(cost="50")])
    mgr = _mgr(tmp_path, broker)
    result = ingest_proposal(_proposal(strike="45"), manager=mgr, force_dry_run=True)
    assert result.state == OrderState.REJECTED.value
    assert result.hard_block is True
    assert result.approval_id is None
    assert "strike_below_wac" in (result.order.get("rejection_reasons_json") or "")
    assert broker.submit_count == 0


def test_ingest_force_dry_run_even_in_paper_auto(tmp_path: Path) -> None:
    broker = FakePaperBroker(positions=[_gis_position()])
    mgr = _mgr(tmp_path, broker, cfg=make_auto_config(AppConfig()))
    # Skip approval queue so READY path would otherwise submit in paper_auto.
    result = ingest_proposal(
        _proposal(require_approval=False),
        manager=mgr,
        force_dry_run=True,
    )
    assert result.state == OrderState.READY.value
    assert broker.submit_count == 0


def test_proposal_from_json_roundtrip() -> None:
    raw = json.dumps(_proposal().model_dump(mode="json"))
    parsed = proposal_from_json(raw)
    assert parsed.playbook_id == "dividend-covered-call"
    assert parsed.symbol == "GIS260401C00045000"


def test_cli_proposals_ingest_and_approvals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from typer.testing import CliRunner

    from dividend_agent.brokers.fake_paper import FakePaperBroker as Fake
    from dividend_agent.cli import app

    root = Path(__file__).resolve().parents[2]
    example = root / "config" / "strategy.example.yaml"
    db = tmp_path / "cli-prop.sqlite3"
    broker = Fake(positions=[_gis_position()])

    monkeypatch.setattr(
        "dividend_agent.brokers.factory.create_broker_adapter",
        lambda: broker,
    )

    payload = _proposal().model_dump(mode="json")
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "proposals",
            "ingest",
            "--config",
            str(example),
            "--db",
            str(db),
            "--json",
            json.dumps(payload),
        ],
    )
    assert result.exit_code == 0, result.stdout + result.stderr
    assert "approval_id" in result.stdout
    assert broker.submit_count == 0

    listed = runner.invoke(app, ["approvals", "list", "--db", str(db)])
    assert listed.exit_code == 0
    rows = json.loads(listed.stdout)
    assert len(rows) == 1
    approval_id = rows[0]["approval_id"]

    approved = runner.invoke(
        app,
        [
            "approvals",
            "approve",
            approval_id,
            "--config",
            str(example),
            "--db",
            str(db),
            "--no-submit",
        ],
    )
    assert approved.exit_code == 0, approved.stdout + approved.stderr
    assert broker.submit_count == 0

    props = runner.invoke(app, ["proposals", "list", "--db", str(db)])
    assert props.exit_code == 0
    prop_rows = json.loads(props.stdout)
    assert prop_rows
    assert prop_rows[0]["playbook_id"] == "dividend-covered-call"


def test_cli_proposals_ingest_rejects_hard_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from typer.testing import CliRunner

    from dividend_agent.brokers.fake_paper import FakePaperBroker as Fake
    from dividend_agent.cli import app

    root = Path(__file__).resolve().parents[2]
    example = root / "config" / "strategy.example.yaml"
    db = tmp_path / "cli-reject.sqlite3"
    broker = Fake(positions=[_gis_position(cost="50")])
    monkeypatch.setattr(
        "dividend_agent.brokers.factory.create_broker_adapter",
        lambda: broker,
    )
    payload = _proposal(strike="40").model_dump(mode="json")
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "proposals",
            "ingest",
            "--config",
            str(example),
            "--db",
            str(db),
            "--json",
            json.dumps(payload),
        ],
    )
    assert result.exit_code == 1
    assert broker.submit_count == 0
