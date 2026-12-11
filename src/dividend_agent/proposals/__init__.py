"""External LLM proposal ingest → deterministic OrderManager gateway."""

from __future__ import annotations

from dividend_agent.proposals.ingest import (
    ProposalIngestError,
    ProposalIngestResult,
    ingest_proposal,
)
from dividend_agent.proposals.schema import ExternalProposal, proposal_from_json

__all__ = [
    "ExternalProposal",
    "ProposalIngestError",
    "ProposalIngestResult",
    "ingest_proposal",
    "proposal_from_json",
]
