import Link from "next/link";
import { connection } from "next/server";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { listPlaybooks } from "@/lib/playbooks";

export default async function PlaybooksPage() {
  await connection();
  const playbooks = await listPlaybooks();

  return (
    <div>
      <PageHeader
        kicker="Strategy library"
        title="Playbooks"
        description="Loadable strategy configurations. Import a YAML playbook to run the same engine with different policy."
        actions={
          <Button render={<Link href="/playbooks/import" />}>
            Import playbook
          </Button>
        }
      />

      {playbooks.length === 0 ? (
        <div className="pb-panel pb-rise p-8 text-center">
          <p className="pb-display text-xl text-[var(--pb-ink)]">
            No playbooks loaded
          </p>
          <p className="mt-2 text-sm text-[var(--pb-muted)]">
            Import a YAML file to get started, or restore the seeded dividend
            covered-call playbook under{" "}
            <span className="pb-mono">data/playbooks/</span>.
          </p>
          <Button className="mt-6" render={<Link href="/playbooks/import" />}>
            Import playbook
          </Button>
        </div>
      ) : (
        <ul className="pb-rise divide-y divide-white/8 border-y border-white/8">
          {playbooks.map((pb) => (
            <li key={pb.id}>
              <Link
                href={`/playbooks/${pb.id}`}
                className="group flex flex-col gap-3 py-5 transition-colors hover:bg-white/[0.03] sm:flex-row sm:items-center sm:justify-between sm:gap-6"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="pb-display text-xl text-[var(--pb-ink)] transition-colors group-hover:text-[var(--pb-accent)]">
                      {pb.name}
                    </h2>
                    <Badge
                      variant="outline"
                      className={
                        pb.status === "active"
                          ? "border-[var(--pb-accent)]/40 text-[var(--pb-accent)]"
                          : "border-white/20 text-[var(--pb-muted)]"
                      }
                    >
                      {pb.status}
                    </Badge>
                  </div>
                  <p className="mt-1 line-clamp-2 text-sm text-[var(--pb-muted)]">
                    {pb.description}
                  </p>
                </div>
                <div className="flex shrink-0 flex-wrap gap-x-6 gap-y-1 pb-mono text-xs text-[var(--pb-muted)]">
                  <span>{pb.engine}</span>
                  <span>{pb.mode}</span>
                  <span>Budget {pb.budgetLabel}</span>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
