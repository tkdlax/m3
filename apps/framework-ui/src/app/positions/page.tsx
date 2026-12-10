import { PageHeader } from "@/components/page-header";
import { positions } from "@/lib/mock-data";
import { pct, usdPrecise } from "@/lib/format";

export default function PositionsPage() {
  return (
    <div>
      <PageHeader
        kicker="Holdings"
        title="Positions"
        description="Account-level sample holdings attributed to the active playbook. No live broker calls from the browser."
      />

      <div className="pb-rise overflow-x-auto">
        <table className="w-full min-w-[720px] border-collapse text-left text-sm">
          <thead>
            <tr className="border-b border-white/10 text-[11px] uppercase tracking-[0.16em] text-[var(--pb-muted)]">
              <th className="py-3 pr-4 font-medium">Symbol</th>
              <th className="py-3 pr-4 font-medium">Qty</th>
              <th className="py-3 pr-4 font-medium">WAC</th>
              <th className="py-3 pr-4 font-medium">Mkt</th>
              <th className="py-3 pr-4 font-medium">Day</th>
              <th className="py-3 pr-4 font-medium">Playbook</th>
              <th className="py-3 pr-4 font-medium">Covered</th>
              <th className="py-3 font-medium">Short calls</th>
            </tr>
          </thead>
          <tbody>
            {positions.map((p) => (
              <tr
                key={p.symbol}
                className="border-b border-white/6 transition-colors hover:bg-white/[0.03]"
              >
                <td className="py-4 pr-4">
                  <span className="pb-mono text-base font-medium text-[var(--pb-ink)]">
                    {p.symbol}
                  </span>
                </td>
                <td className="pb-mono py-4 pr-4 text-[var(--pb-ink)]">
                  {p.qty}
                </td>
                <td className="pb-mono py-4 pr-4 text-[var(--pb-muted)]">
                  {usdPrecise(p.wac)}
                </td>
                <td className="pb-mono py-4 pr-4 text-[var(--pb-ink)]">
                  {usdPrecise(p.mkt)}
                </td>
                <td
                  className={`pb-mono py-4 pr-4 ${
                    p.dayChangePct >= 0
                      ? "text-[var(--pb-ok)]"
                      : "text-[var(--pb-danger)]"
                  }`}
                >
                  {pct(p.dayChangePct)}
                </td>
                <td className="py-4 pr-4 text-[var(--pb-muted)]">
                  {p.playbookName}
                </td>
                <td className="pb-mono py-4 pr-4">{p.coveredLots}</td>
                <td className="pb-mono py-4 text-[var(--pb-muted)]">
                  {p.shortCalls ?? "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
