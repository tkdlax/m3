export type DataSource = "live" | "mock";

export type BrokerVerifyStatus = "ok" | "fail" | "unknown";

export type PortfolioSnapshot = {
  equity: number;
  cash: number;
  buyingPower: number;
  dayPnl: number | null;
  openOrders: number;
  accountId: string | null;
  lastReconcile: string | null;
  verifyPaper: BrokerVerifyStatus;
  verifyDetail: string;
  mode: "paper_dry_run" | "paper_auto" | "research_only";
  paused: boolean;
  brokerEnv: "PAPER";
  activePlaybookId: string | null;
  activePlaybookName: string | null;
  cashBudgetUsd: number | null;
  source: DataSource;
};

export type AlpacaIntegrationStatus = {
  id: "alpaca";
  name: string;
  configured: boolean;
  paperBaseUrl: string;
  keyPresent: boolean;
  secretPresent: boolean;
  tradingPaused: boolean;
  verifyPaper: BrokerVerifyStatus;
  verifyDetail: string;
  detail: string;
  source: DataSource;
};

export type DryRunResult = {
  ok: boolean;
  paused: boolean;
  jobs: string[];
  message: string;
  detail: string;
  source: DataSource;
  wouldUnpause: false;
  paperAutoEnabled: false;
};

export type ActivatePlaybookResult = {
  ok: boolean;
  playbookId: string;
  playbookName: string;
  cashBudgetUsd: number;
  availableCash: number;
  message: string;
  source: DataSource;
};

export type OnboardingState = {
  steps: {
    connectAlpaca: "done" | "blocked" | "pending";
    portfolio: "done" | "blocked" | "pending";
    activatePlaybook: "done" | "blocked" | "pending";
    dryRun: "done" | "blocked" | "pending";
  };
  alpaca: AlpacaIntegrationStatus;
  portfolio: PortfolioSnapshot;
  activePlaybookId: string | null;
  activePlaybookName: string | null;
  cashBudgetUsd: number | null;
  lastDryRun: DryRunResult | null;
  targetBudgetUsd: number;
  agentApiConfigured: boolean;
  source: DataSource;
  notes: string[];
};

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

export type LiveJobRow = {
  id: string;
  name: string;
  lastPeriodKey: string;
  status: "ok" | "failed" | "skipped_paused" | "idle" | string;
  duration: string | null;
  source: DataSource;
};
