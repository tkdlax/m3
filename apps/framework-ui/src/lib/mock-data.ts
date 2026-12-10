export type AccountSnapshot = {
  equity: number;
  cash: number;
  buyingPower: number;
  dayPnl: number;
  dayPnlPct: number;
  openOrders: number;
  lastReconcile: string;
  verifyPaper: "ok" | "fail" | "unknown";
  mode: "paper_dry_run" | "paper_auto" | "research_only";
  paused: boolean;
  brokerEnv: "PAPER";
  activePlaybookId: string;
  activePlaybookName: string;
};

export type Position = {
  symbol: string;
  qty: number;
  wac: number;
  mkt: number;
  playbookId: string;
  playbookName: string;
  coveredLots: number;
  shortCalls: string | null;
  dayChangePct: number;
};

export type Approval = {
  id: string;
  type: string;
  symbol: string;
  expires: string;
  playbookId: string;
  reason: string;
  status: "pending" | "approved" | "rejected";
  hardBlock: "pass" | "fail";
};

export type JobRow = {
  id: string;
  name: string;
  lastPeriodKey: string;
  status: "ok" | "failed" | "skipped_paused" | "idle";
  duration: string | null;
};

export type Integration = {
  id: string;
  name: string;
  configured: boolean;
  detail: string;
  verify?: string;
};

export const account: AccountSnapshot = {
  equity: 98420,
  cash: 41250,
  buyingPower: 82500,
  dayPnl: 312.4,
  dayPnlPct: 0.0032,
  openOrders: 1,
  lastReconcile: "2026-12-10 10:02 MT",
  verifyPaper: "ok",
  mode: "paper_dry_run",
  paused: true,
  brokerEnv: "PAPER",
  activePlaybookId: "dividend-covered-call",
  activePlaybookName: "Dividend Covered Call",
};

export const equitySeries = [
  { day: "Mon", value: 96800 },
  { day: "Tue", value: 97120 },
  { day: "Wed", value: 96940 },
  { day: "Thu", value: 97880 },
  { day: "Fri", value: 98110 },
  { day: "Mon", value: 98340 },
  { day: "Tue", value: 98420 },
];

export const positions: Position[] = [
  {
    symbol: "GIS",
    qty: 240,
    wac: 38.2,
    mkt: 41.05,
    playbookId: "dividend-covered-call",
    playbookName: "Dividend Covered Call",
    coveredLots: 2,
    shortCalls: "1× 2027-01-17 42.5C",
    dayChangePct: 0.006,
  },
  {
    symbol: "KO",
    qty: 180,
    wac: 62.1,
    mkt: 64.4,
    playbookId: "dividend-covered-call",
    playbookName: "Dividend Covered Call",
    coveredLots: 1,
    shortCalls: null,
    dayChangePct: -0.002,
  },
  {
    symbol: "PEP",
    qty: 100,
    wac: 168.0,
    mkt: 172.25,
    playbookId: "dividend-covered-call",
    playbookName: "Dividend Covered Call",
    coveredLots: 1,
    shortCalls: "1× 2026-12-20 175C",
    dayChangePct: 0.004,
  },
  {
    symbol: "MO",
    qty: 200,
    wac: 48.5,
    mkt: 52.1,
    playbookId: "dividend-covered-call",
    playbookName: "Dividend Covered Call",
    coveredLots: 2,
    shortCalls: null,
    dayChangePct: 0.001,
  },
];

export const approvals: Approval[] = [
  {
    id: "ap_01",
    type: "aggressive_band",
    symbol: "GIS",
    expires: "16:00 MT",
    playbookId: "dividend-covered-call",
    reason: "82% PoP below 90% floor",
    status: "pending",
    hardBlock: "pass",
  },
  {
    id: "ap_02",
    type: "yield_outlier",
    symbol: "MO",
    expires: "15:30 MT",
    playbookId: "dividend-covered-call",
    reason: "Trailing yield 9.4% ≥ review band",
    status: "pending",
    hardBlock: "pass",
  },
  {
    id: "ap_03",
    type: "spread_wide",
    symbol: "PEP",
    expires: "14:00 MT",
    playbookId: "dividend-covered-call",
    reason: "Bid/ask spread exceeds policy",
    status: "pending",
    hardBlock: "fail",
  },
];

export const jobs: JobRow[] = [
  {
    id: "startup",
    name: "startup",
    lastPeriodKey: "2026-12-10",
    status: "ok",
    duration: "4s",
  },
  {
    id: "trading_day",
    name: "trading_day",
    lastPeriodKey: "2026-12-10",
    status: "skipped_paused",
    duration: "12s",
  },
  {
    id: "monthly",
    name: "monthly",
    lastPeriodKey: "2026-12",
    status: "failed",
    duration: "41s",
  },
  {
    id: "event_review",
    name: "event_review",
    lastPeriodKey: "—",
    status: "idle",
    duration: null,
  },
];

export const integrations: Integration[] = [
  {
    id: "alpaca",
    name: "Alpaca paper",
    configured: true,
    detail: "Keys present · never shown in UI",
    verify: "verify-paper: OK",
  },
  {
    id: "sec",
    name: "SEC User-Agent",
    configured: true,
    detail: "Set via host env",
  },
  {
    id: "notifications",
    name: "Notifications",
    configured: true,
    detail: "Channel: file",
  },
  {
    id: "llm",
    name: "Optional LLM",
    configured: false,
    detail: "Not configured (v0)",
  },
  {
    id: "mcp",
    name: "MCP control plane",
    configured: true,
    detail: "Sidecar 127.0.0.1:8765 · auth token: set (masked)",
  },
];

export const attention = [
  { tone: "warn" as const, text: "3 approvals pending" },
  { tone: "danger" as const, text: "1 job failed (monthly)" },
  { tone: "muted" as const, text: "Research stale: 2 tickers" },
];
