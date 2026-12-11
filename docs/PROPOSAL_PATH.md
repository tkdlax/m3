# External LLM proposal path (P1)

Chat agents research and propose through **our MCP**. The app gateway validates,
queues approvals, and is the only place that may submit paper orders.

## Connect

1. Enable the control plane (`docs/MCP_CONTROL_PLANE.md`) — stdio or localhost `:8765`.
2. `playbook_get_criteria` — load criteria / hard blocks / how-to-propose.
3. `proposals_submit` — typed JSON (`schema_version: "1"`, unknown fields refused).
4. `approvals_list` → `approvals_approve` with a concrete `approval_id` (MCP always `--no-submit`).

CLI twin: `dividend-agent proposals ingest` (subcommand avoids the MCP denylist token `submit`).

## Guarantees

- No Alpaca secrets in MCP tool payloads
- No order-submit MCP tools
- Ingest always `force_dry_run=True`
- Default `require_approval=true` for external proposals
- Hard blocks never enter the approval queue
- `TRADING_PAUSED` / paper verification still fail-closed on any real submit path

## UI approvals (P2)

With `compose.api.yaml` on TrueNAS and `AGENT_API_URL=http://127.0.0.1:8787` (SSH tunnel),
Playbook UI Approvals/Jobs call the same gateway queue. Approve from UI never submits;
MCP path above still works solo without the UI.

## Example

```bash
uv run dividend-agent playbook criteria dividend-covered-call \
  --config config/strategy.example.yaml

uv run dividend-agent proposals ingest \
  --config config/strategy.example.yaml \
  --db ./data/agent.sqlite3 \
  --json '{"schema_version":"1","playbook_id":"dividend-covered-call","account_id":"paper-account","symbol":"GIS260401C00045000","side":"sell","quantity":"1","order_type":"limit","limit_price":"0.55","strike":"45","deliverable_shares":100,"rule_config_version":"v1","require_approval":true,"extras":{"underlying":"GIS"}}'

uv run dividend-agent approvals list --db ./data/agent.sqlite3
```
