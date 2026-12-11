import Link from "next/link";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { getAlpacaStatus } from "@/lib/agent/client";
import { integrations as staticIntegrations } from "@/lib/mock-data";

export default async function IntegrationsPage() {
  const alpaca = await getAlpacaStatus();
  const items = [
    {
      id: alpaca.id,
      name: alpaca.name,
      configured: alpaca.configured,
      detail: alpaca.detail,
      verify: `verify-paper: ${alpaca.verifyPaper.toUpperCase()} · ${alpaca.verifyDetail}`,
      source: alpaca.source,
    },
    ...staticIntegrations
      .filter((i) => i.id !== "alpaca")
      .map((i) => ({ ...i, source: "mock" as const })),
  ];

  return (
    <div>
      <PageHeader
        kicker="Secrets status"
        title="Integrations"
        description="Presence and verify flags only. Secret values are never shown, stored in the browser, or returned by the API."
        actions={
          <Button
            variant="outline"
            className="border-white/15 bg-white/5"
            render={<Link href="/setup" />}
          >
            Setup flow
          </Button>
        }
      />

      <ul className="pb-rise divide-y divide-white/8 border-y border-white/8">
        {items.map((item) => (
          <li
            key={item.id}
            className="flex flex-col gap-2 py-5 sm:flex-row sm:items-center sm:justify-between"
          >
            <div>
              <h2 className="pb-display text-lg text-[var(--pb-ink)]">
                {item.name}
              </h2>
              <p className="mt-1 text-sm text-[var(--pb-muted)]">{item.detail}</p>
              {"verify" in item && item.verify ? (
                <p className="mt-1 pb-mono text-xs text-[var(--pb-ok)]">
                  {item.verify}
                </p>
              ) : null}
              <p className="mt-1 pb-mono text-[10px] uppercase tracking-[0.14em] text-[var(--pb-muted)]">
                {item.source}
              </p>
            </div>
            <span
              className={`inline-flex w-fit items-center gap-2 rounded-md border px-2.5 py-1 text-xs uppercase tracking-[0.14em] ${
                item.configured
                  ? "border-[var(--pb-ok)]/30 text-[var(--pb-ok)]"
                  : "border-white/15 text-[var(--pb-muted)]"
              }`}
            >
              <span
                className={`size-1.5 rounded-full ${
                  item.configured
                    ? "bg-[var(--pb-ok)]"
                    : "bg-[var(--pb-muted)]"
                }`}
              />
              {item.configured ? "configured" : "not configured"}
            </span>
          </li>
        ))}
      </ul>

      <p className="mt-8 max-w-2xl text-sm leading-relaxed text-[var(--pb-muted)]">
        Rotate credentials on the host (TrueNAS/.env or vault mount). Set{" "}
        <span className="pb-mono">AGENT_API_URL</span> on this UI to reach the
        TrueNAS control plane for live verify; otherwise the sample adapter is
        used.
      </p>
    </div>
  );
}
