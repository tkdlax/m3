import Link from "next/link";
import { connection } from "next/server";
import { notFound } from "next/navigation";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { getPlaybook } from "@/lib/playbooks";

export default async function PlaybookDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  await connection();
  const { id } = await params;
  const playbook = await getPlaybook(id);
  if (!playbook) notFound();

  const strategy = (playbook.parsed.strategy ?? {}) as Record<string, unknown>;
  const covered = (strategy.covered_calls ?? {}) as Record<string, unknown>;
  const execution = (playbook.parsed.execution ?? {}) as Record<
    string,
    unknown
  >;

  return (
    <div>
      <PageHeader
        kicker="Playbook detail"
        title={playbook.name}
        description={playbook.description}
        actions={
          <>
            <Button
              variant="outline"
              className="border-white/15 bg-white/5"
              render={<Link href="/playbooks" />}
            >
              All playbooks
            </Button>
            <Button render={<Link href="/playbooks/import" />}>
              Import another
            </Button>
          </>
        }
      />

      <div className="pb-rise flex flex-wrap gap-2">
        <Badge
          variant="outline"
          className="border-[var(--pb-accent)]/40 text-[var(--pb-accent)]"
        >
          {playbook.status}
        </Badge>
        <Badge variant="outline" className="border-white/20 text-[var(--pb-muted)]">
          {playbook.engine}
        </Badge>
        <Badge variant="outline" className="border-white/20 text-[var(--pb-muted)]">
          {playbook.mode}
        </Badge>
      </div>

      <section className="pb-rise pb-rise-delay-1 mt-8 grid gap-8 lg:grid-cols-2">
        <div>
          <p className="pb-kicker mb-4">Screening</p>
          <dl className="space-y-3 text-sm">
            <Row
              label="Yield band"
              value={`${String(strategy.dividend_yield_target_min ?? "—")} – ${String(strategy.dividend_yield_target_max ?? "—")}`}
            />
            <Row
              label="High-yield review"
              value={String(strategy.unusually_high_yield_review_at ?? "—")}
            />
            <Row
              label="Require 10-K"
              value={String(strategy.require_latest_10k ?? "—")}
            />
          </dl>
        </div>
        <div>
          <p className="pb-kicker mb-4">Covered calls</p>
          <dl className="space-y-3 text-sm">
            <Row
              label="Target DTE"
              value={String(covered.target_days_to_expiry ?? "—")}
            />
            <Row
              label="Min PoP"
              value={String(covered.chance_of_profit_min ?? "—")}
            />
            <Row
              label="Strike floor"
              value={String(covered.strike_floor ?? "—")}
            />
          </dl>
        </div>
      </section>

      <section className="pb-rise pb-rise-delay-2 mt-10">
        <p className="pb-kicker mb-4">Execution / §21</p>
        <div className="flex flex-wrap gap-2">
          {[
            "max_position_pct",
            "min_position_notional_usd",
            "max_portfolio_order_notional_usd",
            "min_cash_reserve_usd",
            "min_option_bid_usd_per_share",
            "max_option_bid_ask_spread_pct",
            "min_option_open_interest",
            "max_new_stock_order_notional_usd",
          ].map((key) => {
            const val = execution[key];
            const isNull = val === null || val === undefined;
            return (
              <span
                key={key}
                className={`rounded-md border px-2.5 py-1 pb-mono text-xs ${
                  isNull
                    ? "border-[var(--pb-danger)]/40 bg-[var(--pb-danger)]/10 text-[var(--pb-danger)]"
                    : "border-white/15 text-[var(--pb-muted)]"
                }`}
              >
                {key}: {isNull ? "null" : String(val)}
              </span>
            );
          })}
        </div>
        <p className="mt-3 text-xs text-[var(--pb-muted)]">
          Null §21 limits block auto-submit. Wireframe shows values from YAML
          only — validation against the Python CLI is a later hook.
        </p>
      </section>

      <section className="pb-rise pb-rise-delay-3 mt-10">
        <div className="mb-3 flex items-center justify-between gap-3">
          <p className="pb-kicker">YAML source</p>
          <span className="pb-mono text-xs text-[var(--pb-muted)]">
            {playbook.filename}
          </span>
        </div>
        <pre className="max-h-[28rem] overflow-auto rounded-xl border border-white/10 bg-black/40 p-4 pb-mono text-xs leading-relaxed text-[var(--pb-ink)]">
          {playbook.yaml}
        </pre>
      </section>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-white/6 pb-2">
      <dt className="text-[var(--pb-muted)]">{label}</dt>
      <dd className="pb-mono text-[var(--pb-ink)]">{value}</dd>
    </div>
  );
}
