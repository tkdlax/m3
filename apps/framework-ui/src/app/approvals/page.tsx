"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

type ApprovalRow = {
  id: string;
  type: string;
  symbol: string;
  expires: string;
  playbookId: string;
  reason: string;
  status: string;
  hardBlock: "pass" | "fail" | string;
  source?: "live" | "mock";
};

export default function ApprovalsPage() {
  const [rows, setRows] = useState<ApprovalRow[]>([]);
  const [filter, setFilter] = useState<
    "pending" | "approved" | "rejected" | "all"
  >("pending");
  const [selected, setSelected] = useState<string | null>(null);
  const [source, setSource] = useState<"live" | "mock">("mock");
  const [note, setNote] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (status: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(
        `/api/approvals?status=${encodeURIComponent(status)}`,
        { cache: "no-store" },
      );
      const data = (await res.json()) as {
        approvals?: ApprovalRow[];
        source?: "live" | "mock";
        note?: string;
        error?: string;
      };
      if (!res.ok) {
        setError(data.error ?? `Failed to load approvals (${res.status})`);
        setRows([]);
        return;
      }
      const next = data.approvals ?? [];
      setRows(next);
      setSource(data.source === "live" ? "live" : "mock");
      setNote(data.note ?? null);
      setSelected((prev) => {
        if (prev && next.some((r) => r.id === prev)) return prev;
        return next.find((r) => r.status === "pending")?.id ?? next[0]?.id ?? null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load approvals");
      setRows([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(filter);
  }, [filter, load]);

  const visible = rows;
  const detail = rows.find((r) => r.id === selected) ?? null;

  async function act(id: string, action: "approve" | "reject") {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`/api/approvals/${encodeURIComponent(id)}/${action}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      const data = (await res.json()) as { error?: string };
      if (!res.ok) {
        setError(data.error ?? `${action} failed`);
        return;
      }
      await load(filter);
    } catch (err) {
      setError(err instanceof Error ? err.message : `${action} failed`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        kicker="Exception queue"
        title="Approvals"
        description={
          source === "live"
            ? "Live queue from the agent control plane. Approve/reject is always --no-submit; the UI never submits paper orders."
            : "Sample queue until AGENT_API_URL reaches the agent HTTP control plane. Live approve/reject is via that bridge or MCP/CLI (--no-submit)."
        }
      />

      <div className="pb-rise mb-4 flex flex-wrap items-center gap-3 text-xs text-[var(--pb-muted)]">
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
        {note ? <span>{note}</span> : null}
      </div>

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
              ? ` (${rows.filter((a) => a.status === "pending").length})`
              : ""}
          </button>
        ))}
        <Button
          variant="outline"
          className="ml-auto border-white/15"
          disabled={loading || busy}
          onClick={() => void load(filter)}
        >
          Refresh
        </Button>
      </div>

      {error ? (
        <p className="mb-4 text-sm text-[var(--pb-danger)]">{error}</p>
      ) : null}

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
                    <p className="pb-mono text-sm text-[var(--pb-accent)]">
                      {a.id}
                    </p>
                    <p className="mt-1 text-sm text-[var(--pb-ink)]">
                      {a.type} · {a.symbol}
                    </p>
                    <p className="mt-1 text-xs text-[var(--pb-muted)]">
                      {a.reason}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 text-xs text-[var(--pb-muted)]">
                    <span>Expires {a.expires || "—"}</span>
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
              <h2 className="pb-display mt-2 text-2xl text-[var(--pb-ink)]">
                {detail.id}
              </h2>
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
              <p className="mt-4 text-sm leading-relaxed text-[var(--pb-muted)]">
                Proposed action · snapshot · hard-block check:{" "}
                <span
                  className={
                    detail.hardBlock === "fail"
                      ? "text-[var(--pb-danger)]"
                      : "text-[var(--pb-ok)]"
                  }
                >
                  {String(detail.hardBlock).toUpperCase()}
                </span>
              </p>
              <div className="mt-6 flex flex-wrap gap-2">
                <Button
                  disabled={
                    busy ||
                    detail.status !== "pending" ||
                    detail.hardBlock === "fail" ||
                    source !== "live"
                  }
                  onClick={() => void act(detail.id, "approve")}
                >
                  Approve
                </Button>
                <Button
                  variant="outline"
                  className="border-white/15"
                  disabled={busy || detail.status !== "pending" || source !== "live"}
                  onClick={() => void act(detail.id, "reject")}
                >
                  Reject
                </Button>
              </div>
              {source !== "live" ? (
                <p className="mt-3 text-xs text-[var(--pb-warn)]">
                  Connect AGENT_API_URL to approve/reject for real (always
                  --no-submit).
                </p>
              ) : null}
              {detail.hardBlock === "fail" ? (
                <p className="mt-3 text-xs text-[var(--pb-danger)]">
                  Hard-block FAIL cannot be overridden from the UI.
                </p>
              ) : null}
            </>
          ) : (
            <p className="text-sm text-[var(--pb-muted)]">
              Select an approval to inspect.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
