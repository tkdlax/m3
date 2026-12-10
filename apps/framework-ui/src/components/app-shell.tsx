"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BookOpen,
  Briefcase,
  CheckSquare,
  Cable,
  LayoutDashboard,
  ListChecks,
  Menu,
  PauseCircle,
  ShieldAlert,
} from "lucide-react";
import { useEffect, useState } from "react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTrigger } from "@/components/ui/sheet";
import type { PortfolioSnapshot } from "@/lib/agent/types";

const nav = [
  { href: "/setup", label: "Setup", icon: ListChecks },
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/positions", label: "Positions", icon: Briefcase },
  { href: "/playbooks", label: "Playbooks", icon: BookOpen },
  { href: "/approvals", label: "Approvals", icon: CheckSquare, badge: 3 },
  { href: "/jobs", label: "Jobs", icon: Activity },
  { href: "/integrations", label: "Integrations", icon: Cable },
];

function NavLinks({
  onNavigate,
  className,
}: {
  onNavigate?: () => void;
  className?: string;
}) {
  const pathname = usePathname();

  return (
    <nav className={cn("flex flex-col gap-1", className)}>
      {nav.map((item) => {
        const active =
          item.href === "/"
            ? pathname === "/"
            : pathname === item.href || pathname.startsWith(`${item.href}/`);
        const Icon = item.icon;
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            className={cn(
              "group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors duration-200",
              active
                ? "bg-[var(--pb-accent)]/15 text-[var(--pb-accent)]"
                : "text-[var(--pb-muted)] hover:bg-white/5 hover:text-[var(--pb-ink)]",
            )}
          >
            <Icon
              className={cn(
                "size-4 shrink-0 transition-transform duration-200",
                active && "scale-110",
              )}
            />
            <span className="flex-1 font-medium tracking-wide">{item.label}</span>
            {item.badge ? (
              <span className="rounded-md bg-[var(--pb-warn)]/20 px-1.5 py-0.5 font-mono text-[10px] text-[var(--pb-warn)]">
                {item.badge}
              </span>
            ) : null}
          </Link>
        );
      })}
    </nav>
  );
}

function BrandMark() {
  return (
    <Link href="/" className="group flex items-center gap-3 px-1">
      <span className="relative flex size-10 items-center justify-center overflow-hidden rounded-xl bg-[var(--pb-accent)] text-[var(--pb-void)] shadow-[0_0_24px_rgba(200,245,66,0.25)] transition-transform duration-300 group-hover:scale-105">
        <span className="font-[family-name:var(--font-display)] text-lg font-bold leading-none">
          P
        </span>
      </span>
      <span className="flex flex-col">
        <span className="font-[family-name:var(--font-display)] text-xl font-semibold tracking-tight text-[var(--pb-ink)]">
          Playbook
        </span>
        <span className="text-[11px] uppercase tracking-[0.18em] text-[var(--pb-muted)]">
          M3 Framework
        </span>
      </span>
    </Link>
  );
}

function StatusBanner() {
  const [portfolio, setPortfolio] = useState<PortfolioSnapshot | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/broker/status", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((data: { portfolio?: PortfolioSnapshot } | null) => {
        if (!cancelled && data?.portfolio) setPortfolio(data.portfolio);
      })
      .catch(() => {
        /* banner stays on defaults */
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const brokerEnv = portfolio?.brokerEnv ?? "PAPER";
  const mode = portfolio?.mode ?? "paper_dry_run";
  const playbookId = portfolio?.activePlaybookId;
  const playbookName = portfolio?.activePlaybookName ?? "none active";
  const source = portfolio?.source ?? "mock";

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-white/8 bg-black/25 px-4 py-2.5 text-xs sm:px-6">
      <span className="inline-flex items-center gap-1.5 font-mono text-[var(--pb-accent)]">
        <span className="size-1.5 rounded-full bg-[var(--pb-accent)] animate-pulse" />
        {brokerEnv}
      </span>
      <span className="text-[var(--pb-muted)]">
        Mode <span className="font-mono text-[var(--pb-ink)]">{mode}</span>
      </span>
      <span className="inline-flex items-center gap-1 text-[var(--pb-warn)]">
        <PauseCircle className="size-3.5" />
        Paused: YES
      </span>
      <span className="text-[var(--pb-muted)]">
        Playbook{" "}
        {playbookId ? (
          <Link
            href={`/playbooks/${playbookId}`}
            className="font-mono text-[var(--pb-ink)] underline-offset-2 hover:underline"
          >
            {playbookName}
          </Link>
        ) : (
          <span className="font-mono text-[var(--pb-ink)]">{playbookName}</span>
        )}
      </span>
      <span
        className={
          source === "live" ? "text-[var(--pb-ok)]" : "text-[var(--pb-muted)]"
        }
      >
        {source === "live" ? "live" : "sample"}
      </span>
      <div className="ml-auto">
        <Button
          variant="outline"
          size="sm"
          className="h-7 border-[var(--pb-danger)]/40 bg-[var(--pb-danger)]/10 text-[var(--pb-danger)] hover:bg-[var(--pb-danger)]/20"
          type="button"
        >
          <ShieldAlert className="size-3.5" />
          Kill switch
        </Button>
      </div>
    </div>
  );
}

export function AppShell({
  children,
  viewer,
}: {
  children: React.ReactNode;
  viewer?: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);

  return (
    <div className="relative min-h-screen text-[var(--pb-ink)]">
      <div className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute -left-24 top-0 h-[42rem] w-[42rem] rounded-full bg-[radial-gradient(circle_at_center,rgba(200,245,66,0.12),transparent_65%)] blur-2xl" />
        <div className="absolute bottom-0 right-0 h-[36rem] w-[36rem] rounded-full bg-[radial-gradient(circle_at_center,rgba(56,140,110,0.18),transparent_70%)] blur-2xl" />
        <div
          className="absolute inset-0 opacity-[0.035]"
          style={{
            backgroundImage:
              "url(\"data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E\")",
          }}
        />
      </div>

      <div className="relative z-10 flex min-h-screen">
        <aside className="hidden w-64 shrink-0 flex-col border-r border-white/8 bg-[var(--pb-panel)]/70 backdrop-blur-xl md:flex">
          <div className="px-4 py-6">
            <BrandMark />
          </div>
          <div className="flex-1 px-3 pb-4">
            <p className="mb-2 px-3 text-[10px] uppercase tracking-[0.2em] text-[var(--pb-muted)]">
              Workspace
            </p>
            <NavLinks />
          </div>
          <div className="border-t border-white/8 p-4 text-xs text-[var(--pb-muted)]">
            <p className="font-medium text-[var(--pb-ink)]">Paper only</p>
            <p className="mt-1 leading-relaxed">
              Setup flow · agent adapter · no browser Alpaca writes
            </p>
            {viewer ? <div className="mt-3">{viewer}</div> : null}
          </div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex items-center gap-3 border-b border-white/8 bg-[var(--pb-panel)]/50 px-4 py-3 backdrop-blur-md md:hidden">
            <Sheet open={open} onOpenChange={setOpen}>
              <SheetTrigger
                render={
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label="Open menu"
                  />
                }
              >
                <Menu className="size-4" />
              </SheetTrigger>
              <SheetContent
                side="left"
                className="w-72 border-white/10 bg-[var(--pb-void)] p-0"
              >
                <div className="px-4 py-6">
                  <BrandMark />
                </div>
                <div className="px-3">
                  <NavLinks onNavigate={() => setOpen(false)} />
                </div>
              </SheetContent>
            </Sheet>
            <BrandMark />
          </header>

          <StatusBanner />

          <main className="flex-1 px-4 py-6 sm:px-6 lg:px-10 lg:py-8">
            {children}
          </main>
        </div>
      </div>
    </div>
  );
}
