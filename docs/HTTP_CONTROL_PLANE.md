# HTTP control plane (Playbook UI → agent)

Thin JSON API for `apps/framework-ui` when `AGENT_API_URL` is set. Same fail-closed rules as MCP/CLI: paper-only, `TRADING_PAUSED` enforced, approvals always **no-submit**, **no Alpaca secrets** in responses.

## Endpoints

| Method | Path | Role |
|---|---|---|
| GET | `/health` | Process / readiness |
| GET | `/integrations/alpaca` | Key **presence** + pause (never values) |
| GET | `/broker/verify-paper` | Paper verify |
| GET | `/broker/status` | Ledger equity / cash / buying power |
| GET | `/packs/active` | Last pack activation from `/data` (or empty) |
| POST | `/packs/activate` | Record pack + sleeve budget (`paper_dry_run`) |
| POST | `/jobs/run` | Scheduler once; refuses unpause / `paper_auto` |
| GET | `/approvals?status=pending\|all\|…` | Approval queue |
| POST | `/approvals/{id}/approve` | Approve (`--no-submit`) |
| POST | `/approvals/{id}/reject` | Reject |
| GET | `/scheduler/status` | Recent job keys |

Cross-site POSTs with `Sec-Fetch-Site` other than `same-origin` / `none` are refused. Missing `Sec-Fetch-Site` is allowed (Next.js server-side / curl).

## Local run

```bash
uv sync
export TRADING_PAUSED=true
export DIVIDEND_AGENT_CONFIG_PATH=config/strategy.example.yaml
export DIVIDEND_AGENT_DB_PATH=./data/agent.sqlite3
export DIVIDEND_AGENT_REPORTS_DIR=./reports
uv run dividend-agent-api
# listens on 127.0.0.1:8787
```

Point the UI:

```bash
cd apps/framework-ui
export AGENT_API_URL=http://127.0.0.1:8787
# optional: export AGENT_API_TOKEN=…
npm run dev
```

## TrueNAS Compose

```bash
# Named volumes (dev host)
docker compose -f compose.yaml -f compose.api.yaml --env-file .env up -d --build

# Jake TrueNAS datasets (share /data with the agent)
docker compose -f compose.yaml -f compose.truenas.yaml \
  -f compose.api.yaml -f compose.truenas.api.yaml \
  --env-file .env up -d --build
```

Binds **127.0.0.1:8787** only. For LAN / Tailscale / hosted UI, set `AGENT_API_TOKEN` (or `MCP_AUTH_TOKEN`) and keep the publish address loopback + tunnel, or put a reverse proxy with auth in front — do **not** publish `0.0.0.0:8787` without a token (the process refuses non-loopback bind when the token is empty).

## Pointing UI at TrueNAS

### A. Local UI + SSH tunnel (Mac)

```bash
ssh -N -L 8787:127.0.0.1:8787 jake@rjmsanas.local
# or 192.168.68.5
export AGENT_API_URL=http://127.0.0.1:8787
cd apps/framework-ui && npm run dev
```

### B. Local UI on Tailscale

If the API is reachable only via Tailscale IP / MagicDNS **and** `AGENT_API_TOKEN` is set:

```bash
export AGENT_API_URL=http://rjmsanas:8787   # example MagicDNS
export AGENT_API_TOKEN=…                    # required for non-loopback
```

Prefer SSH tunnel even on Tailscale so the Compose publish stays loopback.

### C. Cursor-hosted Playbook UI

Set app secrets:

- `AGENT_API_URL` — reachable URL from the hosted app (tunnel, Tailscale subnet router, or authenticated reverse proxy)
- `AGENT_API_TOKEN` — same bearer as the agent

If the hosted app cannot reach TrueNAS, leave `AGENT_API_URL` unset; Setup/Approvals use the labeled **sample adapter**. Live cash still comes from Alpaca paper via a Mac→NAS tunnel demo.

## Fail-closed guarantees

- `POST /jobs/run` rejects `trading_paused: false`, `auto_paper_orders_enabled: true`, `mode: paper_auto`
- UI job runs refused when host `TRADING_PAUSED` is already false (promote via host CLI only)
- Approvals never submit paper orders
- `/integrations/alpaca` returns booleans / URLs only — never key material

## Related

- [AGENT_BRIDGE.md](../apps/framework-ui/docs/AGENT_BRIDGE.md) — UI adapter contract
- [MCP_CONTROL_PLANE.md](./MCP_CONTROL_PLANE.md) — chat MCP (stdio / `:8765`)
- [TRUENAS_DEPLOYMENT.md](./TRUENAS_DEPLOYMENT.md) — datasets and Compose
