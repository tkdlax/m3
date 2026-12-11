"""Playbook criteria MCP/CLI teaching surface."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from dividend_agent.cli import app
from dividend_agent.playbooks import get_playbook_criteria, list_playbooks, proposal_instructions

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "config" / "strategy.example.yaml"
UI_PLAYBOOKS = ROOT / "apps" / "framework-ui" / "data" / "playbooks"


def test_list_playbooks_includes_host_and_seed() -> None:
    rows = list_playbooks(config_path=EXAMPLE, playbooks_dir=UI_PLAYBOOKS)
    ids = {r["id"] for r in rows}
    assert "host-strategy" in ids
    assert "dividend-covered-call" in ids


def test_get_criteria_for_seed_playbook() -> None:
    payload = get_playbook_criteria(
        "dividend-covered-call",
        config_path=EXAMPLE,
        playbooks_dir=UI_PLAYBOOKS,
    )
    assert payload["id"] == "dividend-covered-call"
    assert payload["strategy"]["covered_calls"]["strike_floor"]
    assert "strike_below_wac" in payload["hard_blocks"]
    assert payload["how_to_propose"]["submit_tool"] == "proposals_submit"
    assert "proposals_submit" in payload["how_to_propose"]["mcp_tools"]
    assert payload["skill_excerpt"]
    sizing = payload["position_sizing"]
    assert sizing["formula"].startswith("max(portfolio_equity")
    assert payload["execution"]["max_position_pct"] == 0.10
    assert payload["execution"]["min_position_notional_usd"] == 5000
    assert sizing["examples_usd"]["equity_100000"] == 10000.0
    assert sizing["examples_usd"]["equity_40000"] == 5000.0
    assert sizing["examples_usd"]["equity_30000"] == 5000.0
    assert sizing["null_execution_guardrails_for_auto_submit"] == []


HOST_PAPER = ROOT / "config" / "strategy.host.paper.yaml"


def test_host_paper_strategy_has_no_null_auto_submit_guardrails() -> None:
    payload = get_playbook_criteria(
        "host-strategy",
        config_path=HOST_PAPER,
        playbooks_dir=UI_PLAYBOOKS,
    )
    assert payload["execution"]["max_position_pct"] == 0.10
    assert payload["execution"]["min_position_notional_usd"] == 5000
    assert payload["position_sizing"]["null_execution_guardrails_for_auto_submit"] == []
    assert payload["position_sizing"]["examples_usd"]["equity_100000"] == 10000.0


def test_proposal_instructions_forbid_secrets() -> None:
    howto = proposal_instructions()
    joined = " ".join(howto["rules"])
    assert "ALPACA" in joined
    assert "force_dry_run" in joined


def test_cli_playbook_criteria() -> None:
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "playbook",
            "criteria",
            "dividend-covered-call",
            "--config",
            str(EXAMPLE),
            "--playbooks-dir",
            str(UI_PLAYBOOKS),
        ],
    )
    assert result.exit_code == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["how_to_propose"]["proposal_schema_version"] == "1"
