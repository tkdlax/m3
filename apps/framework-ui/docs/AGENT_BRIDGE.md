# Agent bridge — Playbook UI ↔ TrueNAS dividend-agent

## Goal

Live equity/cash/verify from Alpaca **paper** without putting write credentials in the browser or on Cursor-hosted app files.

```text
Browser (Playbook UI)
  → Next.js route handlers (apps/framework-ui)
      → AGENT_API_URL (TrueNAS LAN / SSH tunnel)
          → thin HTTP API wrapping dividend-agent CLI
              → Alpaca paper (keys only in TrueNAS .env)
```

## Fail-closed defaults

- `TRADING_PAUSED=true` on the agent host
- UI dry-run always sends `trading_paused: true` and `auto_paper_orders_enabled: false`
- No UI path to enable `paper_auto` or unpause (Jake must OK that later)

## Env on the UI host

```bash
# Cursor app secrets or local .env.local
AGENT_API_URL=http://127.0.0.1:8787
AGENT_API_TOKEN=  # optional Bearer; reuse MCP_AUTH_TOKEN pattern
```

When unset or unreachable, the UI uses the **sample adapter** (labeled in the banner / Setup).

## TrueNAS deploy path

1. Agent Compose already healthy at `/mnt/RJMSA_Nas/dividend-agent/src` with paper `.env`.
2. Bring up the HTTP control plane (`dividend-agent-api` on `127.0.0.1:8787`):

```bash
docker compose -f compose.yaml -f compose.truenas.yaml \
  -f compose.api.yaml -f compose.truenas.api.yaml \
  --env-file .env up -d --build
```

Full contract: repo `docs/HTTP_CONTROL_PLANE.md`. Endpoints include integrations/alpaca, broker verify+status, packs/active + packs/activate, jobs/run, approvals list/approve/reject, scheduler/status.

Setup Step 3 (Activate) unlocks once Alpaca is connected. After activate, state is refreshed from `GET /packs/active` on the agent and a local tmp session file so the step stays **done** across UI restarts.
3. Bind `127.0.0.1` only (same posture as `compose.mcp.yaml` on `:8765`).
4. From Jake’s Mac: SSH tunnel, then point the UI at the tunnel.

### SSH tunnel (Mac → TrueNAS)

```bash
# TrueNAS: rjmsanas.local or 192.168.68.5
ssh -N -L 8787:127.0.0.1:8787 jake@rjmsanas.local
```

Then locally:

```bash
export AGENT_API_URL=http://127.0.0.1:8787
cd apps/framework-ui && npm run dev
```

For the Cursor-hosted private app, set `AGENT_API_URL` only if a reachable bridge exists (tailnet / reverse proxy with auth). Otherwise keep the sample adapter and use Mac→TrueNAS for live demos.

## Seeing ~$10k paper cash

Cash is whatever the Alpaca **paper** account holds. There is no funding API in this UI.

1. Open the [Alpaca paper dashboard](https://app.alpaca.markets/paper/dashboard/overview)
2. Reset or adjust the paper account so **cash ≈ $10,000** uninvested
3. On TrueNAS: `dividend-agent broker reconcile` then `broker status`
4. Refresh Setup / Overview with `AGENT_API_URL` pointed at the bridge

## UI routes (this app)

| Method | Path | Role |
|---|---|---|
| GET | `/api/onboarding` | Aggregate setup state |
| GET | `/api/broker/status` | Equity / cash / buying power |
| GET | `/api/broker/verify` | verify-paper + Alpaca presence |
| GET | `/api/integrations` | Secrets status (no values) |
| POST | `/api/playbooks/:id/activate` | Activate + sleeve budget |
| POST | `/api/jobs/dry-run` | Supervised paused scheduler run |
| GET | `/api/jobs/status` | Live or sample scheduler rows |
| GET | `/api/approvals` | Live or sample approval queue |
| POST | `/api/approvals/:id/approve` | Approve (`--no-submit` on agent) |
| POST | `/api/approvals/:id/reject` | Reject |

All POSTs go through `assertSameOriginMutation` (CSRF).

## Hosted vs local UI

| UI host | How to reach TrueNAS API |
|---|---|
| Local `npm run dev` | SSH tunnel `8787` or Tailscale + `AGENT_API_TOKEN` |
| Cursor-hosted private app | App secret `AGENT_API_URL` must be reachable (tunnel/tailnet/proxy) + `AGENT_API_TOKEN`; otherwise sample adapter |

Never put `ALPACA_PAPER_*` in UI env or browser bundles.
