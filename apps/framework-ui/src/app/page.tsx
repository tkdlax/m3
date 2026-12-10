import Link from "next/link";
import { PageHeader } from "@/components/page-header";
import { EquitySpark } from "@/components/equity-spark";
import { Button } from "@/components/ui/button";
import { account, attention, approvals, jobs } from "@/lib/mock-data";
import { pct, signedUsd, usd } from "@/lib/format";

export default function OverviewPage() {
  const pending = approvals.filter((a) => a.status === "pending").length;
  const failedJobs = jobs.filter((j) => j.status === "failed").length;

  return (
    <div>
      <PageHeader
        kicker="Portfolio"
        title="Overview"
        description="Paper account pulse for the active playbook — sample data for the v0 wireframe."
        actions={
          <>
            <Button
              render={<Link href="/playbooks" />}
              variant="outline"
              className="border-white/15 bg-white/5"
            >
              Browse playbooks
            </Button>
            <Button render={<Link href="/approvals" />}>
              Review approvals
            </Button>
          </>
        }
      />

      <section className="pb-rise grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          { label: "Equity", value: usd(account.equity) },
          { label: "Cash", value: usd(account.cash) },
          { label: "Buying power", value: usd(account.buyingPower) },
          {
            label: "Day P&L",
            value: `${signedUsd(account.dayPnl)} (${pct(account.dayPnlPct)})`,
            accent: account.dayPnl >= 0,
          },
        ].map((m) => (
          <div
            key={m.label}
            className="border-b border-white/10 pb-3 pt-1 sm:border-b-0 sm:border-l sm:border-white/10 sm:pb-0 sm:pl-5 sm:first:border-l-0 sm:first:pl-0"
          >
            <p className="pb-kicker">{m.label}</p>
            <p
              className={`pb-mono mt-2 text-2xl font-medium tracking-tight ${
                m.accent === undefined
                  ? "text-[var(--pb-ink)]"
                  : m.accent
                    ? "text-[var(--pb-ok)]"
                    : "text-[var(--pb-danger)]"
              }`}
            >
              {m.value}
            </p>
          </div>
        ))}
      </section>

      <section className="pb-rise pb-rise-delay-1 mt-10 grid gap-8 lg:grid-cols-[1.4fr_1fr]">
        <div>
          <div className="mb-3 flex items-end justify-between gap-3">
            <div>
              <p className="pb-kicker">Equity · 7 sessions</p>
              <p className="pb-display mt-1 text-xl text-[var(--pb-ink)]">
                Sample performance
              </p>
            </div>
            <p className="text-xs text-[var(--pb-muted)]">
              Last reconcile {account.lastReconcile} · verify-paper{" "}
              <span className="text-[var(--pb-ok)]">OK</span>
            </p>
          </div>
          <EquitySpark className="h-40 w-full" />
        </div>

        <div>
          <p className="pb-kicker mb-3">Needs attention</p>
          <ul className="space-y-3">
            {attention.map((item) => (
              <li
                key={item.text}
                className="flex items-start gap-3 border-l-2 border-[var(--pb-accent)]/40 pl-3"
              >
                <span
                  className={`mt-1 size-1.5 shrink-0 rounded-full ${
                    item.tone === "danger"
                      ? "bg-[var(--pb-danger)]"
                      : item.tone === "warn"
                        ? "bg-[var(--pb-warn)]"
                        : "bg-[var(--pb-muted)]"
                  }`}
                />
                <span className="text-sm text-[var(--pb-ink)]">{item.text}</span>
              </li>
            ))}
          </ul>
          <div className="mt-6 flex flex-wrap gap-4 text-sm text-[var(--pb-muted)]">
            <Link href="/approvals" className="hover:text-[var(--pb-accent)]">
              {pending} approvals →
            </Link>
            <Link href="/jobs" className="hover:text-[var(--pb-accent)]">
              {failedJobs} failed jobs →
            </Link>
            <Link
              href={`/playbooks/${account.activePlaybookId}`}
              className="hover:text-[var(--pb-accent)]"
            >
              Active playbook →
            </Link>
          </div>
        </div>
      </section>

      <section className="pb-rise pb-rise-delay-2 mt-12 border-t border-white/8 pt-8">
        <p className="pb-kicker">Active sleeve</p>
        <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-baseline sm:justify-between">
          <h2 className="pb-display text-2xl text-[var(--pb-ink)]">
            {account.activePlaybookName}
          </h2>
          <p className="pb-mono text-sm text-[var(--pb-muted)]">
            Budget cash $25,000 · Used $18,420 · Reserved $1,200
          </p>
        </div>
        <p className="mt-2 max-w-xl text-sm text-[var(--pb-muted)]">
          v0 shows one sleeve mapped to the seeded dividend covered-call
          playbook. Multi-sleeve capital accounting stays out of scope.
        </p>
      </section>
    </div>
  );
}
