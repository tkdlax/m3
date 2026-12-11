"""Business logic for the Playbook UI HTTP control plane.

Calls the same Python modules as the CLI. Never returns ALPACA_* values.
Always keeps approvals on the --no-submit path and refuses unpause / paper_auto
requests from the UI.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from dividend_agent.brokers.credentials import (
    DEFAULT_PAPER_BASE_URL,
    load_alpaca_paper_credentials_from_env,
)
from dividend_agent.brokers.interface import BrokerConfigError, PaperNotVerifiedError
from dividend_agent.execution.kill_switch import is_trading_paused
from dividend_agent.http_api.config import ApiConfig


class ApiServiceError(RuntimeError):
    """Mapped to an HTTP error response."""

    def __init__(self, message: str, *, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def health(*, config: ApiConfig) -> dict[str, Any]:
    from dividend_agent.app import health_payload
    from dividend_agent.config import ConfigError, load_config

    cfg = None
    if config.config_path.is_file():
        try:
            cfg = load_config(config.config_path)
        except ConfigError:
            cfg = None
    payload = health_payload(
        cfg,
        db_path=config.db_path if config.db_path.exists() else None,
        check_broker=False,
    )
    payload["control_plane"] = "http"
    payload["trading_paused"] = is_trading_paused()
    return payload


def integrations_alpaca(*, environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Secrets status only — never key/secret values."""
    env = dict(os.environ if environ is None else environ)
    key_present = bool((env.get("ALPACA_PAPER_API_KEY") or "").strip())
    secret_present = bool((env.get("ALPACA_PAPER_API_SECRET") or "").strip())
    paper_base = (env.get("ALPACA_PAPER_BASE_URL") or DEFAULT_PAPER_BASE_URL).strip()
    paused = is_trading_paused(environ=env)

    verify_paper = "unknown"
    verify_detail = "Credentials not verified in this call"
    configured = False
    try:
        creds = load_alpaca_paper_credentials_from_env(environ=env)
        configured = creds is not None and creds.configured
        if configured:
            # Presence-only check; optional live verify is separate endpoint.
            verify_detail = "Paper keys present on agent host (values never returned)"
            verify_paper = "unknown"
        else:
            verify_detail = "Alpaca paper keys not configured on agent host"
            verify_paper = "fail"
    except BrokerConfigError as exc:
        configured = False
        verify_paper = "fail"
        verify_detail = str(exc)

    return {
        "configured": configured and key_present and secret_present,
        "paper_base_url": paper_base or DEFAULT_PAPER_BASE_URL,
        "key_present": key_present,
        "secret_present": secret_present,
        "trading_paused": paused,
        "verify_paper": verify_paper,
        "verify_detail": verify_detail,
        "detail": (
            "Keys present on agent host · values never returned to the browser"
            if key_present and secret_present
            else "Configure ALPACA_PAPER_* on the agent host only"
        ),
    }


def broker_verify_paper() -> dict[str, Any]:
    from dividend_agent.brokers.factory import create_broker_adapter
    from dividend_agent.brokers.interface import require_verified_paper

    try:
        adapter = create_broker_adapter()
    except BrokerConfigError as exc:
        raise ApiServiceError(f"fail closed: {exc}", status=503) from exc

    try:
        result = adapter.verify_paper()
        payload: dict[str, Any] = {
            "status": result.status.value,
            "account_id": result.account_id,
            "detail": result.detail,
            "capabilities": list(result.capabilities),
        }
        try:
            require_verified_paper(result)
            payload["verified"] = True
        except PaperNotVerifiedError:
            payload["verified"] = False
        return payload
    finally:
        close = getattr(adapter, "close", None)
        if callable(close):
            close()


def broker_status(*, config: ApiConfig) -> list[dict[str, Any]]:
    from dividend_agent.storage import LedgerRepository
    from dividend_agent.storage.db import open_migrated

    if not config.db_path.exists():
        raise ApiServiceError(
            f"no ledger: {config.db_path} does not exist. Run broker reconcile first.",
            status=404,
        )
    conn = open_migrated(config.db_path)
    try:
        repo = LedgerRepository(conn)
        accounts = repo.list_accounts()
        if not accounts:
            raise ApiServiceError("ledger empty: no accounts synced yet", status=404)
        payloads: list[dict[str, Any]] = []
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
                    "open_orders": repo.count_orders(account_id),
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
        return payloads
    finally:
        conn.close()


def _refuse_unpause_or_auto(body: Mapping[str, Any]) -> None:
    if body.get("trading_paused") is False:
        raise ApiServiceError(
            "UI cannot unpause trading; TRADING_PAUSED stays enforced on the agent host",
            status=400,
        )
    if body.get("auto_paper_orders_enabled") is True:
        raise ApiServiceError(
            "UI cannot enable auto_paper_orders; keep paper_dry_run / paused",
            status=400,
        )
    mode = body.get("mode")
    if isinstance(mode, str) and mode.strip().lower() == "paper_auto":
        raise ApiServiceError(
            "UI cannot switch mode to paper_auto; promote on the agent host only",
            status=400,
        )


def packs_active(*, config: ApiConfig) -> dict[str, Any]:
    """Return last UI pack activation from pack state file (no secrets)."""
    path = config.pack_state_path
    if not path.is_file():
        return {
            "ok": True,
            "active": False,
            "pack_id": None,
            "cash_budget_usd": None,
            "activated_at": None,
            "mode": "paper_dry_run",
            "trading_paused": True,
        }
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ApiServiceError(f"pack state unreadable: {exc}", status=500) from exc
    if not isinstance(raw, dict):
        raise ApiServiceError("pack state must be a JSON object", status=500)
    pack_id = str(raw.get("pack_id") or "").strip() or None
    budget_raw = raw.get("cash_budget_usd")
    budget: float | None
    try:
        budget = float(budget_raw) if budget_raw is not None else None
    except (TypeError, ValueError):
        budget = None
    return {
        "ok": True,
        "active": bool(pack_id and budget is not None and budget > 0),
        "pack_id": pack_id,
        "cash_budget_usd": budget,
        "activated_at": raw.get("activated_at"),
        "mode": raw.get("mode") or "paper_dry_run",
        "auto_paper_orders_enabled": False,
        "trading_paused": True,
        "state_path": str(path),
    }


def packs_activate(body: Mapping[str, Any], *, config: ApiConfig) -> dict[str, Any]:
    """Record playbook activation + sleeve budget under /data (fail-closed).

    Does not enable paper_auto or clear TRADING_PAUSED. Host strategy.yaml may be
    read-only on TrueNAS; state is persisted beside the ledger.
    """
    _refuse_unpause_or_auto(body)
    pack_id = str(body.get("pack_id") or body.get("playbook_id") or "").strip()
    if not pack_id:
        raise ApiServiceError("pack_id is required", status=400)
    raw_budget = body.get("cash_budget_usd")
    if raw_budget is None:
        raise ApiServiceError("cash_budget_usd is required", status=400)
    try:
        budget = float(raw_budget)
    except (TypeError, ValueError) as exc:
        raise ApiServiceError("cash_budget_usd must be a number", status=400) from exc
    if budget <= 0:
        raise ApiServiceError("cash_budget_usd must be positive", status=400)

    state = {
        "pack_id": pack_id,
        "cash_budget_usd": budget,
        "mode": "paper_dry_run",
        "auto_paper_orders_enabled": False,
        "trading_paused": True,
        "activated_at": _now_iso(),
    }
    # Persist beside the ledger only — do not rewrite strategy.yaml (AppConfig
    # forbids unknown keys; TrueNAS often mounts config read-only).
    config.pack_state_path.parent.mkdir(parents=True, exist_ok=True)
    config.pack_state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

    return {
        "ok": True,
        "pack_id": pack_id,
        "cash_budget_usd": budget,
        "mode": "paper_dry_run",
        "auto_paper_orders_enabled": False,
        "trading_paused": True,
        "message": (
            f"Activated pack {pack_id} with ${budget:,.0f} sleeve budget "
            "(paper_dry_run; TRADING_PAUSED unchanged; state under /data)."
        ),
        "state_path": str(config.pack_state_path),
    }


def jobs_run(body: Mapping[str, Any], *, config: ApiConfig) -> dict[str, Any]:
    """Run scheduler jobs once. UI path always stays paused / non-auto."""
    _refuse_unpause_or_auto(body)
    if not is_trading_paused():
        # Host may be unpaused for operator promotion — UI dry-run still must not
        # claim it is driving submits; refuse UI-triggered runs when unpaused so
        # Setup cannot accidentally kick jobs into a submit-capable host without
        # Jake's intent. Operator CLI remains available on the host.
        raise ApiServiceError(
            "TRADING_PAUSED is false on the agent host — refusing UI job run "
            "(use CLI on the host after intentional promotion)",
            status=409,
        )

    from dividend_agent.brokers.factory import create_broker_adapter
    from dividend_agent.config import ConfigError, load_config
    from dividend_agent.scheduling.cycle import format_cycle_json, run_jobs

    jobs_raw = body.get("jobs") or ["startup", "trading_day"]
    if isinstance(jobs_raw, str):
        names = [j.strip() for j in jobs_raw.split(",") if j.strip()]
    elif isinstance(jobs_raw, list):
        names = [str(j).strip() for j in jobs_raw if str(j).strip()]
    else:
        raise ApiServiceError("jobs must be a list or comma-separated string", status=400)
    if not names:
        raise ApiServiceError("at least one job is required", status=400)

    force = bool(body.get("force", False))

    try:
        cfg = load_config(config.config_path)
    except ConfigError as exc:
        raise ApiServiceError(f"config error: {exc}", status=400) from exc

    try:
        adapter = create_broker_adapter()
    except BrokerConfigError as exc:
        raise ApiServiceError(f"fail closed: {exc}", status=503) from exc

    try:
        cycle = run_jobs(
            config=cfg,
            broker=adapter,
            db_path=config.db_path,
            reports_dir=config.reports_dir,
            job_names=names,
            force=force,
        )
    except Exception as exc:  # noqa: BLE001
        raise ApiServiceError(f"scheduler failed: {exc}", status=500) from exc
    finally:
        close = getattr(adapter, "close", None)
        if callable(close):
            close()

    return {
        "ok": True,
        "paused": True,
        "jobs": names,
        "message": "Supervised dry-run requested. Kill switch remains ON.",
        "detail": "Agent accepted job run with TRADING_PAUSED enforced.",
        "would_unpause": False,
        "paper_auto_enabled": False,
        "cycle": json.loads(format_cycle_json(cycle)),
    }


def _map_approval_row(row: Mapping[str, Any]) -> dict[str, Any]:
    snapshot: dict[str, Any] = {}
    raw_snap = row.get("snapshot_json")
    if isinstance(raw_snap, str) and raw_snap.strip():
        try:
            parsed = json.loads(raw_snap)
            if isinstance(parsed, dict):
                snapshot = parsed
        except json.JSONDecodeError:
            snapshot = {}
    elif isinstance(row.get("snapshot"), dict):
        snapshot = dict(row["snapshot"])  # mapping already checked

    symbol = (
        snapshot.get("symbol")
        or snapshot.get("underlying")
        or snapshot.get("ticker")
        or row.get("client_order_id")
        or "—"
    )
    playbook_id = snapshot.get("playbook_id") or snapshot.get("pack_id") or "host-strategy"
    hard_reasons = snapshot.get("hard_block_reasons") or snapshot.get("hard_blocks") or []
    hard_block = "fail" if hard_reasons else "pass"
    status = str(row.get("status") or "pending")
    if status == "pending":
        ui_status = "pending"
    elif status in {"approved", "rejected"}:
        ui_status = status
    else:
        ui_status = status

    return {
        "id": row.get("approval_id") or row.get("id"),
        "type": row.get("approval_type") or row.get("type") or "exception",
        "symbol": str(symbol),
        "expires": row.get("expires_at") or row.get("expires") or "",
        "playbookId": str(playbook_id),
        "reason": row.get("reason") or "",
        "status": ui_status,
        "hardBlock": hard_block,
        "client_order_id": row.get("client_order_id"),
        "risk_details": row.get("risk_details") or "",
    }


def _validate_approval_id(approval_id: str) -> str:
    import re

    value = approval_id.strip()
    if not re.fullmatch(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$", value):
        raise ApiServiceError(
            "approval_id must be a concrete queue id "
            "(alphanumeric / . _ : -); free-text trade approvals are refused",
            status=400,
        )
    return value


def approvals_list(
    *,
    config: ApiConfig,
    status: str | None = None,
) -> list[dict[str, Any]]:
    from dividend_agent.execution.approval_queue import ApprovalQueue
    from dividend_agent.storage import ExecutionRepository
    from dividend_agent.storage.db import open_migrated

    if not config.db_path.exists():
        return []

    conn = open_migrated(config.db_path)
    try:
        repo = ExecutionRepository(conn)
        queue = ApprovalQueue(repo)
        want = (status or "pending").strip().lower()
        if want in {"", "pending"}:
            rows = queue.list_pending()
        elif want == "all":
            rows = repo.list_approvals(status=None)
        else:
            rows = repo.list_approvals(status=want)
    finally:
        conn.close()
    return [_map_approval_row(r) for r in rows]


def approvals_approve(approval_id: str, *, config: ApiConfig) -> dict[str, Any]:
    """Approve with forced --no-submit semantics (UI/MCP path)."""
    from dividend_agent.execution.approval_queue import ApprovalError, ApprovalQueue
    from dividend_agent.storage import ExecutionRepository
    from dividend_agent.storage.db import open_migrated

    aid = _validate_approval_id(approval_id)
    conn = open_migrated(config.db_path)
    try:
        row = ApprovalQueue(ExecutionRepository(conn)).approve(aid)
    except ApprovalError as exc:
        raise ApiServiceError(f"approval refused: {exc}", status=400) from exc
    finally:
        conn.close()
    return _map_approval_row(row)


def approvals_reject(approval_id: str, *, config: ApiConfig) -> dict[str, Any]:
    from dividend_agent.execution.approval_queue import ApprovalError, ApprovalQueue
    from dividend_agent.storage import ExecutionRepository
    from dividend_agent.storage.db import open_migrated

    aid = _validate_approval_id(approval_id)
    conn = open_migrated(config.db_path)
    try:
        row = ApprovalQueue(ExecutionRepository(conn)).reject(aid)
    except ApprovalError as exc:
        raise ApiServiceError(f"reject failed: {exc}", status=400) from exc
    finally:
        conn.close()
    return _map_approval_row(row)


def scheduler_status(*, config: ApiConfig) -> dict[str, Any]:
    from dividend_agent.storage.db import open_migrated

    if not config.db_path.exists():
        return {"job_keys": [], "notifications": [], "trading_paused": is_trading_paused()}

    conn = open_migrated(config.db_path)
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
    return {
        "job_keys": keys,
        "notifications": notes,
        "trading_paused": is_trading_paused(),
    }
