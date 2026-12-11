"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, useTransition } from "react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import type { OnboardingState } from "@/lib/agent/types";
import { usd, usdPrecise } from "@/lib/format";

type PlaybookOption = {
  id: string;
  name: string;
  status: string;
  budgetLabel: string;
};

const STEP_ORDER = [
  "connectAlpaca",
  "portfolio",
  "activatePlaybook",
  "dryRun",
] as const;

const STEP_LABEL: Record<(typeof STEP_ORDER)[number], string> = {
  connectAlpaca: "Connect Alpaca",
  portfolio: "Portfolio",
  activatePlaybook: "Activate playbook",
  dryRun: "Start dry-run",
};

export default function SetupPage() {
  const [state, setState] = useState<OnboardingState | null>(null);
  const [playbooks, setPlaybooks] = useState<PlaybookOption[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [budget, setBudget] = useState("10000");
  const [selectedId, setSelectedId] = useState("dividend-covered-call");
  const [pending, startTransition] = useTransition();

  const refresh = useCallback(async () => {
    const [onboardingRes, playbooksRes] = await Promise.all([
      fetch("/api/onboarding", { cache: "no-store" }),
      fetch("/api/playbooks", { cache: "no-store" }),
    ]);
    if (!onboardingRes.ok) {
      throw new Error("Could not load onboarding state.");
    }
    const onboarding = (await onboardingRes.json()) as OnboardingState;
    setState(onboarding);
    if (onboarding.cashBudgetUsd) {
      setBudget(String(onboarding.cashBudgetUsd));
    } else {
      setBudget(String(onboarding.targetBudgetUsd));
    }
    if (onboarding.activePlaybookId) {
      setSelectedId(onboarding.activePlaybookId);
    }
    if (playbooksRes.ok) {
      const data = (await playbooksRes.json()) as {
        playbooks: PlaybookOption[];
      };
      setPlaybooks(data.playbooks);
      if (
        !onboarding.activePlaybookId &&
        data.playbooks.some((p) => p.id === "dividend-covered-call")
      ) {
        setSelectedId("dividend-covered-call");
      } else if (!onboarding.activePlaybookId && data.playbooks[0]) {
        setSelectedId(data.playbooks[0].id);
      }
    }
  }, []);

  useEffect(() => {
    startTransition(async () => {
      try {
        await refresh();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Load failed.");
      }
    });
  }, [refresh]);

  function activate() {
    setError(null);
    setNotice(null);
    const cashBudgetUsd = Number(budget);
    if (!Number.isFinite(cashBudgetUsd) || cashBudgetUsd <= 0) {
      setError("Enter a positive budget in USD.");
      return;
    }
    startTransition(async () => {
      try {
        const res = await fetch(`/api/playbooks/${selectedId}/activate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ cashBudgetUsd }),
        });
        const raw = await res.text();
        let data: { error?: string; activation?: { message?: string } } = {};
        try {
          data = raw ? (JSON.parse(raw) as typeof data) : {};
        } catch {
          setError(
            res.ok
              ? "Activate returned a non-JSON response."
              : `Activate failed (HTTP ${res.status}).`,
          );
          return;
        }
        if (!res.ok) {
          setError(data.error ?? `Activate failed (HTTP ${res.status}).`);
          return;
        }
        setNotice(data.activation?.message ?? "Playbook activated.");
        try {
          await refresh();
        } catch {
          setNotice(
            `${data.activation?.message ?? "Playbook activated."} (refresh failed — reload Setup)`,
          );
        }
      } catch {
        setError("Network error while activating.");
      }
    });
  }

  function dryRun() {
    setError(null);
    setNotice(null);
    startTransition(async () => {
      try {
        const res = await fetch("/api/jobs/dry-run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ jobs: ["startup", "trading_day"] }),
        });
        const data = (await res.json()) as {
          error?: string;
          dryRun?: { message?: string; detail?: string };
        };
        if (!res.ok) {
          setError(data.error ?? "Dry-run failed.");
          return;
        }
        setNotice(
          `${data.dryRun?.message ?? "Dry-run started."} ${data.dryRun?.detail ?? ""}`.trim(),
        );
        await refresh();
      } catch {
        setError("Network error while starting dry-run.");
      }
    });
  }

  const portfolio = state?.portfolio;
  const source = state?.source ?? "mock";

  return (
    <div>
      <PageHeader
        kicker="Jake setup"
        title="Paper onboarding"
        description="Connect Alpaca paper → confirm live cash → activate the dividend covered-call playbook → supervised dry-run while paused."
        actions={
          <Button
            variant="outline"
            className="border-white/15 bg-white/5"
            render={<Link href="/" />}
          >
            Overview
          </Button>
        }
      />

      <div className="pb-rise mb-8 flex flex-wrap items-center gap-2">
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
        <Badge
          variant="outline"
          className="border-[var(--pb-warn)]/40 text-[var(--pb-warn)]"
        >
          TRADING_PAUSED
        </Badge>
        <Badge variant="outline" className="border-white/20 text-[var(--pb-muted)]">
          paper_dry_run only
        </Badge>
      </div>

      <ol className="pb-rise mb-10 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {STEP_ORDER.map((key, index) => {
          const status = state?.steps[key] ?? "pending";
          return (
            <li
              key={key}
              className="border-l-2 border-[var(--pb-accent)]/35 pl-4"
            >
              <p className="pb-kicker">
                Step {index + 1}
              </p>
              <p className="mt-1 text-sm font-medium text-[var(--pb-ink)]">
                {STEP_LABEL[key]}
              </p>
              <p
                className={`mt-2 pb-mono text-xs uppercase tracking-[0.14em] ${
                  status === "done"
                    ? "text-[var(--pb-ok)]"
                    : status === "blocked"
                      ? "text-[var(--pb-muted)]"
                      : "text-[var(--pb-warn)]"
                }`}
              >
                {status}
              </p>
            </li>
          );
        })}
      </ol>

      {error ? (
        <Alert
          variant="destructive"
          className="mb-6 border-[var(--pb-danger)]/40 bg-[var(--pb-danger)]/10"
        >
          <AlertTitle>Action failed</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}
      {notice ? (
        <Alert className="mb-6 border-[var(--pb-ok)]/30 bg-[var(--pb-ok)]/10">
          <AlertTitle>Updated</AlertTitle>
          <AlertDescription>{notice}</AlertDescription>
        </Alert>
      ) : null}

      <section className="pb-rise pb-rise-delay-1 space-y-10">
        <div className="border-t border-white/8 pt-8">
          <p className="pb-kicker">1 · Connect Alpaca</p>
          <h2 className="pb-display mt-2 text-2xl text-[var(--pb-ink)]">
            Paper credentials on TrueNAS
          </h2>
          <p className="mt-2 max-w-2xl text-sm text-[var(--pb-muted)]">
            Status only — key material never enters the browser. Live path reads
            the agent host; sample path mirrors Jake&apos;s configured paper env.
          </p>
          <dl className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 text-sm">
            <Stat
              label="Configured"
              value={state?.alpaca.configured ? "yes" : "no"}
            />
            <Stat
              label="Base URL"
              value={state?.alpaca.paperBaseUrl ?? "—"}
            />
            <Stat
              label="verify-paper"
              value={state?.alpaca.verifyPaper ?? "—"}
            />
            <Stat
              label="Key / secret present"
              value={
                state
                  ? `${state.alpaca.keyPresent ? "key" : "missing"} · ${state.alpaca.secretPresent ? "secret" : "missing"}`
                  : "—"
              }
            />
            <Stat
              label="Kill switch"
              value={state?.alpaca.tradingPaused ? "PAUSED" : "LIVE?"}
            />
          </dl>
          <p className="mt-3 text-xs text-[var(--pb-muted)]">
            {state?.alpaca.verifyDetail}
          </p>
        </div>

        <div className="border-t border-white/8 pt-8">
          <p className="pb-kicker">2 · Portfolio</p>
          <h2 className="pb-display mt-2 text-2xl text-[var(--pb-ink)]">
            Equity · cash · buying power
          </h2>
          <p className="mt-2 max-w-2xl text-sm text-[var(--pb-muted)]">
            From broker reconcile / verify-paper via the agent adapter. Cash is
            whatever Alpaca paper currently holds — reset/fund in the Alpaca
            dashboard if you need ~$10k uninvested.
          </p>
          <div className="mt-5 grid gap-4 sm:grid-cols-3">
            <Metric label="Equity" value={portfolio ? usd(portfolio.equity) : "—"} />
            <Metric label="Cash" value={portfolio ? usdPrecise(portfolio.cash) : "—"} />
            <Metric
              label="Buying power"
              value={portfolio ? usd(portfolio.buyingPower) : "—"}
            />
          </div>
          <p className="mt-3 pb-mono text-xs text-[var(--pb-muted)]">
            Last reconcile {portfolio?.lastReconcile ?? "—"} · open orders{" "}
            {portfolio?.openOrders ?? "—"} · source {portfolio?.source ?? "—"}
          </p>
          <Button
            className="mt-4"
            variant="outline"
            disabled={pending}
            onClick={() =>
              startTransition(async () => {
                setError(null);
                try {
                  await refresh();
                  setNotice("Refreshed portfolio / onboarding state.");
                } catch {
                  setError("Refresh failed.");
                }
              })
            }
          >
            Refresh numbers
          </Button>
        </div>

        <div className="border-t border-white/8 pt-8">
          <p className="pb-kicker">3 · Activate playbook</p>
          <h2 className="pb-display mt-2 text-2xl text-[var(--pb-ink)]">
            Dividend covered call + budget
          </h2>
          <p className="mt-2 max-w-2xl text-sm text-[var(--pb-muted)]">
            Assign a sleeve budget from available paper cash (default target
            $10k). Does not invent a funding API.
          </p>
          <div className="mt-5 grid max-w-xl gap-4">
            <div className="space-y-2">
              <Label htmlFor="playbook">Playbook</Label>
              <select
                id="playbook"
                value={selectedId}
                onChange={(e) => setSelectedId(e.target.value)}
                className="flex h-10 w-full rounded-lg border border-white/15 bg-black/30 px-3 text-sm text-[var(--pb-ink)]"
              >
                {playbooks.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.status})
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="budget">Cash budget (USD)</Label>
              <Input
                id="budget"
                inputMode="decimal"
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                className="border-white/15 bg-black/30"
              />
              <p className="text-xs text-[var(--pb-muted)]">
                Available cash{" "}
                {portfolio ? usdPrecise(portfolio.cash) : "—"} · active budget{" "}
                {state?.cashBudgetUsd != null
                  ? usd(state.cashBudgetUsd)
                  : "not set"}
              </p>
            </div>
            <Button
              onClick={activate}
              disabled={
                pending ||
                state?.steps.activatePlaybook === "blocked" ||
                state?.steps.connectAlpaca !== "done"
              }
            >
              {pending ? "Working…" : "Activate playbook"}
            </Button>
          </div>
        </div>

        <div className="border-t border-white/8 pt-8 pb-4">
          <p className="pb-kicker">4 · Supervised dry-run</p>
          <h2 className="pb-display mt-2 text-2xl text-[var(--pb-ink)]">
            Scheduler run · still paused
          </h2>
          <p className="mt-2 max-w-2xl text-sm text-[var(--pb-muted)]">
            Kicks <span className="pb-mono">startup</span> +{" "}
            <span className="pb-mono">trading_day</span> through the agent
            adapter. Fail-closed: no paper_auto, no unpause without Jake&apos;s
            later explicit OK.
          </p>
          <Button
            className="mt-5"
            onClick={dryRun}
            disabled={pending || !state?.activePlaybookId}
          >
            {pending ? "Working…" : "Start dry-run (paused)"}
          </Button>
          {state?.lastDryRun ? (
            <p className="mt-4 max-w-2xl text-sm text-[var(--pb-accent)]">
              Last dry-run: {state.lastDryRun.message} ({state.lastDryRun.source}
              )
            </p>
          ) : null}
        </div>
      </section>

      {state?.notes?.length ? (
        <ul className="mt-10 space-y-2 border-t border-white/8 pt-6 text-sm text-[var(--pb-muted)]">
          {state.notes.map((n) => (
            <li key={n} className="flex gap-2">
              <span className="text-[var(--pb-accent)]">·</span>
              <span>{n}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="pb-kicker">{label}</dt>
      <dd className="pb-mono mt-1 text-[var(--pb-ink)] break-all">{value}</dd>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="border-b border-white/10 pb-3 sm:border-b-0 sm:border-l sm:border-white/10 sm:pl-5 sm:first:border-l-0 sm:first:pl-0">
      <p className="pb-kicker">{label}</p>
      <p className="pb-mono mt-2 text-2xl font-medium text-[var(--pb-ink)]">
        {value}
      </p>
    </div>
  );
}
