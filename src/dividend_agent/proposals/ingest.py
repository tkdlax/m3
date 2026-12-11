"""Map external proposals → TradeIntent → OrderManager (never submit from MCP)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from dividend_agent.domain.models import TradeIntent
from dividend_agent.execution.order_manager import OrderManager
from dividend_agent.proposals.schema import ExternalProposal

EXTERNAL_APPROVAL_REASON = "external_proposal_requires_approval"


class ProposalIngestError(RuntimeError):
    """Proposal refused before or during gateway processing."""


@dataclass(frozen=True)
class ProposalIngestResult:
    """Gateway outcome for an ingested external proposal."""

    proposal: ExternalProposal
    order: dict[str, Any]
    intent_id: str
    client_order_id: str
    state: str
    hard_block: bool
    requires_approval: bool
    approval_id: str | None
    force_dry_run: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.proposal.schema_version,
            "playbook_id": self.proposal.playbook_id,
            "intent_id": self.intent_id,
            "client_order_id": self.client_order_id,
            "state": self.state,
            "hard_block": self.hard_block,
            "requires_approval": self.requires_approval,
            "approval_id": self.approval_id,
            "force_dry_run": self.force_dry_run,
            "rejection_reasons_json": self.order.get("rejection_reasons_json"),
            "order": self.order,
            "submission": "never_from_proposal_ingest",
        }


def to_trade_intent(proposal: ExternalProposal) -> TradeIntent:
    """Convert a validated external proposal into a domain ``TradeIntent``."""
    extras = dict(proposal.extras)
    extras.update(
        {
            "source": "external_llm",
            "playbook_id": proposal.playbook_id,
            "proposal_schema_version": proposal.schema_version,
        }
    )
    if proposal.rationale:
        extras["rationale"] = proposal.rationale
    # Never allow live markers through mapping even if schema evolves.
    extras.pop("live", None)
    if extras.get("environment") == "live":
        extras["environment"] = "paper"

    return TradeIntent(
        intent_id=proposal.intent_id or uuid4(),
        account_id=proposal.account_id,
        symbol=proposal.symbol,
        instrument_id=proposal.instrument_id,
        side=proposal.side,
        quantity=proposal.quantity,
        order_type=proposal.order_type,
        limit_price=proposal.limit_price,
        expiry=proposal.expiry,
        strike=proposal.strike,
        deliverable_shares=proposal.deliverable_shares,
        market_snapshot_at=proposal.market_snapshot_at,
        evidence_refs=proposal.evidence_refs,
        rule_config_version=proposal.rule_config_version,
        extras=extras,
    )


def ingest_proposal(
    proposal: ExternalProposal,
    *,
    manager: OrderManager,
    force_dry_run: bool = True,
) -> ProposalIngestResult:
    """Validate via OrderManager. Always dry-run unless caller opts out carefully.

    MCP / CLI proposal ingest **must** keep ``force_dry_run=True`` so paper_auto
    mode cannot place orders from a chat proposal tool.
    """
    intent = to_trade_intent(proposal)
    soft: list[str] = list(proposal.exception_reasons)
    if proposal.require_approval and EXTERNAL_APPROVAL_REASON not in soft:
        soft.append(EXTERNAL_APPROVAL_REASON)

    order = manager.process_intent(
        intent,
        exception_reasons=soft,
        force_dry_run=force_dry_run,
    )
    approval_id = _approval_id_for_order(manager, order)
    return ProposalIngestResult(
        proposal=proposal,
        order=order,
        intent_id=str(intent.intent_id),
        client_order_id=str(order["client_order_id"]),
        state=str(order["state"]),
        hard_block=bool(order.get("hard_block")),
        requires_approval=bool(order.get("requires_approval")),
        approval_id=approval_id,
        force_dry_run=force_dry_run,
    )


def _approval_id_for_order(manager: OrderManager, order: dict[str, Any]) -> str | None:
    client_order_id = str(order["client_order_id"])
    pending = manager._repo.pending_approval_for_order(client_order_id)  # noqa: SLF001
    if pending:
        return str(pending["approval_id"])
    # Also surface id from transition detail if present.
    detail = ""
    for event in manager._repo.list_events(client_order_id):  # noqa: SLF001
        detail = str(event.get("detail") or "")
        if detail.startswith("approval_id="):
            return detail.split("=", 1)[1]
    return None
