"""Playbook criteria served to chat agents via MCP (not only static SKILL.md)."""

from __future__ import annotations

from dividend_agent.playbooks.criteria import (
    PlaybookCriteriaError,
    get_playbook_criteria,
    list_playbooks,
    proposal_instructions,
)

__all__ = [
    "PlaybookCriteriaError",
    "get_playbook_criteria",
    "list_playbooks",
    "proposal_instructions",
]
