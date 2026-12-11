"""In-process handlers for the agent HTTP control plane (no secret echo)."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dividend_agent.brokers.credentials import DEFAULT_PAPER_BASE_URL
from dividend_agent.brokers.factory import create_broker_adapter
from dividend_agent.brokers.interface import (
    BrokerConfigError,
    PaperNotVerifiedError,
    require_verified_paper,
)
from dividend_agent.config import ConfigError, load_config
from dividend_agent.domain.models import PaperVerificationStatus
from dividend_agent.execution.approval_queue import ApprovalError, ApprovalQueue
from dividend_agent.storage import ExecutionRepository, LedgerRepository, open_migrated


class HttpApiError(RuntimeError):
    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _env() -> dict[str, str]:
    return dict(os.environ)


def _config_path() -> Path:
    raw = (
        os.environ.get("DIVIDEND_AGENT_CONFIG_PATH")
        or os.environ.get("CONFIG_PATH")
        or "config/strategy.example.yaml"
    )
    return Path(raw)


def _db_path() -> Path:
    raw = os.environ.get("DIVIDEND_AGENT_DB_PATH") or os.environ.get("DB_PATH")
    if raw:
        return Path(raw)
    try:
        return Path(load_config(_config_path()).storage.sqlite_path)
    except ConfigError:
        return Path("./data/agent.sqlite3")


def _reports_dir() -> Path:
    return Path(
        os.environ.get("DIVIDEND_AGENT_REPORTS_DIR") or os.environ.get("REPORTS_DIR") or "./reports"
    )


def _active_pack_path() -> Path:
    return _db_path().parent / "active_pack.json"


def integrations_alpaca() -> dict[str, Any]:
    """Presence-only Alpaca paper status — never returns key/secret values."""
    env = _env()
    key = bool((env.get("ALPACA_PAPER_API_KEY") or "").strip())
    secret = bool((env.get("ALPACA_PAPER_API_SECRET") or "").strip())
    base = (env.get("ALPACA_PAPER_BASE_URL") or DEFAULT_PAPER_BASE_URL).strip()
    paused_raw = (env.get("TRADING_PAUSED") or "true").strip().lower()
    trading_paused = paused_raw not in {"0", "false", "no", "off"}

    verify_paper = "unknown"
    verify_detail = (
        "verify skipped (keys incomplete)" if not (key and secret) else "not verified yet"
    )
    if key and secret:
        try:
            adapter = create_broker_adapter(environ=env)
            try:
                result = adapter.verify_paper()
                if result.status is PaperVerificationStatus.VERIFIED_PAPER:
                    verify_paper = "ok"
                elif result.status is PaperVerificationStatus.FAILED:
                    verify_paper = "fail"
                else:
                    verify_paper = "unknown"
                verify_detail = result.detail
            finally:
                close = getattr(adapter, "close", None)
                if callable(close):
                    close()
        except BrokerConfigError as exc:
            verify_paper = "fail"
            verify_detail = str(exc)

    return {
        "configured": key and secret,
        "paper_base_url": base,
        "key_present": key,
        "secret_present": secret,
        "trading_paused": trading_paused,
        "verify_paper": verify_paper,
        "verify_detail": verify_detail,
        "detail": "Keys present on agent host · values never returned to the browser",
    }


def broker_verify_paper() -> dict[str, Any]:
    try:
        adapter = create_broker_adapter()
    except BrokerConfigError as exc:
        raise HttpApiError(str(exc), status_code=503) from exc
    try:
        result = adapter.verify_paper()
        payload = {
            "status": result.status.value,
            "account_id": result.account_id,
            "detail": result.detail,
            "capabilities": list(result.capabilities),
        }
        try:
            require_verified_paper(result)
            payload["status"] = "ok"
        except PaperNotVerifiedError:
            payload["status"] = "fail"
        return payload
    finally:
        close = getattr(adapter, "close", None)
        if callable(close):
            close()


def broker_status() -> list[dict[str, Any]]:
    db = _db_path()
    if not db.exists():
        raise HttpApiError(f"no ledger at {db}; run broker reconcile first", status_code=404)
    conn = open_migrated(db)
    try:
        repo = LedgerRepository(conn)
        accounts = repo.list_accounts()
        if not accounts:
            raise HttpApiError("ledger empty: no accounts synced yet", status_code=404)
        payloads: list[dict[str, Any]] = []
        for acct in accounts:
            account_id = acct["account_id"]
            job = repo.latest_job("reconcile")
            payloads.append(
                {
                    "account_id": account_id,
                    "status": acct["status"],
                    "cash": acct["cash"],
                    "equity": acct["equity"],
                    "buying_power": acct["buying_power"],
                    "holdings": len(repo.list_holdings(account_id)),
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


def packs_activate(body: dict[str, Any]) -> dict[str, Any]:
    pack_id = str(body.get("pack_id") or body.get("playbook_id") or "").strip()
    if not pack_id:
        raise HttpApiError("pack_id is required")
    try:
        budget = float(body.get("cash_budget_usd") or 0)
    except (TypeError, ValueError) as exc:
        raise HttpApiError("cash_budget_usd must be a number") from exc
    if budget <= 0:
        raise HttpApiError("cash_budget_usd must be positive")

    mode = str(body.get("mode") or "paper_dry_run").strip()
    if mode != "paper_dry_run":
        raise HttpApiError("HTTP activate refuses modes other than paper_dry_run", status_code=403)
    if body.get("auto_paper_orders_enabled") is True:
        raise HttpApiError("HTTP activate refuses auto_paper_orders_enabled=true", status_code=403)
    if body.get("trading_paused") is False:
        raise HttpApiError("HTTP activate refuses trading_paused=false", status_code=403)

    record = {
        "pack_id": pack_id,
        "cash_budget_usd": budget,
        "mode": "paper_dry_run",
        "auto_paper_orders_enabled": False,
        "trading_paused": True,
        "activated_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "source": "http_control_plane",
    }
    path = _active_pack_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return {
        "ok": True,
        "message": f"Activated pack {pack_id} with ${budget:,.0f} budget (paused dry-run).",
        "active_pack": record,
        "path": str(path),
    }


def jobs_run(body: dict[str, Any]) -> dict[str, Any]:
    if body.get("trading_paused") is False:
        raise HttpApiError("HTTP jobs/run refuses trading_paused=false", status_code=403)
    if body.get("auto_paper_orders_enabled") is True:
        raise HttpApiError("HTTP jobs/run refuses auto_paper_orders_enabled=true", status_code=403)
    mode = str(body.get("mode") or "paper_dry_run").strip()
    if mode not in {"paper_dry_run", "research_only"}:
        raise HttpApiError("HTTP jobs/run refuses non-dry-run modes", status_code=403)

    # Fail closed: force pause for this process even if host env was wrong.
    os.environ["TRADING_PAUSED"] = "true"

    jobs_raw = body.get("jobs") or ["startup", "trading_day"]
    if isinstance(jobs_raw, str):
        jobs = [j.strip() for j in jobs_raw.split(",") if j.strip()]
    elif isinstance(jobs_raw, list):
        jobs = [str(j).strip() for j in jobs_raw if str(j).strip()]
    else:
        raise HttpApiError("jobs must be a list or comma-separated string")
    force = bool(body.get("force") or False)

    from dividend_agent.scheduling.cycle import format_cycle_json, run_jobs

    try:
        cfg = load_config(_config_path())
    except ConfigError as exc:
        raise HttpApiError(str(exc), status_code=500) from exc

    try:
        adapter = create_broker_adapter()
    except BrokerConfigError as exc:
        raise HttpApiError(str(exc), status_code=503) from exc

    try:
        cycle = run_jobs(
            config=cfg,
            broker=adapter,
            db_path=_db_path(),
            reports_dir=_reports_dir(),
            job_names=jobs,
            force=force,
            environ=_env(),
        )
    except Exception as exc:  # noqa: BLE001
        raise HttpApiError(f"scheduler failed: {exc}", status_code=500) from exc

    detail = format_cycle_json(cycle)
    return {
        "ok": True,
        "paused": True,
        "jobs": jobs,
        "message": "Supervised dry-run requested. Kill switch remains ON.",
        "detail": detail[:4000],
        "result": cycle.to_dict(),
        "would_unpause": False,
        "paper_auto_enabled": False,
    }


def jobs_status() -> dict[str, Any]:
    db = _db_path()
    if not db.exists():
        return {"jobs": [], "pending_approvals": 0, "db": str(db), "empty": True}
    conn = open_migrated(db)
    try:
        exec_repo = ExecutionRepository(conn)
        pending = len(ApprovalQueue(exec_repo).list_pending())
        job_rows = conn.execute(
            """
            SELECT job_name, period_key, status, updated_at, result_json
            FROM job_keys
            ORDER BY updated_at DESC
            LIMIT 50
            """
        ).fetchall()
        jobs = [
            {
                "id": r["job_name"],
                "name": r["job_name"],
                "lastPeriodKey": r["period_key"],
                "status": _map_job_status(str(r["status"])),
                "duration": None,
                "updated_at": r["updated_at"],
                "detail": r["result_json"],
            }
            for r in job_rows
        ]
        return {
            "jobs": jobs,
            "pending_approvals": pending,
            "trading_paused": (_env().get("TRADING_PAUSED") or "true").lower()
            not in {"0", "false", "no", "off"},
            "db": str(db),
        }
    finally:
        conn.close()


def _map_job_status(status: str) -> str:
    if status in {"completed", "ok"}:
        return "ok"
    if status in {"failed", "error"}:
        return "failed"
    if status.startswith("skipped_paused") or status == "skipped_paused":
        return "skipped_paused"
    if status.startswith("skipped"):
        return "idle"
    return "idle"


def approvals_list(*, status: str | None = "pending") -> list[dict[str, Any]]:
    db = _db_path()
    if not db.exists():
        return []
    conn = open_migrated(db)
    try:
        repo = ExecutionRepository(conn)
        queue = ApprovalQueue(repo)
        rows = queue.list_pending() if status == "pending" else repo.list_approvals(status=status)
        return [_public_approval(r) for r in rows]
    finally:
        conn.close()


def approvals_approve(approval_id: str) -> dict[str, Any]:
    """Approve by id — never submits paper orders from HTTP."""
    db = _db_path()
    conn = open_migrated(db)
    try:
        row = ApprovalQueue(ExecutionRepository(conn)).approve(approval_id)
        return _public_approval(row)
    except ApprovalError as exc:
        raise HttpApiError(str(exc), status_code=400) from exc
    finally:
        conn.close()


def approvals_reject(approval_id: str) -> dict[str, Any]:
    db = _db_path()
    conn = open_migrated(db)
    try:
        row = ApprovalQueue(ExecutionRepository(conn)).reject(approval_id)
        return _public_approval(row)
    except ApprovalError as exc:
        raise HttpApiError(str(exc), status_code=400) from exc
    finally:
        conn.close()


def health() -> dict[str, Any]:
    return {
        "ok": True,
        "service": "dividend-agent-http",
        "trading_paused": (_env().get("TRADING_PAUSED") or "true").lower()
        not in {"0", "false", "no", "off"},
        "config_path": str(_config_path()),
        "db_path": str(_db_path()),
    }


def _public_approval(row: dict[str, Any]) -> dict[str, Any]:
    snapshot: dict[str, Any] = {}
    raw = row.get("snapshot_json")
    if isinstance(raw, str) and raw:
        try:
            loaded = json.loads(raw)
            if isinstance(loaded, dict):
                snapshot = loaded
        except json.JSONDecodeError:
            snapshot = {}
    hard_reasons = snapshot.get("hard_block_reasons") or []
    return {
        "approval_id": row.get("approval_id"),
        "id": row.get("approval_id"),
        "client_order_id": row.get("client_order_id"),
        "type": row.get("approval_type"),
        "status": row.get("status"),
        "reason": row.get("reason"),
        "expires": row.get("expires_at"),
        "expires_at": row.get("expires_at"),
        "created_at": row.get("created_at"),
        "decided_at": row.get("decided_at"),
        "decided_by": row.get("decided_by"),
        "hard_block": "fail" if hard_reasons else "pass",
        "symbol": snapshot.get("symbol") or _symbol_from_order(row.get("client_order_id")),
        "playbook_id": snapshot.get("playbook_id") or "host-strategy",
        "snapshot": {
            "soft_reasons": snapshot.get("soft_reasons") or [],
            "hard_block_reasons": hard_reasons,
            "intent_id": snapshot.get("intent_id"),
        },
    }


def _symbol_from_order(client_order_id: object) -> str | None:
    if not isinstance(client_order_id, str) or not client_order_id:
        return None
    db = _db_path()
    if not db.exists():
        return None
    conn = open_migrated(db)
    try:
        order = ExecutionRepository(conn).get_order(client_order_id)
        if order:
            return str(order.get("symbol") or "") or None
    finally:
        conn.close()
    return None
