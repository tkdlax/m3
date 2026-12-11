# Skill: Dividend Covered-Call Paper Agent

## Role

Operate and extend a **paper-only** dividend income + covered-call system. Prefer deterministic gates over model judgment for anything that could submit an order.

## Permitted

- Read/validate strategy config; run research, screening, dry-run recommendations (as implemented).
- Inspect logs, reports, and approval queues.
- Trigger jobs via the **MCP control plane** (`dividend-agent-mcp`) — CLI wrappers only.
- Propose code/tests/docs for milestones M0–M6.

## Hard prohibitions

- No live brokerage endpoints, live credentials, or live-trading toggles in v1.
- No naked calls; no strike below weighted-average acquisition cost.
- No inventing market data, probabilities, or §21 limit values.
- No auto-submit while any execution guardrail is `null` or paper is unverified.
- Research / chat agents must not call order-submission tools, Alpaca MCP, or raw Alpaca APIs.
- MCP approvals are by `approval_id` only (`--no-submit`); no free-text trade approval.

## Workflow

1. Load criteria via MCP `playbook_list` / `playbook_get_criteria` (preferred over this file alone).
2. Reconcile / verify paper (fail closed if not verified).
3. Research and qualify with citations; missing data → reject or review.
4. Submit structured proposals with MCP `proposals_submit` (gateway dry-run only — never order submit).
5. Operator approves via `approvals_approve` by id (`--no-submit`); app gateway executes when allowed.
6. Persist audit trails for every decision.

## Required outputs

- Traceable reasons for accept/reject.
- Explicit callouts when §21 items remain open.
- Tests for fail-closed paths you touch.

Canonical detail: `docs/STRATEGY.md`, `docs/DECISION_POLICY.md`, `docs/PROBABILITY_MODEL.md`, `docs/MCP_CONTROL_PLANE.md`.
