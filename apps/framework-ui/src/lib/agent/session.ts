import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import type { DryRunResult } from "./types";

/**
 * Onboarding session persisted under tmp (Cursor-hosted cwd is often read-only).
 * Live TruthNAS activation is also re-hydrated from GET /packs/active when configured.
 */
type Session = {
  activePlaybookId: string | null;
  activePlaybookName: string | null;
  cashBudgetUsd: number | null;
  lastDryRun: DryRunResult | null;
};

const SESSION_DIR =
  process.env.PLAYBOOK_DATA_DIR?.trim() ||
  path.join(os.tmpdir(), "playbook-framework");
const SESSION_PATH = path.join(SESSION_DIR, "onboarding-session.json");

const globalForSession = globalThis as typeof globalThis & {
  __playbookOnboarding?: Session;
};

function emptySession(): Session {
  return {
    activePlaybookId: null,
    activePlaybookName: null,
    cashBudgetUsd: null,
    lastDryRun: null,
  };
}

function readDisk(): Session | null {
  try {
    if (!fs.existsSync(/*turbopackIgnore: true*/ SESSION_PATH)) return null;
    const raw = JSON.parse(
      fs.readFileSync(/*turbopackIgnore: true*/ SESSION_PATH, "utf8"),
    ) as Partial<Session>;
    if (!raw || typeof raw !== "object") return null;
    return {
      activePlaybookId:
        typeof raw.activePlaybookId === "string" ? raw.activePlaybookId : null,
      activePlaybookName:
        typeof raw.activePlaybookName === "string"
          ? raw.activePlaybookName
          : null,
      cashBudgetUsd:
        typeof raw.cashBudgetUsd === "number" &&
        Number.isFinite(raw.cashBudgetUsd)
          ? raw.cashBudgetUsd
          : null,
      lastDryRun:
        raw.lastDryRun && typeof raw.lastDryRun === "object"
          ? (raw.lastDryRun as DryRunResult)
          : null,
    };
  } catch {
    return null;
  }
}

function writeDisk(session: Session): void {
  try {
    fs.mkdirSync(/*turbopackIgnore: true*/ SESSION_DIR, { recursive: true });
    fs.writeFileSync(
      /*turbopackIgnore: true*/ SESSION_PATH,
      `${JSON.stringify(session, null, 2)}\n`,
      "utf8",
    );
  } catch {
    // Hosted FS may still refuse writes; memory session remains for this process.
  }
}

function store(): Session {
  if (!globalForSession.__playbookOnboarding) {
    globalForSession.__playbookOnboarding = readDisk() ?? emptySession();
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
  writeDisk(s);
  return { ...s };
}

export function setLastDryRun(result: DryRunResult): Session {
  const s = store();
  s.lastDryRun = result;
  writeDisk(s);
  return { ...s };
}
