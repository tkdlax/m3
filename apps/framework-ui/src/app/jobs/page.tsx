"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

type JobRow = {
  id: string;
  name: string;
  lastPeriodKey: string;
  status: "ok" | "failed" | "skipped_paused" | "idle" | string;
  duration: string | null;
  source?: "live" | "mock";
};

const statusColor: Record<string, string> = {
  ok: "text-[var(--pb-ok)]",
  failed: "text-[var(--pb-danger)]",
  skipped_paused: "text-[var(--pb-warn)]",
  idle: "text-[var(--pb-muted)]",
};

export default function JobsPage() {
  const [rows, setRows] = useState<JobRow[]>([]);
  const [selected, setSelected] = useState<Record<string, boolean>>({
    startup: true,
    trading_day: true,
  });
  const [force, setForce] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [source, setSource] = useState<"live" | "mock">("mock");
  const [paused, setPaused] = useState(true);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/jobs/status", { cache: "no-store" });
      const data = (await res.json()) as {
        jobs?: JobRow[];
        source?: "live" | "mock";
        tradingPaused?: boolean;
        note?: string;
        error?: string;
      };
      if (!res.ok) {
        setError(data.error ?? `Failed to load jobs (${res.status})`);
        return;
      }
      setRows(data.jobs ?? []);
      setSource(data.source === "live" ? "live" : "mock");
      setPaused(data.tradingPaused !== false);
      setNote(data.note ?? null);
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
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/jobs/dry-run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jobs: ids, force }),
      });
      const data = (await res.json()) as {
        error?: string;
        dryRun?: {
          message?: string;
          detail?: string;
          source?: string;
          paused?: boolean;
          wouldUnpause?: boolean;
          paperAutoEnabled?: boolean;
        };
      };
      if (!res.ok) {
        setError(data.error ?? "Dry-run failed");
        return;
      }
      setNote(
        [
          data.dryRun?.message,
          data.dryRun?.detail,
          data.dryRun?.source === "live" ? "(live agent)" : "(sample adapter)",
          force ? "--force requested in UI (agent may still refuse)" : null,
        ]
          .filter(Boolean)
          .join(" · "),
      );
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Dry-run failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        kicker="Scheduler"
        title="Jobs"
        description={
          source === "live"
            ? "Live scheduler status from the agent. Run stays paused / paper_dry_run — this UI never unpauses or enables paper_auto."
            : "Sample job status until AGENT_API_URL reaches the agent HTTP control plane."
        }
      />

      <div className="pb-rise mb-6 flex flex-wrap items-center gap-4 text-sm text-[var(--pb-muted)]">
        <Badge
          variant="outline"
          className={
            source === "live"
              ? "border-[var(--pb-ok)]/40 text-[var(--pb-ok)]"
              : "border-[var(--pb-warn)]/40 text-[var(--pb-warn)]"
          }
        >
          {source === "live" ? "live agent" : "sample adapter"}
        </Badge>
        <span>
          TRADING_PAUSED:{" "}
          <span className={paused ? "text-[var(--pb-warn)]" : "text-[var(--pb-danger)]"}>
            {paused ? "true" : "false"}
          </span>
        </span>
        {note ? <span className="text-[var(--pb-accent)]">{note}</span> : null}
        <Button
          variant="outline"
          className="ml-auto border-white/15"
          disabled={loading || busy}
          onClick={() => void load()}
        >
          Refresh
        </Button>
      </div>

      {error ? (
        <p className="mb-4 text-sm text-[var(--pb-danger)]">{error}</p>
      ) : null}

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
            ) : (
              rows.map((j) => (
                <tr key={j.id} className="border-b border-white/6">
                  <td className="py-3 pr-3">
                    <input
                      type="checkbox"
                      checked={!!selected[j.id]}
                      onChange={(e) =>
                        setSelected((s) => ({ ...s, [j.id]: e.target.checked }))
                      }
                      aria-label={`Select ${j.name}`}
                      className="size-4 accent-[var(--pb-accent)]"
                    />
                  </td>
                  <td className="pb-mono py-3 pr-3 text-[var(--pb-ink)]">
                    {j.name}
                  </td>
                  <td className="pb-mono py-3 pr-3 text-[var(--pb-muted)]">
                    {j.lastPeriodKey}
                  </td>
                  <td
                    className={`pb-mono py-3 pr-3 ${statusColor[j.status] ?? "text-[var(--pb-muted)]"}`}
                  >
                    {j.status}
                  </td>
                  <td className="pb-mono py-3 text-[var(--pb-muted)]">
                    {j.duration ?? "—"}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="pb-rise pb-rise-delay-2 mt-8 flex flex-wrap items-center gap-4">
        <Button disabled={busy} onClick={() => void runSelected()}>
          Run selected…
        </Button>
        <label className="flex items-center gap-2 text-sm text-[var(--pb-muted)]">
          <input
            type="checkbox"
            checked={force}
            onChange={(e) => setForce(e.target.checked)}
            className="accent-[var(--pb-accent)]"
          />
          --force (agent may still refuse)
        </label>
      </div>
    </div>
  );
}
