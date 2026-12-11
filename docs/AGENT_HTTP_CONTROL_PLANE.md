# Agent HTTP control plane (P2)

Thin loopback JSON API so Playbook UI Setup / Approvals / Jobs talk to
`dividend-agent` on TrueNAS without putting Alpaca secrets in the browser.

## Routes (UI `AGENT_API_URL`)

| Method | Path | Role |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/integrations/alpaca` | Key/secret **presence** + pause + verify (no values) |
| GET | `/broker/verify-paper` | Paper verify |
| GET | `/broker/status` | Ledger cash/equity |
| POST | `/packs/activate` | Write active pack + budget (`paper_dry_run` only) |
| POST | `/jobs/run` | Scheduler once; **forces** `TRADING_PAUSED=true` |
| GET | `/jobs/status` | Recent `job_keys` + pending approvals count |
| GET | `/approvals` | Approval queue (`?status=pending\|all\|…`) |
| POST | `/approvals/{id}/approve` | Approve **without submit** |
| POST | `/approvals/{id}/reject` | Reject |

## TrueNAS

```bash
cd /mnt/RJMSA_Nas/dividend-agent/src
docker compose -f compose.yaml -f compose.truenas.yaml -f compose.api.yaml \
  --env-file .env up -d --build
# Loopback only:
#   ssh -N -L 8787:127.0.0.1:8787 jake@rjmsanas.local
export AGENT_API_URL=http://127.0.0.1:8787
# optional: export AGENT_API_TOKEN=…  (same value as AGENT_API_TOKEN on api service)
```

## Local dev

```bash
uv sync --extra http --all-extras
export DIVIDEND_AGENT_CONFIG_PATH=config/strategy.example.yaml
export DIVIDEND_AGENT_DB_PATH=./data/agent.sqlite3
export TRADING_PAUSED=true
uv run dividend-agent-api   # 127.0.0.1:8787
```

## Guarantees

- No Alpaca secret values in JSON responses
- `/packs/activate` and `/jobs/run` refuse unpause / `paper_auto` / auto-submit
- Approval mutate endpoints never call order submit
- Non-loopback bind requires `AGENT_API_TOKEN`
- Cross-site POSTs with `Sec-Fetch-Site` other than `same-origin`/`none` are refused

See also `apps/framework-ui/docs/AGENT_BRIDGE.md` and `docs/PROPOSAL_PATH.md`.
