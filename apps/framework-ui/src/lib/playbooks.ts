import { promises as fs } from "fs";
import os from "os";
import path from "path";
import { parse as parseYaml, stringify as stringifyYaml } from "yaml";

export type PlaybookMeta = {
  id: string;
  name: string;
  engine: string;
  description: string;
  status: "active" | "draft" | "archived";
  mode: string;
  filename: string;
  budgetLabel: string;
  updatedAt: string;
};

export type PlaybookDetail = PlaybookMeta & {
  yaml: string;
  parsed: Record<string, unknown>;
};

/** Bundled seed YAMLs shipped with the app (may be read-only on host). */
const SEED_DIR = path.join(process.cwd(), "data", "playbooks");

/**
 * Writable runtime store. Cursor-hosted images often make cwd read-only;
 * activate/import must write under tmp (ephemeral across restarts).
 */
const DATA_DIR =
  process.env.PLAYBOOK_DATA_DIR?.trim() ||
  path.join(os.tmpdir(), "playbook-framework", "playbooks");

/** Max YAML body size for import (bytes). */
export const MAX_PLAYBOOK_YAML_BYTES = 256 * 1024;

function slugify(input: string): string {
  return input
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 64);
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function readMeta(
  filename: string,
  parsed: Record<string, unknown>,
  yaml: string,
  mtime: Date,
): PlaybookMeta {
  const playbook = asRecord(parsed.playbook);
  const id =
    (typeof playbook.id === "string" && playbook.id) ||
    filename.replace(/\.ya?ml$/i, "");
  const name =
    (typeof playbook.name === "string" && playbook.name) ||
    id
      .split("-")
      .map((p) => p.charAt(0).toUpperCase() + p.slice(1))
      .join(" ");
  const engine =
    (typeof playbook.engine === "string" && playbook.engine) ||
    "dividend-cc-v1";
  const description =
    (typeof playbook.description === "string" && playbook.description) ||
    "Imported playbook configuration.";
  const statusRaw =
    typeof playbook.status === "string" ? playbook.status : "draft";
  const status =
    statusRaw === "active" || statusRaw === "archived" ? statusRaw : "draft";
  const mode =
    typeof parsed.mode === "string" ? parsed.mode : "paper_dry_run";
  const sleeve = asRecord(parsed.sleeve);
  const budget =
    typeof sleeve.cash_budget_usd === "number"
      ? `$${sleeve.cash_budget_usd.toLocaleString("en-US")}`
      : "—";

  void yaml;
  return {
    id,
    name,
    engine,
    description,
    status,
    mode,
    filename,
    budgetLabel: budget,
    updatedAt: mtime.toISOString(),
  };
}

export async function ensurePlaybooksDir(): Promise<void> {
  await fs.mkdir(/*turbopackIgnore: true*/ DATA_DIR, { recursive: true });
  const existing = await fs.readdir(/*turbopackIgnore: true*/ DATA_DIR);
  if (existing.some((f) => /\.ya?ml$/i.test(f))) return;
  try {
    const seeds = await fs.readdir(SEED_DIR);
    for (const filename of seeds.filter((f) => /\.ya?ml$/i.test(f))) {
      await fs.copyFile(
        path.join(SEED_DIR, filename),
        path.join(/*turbopackIgnore: true*/ DATA_DIR, filename),
      );
    }
  } catch {
    // Seed dir missing in odd layouts — Setup will show empty until import.
  }
}

export async function listPlaybooks(): Promise<PlaybookMeta[]> {
  await ensurePlaybooksDir();
  const entries = await fs.readdir(/*turbopackIgnore: true*/ DATA_DIR);
  const yamlFiles = entries.filter((f) => /\.ya?ml$/i.test(f));
  const rows: PlaybookMeta[] = [];

  for (const filename of yamlFiles) {
    try {
      const full = path.join(DATA_DIR, filename);
      const [raw, stat] = await Promise.all([
        fs.readFile(full, "utf8"),
        fs.stat(full),
      ]);
      const parsed = asRecord(parseYaml(raw));
      rows.push(readMeta(filename, parsed, raw, stat.mtime));
    } catch {
      // skip unreadable files
    }
  }

  return rows.sort((a, b) => a.name.localeCompare(b.name));
}

export async function getPlaybook(id: string): Promise<PlaybookDetail | null> {
  const all = await listPlaybooks();
  const meta = all.find((p) => p.id === id);
  if (!meta) return null;
  const full = path.join(DATA_DIR, meta.filename);
  const raw = await fs.readFile(full, "utf8");
  const parsed = asRecord(parseYaml(raw));
  return { ...meta, yaml: raw, parsed };
}

export type ImportResult =
  | { ok: true; playbook: PlaybookMeta }
  | { ok: false; error: string };

export function validatePlaybookYaml(raw: string): {
  ok: true;
  parsed: Record<string, unknown>;
} | { ok: false; error: string } {
  let parsedUnknown: unknown;
  try {
    parsedUnknown = parseYaml(raw);
  } catch (err) {
    return {
      ok: false,
      error: err instanceof Error ? err.message : "Invalid YAML",
    };
  }

  if (!parsedUnknown || typeof parsedUnknown !== "object") {
    return { ok: false, error: "YAML root must be a mapping." };
  }

  const parsed = asRecord(parsedUnknown);
  if (parsed.schema_version == null) {
    return { ok: false, error: "Missing schema_version." };
  }
  if (typeof parsed.mode !== "string") {
    return { ok: false, error: "Missing mode (e.g. paper_dry_run)." };
  }
  if (!parsed.strategy || typeof parsed.strategy !== "object") {
    return { ok: false, error: "Missing strategy block." };
  }
  if (!parsed.execution || typeof parsed.execution !== "object") {
    return { ok: false, error: "Missing execution block." };
  }

  return { ok: true, parsed };
}

export function assertPlaybookYamlSize(
  raw: string,
): { ok: true } | { ok: false; error: string } {
  const bytes = Buffer.byteLength(raw, "utf8");
  if (bytes > MAX_PLAYBOOK_YAML_BYTES) {
    return {
      ok: false,
      error: `YAML exceeds ${MAX_PLAYBOOK_YAML_BYTES / 1024} KiB limit (${bytes} bytes).`,
    };
  }
  return { ok: true };
}

export async function importPlaybookYaml(
  raw: string,
  options?: { name?: string; id?: string },
): Promise<ImportResult> {
  const size = assertPlaybookYamlSize(raw);
  if (!size.ok) return size;

  const validated = validatePlaybookYaml(raw);
  if (!validated.ok) return validated;

  await ensurePlaybooksDir();
  const parsed = { ...validated.parsed };
  const playbook = asRecord(parsed.playbook);
  const name =
    options?.name?.trim() ||
    (typeof playbook.name === "string" && playbook.name) ||
    "Imported Playbook";
  let id =
    options?.id?.trim() ||
    (typeof playbook.id === "string" && playbook.id) ||
    slugify(name);

  if (!id) id = `playbook-${Date.now()}`;
  id = slugify(id) || `playbook-${Date.now()}`;

  const existing = await listPlaybooks();
  if (existing.some((p) => p.id === id)) {
    id = `${id}-${Date.now().toString(36)}`;
  }

  parsed.playbook = {
    ...playbook,
    id,
    name,
    engine:
      (typeof playbook.engine === "string" && playbook.engine) ||
      "dividend-cc-v1",
    description:
      (typeof playbook.description === "string" && playbook.description) ||
      "Imported via Playbook UI.",
    status: "draft",
  };

  const filename = `${id}.yaml`;
  const full = path.join(DATA_DIR, filename);
  const yamlOut = stringifyYaml(parsed, { lineWidth: 100 });
  await fs.writeFile(full, yamlOut, "utf8");
  const stat = await fs.stat(full);
  return {
    ok: true,
    playbook: readMeta(filename, parsed, yamlOut, stat.mtime),
  };
}

export type ActivateResult =
  | { ok: true; playbook: PlaybookMeta }
  | { ok: false; error: string };

/** Mark one playbook active, demote others, set sleeve cash budget. */
export async function activatePlaybook(
  id: string,
  cashBudgetUsd: number,
): Promise<ActivateResult> {
  if (!Number.isFinite(cashBudgetUsd) || cashBudgetUsd <= 0) {
    return { ok: false, error: "cashBudgetUsd must be a positive number." };
  }

  const target = await getPlaybook(id);
  if (!target) return { ok: false, error: "Playbook not found." };

  const all = await listPlaybooks();
  for (const meta of all) {
    const full = path.join(DATA_DIR, meta.filename);
    const raw = await fs.readFile(full, "utf8");
    const parsed = asRecord(parseYaml(raw));
    const playbook = asRecord(parsed.playbook);
    const sleeve = asRecord(parsed.sleeve);
    const isTarget = meta.id === id;
    parsed.playbook = {
      ...playbook,
      status: isTarget ? "active" : meta.status === "archived" ? "archived" : "draft",
    };
    if (isTarget) {
      parsed.sleeve = {
        ...sleeve,
        cash_budget_usd: cashBudgetUsd,
      };
      if (typeof parsed.mode !== "string") {
        parsed.mode = "paper_dry_run";
      }
      const execution = asRecord(parsed.execution);
      parsed.execution = {
        ...execution,
        auto_paper_orders_enabled: false,
      };
    }
    const yamlOut = stringifyYaml(parsed, { lineWidth: 100 });
    await fs.writeFile(full, yamlOut, "utf8");
  }

  const updated = await getPlaybook(id);
  if (!updated) return { ok: false, error: "Playbook missing after activate." };
  return { ok: true, playbook: updated };
}
