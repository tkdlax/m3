# Playbook — M3 Framework UI

Investment-framework UI for the dividend covered-call agent. Setup flow: **Connect Alpaca → Portfolio → Activate playbook → Dry-run (paused)**.

## Run locally

```bash
cd apps/framework-ui
npm install
npm run dev
```

Open [http://127.0.0.1:4317](http://127.0.0.1:4317). Auth for published hosting uses Cursor private/team identity — no custom login UI.

## Setup flow

1. **Setup** (`/setup`) — Alpaca paper status (keys never in browser)
2. Live (or sample) equity / cash / buying power from the agent adapter
3. Activate seeded **Dividend Covered Call** and assign budget from available cash (~$10k target)
4. Start supervised dry-run (`startup` + `trading_day`) while **TRADING_PAUSED** stays true

The UI never enables `paper_auto` or unpauses trading.

## Agent adapter (`AGENT_API_URL`)

Browser routes call Next.js API handlers. Those handlers talk to a thin TrueNAS control-plane HTTP API when `AGENT_API_URL` is set; otherwise a **sample adapter** is used (clearly labeled).

| Env | Purpose |
|---|---|
| `AGENT_API_URL` | Base URL of the agent control-plane HTTP API (no trailing slash) |
| `AGENT_API_TOKEN` | Optional Bearer token (same idea as `MCP_AUTH_TOKEN`) |

Expected upstream paths (JSON):

- `GET /integrations/alpaca`
- `GET /broker/verify-paper`
- `GET /broker/status`
- `POST /packs/activate`
- `POST /jobs/run` (UI always sends `trading_paused: true`, `auto_paper_orders_enabled: false`)
- `GET /approvals`, `POST /approvals/{id}/approve|reject` (always `--no-submit`)
- `GET /scheduler/status`

See [docs/AGENT_BRIDGE.md](./docs/AGENT_BRIDGE.md) and repo
[`docs/HTTP_CONTROL_PLANE.md`](../../docs/HTTP_CONTROL_PLANE.md) for TrueNAS
Compose, SSH tunnel, Tailscale, and hosted-UI pointing notes.

## Playbooks

- Seeded: `data/playbooks/dividend-covered-call.yaml`
- Import: **Playbooks → Import playbook** (upload or paste YAML, max 256 KiB)
- Stored under `data/playbooks/*.yaml`
- Mutating routes refuse cross-site writes (`Sec-Fetch-Site`)

## Stack

Next.js + TypeScript + Tailwind + shadcn/ui. No Alpaca write credentials in the browser.
