# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Added

- P2 HTTP control plane for Playbook UI: `dividend-agent-api` on `127.0.0.1:8787`
  (`src/dividend_agent/http_api/`, `compose.api.yaml` / `compose.truenas.api.yaml`,
  `docs/HTTP_CONTROL_PLANE.md`). Setup/Approvals/Jobs use live `AGENT_API_URL` data;
  approvals always no-submit; refuses unpause / `paper_auto`; never returns Alpaca
  secrets. UI falls back to labeled sample adapter when the bridge is unset.
- P1 external LLM proposal path: typed `ExternalProposal` → `proposals ingest` /
  MCP `proposals_submit` into `OrderManager` (always force dry-run); MCP
  `playbook_list` / `playbook_get_criteria` serve criteria + how-to-propose;
  `proposals list` for gateway outcomes; tests for ingest + hard-block reject.
  Chat still has no order-submit tools and never receives Alpaca secrets.
- MCP control plane for Grok/Claude/Cursor: allowlisted CLI tools only
  (`src/dividend_agent/mcp_server/`), optional `compose.mcp.yaml` localhost sidecar,
  `docs/MCP_CONTROL_PLANE.md`, `reports summary` CLI; no Alpaca secrets or order submit.
- Milestone B market data: read-only Alpaca REST quotes/option chains/corporate-action
  dividend calendar with freshness checks; production path no longer requires chain
  JSON fixtures; ADR 0004 documents REST-before-MCP for market data.
- Milestone A gateway enforcement: independent coverage/WAC before submit/approve/retry,
  atomic share reservations, numeric §21 limit checks, exact paper URL validation,
  fail-closed `TRADING_PAUSED`, atomic scheduler lease acquire/renew, decision-stable
  client order IDs, no duplicate submit on timeout/lookup ambiguity.
- M6 TrueNAS release: hardened Compose (non-root, read-only root, no ports),
  entrypoint scheduler loop, backup/restore/promote scripts, SCALE deployment
  runbook, operator promote path, CI docker compose build, RELEASE_NOTES.
- M5 autonomous scheduler: startup/trading-day/monthly/event jobs, NYSE holiday
  skip, worker lock, idempotent job_keys, file+SQLite alerts, monthly reports;
  TRADING_PAUSED pauses trading independently of research/reporting.
- M4 paper execution: order state machine, client-order-id idempotency, timeout
  lookup-before-retry, approval queue (hard blocks never approvable), kill switch,
  paper verify before submit, CLI trade/approvals. No live trading path.
- M3 options engine: chain parsing, contract/deliverable validation, BS terminal COP/OTM
  model, WAC/coverage/ex-div/stale-quote/liquidity hard gates, explainable TradeIntents,
  CLI `options evaluate`. No order submission. §21 liquidity nulls fail closed.
- M2 research: SEC EDGAR client (User-Agent, cache, rate limit, citations), company facts,
  declared/forecast dividend labeling, screener, deterministic memos + `ResearchAgent`,
  SQLite issuers/filings/memos, CLI `research symbol|screen`. Missing data fails closed.
- M1 broker + ledger: Alpaca paper REST adapter (`verify_paper`, account, positions, orders,
  activities), SQLite WAL migrations/repository, reconciliation into local journal, CLI
  (`broker verify-paper|reconcile|status`, `ledger migrate`). No order submission.
- M0 repository skeleton: package layout, config validation, fail-closed null guardrails,
  CLI stubs (`config validate`, `health`, `version`, `broker verify-paper`), Docker Compose,
  CI, and documentation stubs. Default mode `paper_dry_run`. No live trading path.
