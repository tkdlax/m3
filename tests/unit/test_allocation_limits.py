"""Numeric §21 limit enforcement (boundary + over-limit + position floor)."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

from dividend_agent.brokers.types import AccountSnapshot, PositionSnapshot
from dividend_agent.config import AppConfig
from dividend_agent.domain.models import TradeIntent
from dividend_agent.execution.guardrails import numeric_limit_violations
from dividend_agent.execution.order_manager import make_auto_config
from dividend_agent.strategy.allocation import (
    effective_max_position_notional,
    evaluate_allocation_limits,
)


def _account(*, cash: str = "10000", equity: str = "100000") -> AccountSnapshot:
    return AccountSnapshot(
        account_id="acct",
        status="ACTIVE",
        cash=Decimal(cash),
        buying_power=Decimal(cash),
        equity=Decimal(equity),
        portfolio_value=Decimal(equity),
        options_approved_level=3,
    )


def _call_intent(*, qty: str = "1", limit: str = "0.55") -> TradeIntent:
    return TradeIntent(
        account_id="acct",
        symbol="GIS260401C00045000",
        side="sell",
        quantity=Decimal(qty),
        order_type="limit",
        limit_price=Decimal(limit),
        strike=Decimal("45"),
        deliverable_shares=100,
        rule_config_version="v1",
        intent_id=uuid4(),
        extras={"underlying": "GIS"},
    )


def _stock_buy(*, qty: str = "10", limit: str = "40") -> TradeIntent:
    return TradeIntent(
        account_id="acct",
        symbol="GIS",
        side="buy",
        quantity=Decimal(qty),
        order_type="limit",
        limit_price=Decimal(limit),
        rule_config_version="v1",
        intent_id=uuid4(),
        extras={"underlying": "GIS"},
    )


def test_effective_max_position_notional_formula() -> None:
    assert effective_max_position_notional(
        portfolio_equity=100_000, max_position_pct=0.10, min_position_notional_usd=5000
    ) == Decimal("10000")
    assert effective_max_position_notional(
        portfolio_equity=40_000, max_position_pct=0.10, min_position_notional_usd=5000
    ) == Decimal("5000")
    assert effective_max_position_notional(
        portfolio_equity=30_000, max_position_pct=0.10, min_position_notional_usd=5000
    ) == Decimal("5000")
    assert (
        effective_max_position_notional(
            portfolio_equity=100_000, max_position_pct=0.10, min_position_notional_usd=None
        )
        is None
    )
    assert (
        effective_max_position_notional(
            portfolio_equity=100_000, max_position_pct=None, min_position_notional_usd=5000
        )
        is None
    )


def test_option_notional_boundary_and_over() -> None:
    cfg = make_auto_config(AppConfig())
    # max_portfolio_order_notional_usd = 5000; 1*100*0.55 = 55 OK
    ok = evaluate_allocation_limits(
        config=cfg, intent=_call_intent(), account=_account(), positions=[]
    )
    assert ok == []
    # 100 contracts * 100 * 0.55 = 5500 > 5000
    bad = evaluate_allocation_limits(
        config=cfg,
        intent=_call_intent(qty="100"),
        account=_account(),
        positions=[],
    )
    assert any(r.startswith("order_notional_exceeded") for r in bad)


def test_stock_notional_uses_effective_position_cap() -> None:
    cfg = make_auto_config(AppConfig())
    # equity 100k → effective cap 10k; 10*40=400 OK
    ok = evaluate_allocation_limits(
        config=cfg, intent=_stock_buy(), account=_account(), positions=[]
    )
    assert ok == []
    # 300*40=12000 > 10000 effective
    over = evaluate_allocation_limits(
        config=cfg,
        intent=_stock_buy(qty="300", limit="40"),
        account=_account(),
        positions=[],
    )
    assert any(r.startswith("stock_order_notional_exceeded") for r in over)
    assert any(r.startswith("issuer_allocation_exceeded") for r in over)

    # equity 40k → floor $5k; 120*40=4800 OK; 130*40=5200 over
    ok_floor = evaluate_allocation_limits(
        config=cfg,
        intent=_stock_buy(qty="120", limit="40"),
        account=_account(equity="40000", cash="20000"),
        positions=[],
    )
    assert ok_floor == []
    over_floor = evaluate_allocation_limits(
        config=cfg,
        intent=_stock_buy(qty="130", limit="40"),
        account=_account(equity="40000", cash="20000"),
        positions=[],
    )
    assert any(r.startswith("stock_order_notional_exceeded") for r in over_floor)

    cash_breach = evaluate_allocation_limits(
        config=cfg,
        intent=_stock_buy(qty="50", limit="40"),  # notional 2000; cash 1500-2000
        account=_account(cash="1500"),
        positions=[],
    )
    assert any(r.startswith("cash_reserve_breach") for r in cash_breach)


def test_issuer_allocation_over_effective_cap() -> None:
    cfg = make_auto_config(AppConfig())  # 10% / $5k floor → $10k on $100k
    positions = [
        PositionSnapshot(
            symbol="GIS",
            qty=Decimal("1000"),
            avg_entry_price=Decimal("50"),
            market_value=Decimal("50000"),
            side="long",
        )
    ]
    # 50000 > 10000 effective
    bad = numeric_limit_violations(
        config=cfg,
        intent=_call_intent(),
        account=_account(),
        positions=positions,
    )
    assert any(r.startswith("issuer_allocation_exceeded") for r in bad)


def test_missing_position_floor_fails_closed_for_auto_submit() -> None:
    cfg = make_auto_config(AppConfig())
    cfg = cfg.model_copy(
        update={
            "execution": cfg.execution.model_copy(update={"min_position_notional_usd": None}),
        }
    )
    assert "min_position_notional_usd" in cfg.execution.unresolved_guardrails
    assert any("min_position_notional_usd" in b for b in cfg.auto_submit_blockers())
