"""Command-line interface (M0 + M1 broker/ledger)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from dividend_agent import __version__
from dividend_agent.app import health_payload
from dividend_agent.brokers.factory import create_broker_adapter
from dividend_agent.brokers.interface import (
    BrokerConfigError,
    BrokerTransportError,
    PaperNotVerifiedError,
    require_verified_paper,
)
from dividend_agent.config import ConfigError, load_config
from dividend_agent.execution.guardrails import (
    NullGuardrailError,
    assert_guardrails_resolved_for_auto_submit,
    null_execution_guardrails,
)
from dividend_agent.execution.reconciliation import Reconciler
from dividend_agent.research.pipeline import ResearchPipeline
from dividend_agent.research.screener import MarketSnapshotInput
from dividend_agent.research.sec_edgar import SecEdgarError
from dividend_agent.storage import LedgerRepository, ResearchRepository, open_migrated

app = typer.Typer(
    name="dividend-agent",
    help="Paper-only dividend + covered-call agent (no live trading in v1).",
    no_args_is_help=True,
)
config_app = typer.Typer(help="Strategy configuration commands.")
broker_app = typer.Typer(help="Broker paper-verification and ledger commands.")
ledger_app = typer.Typer(help="Local SQLite ledger status.")
research_app = typer.Typer(help="SEC research and issuer screening (read-only).")
options_app = typer.Typer(help="Covered-call evaluation (proposals only unless trade submit).")
trade_app = typer.Typer(help="Paper order lifecycle (dry-run / paper_auto).")
approvals_app = typer.Typer(help="Human approval queue.")
proposals_app = typer.Typer(help="External LLM proposal ingest (gateway dry-run only).")
playbook_app = typer.Typer(help="Playbook criteria for chat agents (read-only).")
scheduler_app = typer.Typer(help="Autonomous scheduler cycles (idempotent).")
ops_app = typer.Typer(help="Operator promote / emergency helpers.")
reports_app = typer.Typer(help="Reports and operator status summaries (read-only).")
app.add_typer(config_app, name="config")
app.add_typer(broker_app, name="broker")
app.add_typer(ledger_app, name="ledger")
app.add_typer(research_app, name="research")
app.add_typer(options_app, name="options")
app.add_typer(trade_app, name="trade")
app.add_typer(approvals_app, name="approvals")
app.add_typer(proposals_app, name="proposals")
app.add_typer(playbook_app, name="playbook")
app.add_typer(scheduler_app, name="scheduler")
app.add_typer(ops_app, name="ops")
app.add_typer(reports_app, name="reports")

console = Console(stderr=False)
err_console = Console(stderr=True)


def _resolve_db_path(config: Path | None, db: Path | None) -> Path:
    if db is not None:
        return db
    if config is not None:
        cfg = load_config(config)
        return Path(cfg.storage.sqlite_path)
    return Path("/data/agent.sqlite3")


@app.command("version")
def version_cmd() -> None:
    """Print package version."""
    console.print(__version__)


@app.command("health")
def health_cmd(
    config: Annotated[
        Path | None,
        typer.Option("--config", "-c", help="Optional strategy YAML for mode context."),
    ] = None,
    readiness: Annotated[
        bool,
        typer.Option(
            "--readiness",
            help="Operational readiness (DB/jobs/cycles). Exit 1 if not_ready.",
        ),
    ] = False,
    liveness: Annotated[
        bool,
        typer.Option(
            "--liveness",
            help="Process-only liveness (Docker HEALTHCHECK). Always ok if process answers.",
        ),
    ] = False,
    check_broker: Annotated[
        bool,
        typer.Option("--check-broker", help="Also verify paper broker when checking ops."),
    ] = False,
    db: Annotated[
        Path | None,
        typer.Option("--db", help="SQLite path for operational health/readiness."),
    ] = None,
) -> None:
    """Health: operational by default when DB known; --liveness for Docker."""
    from dividend_agent.app import readiness_payload

    loaded = None
    if config is not None:
        try:
            loaded = load_config(config)
        except ConfigError as exc:
            err_console.print(f"[red]config error:[/red] {exc}")
            raise typer.Exit(code=2) from exc
    db_path = db
    # Do not force strategy default /data/... when the file is absent (local laptop).
    if db_path is None and loaded is not None:
        candidate = Path(loaded.storage.sqlite_path)
        if candidate.exists():
            db_path = candidate
    if readiness:
        report = readiness_payload(
            config=loaded,
            db_path=db_path,
            check_broker=check_broker,
        )
        console.print_json(json.dumps(report))
        if report.get("status") == "not_ready":
            raise typer.Exit(code=1)
        return
    payload = health_payload(
        loaded,
        liveness_only=liveness,
        db_path=db_path,
        check_broker=check_broker,
    )
    console.print_json(json.dumps(payload))
    # Exit 1 only when not_ready/unhealthy (failed jobs/cycles/DB). Degraded
    # (pending approvals, no jobs yet) keeps status≠ok but exit 0 for scripts.
    if payload.get("status") == "unhealthy" and not liveness:
        raise typer.Exit(code=1)


@config_app.command("validate")
def config_validate(
    path: Annotated[
        Path,
        typer.Argument(help="Path to strategy YAML (e.g. config/strategy.example.yaml)."),
    ],
    check_auto_submit: Annotated[
        bool,
        typer.Option(
            "--check-auto-submit",
            help="Also fail if unresolved null guardrails would block paper_auto.",
        ),
    ] = False,
) -> None:
    """Validate strategy configuration schema and paper-only constraints."""
    try:
        cfg = load_config(path)
    except ConfigError as exc:
        err_console.print(f"[red]invalid:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    table = Table(title="Config validation")
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("schema_version", str(cfg.schema_version))
    table.add_row("mode", cfg.mode.value)
    table.add_row("broker.environment", cfg.broker.environment.value)
    table.add_row(
        "unresolved_guardrails",
        ", ".join(null_execution_guardrails(cfg)) or "(none)",
    )
    console.print(table)

    if check_auto_submit:
        try:
            assert_guardrails_resolved_for_auto_submit(cfg)
        except NullGuardrailError as exc:
            err_console.print(f"[red]auto-submit blocked:[/red] {exc}")
            raise typer.Exit(code=1) from exc

    console.print("[green]ok[/green] configuration is valid for dry-run / research.")
    if cfg.auto_submit_blockers():
        err_console.print(
            "[yellow]note:[/yellow] auto-submit remains fail-closed until mode, "
            "flags, and §21 guardrails are explicitly set."
        )


@broker_app.command("verify-paper")
def broker_verify_paper() -> None:
    """Positively verify Alpaca paper account; fail closed if unverified."""
    try:
        adapter = create_broker_adapter()
    except BrokerConfigError as exc:
        err_console.print(f"[red]fail closed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    result = adapter.verify_paper()
    console.print(
        {
            "status": result.status.value,
            "account_id": result.account_id,
            "detail": result.detail,
            "capabilities": list(result.capabilities),
        }
    )
    try:
        require_verified_paper(result)
    except PaperNotVerifiedError as exc:
        err_console.print(
            "[red]fail closed:[/red] paper account not verified; "
            "no orders may be submitted. Provide ALPACA_PAPER_API_KEY / "
            "ALPACA_PAPER_API_SECRET against paper-api.alpaca.markets."
        )
        raise typer.Exit(code=1) from exc
    console.print("[green]ok[/green] paper account verified (read-only M1).")


@broker_app.command("reconcile")
def broker_reconcile(
    config: Annotated[
        Path | None,
        typer.Option("--config", "-c", help="Strategy YAML for sqlite_path."),
    ] = None,
    db: Annotated[
        Path | None,
        typer.Option("--db", help="Override SQLite path."),
    ] = None,
) -> None:
    """Pull paper account/positions/orders/activities into SQLite. No trades."""
    try:
        db_path = _resolve_db_path(config, db)
    except ConfigError as exc:
        err_console.print(f"[red]config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    try:
        adapter = create_broker_adapter()
    except BrokerConfigError as exc:
        err_console.print(f"[red]fail closed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    conn = open_migrated(db_path)
    try:
        repo = LedgerRepository(conn)
        reconciler = Reconciler(adapter, repo)
        result = reconciler.reconcile()
    except PaperNotVerifiedError as exc:
        err_console.print(f"[red]fail closed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    except BrokerTransportError as exc:
        err_console.print(f"[red]broker error:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    finally:
        conn.close()
        close = getattr(adapter, "close", None)
        if callable(close):
            close()

    console.print(
        {
            "account_id": result.account_id,
            "positions": result.positions,
            "orders": result.orders,
            "activities": result.activities,
            "job_id": result.job_id,
            "detail": result.detail,
            "mismatches": result.mismatches,
            "db": str(db_path),
        }
    )
    if result.mismatches:
        err_console.print("[yellow]warnings:[/yellow] " + "; ".join(result.mismatches))
    console.print("[green]ok[/green] reconciliation complete (no orders submitted).")


@broker_app.command("status")
def broker_status(
    config: Annotated[
        Path | None,
        typer.Option("--config", "-c", help="Strategy YAML for sqlite_path."),
    ] = None,
    db: Annotated[
        Path | None,
        typer.Option("--db", help="Override SQLite path."),
    ] = None,
) -> None:
    """Show last verified ledger snapshot from SQLite (no broker call required)."""
    try:
        db_path = _resolve_db_path(config, db)
    except ConfigError as exc:
        err_console.print(f"[red]config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    if not db_path.exists():
        err_console.print(
            f"[red]no ledger:[/red] {db_path} does not exist. "
            "Run `broker reconcile` after configuring paper credentials."
        )
        raise typer.Exit(code=1)

    conn = open_migrated(db_path)
    try:
        repo = LedgerRepository(conn)
        accounts = repo.list_accounts()
        if not accounts:
            err_console.print("[yellow]ledger empty:[/yellow] no accounts synced yet.")
            raise typer.Exit(code=1)
        payloads = []
        for acct in accounts:
            account_id = acct["account_id"]
            holdings = repo.list_holdings(account_id)
            job = repo.latest_job("reconcile")
            payloads.append(
                {
                    "account_id": account_id,
                    "status": acct["status"],
                    "cash": acct["cash"],
                    "equity": acct["equity"],
                    "buying_power": acct["buying_power"],
                    "holdings": len(holdings),
                    "orders": repo.count_orders(account_id),
                    "activities": repo.count_activities(account_id),
                    "synced_at": acct["synced_at"],
                    "last_reconcile": None
                    if job is None
                    else {
                        "id": job.id,
                        "status": job.status,
                        "finished_at": job.finished_at,
                        "detail": job.detail,
                    },
                }
            )
    finally:
        conn.close()

    console.print_json(json.dumps(payloads))


@ledger_app.command("migrate")
def ledger_migrate(
    db: Annotated[
        Path,
        typer.Option("--db", help="SQLite path to migrate."),
    ] = Path("/data/agent.sqlite3"),
) -> None:
    """Apply SQLite migrations (WAL) without contacting the broker."""
    conn = open_migrated(db)
    try:
        from dividend_agent.storage.db import current_schema_version

        version = current_schema_version(conn)
    finally:
        conn.close()
    console.print({"db": str(db), "schema_version": version})
    console.print("[green]ok[/green] migrations applied.")


def _parse_market_opts(
    price: float | None,
    week52_high: float | None,
    week52_low: float | None,
    avg_dollar_volume: float | None,
    optionable: bool | None,
) -> MarketSnapshotInput:
    from datetime import date
    from decimal import Decimal

    return MarketSnapshotInput(
        price=None if price is None else Decimal(str(price)),
        price_as_of=date.today() if price is not None else None,
        week52_high=None if week52_high is None else Decimal(str(week52_high)),
        week52_low=None if week52_low is None else Decimal(str(week52_low)),
        avg_dollar_volume=(None if avg_dollar_volume is None else Decimal(str(avg_dollar_volume))),
        optionable=optionable,
    )


@research_app.command("symbol")
def research_symbol_cmd(
    ticker: Annotated[str, typer.Argument(help="Ticker symbol to research.")],
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="Strategy YAML."),
    ] = Path("config/strategy.example.yaml"),
    db: Annotated[
        Path | None,
        typer.Option("--db", help="SQLite path to persist memo (optional)."),
    ] = None,
    cache_dir: Annotated[
        Path | None,
        typer.Option("--cache-dir", help="SEC JSON cache directory."),
    ] = Path(".cache/sec"),
    price: Annotated[float | None, typer.Option(help="Market price (required for yields).")] = None,
    week52_high: Annotated[float | None, typer.Option(help="52-week high.")] = None,
    week52_low: Annotated[float | None, typer.Option(help="52-week low.")] = None,
    avg_dollar_volume: Annotated[float | None, typer.Option(help="Average dollar volume.")] = None,
    optionable: Annotated[bool | None, typer.Option(help="Optionable flag.")] = None,
) -> None:
    """Build a cited issuer research memo from SEC EDGAR (no orders)."""
    try:
        cfg = load_config(config)
    except ConfigError as exc:
        err_console.print(f"[red]config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    market = _parse_market_opts(price, week52_high, week52_low, avg_dollar_volume, optionable)
    pipeline: ResearchPipeline | None = None
    try:
        pipeline = ResearchPipeline.from_config(cfg, cache_dir=cache_dir)
        memo = pipeline.research_symbol(ticker, market=market)
    except SecEdgarError as exc:
        err_console.print(f"[red]research fail closed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    finally:
        if pipeline is not None:
            pipeline.sec.close()

    payload = {
        "ticker": memo.identity.ticker,
        "cik": memo.identity.cik,
        "decision": memo.decision,
        "decision_reasons": list(memo.decision_reasons),
        "unknowns": list(memo.unknowns),
        "thesis": memo.thesis,
        "criteria": [c.model_dump(mode="json") for c in memo.criteria],
        "citations": [c.model_dump(mode="json") for c in memo.citations[:20]],
        "filings": [c.model_dump(mode="json") for c in memo.filings[:10]],
        "memo_id": str(memo.memo_id),
    }
    console.print_json(json.dumps(payload))

    if db is not None:
        conn = open_migrated(db)
        try:
            ResearchRepository(conn).save_memo(memo)
        finally:
            conn.close()
        console.print(f"[green]ok[/green] memo persisted to {db}")

    if memo.decision == "reject":
        raise typer.Exit(code=1)


@research_app.command("screen")
def research_screen_cmd(
    ticker: Annotated[str, typer.Argument(help="Ticker to screen.")],
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="Strategy YAML."),
    ] = Path("config/strategy.example.yaml"),
    price: Annotated[float | None, typer.Option(help="Market price.")] = None,
    week52_high: Annotated[float | None, typer.Option()] = None,
    week52_low: Annotated[float | None, typer.Option()] = None,
    avg_dollar_volume: Annotated[float | None, typer.Option()] = None,
    optionable: Annotated[bool | None, typer.Option()] = None,
    trailing_yield: Annotated[
        float | None,
        typer.Option(help="Override trailing yield (e.g. 0.06) when SEC dividends unavailable."),
    ] = None,
) -> None:
    """Run deterministic screen gates; missing data fails closed / review."""
    from decimal import Decimal

    from dividend_agent.research.dividends import (
        DividendLabel,
        DividendSnapshot,
    )
    from dividend_agent.research.screener import screen_issuer

    try:
        cfg = load_config(config)
    except ConfigError as exc:
        err_console.print(f"[red]config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    market = _parse_market_opts(price, week52_high, week52_low, avg_dollar_volume, optionable)
    unknowns: list[str] = []
    trailing = None if trailing_yield is None else Decimal(str(trailing_yield))
    if trailing is None:
        unknowns.append("trailing_yield_not_provided")
    div = DividendSnapshot(
        ticker=ticker.upper(),
        trailing_yield=trailing,
        trailing_yield_label=DividendLabel.TRAILING,
        price_for_yield=market.price,
        unknowns=tuple(unknowns),
    )
    result = screen_issuer(ticker, strategy=cfg.strategy, dividends=div, market=market)
    console.print_json(json.dumps(result.model_dump(mode="json")))
    if not result.accepted:
        raise typer.Exit(code=1)


@options_app.command("evaluate")
def options_evaluate_cmd(
    chain_path: Annotated[
        Path | None,
        typer.Argument(
            help=(
                "Optional option-chain JSON for replay/testing only. "
                "Omit and pass --underlying to fetch a live chain (Milestone B)."
            ),
        ),
    ] = None,
    underlying: Annotated[
        str | None,
        typer.Option(
            "--underlying",
            help="Fetch live Alpaca option chain for this symbol (production path).",
        ),
    ] = None,
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help="Strategy YAML."),
    ] = Path("config/strategy.example.yaml"),
    shares: Annotated[int, typer.Option(help="Shares owned.")] = 100,
    wac: Annotated[float, typer.Option(help="Weighted-average cost per share.")] = 40.0,
    reserved_calls: Annotated[
        int, typer.Option(help="Shares already reserved by open short calls.")
    ] = 0,
    as_of: Annotated[
        str | None, typer.Option(help="As-of date YYYY-MM-DD (fixture replay only).")
    ] = None,
    ex_date: Annotated[
        str | None, typer.Option(help="Next ex-dividend date YYYY-MM-DD (optional override).")
    ] = None,
    set_liquidity_guardrails: Annotated[
        bool,
        typer.Option(
            "--set-liquidity-guardrails/--no-set-liquidity-guardrails",
            help=(
                "For dry-run evaluation only: temporarily set example liquidity "
                "thresholds so candidates can pass §21 gates. Does NOT write config "
                "or enable auto-submit. Default off = fail closed on nulls."
            ),
        ),
    ] = False,
) -> None:
    """Evaluate covered-call candidates; print intents/rejections. No orders."""
    from datetime import UTC, date, datetime, time
    from decimal import Decimal

    from dividend_agent.options.chains import load_chain_json
    from dividend_agent.options.ex_dividend import ExDividendWindow
    from dividend_agent.portfolio.lots import CoverageState, ShareLot
    from dividend_agent.strategy.candidate_selection import select_covered_call_intents

    try:
        cfg = load_config(config)
    except ConfigError as exc:
        err_console.print(f"[red]config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    if set_liquidity_guardrails:
        # Explicit operator opt-in for local evaluation — not persisted; not auto-submit.
        cfg = cfg.model_copy(
            update={
                "execution": cfg.execution.model_copy(
                    update={
                        "min_option_bid_usd_per_share": 0.05,
                        "max_option_bid_ask_spread_pct": 0.50,
                        "min_option_open_interest": 10,
                    }
                )
            }
        )

    fixture_used = False
    if chain_path is not None:
        try:
            chain = load_chain_json(chain_path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            err_console.print(f"[red]chain error:[/red] {exc}")
            raise typer.Exit(code=1) from exc
        fixture_used = True
        as_of_date = date.fromisoformat(as_of) if as_of else (chain.as_of or date.today())
        # Anchor "now" to as_of so historical fixtures are not rejected as stale
        # against wall-clock time during replay evaluation.
        eval_now = datetime.combine(as_of_date, time(15, 0), tzinfo=UTC)
        ex_window = ExDividendWindow(ex_date=date.fromisoformat(ex_date)) if ex_date else None
        coverage = CoverageState(
            symbol=chain.underlying,
            lots=(ShareLot(qty=Decimal(shares), cost_per_share=Decimal(str(wac))),),
            shares_reserved_by_open_calls=Decimal(reserved_calls),
        )
        result = select_covered_call_intents(
            config=cfg,
            chain=chain,
            coverage=coverage,
            as_of=as_of_date,
            now=eval_now,
            ex_div=ex_window,
        )
        meta: dict[str, object] = {"fixture_used": True, "chain_source": chain.source}
    elif underlying:
        from dividend_agent.market_data.factory import create_market_data_adapter
        from dividend_agent.market_data.interface import MarketDataError
        from dividend_agent.market_data.service import evaluate_underlying_live

        coverage = CoverageState(
            symbol=underlying.upper(),
            lots=(ShareLot(qty=Decimal(shares), cost_per_share=Decimal(str(wac))),),
            shares_reserved_by_open_calls=Decimal(reserved_calls),
        )
        md = create_market_data_adapter()
        try:
            result, meta = evaluate_underlying_live(
                config=cfg,
                market_data=md,
                coverage=coverage,
                account_id="cli",
            )
        except MarketDataError as exc:
            err_console.print(f"[red]market data error (fail closed):[/red] {exc}")
            raise typer.Exit(code=1) from exc
        if ex_date:
            # Operator override after live fetch (still no submit).
            err_console.print(
                "[yellow]note:[/yellow] --ex-date override ignored on live path; "
                "calendar comes from market data."
            )
    else:
        err_console.print(
            "[red]provide a chain JSON argument (replay) or --underlying (live)[/red]"
        )
        raise typer.Exit(code=2)

    payload = {
        "underlying": result.underlying,
        "accepted_intents": len(result.intents),
        "evaluations": [e.model_dump(mode="json") for e in result.evaluations],
        "intents": [i.model_dump(mode="json") for i in result.intents],
        "skipped": list(result.skipped),
        "submission": "disabled_evaluate_only",
        "liquidity_guardrails_overridden_in_memory": set_liquidity_guardrails,
        "fixture_used": fixture_used,
        **meta,
    }
    console.print_json(json.dumps(payload))
    if not result.intents:
        err_console.print(
            "[yellow]no accepted intents[/yellow] — see rejection_reasons "
            "(null §21 liquidity guardrails fail closed unless "
            "--set-liquidity-guardrails)."
        )
        raise typer.Exit(code=1)
    console.print(
        f"[green]ok[/green] {len(result.intents)} TradeIntent(s) proposed (not submitted)."
    )


@trade_app.command("status")
def trade_status_cmd(
    db: Annotated[Path, typer.Option("--db", help="SQLite path.")] = Path("/data/agent.sqlite3"),
    client_order_id: Annotated[
        str | None, typer.Option("--client-order-id", help="Filter one order.")
    ] = None,
) -> None:
    """Show local paper order lifecycle rows."""
    from dividend_agent.storage import ExecutionRepository

    conn = open_migrated(db)
    try:
        repo = ExecutionRepository(conn)
        if client_order_id:
            row = repo.get_order(client_order_id)
            rows = [row] if row else []
        else:
            rows = repo.list_orders()
    finally:
        conn.close()
    console.print_json(json.dumps(rows))


@trade_app.command("recover")
def trade_recover_cmd(
    client_order_id: Annotated[str, typer.Argument()],
    config: Annotated[Path, typer.Option("--config", "-c")] = Path("config/strategy.example.yaml"),
    db: Annotated[Path, typer.Option("--db")] = Path("/data/agent.sqlite3"),
) -> None:
    """Recover an ambiguous order by querying broker client_order_id (paper only)."""
    from dividend_agent.brokers.factory import create_broker_adapter
    from dividend_agent.execution.order_manager import OrderManager
    from dividend_agent.storage import ExecutionRepository

    try:
        cfg = load_config(config)
    except ConfigError as exc:
        err_console.print(f"[red]config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc
    try:
        adapter = create_broker_adapter()
    except BrokerConfigError as exc:
        err_console.print(f"[red]fail closed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    conn = open_migrated(db)
    try:
        mgr = OrderManager(config=cfg, broker=adapter, repo=ExecutionRepository(conn))
        row = mgr.recover_after_restart(client_order_id)
    except Exception as exc:  # noqa: BLE001
        err_console.print(f"[red]recover failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    finally:
        conn.close()
        close = getattr(adapter, "close", None)
        if callable(close):
            close()
    console.print_json(json.dumps(row))


@proposals_app.command("ingest")
def proposals_ingest_cmd(
    config: Annotated[Path, typer.Option("--config", "-c")] = Path("config/strategy.example.yaml"),
    db: Annotated[Path, typer.Option("--db")] = Path("/data/agent.sqlite3"),
    json_payload: Annotated[
        str | None,
        typer.Option("--json", help="External proposal JSON object."),
    ] = None,
    file: Annotated[
        Path | None,
        typer.Option("--file", "-f", help="Path to proposal JSON file."),
    ] = None,
) -> None:
    """Ingest an external LLM proposal into the gateway (always force dry-run).

    Never places paper orders. Default require_approval queues an approval row.
    MCP tool name remains proposals_submit → this CLI (submit token is denylisted).
    """
    from dividend_agent.brokers.factory import create_broker_adapter
    from dividend_agent.execution.approval_queue import ApprovalQueue
    from dividend_agent.execution.order_manager import OrderManager
    from dividend_agent.proposals import ProposalIngestError, ingest_proposal, proposal_from_json
    from dividend_agent.storage import ExecutionRepository

    if (json_payload is None) == (file is None):
        err_console.print("[red]provide exactly one of --json or --file[/red]")
        raise typer.Exit(code=2)
    try:
        raw: str = file.read_text(encoding="utf-8") if file is not None else (json_payload or "")
        proposal = proposal_from_json(raw)
    except (OSError, ValueError, TypeError) as exc:
        err_console.print(f"[red]invalid proposal:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    try:
        cfg = load_config(config)
    except ConfigError as exc:
        err_console.print(f"[red]config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    try:
        adapter = create_broker_adapter()
    except BrokerConfigError as exc:
        err_console.print(f"[red]fail closed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    conn = open_migrated(db)
    try:
        repo = ExecutionRepository(conn)
        mgr = OrderManager(
            config=cfg,
            broker=adapter,
            repo=repo,
            approvals=ApprovalQueue(repo),
        )
        try:
            result = ingest_proposal(proposal, manager=mgr, force_dry_run=True)
        except ProposalIngestError as exc:
            err_console.print(f"[red]ingest refused:[/red] {exc}")
            raise typer.Exit(code=1) from exc
    finally:
        conn.close()
        close = getattr(adapter, "close", None)
        if callable(close):
            close()

    console.print_json(json.dumps(result.as_dict()))
    if result.hard_block:
        err_console.print("[yellow]hard-blocked[/yellow] — not queued for approval.")
        raise typer.Exit(code=1)
    if result.approval_id:
        console.print(f"[green]queued[/green] approval_id={result.approval_id}")
    else:
        console.print(f"[green]accepted[/green] state={result.state} (dry-run; not submitted)")


@proposals_app.command("list")
def proposals_list_cmd(
    db: Annotated[Path, typer.Option("--db")] = Path("/data/agent.sqlite3"),
    limit: Annotated[int, typer.Option("--limit", min=1, max=500)] = 50,
) -> None:
    """List recent gateway orders that originated from external LLM proposals."""
    from dividend_agent.storage import ExecutionRepository

    conn = open_migrated(db)
    try:
        rows = ExecutionRepository(conn).list_orders()
    finally:
        conn.close()
    external: list[dict[str, object]] = []
    for row in reversed(rows):
        intent_raw = row.get("intent_json") or "{}"
        try:
            intent = json.loads(str(intent_raw))
        except json.JSONDecodeError:
            continue
        extras = intent.get("extras") if isinstance(intent, dict) else None
        if not isinstance(extras, dict) or extras.get("source") != "external_llm":
            continue
        external.append(
            {
                "client_order_id": row.get("client_order_id"),
                "intent_id": row.get("intent_id"),
                "symbol": row.get("symbol"),
                "state": row.get("state"),
                "hard_block": row.get("hard_block"),
                "requires_approval": row.get("requires_approval"),
                "playbook_id": extras.get("playbook_id"),
                "created_at": row.get("created_at"),
                "rejection_reasons_json": row.get("rejection_reasons_json"),
            }
        )
        if len(external) >= limit:
            break
    console.print_json(json.dumps(external))


@playbook_app.command("list")
def playbook_list_cmd(
    config: Annotated[Path, typer.Option("--config", "-c")] = Path("config/strategy.example.yaml"),
    playbooks_dir: Annotated[
        Path | None,
        typer.Option("--playbooks-dir", help="Optional directory of playbook YAML packs."),
    ] = None,
) -> None:
    """List host strategy + pack playbooks (read-only)."""
    from dividend_agent.playbooks import PlaybookCriteriaError, list_playbooks

    try:
        rows = list_playbooks(config_path=config, playbooks_dir=playbooks_dir)
    except PlaybookCriteriaError as exc:
        err_console.print(f"[red]playbook list failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print_json(json.dumps(rows))


@playbook_app.command("criteria")
def playbook_criteria_cmd(
    playbook_id: Annotated[str, typer.Argument(help="Playbook id (or host-strategy).")],
    config: Annotated[Path, typer.Option("--config", "-c")] = Path("config/strategy.example.yaml"),
    playbooks_dir: Annotated[
        Path | None,
        typer.Option("--playbooks-dir", help="Optional directory of playbook YAML packs."),
    ] = None,
) -> None:
    """Serve playbook criteria + how-to-propose for chat agents."""
    from dividend_agent.playbooks import PlaybookCriteriaError, get_playbook_criteria

    try:
        payload = get_playbook_criteria(
            playbook_id,
            config_path=config,
            playbooks_dir=playbooks_dir,
        )
    except (PlaybookCriteriaError, ConfigError) as exc:
        err_console.print(f"[red]criteria failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print_json(json.dumps(payload))


@approvals_app.command("list")
def approvals_list_cmd(
    db: Annotated[Path, typer.Option("--db")] = Path("/data/agent.sqlite3"),
) -> None:
    """List pending approvals."""
    from dividend_agent.execution.approval_queue import ApprovalQueue
    from dividend_agent.storage import ExecutionRepository

    conn = open_migrated(db)
    try:
        rows = ApprovalQueue(ExecutionRepository(conn)).list_pending()
    finally:
        conn.close()
    console.print_json(json.dumps(rows))


@approvals_app.command("approve")
def approvals_approve_cmd(
    approval_id: Annotated[str, typer.Argument()],
    config: Annotated[Path, typer.Option("--config", "-c")] = Path("config/strategy.example.yaml"),
    db: Annotated[Path, typer.Option("--db")] = Path("/data/agent.sqlite3"),
    submit: Annotated[
        bool,
        typer.Option(
            "--submit/--no-submit",
            help="After approve, submit if mode=paper_auto and guardrails allow.",
        ),
    ] = False,
) -> None:
    """Approve a pending exception (hard blocks always refused)."""
    from dividend_agent.brokers.factory import create_broker_adapter
    from dividend_agent.execution.approval_queue import ApprovalError, ApprovalQueue
    from dividend_agent.execution.order_manager import OrderManager
    from dividend_agent.storage import ExecutionRepository

    try:
        cfg = load_config(config)
    except ConfigError as exc:
        err_console.print(f"[red]config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc
    conn = open_migrated(db)
    try:
        repo = ExecutionRepository(conn)
        queue = ApprovalQueue(repo)
        if not submit:
            row = queue.approve(approval_id)
            console.print_json(json.dumps(row))
        else:
            try:
                adapter = create_broker_adapter()
            except BrokerConfigError as exc:
                err_console.print(f"[red]fail closed:[/red] {exc}")
                raise typer.Exit(code=1) from exc
            mgr = OrderManager(config=cfg, broker=adapter, repo=repo, approvals=queue)
            try:
                row = mgr.apply_approval_and_submit(approval_id)
            finally:
                close = getattr(adapter, "close", None)
                if callable(close):
                    close()
            console.print_json(json.dumps(row))
    except ApprovalError as exc:
        err_console.print(f"[red]approval refused:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    finally:
        conn.close()


@approvals_app.command("reject")
def approvals_reject_cmd(
    approval_id: Annotated[str, typer.Argument()],
    db: Annotated[Path, typer.Option("--db")] = Path("/data/agent.sqlite3"),
) -> None:
    """Reject a pending approval."""
    from dividend_agent.execution.approval_queue import ApprovalError, ApprovalQueue
    from dividend_agent.storage import ExecutionRepository

    conn = open_migrated(db)
    try:
        row = ApprovalQueue(ExecutionRepository(conn)).reject(approval_id)
    except ApprovalError as exc:
        err_console.print(f"[red]reject failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    finally:
        conn.close()
    console.print_json(json.dumps(row))


@scheduler_app.command("run")
def scheduler_run_cmd(
    jobs: Annotated[
        str,
        typer.Option(
            "--jobs",
            help="Comma-separated: startup,trading_day,monthly,event_review",
        ),
    ] = "startup,trading_day",
    config: Annotated[Path, typer.Option("--config", "-c")] = Path("config/strategy.example.yaml"),
    db: Annotated[Path, typer.Option("--db")] = Path("/data/agent.sqlite3"),
    reports: Annotated[Path, typer.Option("--reports")] = Path("/reports"),
    force: Annotated[bool, typer.Option("--force", help="Ignore idempotency keys.")] = False,
    period: Annotated[
        str | None,
        typer.Option("--period", help="Override period key for single-job runs."),
    ] = None,
    event: Annotated[
        str | None,
        typer.Option("--event", help="Event key for event_review (e.g. fill:...)."),
    ] = None,
    chain: Annotated[
        Path | None,
        typer.Option("--chain", help="Optional option-chain JSON for monthly evaluate."),
    ] = None,
    research_symbols: Annotated[
        str,
        typer.Option(
            "--research-symbols",
            help="Comma-separated tickers for monthly supervised research/cycle.",
        ),
    ] = "",
) -> None:
    """Run scheduler jobs once under the worker lock (paper verify inside jobs)."""
    from dividend_agent.brokers.factory import create_broker_adapter
    from dividend_agent.scheduling.cycle import format_cycle_json, run_jobs

    try:
        cfg = load_config(config)
    except ConfigError as exc:
        err_console.print(f"[red]config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc
    try:
        adapter = create_broker_adapter()
    except BrokerConfigError as exc:
        err_console.print(f"[red]fail closed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    names = [j.strip() for j in jobs.split(",") if j.strip()]
    period_keys: dict[str, str] = {}
    if period and len(names) == 1:
        period_keys[names[0]] = period
    if event:
        period_keys["event_review"] = event
        if "event_review" not in names:
            names.append("event_review")
    symbols = tuple(s.strip().upper() for s in research_symbols.split(",") if s.strip())
    try:
        cycle = run_jobs(
            config=cfg,
            broker=adapter,
            db_path=db,
            reports_dir=reports,
            job_names=names,
            force=force,
            period_keys=period_keys or None,
            option_chain_path=chain,
            research_symbols=symbols,
        )
    except Exception as exc:  # noqa: BLE001
        err_console.print(f"[red]scheduler failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print_json(format_cycle_json(cycle))


@scheduler_app.command("cycle")
def scheduler_cycle_cmd(
    symbol: Annotated[str, typer.Argument(help="Underlying ticker for supervised cycle.")],
    config: Annotated[Path, typer.Option("--config", "-c")] = Path("config/strategy.example.yaml"),
    db: Annotated[Path, typer.Option("--db")] = Path("/data/agent.sqlite3"),
    chain: Annotated[
        Path | None,
        typer.Option("--chain", help="Option-chain JSON fixture for call selection."),
    ] = None,
    cycle_id: Annotated[
        str | None,
        typer.Option("--cycle-id", help="Resume an existing cycle id."),
    ] = None,
    stock_limit: Annotated[
        str | None,
        typer.Option("--stock-limit", help="Limit price for accumulation buy."),
    ] = None,
) -> None:
    """Run or resume a supervised paper cycle (research→buy→fill→call→reconcile).

    Defaults remain paper_dry_run / paused — proposes through the gateway without
    inventing fills. Resume after a broker fill with the same ``--cycle-id``.
    """
    from decimal import Decimal

    from dividend_agent.brokers.factory import create_broker_adapter
    from dividend_agent.orchestration.paper_cycle import run_supervised_cycle
    from dividend_agent.research.pipeline import ResearchPipeline

    try:
        cfg = load_config(config)
    except ConfigError as exc:
        err_console.print(f"[red]config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc
    try:
        adapter = create_broker_adapter()
    except BrokerConfigError as exc:
        err_console.print(f"[red]fail closed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    conn = open_migrated(db)
    try:
        pipeline = ResearchPipeline.from_config(cfg)
        outcome = run_supervised_cycle(
            config=cfg,
            broker=adapter,
            conn=conn,
            symbol=symbol,
            research_pipeline=pipeline,
            option_chain_path=chain,
            stock_limit_price=Decimal(stock_limit) if stock_limit else None,
            cycle_id=cycle_id,
            resume=bool(cycle_id),
        )
    except Exception as exc:  # noqa: BLE001
        err_console.print(f"[red]cycle failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    finally:
        conn.close()
    console.print_json(json.dumps(outcome.to_dict()))


@scheduler_app.command("status")
def scheduler_status_cmd(
    db: Annotated[Path, typer.Option("--db")] = Path("/data/agent.sqlite3"),
) -> None:
    """Show recent job_keys and notifications."""
    conn = open_migrated(db)
    try:
        keys = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM job_keys ORDER BY updated_at DESC LIMIT 20"
            ).fetchall()
        ]
        notes = [
            dict(r)
            for r in conn.execute(
                "SELECT id, notification_type, severity, title, created_at FROM notifications "
                "ORDER BY id DESC LIMIT 20"
            ).fetchall()
        ]
    finally:
        conn.close()
    console.print_json(json.dumps({"job_keys": keys, "notifications": notes}))


@ops_app.command("record-promote")
def ops_record_promote_cmd(
    config: Annotated[Path, typer.Option("--config", "-c")] = Path("config/strategy.example.yaml"),
    db: Annotated[Path, typer.Option("--db")] = Path("/data/agent.sqlite3"),
) -> None:
    """Record an audit event that the operator intends to enable paper_auto.

    Does not rewrite config. Fails closed unless auto-submit blockers are clear.
    """
    try:
        cfg = load_config(config)
        cfg.assert_may_auto_submit()
    except ConfigError as exc:
        err_console.print(f"[red]config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc
    except Exception as exc:  # noqa: BLE001 — AutoSubmitBlockedError etc.
        err_console.print(f"[red]promote blocked:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    conn = open_migrated(db)
    try:
        repo = LedgerRepository(conn)
        repo.append_audit(
            "ops.promote_paper_auto_intent",
            {
                "config_path": str(config),
                "mode_in_config": cfg.mode.value,
                "auto_paper_orders_enabled": cfg.execution.auto_paper_orders_enabled,
                "unresolved_guardrails": cfg.execution.unresolved_guardrails,
                "note": (
                    "Operator recorded promote intent after guardrail check. "
                    "Config edit + TRADING_PAUSED=false still required."
                ),
            },
        )
    finally:
        conn.close()
    console.print("[green]ok[/green] audit event ops.promote_paper_auto_intent recorded")


@ops_app.command("emergency-stop")
def ops_emergency_stop_cmd() -> None:
    """Print emergency-stop steps (kill switch). Does not talk to the broker."""
    console.print(
        "Emergency stop (paper):\n"
        "  1. Set TRADING_PAUSED=true in .env (or export it)\n"
        "  2. docker compose restart agent   # or: docker stop dividend-agent\n"
        "  3. Confirm: docker compose exec agent printenv TRADING_PAUSED\n"
        "  4. Optional: revoke Alpaca paper API keys in the Alpaca dashboard\n"
        "Research/reporting may continue; new order submits stay blocked.\n"
        "There is no live trading path in v1."
    )


@reports_app.command("summary")
def reports_summary_cmd(
    config: Annotated[
        Path | None,
        typer.Option("--config", "-c", help="Optional strategy YAML for mode context."),
    ] = None,
    db: Annotated[Path, typer.Option("--db")] = Path("/data/agent.sqlite3"),
    reports: Annotated[Path, typer.Option("--reports")] = Path("/reports"),
) -> None:
    """Read-only status: health, pending approvals, recent report files."""
    from dividend_agent.execution.approval_queue import ApprovalQueue
    from dividend_agent.storage import ExecutionRepository

    loaded = None
    if config is not None:
        try:
            loaded = load_config(config)
        except ConfigError as exc:
            err_console.print(f"[red]config error:[/red] {exc}")
            raise typer.Exit(code=2) from exc

    pending: list[dict[str, object]] = []
    if db.exists():
        conn = open_migrated(db)
        try:
            pending = ApprovalQueue(ExecutionRepository(conn)).list_pending()
        finally:
            conn.close()

    report_files: list[str] = []
    if reports.is_dir():
        report_files = sorted(
            (p.name for p in reports.iterdir() if p.is_file()),
            reverse=True,
        )[:20]

    payload = {
        "health": health_payload(loaded),
        "db": str(db),
        "db_exists": db.exists(),
        "pending_approvals": len(pending),
        "pending_approval_ids": [str(r.get("id", "")) for r in pending[:50]],
        "reports_dir": str(reports),
        "recent_reports": report_files,
        "submission": "not_available_via_reports_summary",
    }
    console.print_json(json.dumps(payload))


def main() -> None:
    """Console script entrypoint."""
    try:
        app()
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
