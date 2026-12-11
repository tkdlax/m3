"""Versioned external proposal contract (LLM → our MCP → gateway).

Chat agents author this shape only. Mapping to ``TradeIntent`` and validation
live in the app; secrets and order submit never leave the gateway process.
"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ExternalProposal(BaseModel):
    """Structured proposal accepted by ``proposals submit`` / MCP ``proposals_submit``.

    Unknown fields are rejected. Live-trading markers are hard-refused before
    the gateway runs.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["1"] = "1"
    playbook_id: str = Field(min_length=1, max_length=128)
    account_id: str = Field(min_length=1, max_length=128)
    symbol: str = Field(min_length=1, max_length=64)
    side: str = Field(min_length=1, max_length=32)
    quantity: Decimal = Field(gt=0)
    order_type: str = Field(default="limit", min_length=1, max_length=32)
    limit_price: Decimal | None = None
    strike: Decimal | None = None
    expiry: datetime | None = None
    deliverable_shares: int | None = Field(default=None, gt=0)
    instrument_id: str | None = Field(default=None, max_length=128)
    market_snapshot_at: datetime | None = None
    evidence_refs: tuple[str, ...] = ()
    rule_config_version: str = Field(min_length=1, max_length=64)
    rationale: str | None = Field(default=None, max_length=4000)
    # Soft exceptions the LLM wants flagged (e.g. aggressive_cop_requires_approval).
    exception_reasons: tuple[str, ...] = ()
    # Default True: external LLM proposals need operator approval before any submit path.
    require_approval: bool = True
    intent_id: UUID | None = None
    extras: dict[str, Any] = Field(default_factory=dict)

    @field_validator("symbol", "side", "order_type", "playbook_id", "account_id")
    @classmethod
    def _strip_nonempty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must be non-empty")
        return cleaned

    @field_validator("symbol")
    @classmethod
    def _symbol_upper(cls, value: str) -> str:
        return value.upper()

    @field_validator("side", "order_type")
    @classmethod
    def _lower_token(cls, value: str) -> str:
        return value.lower()

    @field_validator("exception_reasons")
    @classmethod
    def _clean_reasons(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        out: list[str] = []
        for raw in value:
            reason = raw.strip()
            if not reason:
                continue
            if len(reason) > 128:
                raise ValueError("exception_reasons entries must be <= 128 chars")
            lower = reason.lower()
            if "live" in lower and "trading" in lower:
                raise ValueError("live-trading exception reasons are refused")
            out.append(reason)
        return tuple(out)

    @field_validator("extras")
    @classmethod
    def _refuse_live_extras(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            return {}
        forbidden_keys = {
            "live",
            "alpaca_api_key",
            "alpaca_api_secret",
            "alpaca_paper_api_key",
            "alpaca_paper_api_secret",
            "submit",
            "auto_submit",
        }
        lowered = {str(k).lower(): v for k, v in value.items()}
        for key in forbidden_keys:
            if key in lowered and lowered[key] not in (False, None, "", 0):
                raise ValueError(f"extras.{key} is refused on external proposals")
        env = lowered.get("environment")
        if isinstance(env, str) and env.strip().lower() == "live":
            raise ValueError("extras.environment=live is refused")
        broker_env = lowered.get("broker_environment")
        if isinstance(broker_env, str) and broker_env.strip().lower() == "live":
            raise ValueError("extras.broker_environment=live is refused")
        return value

    @model_validator(mode="after")
    def _paper_only_sides(self) -> ExternalProposal:
        banned = {"live_buy", "live_sell"}
        if self.side in banned:
            raise ValueError(f"side {self.side!r} is refused")
        if self.order_type in {"live", "wire"}:
            raise ValueError(f"order_type {self.order_type!r} is refused")
        return self


def proposal_from_json(raw: str | bytes | dict[str, Any]) -> ExternalProposal:
    """Parse JSON text or mapping into a validated ``ExternalProposal``."""
    if isinstance(raw, dict):
        return ExternalProposal.model_validate(raw)
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid proposal JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("proposal JSON must be an object")
    return ExternalProposal.model_validate(payload)
