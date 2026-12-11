"""Allocation / concentration checks against resolved §21 numeric limits.

Semantics (Milestone A + Jake §21 position floor):
- **Option order notional** = contracts × deliverable × limit_price (premium
  received). Compared to ``max_portfolio_order_notional_usd`` when set.
- **Effective max position notional** =
  ``max(portfolio_equity * max_position_pct, min_position_notional_usd)``.
  Stock buys must keep issuer equity market value (existing + incremental)
  ≤ this effective cap. Stock order notional is capped by remaining room
  under that cap (optional ``max_new_stock_order_notional_usd`` may tighten).
- **Cash reserve** = cash − stock buy notional (calls add cash) ≥
  ``min_cash_reserve_usd``. Covered-call sells do not consume cash reserve.
"""

from __future__ import annotations

from decimal import Decimal

from dividend_agent.brokers.types import AccountSnapshot, PositionSnapshot
from dividend_agent.config import AppConfig, ExecutionConfig
from dividend_agent.domain.models import TradeIntent
from dividend_agent.options.gates import CandidateEvaluation
from dividend_agent.portfolio.lots import CoverageState, contracts_coverable


def _underlying_from_intent(intent: TradeIntent) -> str | None:
    # Local import avoids allocation ↔ execution.guardrails cycle via package __init__.
    from dividend_agent.execution.coverage import underlying_from_intent

    return underlying_from_intent(intent)


def _is_option_intent(intent: TradeIntent) -> bool:
    underlying = _underlying_from_intent(intent)
    if underlying is None:
        return False
    return intent.symbol.upper() != underlying.upper() or intent.strike is not None


def option_premium_notional(intent: TradeIntent) -> Decimal | None:
    """Premium notional for a covered-call sell (contracts × 100 × limit)."""
    if intent.limit_price is None:
        return None
    deliverable = Decimal(intent.deliverable_shares or 100)
    return intent.quantity * deliverable * intent.limit_price


def stock_order_notional(intent: TradeIntent) -> Decimal | None:
    if intent.limit_price is None:
        return None
    return intent.quantity * intent.limit_price


def effective_max_position_notional(
    *,
    portfolio_equity: Decimal | float | int | str,
    max_position_pct: float | None,
    min_position_notional_usd: float | None,
) -> Decimal | None:
    """Return max(equity * pct, floor), or None if either input is unresolved."""
    if max_position_pct is None or min_position_notional_usd is None:
        return None
    equity = Decimal(str(portfolio_equity))
    pct_cap = equity * Decimal(str(max_position_pct))
    floor = Decimal(str(min_position_notional_usd))
    return max(pct_cap, floor)


def effective_max_position_notional_from_config(
    exec_cfg: ExecutionConfig,
    portfolio_equity: Decimal | float | int | str,
) -> Decimal | None:
    """YAML-driven effective position cap for the given equity."""
    return effective_max_position_notional(
        portfolio_equity=portfolio_equity,
        max_position_pct=exec_cfg.max_position_pct,
        min_position_notional_usd=exec_cfg.min_position_notional_usd,
    )


def stock_order_notional_cap(
    *,
    exec_cfg: ExecutionConfig,
    portfolio_equity: Decimal | float | int | str,
    existing_issuer_mv: Decimal = Decimal("0"),
) -> Decimal | None:
    """Max stock order notional from remaining room under the effective position cap.

    Optional ``max_new_stock_order_notional_usd`` is an additional tighter ceiling
    when set; it is never the sole limiter when the position floor formula applies.
    """
    effective = effective_max_position_notional_from_config(exec_cfg, portfolio_equity)
    if effective is None:
        if exec_cfg.max_new_stock_order_notional_usd is None:
            return None
        return Decimal(str(exec_cfg.max_new_stock_order_notional_usd))

    remaining = effective - existing_issuer_mv
    if remaining < 0:
        remaining = Decimal("0")
    if exec_cfg.max_new_stock_order_notional_usd is not None:
        tighter = Decimal(str(exec_cfg.max_new_stock_order_notional_usd))
        remaining = min(remaining, tighter)
    return remaining


def issuer_equity_market_value(
    positions: list[PositionSnapshot],
    underlying: str,
) -> Decimal:
    total = Decimal("0")
    for pos in positions:
        if pos.symbol.upper() != underlying.upper():
            continue
        if (pos.asset_class or "us_equity").lower() not in {"us_equity", "equity", "stock"}:
            continue
        if pos.market_value is not None:
            total += abs(pos.market_value)
        else:
            total += abs(pos.qty) * pos.avg_entry_price
    return total


def evaluate_allocation_limits(
    *,
    config: AppConfig,
    intent: TradeIntent,
    account: AccountSnapshot,
    positions: list[PositionSnapshot],
) -> list[str]:
    """Return hard-block reason codes when resolved numeric limits are violated.

    Null §21 fields are handled by ``assert_guardrails_resolved_for_auto_submit``
    before submission; this function enforces values once they are set.
    """
    reasons: list[str] = []
    exec_cfg = config.execution
    underlying = _underlying_from_intent(intent)
    is_option = _is_option_intent(intent)

    if account.trading_blocked or account.account_blocked:
        reasons.append("account_restricted")

    if is_option:
        # Covered calls require options permission when broker reports a level.
        level = account.options_approved_level
        if level is not None and level < 2:
            reasons.append(f"insufficient_options_permission:{level}")

        premium = option_premium_notional(intent)
        max_n = exec_cfg.max_portfolio_order_notional_usd
        if max_n is not None and premium is not None and premium > Decimal(str(max_n)):
            reasons.append(f"order_notional_exceeded:{premium}>{max_n}")
        elif max_n is not None and premium is None:
            reasons.append("missing_limit_price_for_notional_check")
    else:
        notional = stock_order_notional(intent)
        existing = (
            issuer_equity_market_value(positions, underlying)
            if underlying is not None
            else Decimal("0")
        )
        is_buy = intent.side.lower() in {"buy", "buy_to_cover"}
        order_cap = stock_order_notional_cap(
            exec_cfg=exec_cfg,
            portfolio_equity=account.equity,
            existing_issuer_mv=existing if is_buy else Decimal("0"),
        )
        if order_cap is not None and notional is not None and notional > order_cap:
            reasons.append(f"stock_order_notional_exceeded:{notional}>{order_cap}")
        elif order_cap is not None and notional is None:
            reasons.append("missing_limit_price_for_notional_check")

        effective = effective_max_position_notional_from_config(exec_cfg, account.equity)
        if (
            effective is not None
            and underlying is not None
            and account.equity > 0
            and intent.side.lower() in {"buy", "buy_to_cover"}
        ):
            incremental = notional or Decimal("0")
            projected = existing + incremental
            if projected > effective:
                reasons.append(f"issuer_allocation_exceeded:{projected}>{effective}")

        min_cash = exec_cfg.min_cash_reserve_usd
        if min_cash is not None and intent.side.lower() == "buy":
            spend = notional or Decimal("0")
            remaining = account.cash - spend
            if remaining < Decimal(str(min_cash)):
                reasons.append(f"cash_reserve_breach:{remaining}<{min_cash}")

    # Covered-call path: still enforce issuer concentration on underlying equity
    # already held (calls should not push issuer % via stock, but oversized
    # portfolios are blocked if the effective position cap is exceeded).
    effective = effective_max_position_notional_from_config(exec_cfg, account.equity)
    if is_option and effective is not None and underlying is not None and account.equity > 0:
        existing = issuer_equity_market_value(positions, underlying)
        if existing > effective:
            reasons.append(f"issuer_allocation_exceeded:{existing}>{effective}")

    # Cash reserve: covered-call sell does not spend cash; stock buys checked above.
    # Portfolio-level max order notional for options already applied.

    return reasons


# --- Milestone C: rank + allocate covered calls without overcommitting shares ---


def rank_covered_call_candidates(
    evaluations: list[CandidateEvaluation] | tuple[CandidateEvaluation, ...],
) -> list[CandidateEvaluation]:
    """Rank accepted candidates: higher COP, then higher premium, then farther OTM."""
    accepted = [e for e in evaluations if e.accepted]

    def key(e: CandidateEvaluation) -> tuple[Decimal, Decimal, Decimal]:
        cop = e.probability.chance_of_profit if e.probability is not None else Decimal("0")
        prem = e.premium_per_share or Decimal("0")
        # Farther OTM preferred when COP/premium tie — use strike as proxy with spot in extras
        strike = e.strike
        return (cop, prem, strike)

    return sorted(accepted, key=key, reverse=True)


def allocate_covered_calls(
    *,
    coverage: CoverageState,
    evaluations: list[CandidateEvaluation] | tuple[CandidateEvaluation, ...],
    contracts_per_lot: int = 1,
    deliverable: int = 100,
) -> tuple[list[CandidateEvaluation], list[CandidateEvaluation], list[str]]:
    """Select executable calls without overcommitting unencumbered shares.

    Returns ``(executable, alternatives, notes)``. Alternatives are accepted
    candidates that were not allocated due to coverage limits.
    """
    ranked = rank_covered_call_candidates(evaluations)
    remaining = coverage.unencumbered_shares
    executable: list[CandidateEvaluation] = []
    alternatives: list[CandidateEvaluation] = []
    notes: list[str] = []
    needed_per = Decimal(deliverable) * Decimal(contracts_per_lot)
    max_contracts = contracts_coverable(remaining, deliverable=deliverable)
    if max_contracts <= 0:
        notes.append("no_unencumbered_shares_for_allocation")
        return [], ranked, notes

    slots = max_contracts // max(1, contracts_per_lot)
    for candidate in ranked:
        if slots <= 0:
            alternatives.append(candidate)
            continue
        if remaining < needed_per:
            alternatives.append(candidate)
            continue
        executable.append(candidate)
        remaining -= needed_per
        slots -= 1

    if alternatives:
        notes.append(
            f"coverage_capped_executable={len(executable)}_alternatives={len(alternatives)}"
        )
    return executable, alternatives, notes
