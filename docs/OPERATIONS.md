# Operations

## Modes

| Mode | Orders |
|---|---|
| `research_only` | Never |
| `paper_dry_run` (default) | Persist proposals / READY only; never submit |
| `paper_auto` | Paper submit after gates + resolved §21 limits + `auto_paper_orders_enabled` |

## Kill switch / emergency stop

Set `TRADING_PAUSED=true` (Compose default). Blocks new order submission and trading-day recovery submits; **research, reconciliation, reporting, and alerts continue**. Only `false`/`0`/`no`/`off` unpause; any other value (including typos) is treated as **paused**.

```bash
dividend-agent ops emergency-stop
docker compose stop agent          # hard stop
```

## Promote to paper_auto (operator)

No source-code edits required — only private config + env:

1. Run dry-run cycles until comfortable (`scheduler run --jobs startup,trading_day,monthly`).
2. In private `strategy.yaml`, set every null §21 field (see below) and:
   - `mode: paper_auto`
   - `execution.auto_paper_orders_enabled: true`
3. `dividend-agent config validate /config/strategy.yaml --check-auto-submit`
4. `./scripts/promote_paper_auto.sh /config/strategy.yaml /data/agent.sqlite3`  
   (or `ops record-promote` once the config already passes auto-submit checks)
5. Set `TRADING_PAUSED=false` in `.env` and recreate/restart the agent.
6. `broker verify-paper` then monitor `scheduler status` / `/reports`.

Paper secrets (`ALPACA_PAPER_*`) must live in `.env` only; do not export empty `ALPACA_*` in the shell.

**§21 numeric fields that must be non-null before auto-submit:**  
`max_position_pct`, `min_position_notional_usd`, `max_portfolio_order_notional_usd`, `min_cash_reserve_usd`, `min_option_bid_usd_per_share`, `max_option_bid_ask_spread_pct`, `min_option_open_interest`.

**Position sizing formula:** `effective_max = max(portfolio_equity * max_position_pct, min_position_notional_usd)`.  
Jake paper defaults: `0.10` / `$5000`. Optional `max_new_stock_order_notional_usd` may tighten order size further; when null, orders follow remaining room under `effective_max`.

Use `config/strategy.host.paper.yaml` as the TrueNAS host-strategy template (concrete non-null guardrails for MCP criteria). Keep `TRADING_PAUSED=true` until explicitly unpaused.

Additional policy decisions in PROJECT_SPEC §21 (premium floors, ex-div spanning, AI provider, etc.) should be written into STRATEGY/DECISION_POLICY before relying on unattended submits.

## Scheduler (M5)

Idempotent jobs under a single SQLite worker lock. Period keys prevent duplicate completed runs (use `--force` to override).

| Job | Cadence | Behavior |
|---|---|---|
| `startup` | Each boot / daily | Verify paper, schema, secrets presence, clock, capabilities; reconcile; expire stale approvals |
| `trading_day` | Exchange trading days | Reconcile, open orders, assignment/expiry monitor (persisted), dividend alerts, drift; expire approvals; sync/recover ambiguous orders; advance open cycles; skip holidays; `skipped_paused` when kill switch on |
| `monthly` | Calendar month | Research for `--research-symbols`, supervised cycles, 100-share lot evaluation, gateway propose (submit gated by mode/pause), period-scoped monthly JSON report |
| `event_review` | On demand | Focused review for fills / corp actions / outages / mismatches |

Supervised cycle stages: **research → stock buy → confirmed fill → covered call → reconcile**. Calls are never written against unfilled stock buys. Defaults remain `paper_dry_run` + `TRADING_PAUSED=true`. **Default container jobs are `startup,trading_day,monthly`** (safe under dry_run; `paper_auto` submit still gated).

```bash
dividend-agent scheduler run --jobs startup,trading_day,monthly \
  --research-symbols GIS \
  --config /config/strategy.yaml --db /data/agent.sqlite3 --reports /reports
dividend-agent scheduler cycle GIS --chain /path/to/chain.json --stock-limit 40 \
  --db /data/agent.sqlite3 --config /config/strategy.yaml
dividend-agent health --readiness --db /data/agent.sqlite3
dividend-agent scheduler status --db /data/agent.sqlite3
```

## Readiness vs liveness

| Command | Purpose |
|---|---|
| `dividend-agent health --liveness` | Process liveness only (Compose HEALTHCHECK) |
| `dividend-agent health --db …` | Operational health: **not** `ok` when recent jobs/cycles failed |
| `dividend-agent health --readiness --db …` | Full readiness report (DB, job freshness, cycles, approvals, assignments) |
| `… --check-broker` | Also verify paper credentials |

TrueNAS host validation checklist (Jake paths): [TRUENAS_OPERATOR_CHECKLIST.md](TRUENAS_OPERATOR_CHECKLIST.md). Spec: [PROJECT_SPEC.md](PROJECT_SPEC.md). **SCALE hardware validation is not claimed by this repo.**

## Common commands

```bash
dividend-agent config validate /config/strategy.yaml
dividend-agent config validate /config/strategy.yaml --check-auto-submit
dividend-agent broker verify-paper
dividend-agent broker reconcile --db /data/agent.sqlite3
dividend-agent ledger migrate --db /data/agent.sqlite3
dividend-agent scheduler run --jobs startup,trading_day --db /data/agent.sqlite3 --reports /reports
dividend-agent approvals list --db /data/agent.sqlite3
dividend-agent ops record-promote --config /config/strategy.yaml --db /data/agent.sqlite3
dividend-agent ops emergency-stop
dividend-agent health
```

## Backup / restore / upgrade / rollback

See [TRUENAS_DEPLOYMENT.md](TRUENAS_DEPLOYMENT.md). Helpers:

```bash
./scripts/backup.sh /data ./backup /reports /logs
./scripts/restore.sh ./backup/agent-data-….tar.gz /data
```

## Paper execution notes (M4)

- Client order IDs are stable (`da-<intent_uuid_hex>`). After timeout, **query by client order ID** before retry.
- Hard blocks are never approvable. Live Alpaca URLs are rejected.
- **Do not place live credentials on the host for v1.**
