import type { DryRunResult } from "./types";

/**
 * Process-local onboarding session (ephemeral on Cursor-hosted restarts).
 * Live TruthNAS state comes from AGENT_API_URL when configured.
 */
type Session = {
  activePlaybookId: string | null;
  activePlaybookName: string | null;
  cashBudgetUsd: number | null;
  lastDryRun: DryRunResult | null;
};

const globalForSession = globalThis as typeof globalThis & {
  __playbookOnboarding?: Session;
};

function store(): Session {
  if (!globalForSession.__playbookOnboarding) {
    globalForSession.__playbookOnboarding = {
      activePlaybookId: null,
      activePlaybookName: null,
      cashBudgetUsd: null,
      lastDryRun: null,
    };
  }
  return globalForSession.__playbookOnboarding;
}

export function getOnboardingSession(): Session {
  return { ...store() };
}

export function setActivePlaybook(input: {
  id: string;
  name: string;
  cashBudgetUsd: number;
}): Session {
  const s = store();
  s.activePlaybookId = input.id;
  s.activePlaybookName = input.name;
  s.cashBudgetUsd = input.cashBudgetUsd;
  return { ...s };
}

export function setLastDryRun(result: DryRunResult): Session {
  const s = store();
  s.lastDryRun = result;
  return { ...s };
}
