"use client";

import { useState } from "react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { approvals as seed } from "@/lib/mock-data";
import type { Approval } from "@/lib/mock-data";

export default function ApprovalsPage() {
  const [rows, setRows] = useState<Approval[]>(seed);
  const [filter, setFilter] = useState<
    "pending" | "approved" | "rejected" | "all"
  >("pending");
  const [selected, setSelected] = useState<string | null>(
    seed.find((a) => a.status === "pending")?.id ?? null,
  );

  const visible =
    filter === "all" ? rows : rows.filter((r) => r.status === filter);
  const detail = rows.find((r) => r.id === selected) ?? null;

  function act(id: string, status: "approved" | "rejected") {
    setRows((prev) =>
      prev.map((r) => (r.id === id ? { ...r, status } : r)),
    );
  }

  return (
    <div>
      <PageHeader
        kicker="Exception queue"
        title="Approvals"
        description="Sample queue for layout. Live approve/reject is via MCP approvals_* or dividend-agent approvals CLI (--no-submit). External LLM proposals enter through proposals_submit. UI never submits paper orders."
      />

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
          {visible.length === 0 ? (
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
                Proposed action JSON · snapshot · hard-block check:{" "}
                <span
                  className={
                    detail.hardBlock === "fail"
                      ? "text-[var(--pb-danger)]"
                      : "text-[var(--pb-ok)]"
                  }
                >
                  {detail.hardBlock.toUpperCase()}
                </span>
              </p>
              <div className="mt-6 flex flex-wrap gap-2">
                <Button
                  disabled={
                    detail.status !== "pending" || detail.hardBlock === "fail"
                  }
                  onClick={() => act(detail.id, "approved")}
                >
                  Approve
                </Button>
                <Button
                  variant="outline"
                  className="border-white/15"
                  disabled={detail.status !== "pending"}
                  onClick={() => act(detail.id, "rejected")}
                >
                  Reject
                </Button>
              </div>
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
