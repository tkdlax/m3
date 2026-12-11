"""Load playbook / strategy criteria for MCP teaching tools."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from dividend_agent.config import AppConfig, ConfigError, expand_env_vars, load_config

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_UI_PLAYBOOKS = _REPO_ROOT / "apps" / "framework-ui" / "data" / "playbooks"
_SKILL_PATH = _REPO_ROOT / "SKILL.md"


class PlaybookCriteriaError(RuntimeError):
    """Playbook lookup / parse failure."""


def list_playbooks(
    *,
    config_path: Path | None = None,
    playbooks_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """List known playbooks: active host strategy + optional YAML packs."""
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()

    if config_path is not None and config_path.is_file():
        try:
            cfg = load_config(config_path)
        except ConfigError as exc:
            raise PlaybookCriteriaError(str(exc)) from exc
        pid = "host-strategy"
        rows.append(
            {
                "id": pid,
                "name": "Host strategy.yaml",
                "source": str(config_path),
                "mode": cfg.mode.value,
                "status": "active",
                "engine": "dividend-cc-v1",
            }
        )
        seen.add(pid)

    directory = playbooks_dir or _DEFAULT_UI_PLAYBOOKS
    if directory.is_dir():
        for path in sorted(directory.glob("*.yaml")) + sorted(directory.glob("*.yml")):
            meta = _meta_from_yaml_file(path)
            if meta["id"] in seen:
                continue
            rows.append(meta)
            seen.add(str(meta["id"]))
    return rows


def get_playbook_criteria(
    playbook_id: str,
    *,
    config_path: Path | None = None,
    playbooks_dir: Path | None = None,
) -> dict[str, Any]:
    """Return criteria + hard blocks + how-to-propose for one playbook."""
    pid = playbook_id.strip()
    if not pid:
        raise PlaybookCriteriaError("playbook_id is required")

    if pid in {"host-strategy", "active", "default"} and config_path is not None:
        cfg = load_config(config_path)
        payload = _criteria_from_config(cfg, playbook_id=pid, source=str(config_path))
        payload["how_to_propose"] = proposal_instructions()
        payload["skill_excerpt"] = _skill_excerpt()
        return payload

    directory = playbooks_dir or _DEFAULT_UI_PLAYBOOKS
    path = _find_playbook_file(pid, directory)
    if path is None and config_path is not None and config_path.is_file():
        # Fall back to host strategy when id matches seed name or host-strategy.
        cfg = load_config(config_path)
        payload = _criteria_from_config(cfg, playbook_id=pid, source=str(config_path))
        payload["how_to_propose"] = proposal_instructions()
        payload["skill_excerpt"] = _skill_excerpt()
        return payload
    if path is None:
        raise PlaybookCriteriaError(f"playbook not found: {pid}")

    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise PlaybookCriteriaError(f"playbook YAML must be a mapping: {path}")
    # Strip UI-only envelope before AppConfig validation when present.
    body = dict(expand_env_vars(raw))
    playbook_meta = body.pop("playbook", None)
    sleeve = body.pop("sleeve", None)
    try:
        cfg = AppConfig.model_validate(body)
    except Exception as exc:  # noqa: BLE001
        raise PlaybookCriteriaError(f"invalid playbook config in {path}: {exc}") from exc
    payload = _criteria_from_config(cfg, playbook_id=pid, source=str(path))
    if isinstance(playbook_meta, dict):
        payload["playbook"] = playbook_meta
    if sleeve is not None:
        payload["sleeve"] = sleeve
    payload["how_to_propose"] = proposal_instructions()
    payload["skill_excerpt"] = _skill_excerpt()
    return payload


def proposal_instructions() -> dict[str, Any]:
    """Teach external LLMs how to submit proposals without secrets or submit tools."""
    return {
        "mcp_tools": [
            "playbook_list",
            "playbook_get_criteria",
            "proposals_submit",
            "approvals_list",
            "approvals_approve",
            "approvals_reject",
        ],
        "submit_tool": "proposals_submit",
        "proposal_schema_version": "1",
        "required_fields": [
            "playbook_id",
            "account_id",
            "symbol",
            "side",
            "quantity",
            "rule_config_version",
        ],
        "rules": [
            "Research and propose only — never call submit_order or Alpaca MCP.",
            "Do not send ALPACA_* secrets; the gateway holds paper credentials.",
            "Unknown JSON fields are rejected (extra=forbid).",
            "live / environment=live markers are hard-refused.",
            "proposals_submit always force_dry_run; paper submit is operator/gateway only.",
            "approvals_approve via MCP always uses --no-submit.",
            "Default require_approval=true queues external proposals for an operator.",
        ],
        "example": {
            "schema_version": "1",
            "playbook_id": "dividend-covered-call",
            "account_id": "paper-account-id",
            "symbol": "GIS260401C00045000",
            "side": "sell",
            "quantity": "1",
            "order_type": "limit",
            "limit_price": "0.55",
            "strike": "45",
            "deliverable_shares": 100,
            "rule_config_version": "v1",
            "evidence_refs": ["memo:GIS:2026-12-01"],
            "require_approval": True,
            "extras": {"underlying": "GIS", "intent_kind": "covered_call"},
        },
    }


def _position_sizing_criteria(cfg: AppConfig) -> dict[str, Any]:
    """Expose Jake §21 effective position formula for MCP / Claude teaching."""
    exec_cfg = cfg.execution
    pct = exec_cfg.max_position_pct
    floor = exec_cfg.min_position_notional_usd
    examples: dict[str, float | None] = {}
    sample_equities = (
        ("equity_100000", 100_000),
        ("equity_40000", 40_000),
        ("equity_30000", 30_000),
    )
    for label, equity in sample_equities:
        if pct is None or floor is None:
            examples[label] = None
        else:
            examples[label] = float(max(equity * pct, floor))
    return {
        "formula": "max(portfolio_equity * max_position_pct, min_position_notional_usd)",
        "max_position_pct": pct,
        "min_position_notional_usd": floor,
        "max_new_stock_order_notional_usd": exec_cfg.max_new_stock_order_notional_usd,
        "stock_order_notional_policy": (
            "Capped by remaining room under the effective max position notional. "
            "Optional max_new_stock_order_notional_usd tightens further when set; "
            "it is not the primary limiter."
        ),
        "examples_usd": examples,
        "null_execution_guardrails_for_auto_submit": list(cfg.execution.unresolved_guardrails),
    }


def _criteria_from_config(cfg: AppConfig, *, playbook_id: str, source: str) -> dict[str, Any]:
    strategy = cfg.strategy.model_dump(mode="json")
    execution = cfg.execution.model_dump(mode="json")
    return {
        "id": playbook_id,
        "source": source,
        "mode": cfg.mode.value,
        "broker": cfg.broker.model_dump(mode="json"),
        "strategy": strategy,
        "execution": execution,
        "position_sizing": _position_sizing_criteria(cfg),
        "hard_blocks": [
            "naked_calls",
            "strike_below_wac",
            "insufficient_unencumbered_shares",
            "missing_wac",
            "live_destination",
            "paper_not_verified",
            "trading_paused",
            "null_execution_guardrails_for_auto_submit",
        ],
        "soft_exception_examples": [
            "external_proposal_requires_approval",
            "aggressive_cop_requires_approval",
        ],
        "trading_paused_env": "TRADING_PAUSED",
        "paper_only": True,
    }


def _meta_from_yaml_file(path: Path) -> dict[str, Any]:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        raw = {}
    playbook = raw.get("playbook") if isinstance(raw, dict) else {}
    if not isinstance(playbook, dict):
        playbook = {}
    pid = str(playbook.get("id") or path.stem)
    return {
        "id": pid,
        "name": str(playbook.get("name") or pid),
        "source": str(path),
        "mode": (
            str(raw.get("mode") or "paper_dry_run") if isinstance(raw, dict) else "paper_dry_run"
        ),
        "status": str(playbook.get("status") or "draft"),
        "engine": str(playbook.get("engine") or "dividend-cc-v1"),
        "description": str(playbook.get("description") or ""),
    }


def _find_playbook_file(playbook_id: str, directory: Path) -> Path | None:
    if not directory.is_dir():
        return None
    direct = directory / f"{playbook_id}.yaml"
    if direct.is_file():
        return direct
    alt = directory / f"{playbook_id}.yml"
    if alt.is_file():
        return alt
    for path in directory.glob("*.yaml"):
        meta = _meta_from_yaml_file(path)
        if meta["id"] == playbook_id:
            return path
    return None


def _skill_excerpt() -> str:
    if not _SKILL_PATH.is_file():
        return ""
    text = _SKILL_PATH.read_text(encoding="utf-8")
    # Keep MCP payloads bounded.
    return text[:4000]


def criteria_as_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, default=str)
