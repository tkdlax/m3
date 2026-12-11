"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import type { LiveJobRow } from "@/lib/agent/types";

const statusColor: Record<string, string> = {
  ok: "text-[var(--pb-ok)]",
  failed: "text-[var(--pb-danger)]",
  skipped_paused: "text-[var(--pb-warn)]",
  idle: "text-[var(--pb-muted)]",
};

export default function JobsPage() {
  const [rows, setRows] = useState<LiveJobRow[]>([]);
  const [source, setSource] = useState<"live" | "mock">("mock");
  const [tradingPaused, setTradingPaused] = useState(true);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<Record<string, boolean>>({
    startup: true,
    trading_day: true,
  });
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/jobs", { cache: "no-store" });
      const json = (await res.json()) as {
        jobs?: LiveJobRow[];
        source?: "live" | "mock";
        tradingPaused?: boolean;
        error?: string;
      };
      if (!res.ok) {
        setError(json.error ?? `Failed to load (${res.status})`);
        return;
      }
      setRows(json.jobs ?? []);
      setSource(json.source ?? "mock");
      setTradingPaused(json.tradingPaused !== false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load jobs");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function runSelected() {
    const ids = Object.entries(selected)
      .filter(([, on]) => on)
      .map(([id]) => id);
    if (ids.length === 0) {
      setNote("Select at least one job.");
      return;
    }
    setRunning(true);
    setNote(null);
    setError(null);
    try {
      const res = await fetch("/api/jobs/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jobs: ids, force: false }),
      });
      const json = (await res.json()) as {
        result?: { message?: string; detail?: string; source?: string };
        error?: string;
      };
      if (!res.ok) {
        setError(json.error ?? "Job run failed");
        return;
      }
      setNote(
        json.result?.message ??
          `Requested ${ids.join(", ")} (TRADING_PAUSED stays ON).`,
      );
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed");
    } finally {
      setRunning(false);
    }
  }

  const knownIds = Array.from(
    new Set([...rows.map((r) => r.id), "startup", "trading_day", "monthly"]),
  );

  return (
    <div>
      <PageHeader
        kicker="Scheduler"
        title="Jobs"
        description={
          source === "live"
            ? "Live job keys from dividend-agent. Run always forces TRADING_PAUSED."
            : "Sample job status — set AGENT_API_URL for live scheduler runs."
        }
      />

      <div className="pb-rise mb-6 flex flex-wrap items-center gap-4 text-sm text-[var(--pb-muted)]">
        <span>
          Source:{" "}
          <span className={source === "live" ? "text-[var(--pb-ok)]" : "text-[var(--pb-warn)]"}>
            {source}
          </span>
        </span>
        <span>
          Kill switch:{" "}
          <span className={tradingPaused ? "text-[var(--pb-ok)]" : "text-[var(--pb-danger)]"}>
            {tradingPaused ? "PAUSED" : "UNPAUSED"}
          </span>
        </span>
        <Button variant="outline" className="border-white/15 h-8 px-3 text-xs" onClick={() => void load()}>
          Refresh
        </Button>
      </div>

      {error ? <p className="mb-4 text-sm text-[var(--pb-danger)]">{error}</p> : null}
      {note ? <p className="mb-4 text-sm text-[var(--pb-ok)]">{note}</p> : null}

      <div className="pb-rise pb-rise-delay-1 overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead>
            <tr className="border-b border-white/10 text-[11px] uppercase tracking-[0.16em] text-[var(--pb-muted)]">
              <th className="py-3 pr-3 font-medium">Run</th>
              <th className="py-3 pr-3 font-medium">Job</th>
              <th className="py-3 pr-3 font-medium">Last period</th>
              <th className="py-3 pr-3 font-medium">Status</th>
              <th className="py-3 font-medium">Duration</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={5} className="py-8 text-[var(--pb-muted)]">
                  Loading…
                </td>
              </tr>
            ) : rows.length === 0 ? (
              <tr>
                <td colSpan={5} className="py-8 text-[var(--pb-muted)]">
                  No job keys yet. Run startup / trading_day below.
                </td>
              </tr>
            ) : (
              rows.map((j) => (
                <tr key={`${j.id}-${j.lastPeriodKey}`} className="border-b border-white/6">
                  <td className="py-3 pr-3">
                    <input
                      type="checkbox"
                      checked={Boolean(selected[j.id])}
                      onChange={(e) =>
                        setSelected((prev) => ({ ...prev, [j.id]: e.target.checked }))
                      }
                    />
                  </td>
                  <td className="py-3 pr-3 pb-mono">{j.name}</td>
                  <td className="py-3 pr-3 pb-mono text-[var(--pb-muted)]">{j.lastPeriodKey}</td>
                  <td className={`py-3 pr-3 ${statusColor[j.status] ?? ""}`}>{j.status}</td>
                  <td className="py-3 text-[var(--pb-muted)]">{j.duration ?? "—"}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="pb-rise pb-rise-delay-2 mt-6 flex flex-wrap items-center gap-3">
        {knownIds.map((id) => (
          <label key={id} className="flex items-center gap-2 text-xs text-[var(--pb-muted)]">
            <input
              type="checkbox"
              checked={Boolean(selected[id])}
              onChange={(e) =>
                setSelected((prev) => ({ ...prev, [id]: e.target.checked }))
              }
            />
            {id}
          </label>
        ))}
        <Button disabled={running || source !== "live"} onClick={() => void runSelected()}>
          {running ? "Running…" : "Run selected (paused)"}
        </Button>
        {source !== "live" ? (
          <span className="text-xs text-[var(--pb-warn)]">
            Live run requires AGENT_API_URL → TrueNAS :8787
          </span>
        ) : null}
      </div>
    </div>
  );
}
