import {
  MOCK_TARGET_BUDGET_USD,
  mockActivate,
  mockAlpacaStatus,
  mockDryRun,
  mockPortfolio,
} from "./mock";
import {
  getOnboardingSession,
  setActivePlaybook,
  setLastDryRun,
} from "./session";
import type {
  ActivatePlaybookResult,
  AlpacaIntegrationStatus,
  DataSource,
  DryRunResult,
  OnboardingState,
  PortfolioSnapshot,
} from "./types";

const DEFAULT_JOBS = ["startup", "trading_day"] as const;

function agentApiUrl(): string | null {
  const raw = process.env.AGENT_API_URL?.trim();
  if (!raw) return null;
  return raw.replace(/\/$/, "");
}

function agentApiToken(): string | undefined {
  return process.env.AGENT_API_TOKEN?.trim() || undefined;
}

async function agentFetch<T>(
  path: string,
  init?: RequestInit,
): Promise<{ ok: true; data: T } | { ok: false; error: string }> {
  const base = agentApiUrl();
  if (!base) return { ok: false, error: "AGENT_API_URL unset" };

  const token = agentApiToken();
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  try {
    const res = await fetch(`${base}${path}`, {
      ...init,
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(12_000),
    });
    const text = await res.text();
    let json: unknown = null;
    if (text) {
      try {
        json = JSON.parse(text) as unknown;
      } catch {
        return {
          ok: false,
          error: `Agent API returned non-JSON (${res.status})`,
        };
      }
    }
    if (!res.ok) {
      const err =
        json &&
        typeof json === "object" &&
        "error" in json &&
        typeof (json as { error: unknown }).error === "string"
          ? (json as { error: string }).error
          : `Agent API ${res.status}`;
      return { ok: false, error: err };
    }
    return { ok: true, data: json as T };
  } catch (err) {
    return {
      ok: false,
      error: err instanceof Error ? err.message : "Agent API unreachable",
    };
  }
}

function asNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim() && !Number.isNaN(Number(value))) {
    return Number(value);
  }
  return null;
}

function mapVerify(value: unknown): PortfolioSnapshot["verifyPaper"] {
  if (value === "ok" || value === "verified" || value === "pass") return "ok";
  if (value === "fail" || value === "failed" || value === "error") return "fail";
  return "unknown";
}

export function isAgentApiConfigured(): boolean {
  return Boolean(agentApiUrl());
}

export async function getAlpacaStatus(): Promise<AlpacaIntegrationStatus> {
  const live = await agentFetch<{
    configured?: boolean;
    paper_base_url?: string;
    key_present?: boolean;
    secret_present?: boolean;
    trading_paused?: boolean;
    verify_paper?: string;
    verify_detail?: string;
    detail?: string;
  }>("/integrations/alpaca");

  if (!live.ok) {
    return mockAlpacaStatus();
  }

  const d = live.data;
  const verify = mapVerify(d.verify_paper);
  return {
    id: "alpaca",
    name: "Alpaca paper",
    configured: d.configured !== false && (d.key_present !== false),
    paperBaseUrl: d.paper_base_url ?? "https://paper-api.alpaca.markets",
    keyPresent: d.key_present !== false,
    secretPresent: d.secret_present !== false,
    tradingPaused: d.trading_paused !== false,
    verifyPaper: verify,
    verifyDetail: d.verify_detail ?? "Live agent integration status",
    detail:
      d.detail ??
      "Keys present on agent host · values never returned to the browser",
    source: "live",
  };
}

export async function getPortfolio(): Promise<PortfolioSnapshot> {
  const session = getOnboardingSession();
  const verifyLive = await agentFetch<{
    status?: string;
    account_id?: string;
    detail?: string;
  }>("/broker/verify-paper");
  const statusLive = await agentFetch<
    | Array<{
        account_id?: string;
        cash?: number | string;
        equity?: number | string;
        buying_power?: number | string;
        orders?: number;
        synced_at?: string;
        last_reconcile?: { finished_at?: string | null } | null;
      }>
    | {
        cash?: number | string;
        equity?: number | string;
        buying_power?: number | string;
        account_id?: string;
        open_orders?: number;
        last_reconcile?: string | null;
      }
  >("/broker/status");

  if (!statusLive.ok) {
    return mockPortfolio({
      activePlaybookId: session.activePlaybookId,
      activePlaybookName: session.activePlaybookName,
      cashBudgetUsd: session.cashBudgetUsd,
    });
  }

  type StatusRow = {
    account_id?: string;
    cash?: number | string;
    equity?: number | string;
    buying_power?: number | string;
    orders?: number;
    open_orders?: number;
    synced_at?: string;
    last_reconcile?: string | { finished_at?: string | null } | null;
  };

  const row: StatusRow | undefined = Array.isArray(statusLive.data)
    ? statusLive.data[0]
    : statusLive.data;
  if (!row) {
    return mockPortfolio({
      activePlaybookId: session.activePlaybookId,
      activePlaybookName: session.activePlaybookName,
      cashBudgetUsd: session.cashBudgetUsd,
    });
  }

  const verify =
    verifyLive.ok
      ? mapVerify(verifyLive.data.status)
      : ("unknown" as const);

  let lastReconcile: string | null = null;
  if (typeof row.last_reconcile === "string") {
    lastReconcile = row.last_reconcile;
  } else if (
    row.last_reconcile &&
    typeof row.last_reconcile === "object" &&
    typeof row.last_reconcile.finished_at === "string"
  ) {
    lastReconcile = row.last_reconcile.finished_at;
  } else if (typeof row.synced_at === "string") {
    lastReconcile = row.synced_at;
  }

  return {
    equity: asNumber(row.equity) ?? 0,
    cash: asNumber(row.cash) ?? 0,
    buyingPower: asNumber(row.buying_power) ?? 0,
    dayPnl: null,
    openOrders: asNumber(row.open_orders ?? row.orders) ?? 0,
    accountId: typeof row.account_id === "string" ? row.account_id : null,
    lastReconcile,
    verifyPaper: verify,
    verifyDetail: verifyLive.ok
      ? (verifyLive.data.detail ?? `verify-paper: ${verify}`)
      : verifyLive.error,
    mode: "paper_dry_run",
    paused: true,
    brokerEnv: "PAPER",
    activePlaybookId: session.activePlaybookId,
    activePlaybookName: session.activePlaybookName,
    cashBudgetUsd: session.cashBudgetUsd,
    source: "live",
  };
}

export async function activatePlaybookBudget(input: {
  playbookId: string;
  playbookName: string;
  budgetUsd: number;
}): Promise<ActivatePlaybookResult> {
  const portfolio = await getPortfolio();
  const available = portfolio.cash;
  if (input.budgetUsd <= 0) {
    return {
      ok: false,
      playbookId: input.playbookId,
      playbookName: input.playbookName,
      cashBudgetUsd: 0,
      availableCash: available,
      message: "Budget must be positive.",
      source: portfolio.source,
    };
  }
  if (input.budgetUsd > available + 0.01) {
    return {
      ok: false,
      playbookId: input.playbookId,
      playbookName: input.playbookName,
      cashBudgetUsd: input.budgetUsd,
      availableCash: available,
      message: `Budget $${input.budgetUsd.toLocaleString("en-US")} exceeds available cash $${available.toLocaleString("en-US")}.`,
      source: portfolio.source,
    };
  }

  const live = await agentFetch<{
    ok?: boolean;
    message?: string;
  }>("/packs/activate", {
    method: "POST",
    body: JSON.stringify({
      pack_id: input.playbookId,
      cash_budget_usd: input.budgetUsd,
      mode: "paper_dry_run",
      auto_paper_orders_enabled: false,
    }),
  });

  setActivePlaybook({
    id: input.playbookId,
    name: input.playbookName,
    cashBudgetUsd: input.budgetUsd,
  });

  if (!live.ok) {
    return mockActivate(
      input.playbookId,
      input.playbookName,
      input.budgetUsd,
      available,
    );
  }

  return {
    ok: true,
    playbookId: input.playbookId,
    playbookName: input.playbookName,
    cashBudgetUsd: input.budgetUsd,
    availableCash: available,
    message:
      live.data.message ??
      `Activated ${input.playbookName} with $${input.budgetUsd.toLocaleString("en-US")} budget.`,
    source: "live",
  };
}

export async function startSupervisedDryRun(input?: {
  jobs?: string[];
  force?: boolean;
}): Promise<DryRunResult> {
  const jobs = input?.jobs?.length ? input.jobs : [...DEFAULT_JOBS];
  const live = await agentFetch<{
    ok?: boolean;
    message?: string;
    detail?: string;
    paused?: boolean;
  }>("/jobs/run", {
    method: "POST",
    body: JSON.stringify({
      jobs,
      // UI may request force for idempotency bypass; agent still fail-closed.
      force: Boolean(input?.force),
      mode: "paper_dry_run",
      // Explicit: UI must never request unpause / paper_auto here.
      trading_paused: true,
      auto_paper_orders_enabled: false,
    }),
  });

  const result: DryRunResult = live.ok
    ? {
        ok: true,
        paused: live.data.paused !== false,
        jobs,
        message:
          live.data.message ??
          "Supervised dry-run requested. Kill switch remains ON.",
        detail:
          live.data.detail ??
          "Agent accepted job run with TRADING_PAUSED enforced.",
        source: "live",
        wouldUnpause: false,
        paperAutoEnabled: false,
      }
    : mockDryRun(jobs);

  setLastDryRun(result);
  return result;
}

export type LiveApproval = {
  id: string;
  type: string;
  symbol: string;
  expires: string;
  playbookId: string;
  reason: string;
  status: "pending" | "approved" | "rejected" | string;
  hardBlock: "pass" | "fail";
  source: DataSource;
};

export type LiveJobStatus = {
  id: string;
  name: string;
  lastPeriodKey: string;
  status: "ok" | "failed" | "skipped_paused" | "idle";
  duration: string | null;
  source: DataSource;
};

function mapJobStatus(raw: string | undefined): LiveJobStatus["status"] {
  const s = (raw || "").toLowerCase();
  if (s.includes("skip") || s.includes("pause")) return "skipped_paused";
  if (s.includes("fail") || s.includes("error")) return "failed";
  if (s.includes("ok") || s.includes("success") || s.includes("done")) return "ok";
  if (!s) return "idle";
  return "ok";
}

export async function listApprovals(filter: {
  status?: string;
} = {}): Promise<{ rows: LiveApproval[]; source: DataSource; error?: string }> {
  const q =
    filter.status && filter.status !== "pending"
      ? `?status=${encodeURIComponent(filter.status)}`
      : "?status=pending";
  const live = await agentFetch<
    Array<{
      id?: string;
      type?: string;
      symbol?: string;
      expires?: string;
      playbookId?: string;
      reason?: string;
      status?: string;
      hardBlock?: string;
    }>
  >(`/approvals${q}`);

  if (!live.ok) {
    return { rows: [], source: "mock", error: live.error };
  }

  const rows: LiveApproval[] = (Array.isArray(live.data) ? live.data : []).map(
    (r) => ({
      id: String(r.id ?? ""),
      type: String(r.type ?? "exception"),
      symbol: String(r.symbol ?? "—"),
      expires: String(r.expires ?? ""),
      playbookId: String(r.playbookId ?? "host-strategy"),
      reason: String(r.reason ?? ""),
      status: (r.status as LiveApproval["status"]) || "pending",
      hardBlock: r.hardBlock === "fail" ? "fail" : "pass",
      source: "live",
    }),
  );
  return { rows, source: "live" };
}

export async function decideApproval(
  id: string,
  action: "approve" | "reject",
): Promise<{ ok: boolean; row?: LiveApproval; error?: string; source: DataSource }> {
  const live = await agentFetch<{
    id?: string;
    type?: string;
    symbol?: string;
    expires?: string;
    playbookId?: string;
    reason?: string;
    status?: string;
    hardBlock?: string;
  }>(`/approvals/${encodeURIComponent(id)}/${action}`, {
    method: "POST",
    body: JSON.stringify({ submit: false }),
  });

  if (!live.ok) {
    return { ok: false, error: live.error, source: "mock" };
  }

  return {
    ok: true,
    source: "live",
    row: {
      id: String(live.data.id ?? id),
      type: String(live.data.type ?? "exception"),
      symbol: String(live.data.symbol ?? "—"),
      expires: String(live.data.expires ?? ""),
      playbookId: String(live.data.playbookId ?? "host-strategy"),
      reason: String(live.data.reason ?? ""),
      status:
        (live.data.status as LiveApproval["status"]) ||
        (action === "approve" ? "approved" : "rejected"),
      hardBlock: live.data.hardBlock === "fail" ? "fail" : "pass",
      source: "live",
    },
  };
}

export async function listJobStatuses(): Promise<{
  rows: LiveJobStatus[];
  source: DataSource;
  tradingPaused: boolean;
  error?: string;
}> {
  const live = await agentFetch<{
    job_keys?: Array<{
      job_name?: string;
      period_key?: string;
      status?: string;
      updated_at?: string;
    }>;
    trading_paused?: boolean;
  }>("/scheduler/status");

  if (!live.ok) {
    return {
      rows: [],
      source: "mock",
      tradingPaused: true,
      error: live.error,
    };
  }

  const byName = new Map<string, LiveJobStatus>();
  for (const key of live.data.job_keys ?? []) {
    const id = String(key.job_name || "job");
    if (byName.has(id)) continue;
    byName.set(id, {
      id,
      name: id,
      lastPeriodKey: String(key.period_key || "—"),
      status: mapJobStatus(key.status),
      duration: null,
      source: "live",
    });
  }

  // Ensure the common jobs appear even if idle.
  for (const id of ["startup", "trading_day", "monthly", "event_review"]) {
    if (!byName.has(id)) {
      byName.set(id, {
        id,
        name: id,
        lastPeriodKey: "—",
        status: "idle",
        duration: null,
        source: "live",
      });
    }
  }

  return {
    rows: Array.from(byName.values()),
    source: "live",
    tradingPaused: live.data.trading_paused !== false,
  };
}

/** Re-hydrate local session from agent pack state (survives UI restarts). */
async function hydrateSessionFromAgent(): Promise<void> {
  if (!isAgentApiConfigured()) return;
  const live = await agentFetch<{
    active?: boolean;
    pack_id?: string | null;
    cash_budget_usd?: number | null;
  }>("/packs/active");
  if (!live.ok || !live.data.active || !live.data.pack_id) return;
  const budget = asNumber(live.data.cash_budget_usd);
  if (budget == null || budget <= 0) return;
  const session = getOnboardingSession();
  if (
    session.activePlaybookId === live.data.pack_id &&
    session.cashBudgetUsd === budget
  ) {
    return;
  }
  setActivePlaybook({
    id: live.data.pack_id,
    name: session.activePlaybookName ?? live.data.pack_id,
    cashBudgetUsd: budget,
  });
}

export async function getOnboardingState(): Promise<OnboardingState> {
  const [alpaca, portfolio] = await Promise.all([
    getAlpacaStatus(),
    getPortfolio(),
    hydrateSessionFromAgent(),
  ]);
  const session = getOnboardingSession();
  const source =
    alpaca.source === "live" || portfolio.source === "live" ? "live" : "mock";

  const connectDone =
    alpaca.configured && alpaca.keyPresent && alpaca.secretPresent;
  // Live cash/equity from the agent counts even when verify_paper is "unknown".
  const portfolioDone =
    portfolio.verifyPaper === "ok" ||
    portfolio.source === "mock" ||
    (portfolio.source === "live" && Number.isFinite(portfolio.cash));
  const activateDone = Boolean(
    session.activePlaybookId &&
      session.cashBudgetUsd != null &&
      session.cashBudgetUsd > 0,
  );
  const dryRunDone = Boolean(session.lastDryRun?.ok);

  const notes: string[] = [];
  if (!isAgentApiConfigured()) {
    notes.push(
      "AGENT_API_URL unset — showing sample adapter. Point it at the TrueNAS control-plane for live equity/cash.",
    );
  } else if (source === "mock") {
    notes.push(
      "AGENT_API_URL set but agent unreachable — using sample fallback. Check tunnel / bridge.",
    );
  }
  notes.push(
    "TRADING_PAUSED stays true. This UI never enables paper_auto or unpauses trading.",
  );
  notes.push(
    "Target ~$10k uninvested paper cash comes from the Alpaca paper account (dashboard reset/fund), not a funding API.",
  );

  return {
    steps: {
      connectAlpaca: connectDone ? "done" : "blocked",
      portfolio: !connectDone
        ? "blocked"
        : portfolioDone
          ? "done"
          : "pending",
      // Unlock activate once Alpaca is connected — do not gate on verify_paper.
      activatePlaybook: !connectDone
        ? "blocked"
        : activateDone
          ? "done"
          : "pending",
      dryRun: !activateDone ? "blocked" : dryRunDone ? "done" : "pending",
    },
    alpaca,
    portfolio: {
      ...portfolio,
      activePlaybookId: session.activePlaybookId,
      activePlaybookName: session.activePlaybookName,
      cashBudgetUsd: session.cashBudgetUsd,
    },
    activePlaybookId: session.activePlaybookId,
    activePlaybookName: session.activePlaybookName,
    cashBudgetUsd: session.cashBudgetUsd,
    lastDryRun: session.lastDryRun,
    targetBudgetUsd: MOCK_TARGET_BUDGET_USD,
    agentApiConfigured: isAgentApiConfigured(),
    source,
    notes,
  };
}

export { MOCK_TARGET_BUDGET_USD };
