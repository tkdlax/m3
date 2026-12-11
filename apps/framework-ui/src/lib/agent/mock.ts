import type {
  ActivatePlaybookResult,
  AlpacaIntegrationStatus,
  DryRunResult,
  PortfolioSnapshot,
} from "./types";

/** Demo-shaped paper snapshot when AGENT_API_URL is unset / unreachable. */
export const MOCK_TARGET_BUDGET_USD = 10_000;

export function mockAlpacaStatus(): AlpacaIntegrationStatus {
  return {
    id: "alpaca",
    name: "Alpaca paper",
    configured: true,
    paperBaseUrl: "https://paper-api.alpaca.markets",
    keyPresent: true,
    secretPresent: true,
    tradingPaused: true,
    verifyPaper: "ok",
    verifyDetail:
      "Sample: TrueNAS .env has paper keys (len 26/43) · TRADING_PAUSED=true",
    detail:
      "Keys stay on TrueNAS (.env). Browser never receives write credentials.",
    source: "mock",
  };
}

export function mockPortfolio(overrides?: Partial<PortfolioSnapshot>): PortfolioSnapshot {
  return {
    equity: 10_000,
    cash: 10_000,
    buyingPower: 20_000,
    dayPnl: 0,
    openOrders: 0,
    accountId: "PAPER-SAMPLE",
    lastReconcile: "sample · not live",
    verifyPaper: "ok",
    verifyDetail: "Sample verify-paper OK (fallback)",
    mode: "paper_dry_run",
    paused: true,
    brokerEnv: "PAPER",
    activePlaybookId: null,
    activePlaybookName: null,
    cashBudgetUsd: null,
    source: "mock",
    ...overrides,
  };
}

export function mockActivate(
  playbookId: string,
  playbookName: string,
  budgetUsd: number,
  availableCash: number,
): ActivatePlaybookResult {
  return {
    ok: true,
    playbookId,
    playbookName,
    cashBudgetUsd: budgetUsd,
    availableCash,
    message: `Assigned $${budgetUsd.toLocaleString("en-US")} sleeve budget from available paper cash (sample adapter).`,
    source: "mock",
  };
}

export function mockDryRun(jobs: string[]): DryRunResult {
  return {
    ok: true,
    paused: true,
    jobs,
    message:
      "Supervised dry-run queued under fail-closed pause. No paper_auto, no unpause.",
    detail:
      "Sample: scheduler would run with TRADING_PAUSED=true (submits blocked).",
    source: "mock",
    wouldUnpause: false,
    paperAutoEnabled: false,
  };
}
