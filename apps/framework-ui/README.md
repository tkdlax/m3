# Playbook — M3 Framework UI

Investment-framework wireframe for the dividend covered-call agent. Load **playbooks** (YAML strategy configs), browse sample portfolio/positions, and click through approvals, jobs, and integrations status.

## Run locally

```bash
cd apps/framework-ui
npm install
npm run dev
```

Open [http://127.0.0.1:4317](http://127.0.0.1:4317). Auth for published hosting uses Cursor private/team identity — no custom login UI.

## Playbooks

- Seeded: `data/playbooks/dividend-covered-call.yaml` (from `config/strategy.example.yaml`)
- Import: **Playbooks → Import playbook** (upload or paste YAML)
- Stored under `data/playbooks/*.yaml`

## Stack

Next.js + TypeScript + Tailwind + shadcn/ui. Mock account data only; no Alpaca keys in the browser.
