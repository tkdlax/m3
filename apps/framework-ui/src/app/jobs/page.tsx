"use client";

import { useState } from "react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { jobs as seed } from "@/lib/mock-data";
import type { JobRow } from "@/lib/mock-data";

const statusColor: Record<JobRow["status"], string> = {
  ok: "text-[var(--pb-ok)]",
  failed: "text-[var(--pb-danger)]",
  skipped_paused: "text-[var(--pb-warn)]",
  idle: "text-[var(--pb-muted)]",
};

export default function JobsPage() {
  const [rows, setRows] = useState(seed);
  const [selected, setSelected] = useState<Record<string, boolean>>({
    startup: true,
    trading_day: true,
  });
  const [force, setForce] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  function runSelected() {
    const ids = Object.entries(selected)
      .filter(([, on]) => on)
      .map(([id]) => id);
    if (ids.length === 0) {
      setNote("Select at least one job.");
      return;
    }
    setRows((prev) =>
      prev.map((j) =>
        ids.includes(j.id)
          ? {
              ...j,
              status: j.id === "monthly" && !force ? "failed" : "ok",
              duration: "6s",
              lastPeriodKey:
                j.id === "monthly"
                  ? "2026-12"
                  : new Date().toISOString().slice(0, 10),
            }
          : j,
      ),
    );
    setNote(
      `Simulated scheduler run: ${ids.join(", ")}${force ? " (--force)" : ""}. No agent process invoked.`,
    );
  }

  return (
    <div>
      <PageHeader
        kicker="Scheduler"
        title="Jobs"
        description="Sample job status for the paper agent. Run actions here are simulated for the wireframe."
      />

      <div className="pb-rise mb-6 flex flex-wrap items-center gap-4 text-sm text-[var(--pb-muted)]">
        <span>
          Worker lock:{" "}
          <span className="text-[var(--pb-ok)]">free</span>
        </span>
        <span>Last: trading_day skipped_paused · monthly failed</span>
      </div>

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
            {rows.map((j) => (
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
                <td className={`pb-mono py-3 pr-3 ${statusColor[j.status]}`}>
                  {j.status}
                </td>
                <td className="pb-mono py-3 text-[var(--pb-muted)]">
                  {j.duration ?? "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="pb-rise pb-rise-delay-2 mt-8 flex flex-wrap items-center gap-4">
        <Button onClick={runSelected}>Run selected…</Button>
        <label className="flex items-center gap-2 text-sm text-[var(--pb-muted)]">
          <input
            type="checkbox"
            checked={force}
            onChange={(e) => setForce(e.target.checked)}
            className="accent-[var(--pb-accent)]"
          />
          --force (confirm required in real ops)
        </label>
      </div>
      {note ? (
        <p className="mt-4 text-sm text-[var(--pb-accent)]">{note}</p>
      ) : null}
    </div>
  );
}
