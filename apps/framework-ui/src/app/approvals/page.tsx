"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import type { LiveApproval } from "@/lib/agent/types";

export default function ApprovalsPage() {
  const [rows, setRows] = useState<LiveApproval[]>([]);
  const [source, setSource] = useState<"live" | "mock">("mock");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [filter, setFilter] = useState<
    "pending" | "approved" | "rejected" | "all"
  >("pending");
  const [selected, setSelected] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`/api/approvals?status=${filter}`, {
        cache: "no-store",
      });
      const json = (await res.json()) as {
        approvals?: LiveApproval[];
        source?: "live" | "mock";
        error?: string;
      };
      if (!res.ok) {
        setError(json.error ?? `Failed to load (${res.status})`);
        setRows([]);
        return;
      }
      const next = json.approvals ?? [];
      setRows(next);
      setSource(json.source ?? "mock");
      setSelected((prev) =>
        prev && next.some((a) => a.id === prev)
          ? prev
          : (next.find((a) => a.status === "pending")?.id ?? next[0]?.id ?? null),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load approvals");
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    void load();
  }, [load]);

  const visible = rows;
  const detail = rows.find((r) => r.id === selected) ?? null;

  async function act(id: string, decision: "approved" | "rejected") {
    setBusy(id);
    setError(null);
    try {
      const res = await fetch(
        `/api/approvals/${encodeURIComponent(id)}/${decision === "approved" ? "approve" : "reject"}`,
        { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" },
      );
      const json = (await res.json()) as { error?: string; source?: string };
      if (!res.ok) {
        setError(
          json.error ??
            "Agent approve/reject failed. Set AGENT_API_URL to the TrueNAS bridge.",
        );
        return;
      }
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div>
      <PageHeader
        kicker="Exception queue"
        title="Approvals"
        description={
          source === "live"
            ? "Live queue from dividend-agent. Approve/reject never submits paper orders."
            : "Sample queue (AGENT_API_URL unset or bridge unreachable). MCP/CLI approvals still work."
        }
      />

      <div className="pb-rise mb-4 flex flex-wrap items-center gap-3 text-xs text-[var(--pb-muted)]">
        <span>
          Source:{" "}
          <span className={source === "live" ? "text-[var(--pb-ok)]" : "text-[var(--pb-warn)]"}>
            {source}
          </span>
        </span>
        <Button variant="outline" className="border-white/15 h-8 px-3 text-xs" onClick={() => void load()}>
          Refresh
        </Button>
      </div>

      {error ? (
        <p className="pb-rise mb-4 text-sm text-[var(--pb-danger)]">{error}</p>
      ) : null}

      <div className="pb-rise mb-6 flex flex-wrap gap-2">
        {(["pending", "approved", "rejected", "all"] as const).map((f) => (
          <button
            key={f}
            type="button"
            onClick={() => setFilter(f)}
            className={`rounded-md px-3 py-1.5 text-xs uppercase tracking-[0.14em] transition-colors ${
              filter === f
                ? "bg-[var(--pb-accent)] text-[var(--pb-void)]"
                : "bg-white/5 text-[var(--pb-muted)] hover:text-[var(--pb-ink)]"
            }`}
          >
            {f}
            {f === "pending"
              ? ` (${rows.filter((r) => r.status === "pending").length})`
              : ""}
          </button>
        ))}
      </div>

      <div className="pb-rise pb-rise-delay-1 grid gap-8 lg:grid-cols-[1.1fr_0.9fr]">
        <ul className="divide-y divide-white/8 border-y border-white/8">
          {loading ? (
            <li className="py-10 text-sm text-[var(--pb-muted)]">Loading…</li>
          ) : visible.length === 0 ? (
            <li className="py-10 text-sm text-[var(--pb-muted)]">
              No approvals in this filter.
            </li>
          ) : (
            visible.map((a) => (
              <li key={a.id}>
                <button
                  type="button"
                  onClick={() => setSelected(a.id)}
                  className={`flex w-full flex-col gap-1 py-4 text-left transition-colors hover:bg-white/[0.03] sm:flex-row sm:items-center sm:justify-between ${
                    selected === a.id ? "bg-white/[0.04]" : ""
                  }`}
                >
                  <div>
                    <p className="pb-mono text-sm text-[var(--pb-accent)]">{a.id}</p>
                    <p className="mt-1 text-sm text-[var(--pb-ink)]">
                      {a.type} · {a.symbol}
                    </p>
                    <p className="mt-1 text-xs text-[var(--pb-muted)]">{a.reason}</p>
                  </div>
                  <div className="flex items-center gap-2 text-xs text-[var(--pb-muted)]">
                    <span>Expires {a.expires}</span>
                    <Badge
                      variant="outline"
                      className={
                        a.hardBlock === "fail"
                          ? "border-[var(--pb-danger)]/40 text-[var(--pb-danger)]"
                          : "border-[var(--pb-ok)]/40 text-[var(--pb-ok)]"
                      }
                    >
                      hard-block {a.hardBlock}
                    </Badge>
                  </div>
                </button>
              </li>
            ))
          )}
        </ul>

        <div className="pb-panel p-5">
          {detail ? (
            <>
              <p className="pb-kicker">Detail</p>
              <h2 className="pb-display mt-2 text-2xl text-[var(--pb-ink)]">{detail.id}</h2>
              <dl className="mt-4 space-y-2 text-sm">
                <div className="flex justify-between gap-3">
                  <dt className="text-[var(--pb-muted)]">Type</dt>
                  <dd className="pb-mono">{detail.type}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-[var(--pb-muted)]">Symbol</dt>
                  <dd className="pb-mono">{detail.symbol}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-[var(--pb-muted)]">Status</dt>
                  <dd className="pb-mono">{detail.status}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-[var(--pb-muted)]">Playbook</dt>
                  <dd className="pb-mono">{detail.playbookId}</dd>
                </div>
              </dl>
              <div className="mt-6 flex flex-wrap gap-2">
                <Button
                  disabled={
                    detail.status !== "pending" ||
                    detail.hardBlock === "fail" ||
                    busy === detail.id ||
                    source !== "live"
                  }
                  onClick={() => void act(detail.id, "approved")}
                >
                  {busy === detail.id ? "Working…" : "Approve"}
                </Button>
                <Button
                  variant="outline"
                  className="border-white/15"
                  disabled={
                    detail.status !== "pending" ||
                    busy === detail.id ||
                    source !== "live"
                  }
                  onClick={() => void act(detail.id, "rejected")}
                >
                  Reject
                </Button>
              </div>
              {source !== "live" ? (
                <p className="mt-3 text-xs text-[var(--pb-warn)]">
                  Connect AGENT_API_URL to enable live approve/reject (or use MCP approvals_*).
                </p>
              ) : null}
              {detail.hardBlock === "fail" ? (
                <p className="mt-3 text-xs text-[var(--pb-danger)]">
                  Hard-block FAIL cannot be overridden from the UI.
                </p>
              ) : null}
            </>
          ) : (
            <p className="text-sm text-[var(--pb-muted)]">Select an approval to inspect.</p>
          )}
        </div>
      </div>
    </div>
  );
}
