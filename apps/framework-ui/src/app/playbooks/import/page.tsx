"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

const SAMPLE = `# Paste or upload a playbook YAML
schema_version: 1
mode: paper_dry_run
playbook:
  name: High Yield Covered Call
  engine: dividend-cc-v1
  description: Tighter yield band example.
strategy:
  dividend_yield_target_min: 0.06
  dividend_yield_target_max: 0.09
  covered_calls:
    target_days_to_expiry: 30
    chance_of_profit_min: 0.88
execution:
  auto_paper_orders_enabled: false
  human_approval_on_exceptions: true
  hard_blocks_cannot_be_overridden: true
`;

export default function ImportPlaybookPage() {
  const router = useRouter();
  const [yaml, setYaml] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function onFile(file: File | null) {
    if (!file) return;
    if (file.size > 256 * 1024) {
      setError("YAML file exceeds 256 KiB limit.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      setYaml(String(reader.result ?? ""));
      setError(null);
    };
    reader.onerror = () => setError("Could not read file.");
    reader.readAsText(file);
  }

  function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    startTransition(async () => {
      try {
        const res = await fetch("/api/playbooks", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ yaml, name: name || undefined }),
        });
        const data = (await res.json()) as {
          error?: string;
          playbook?: { id: string };
        };
        if (!res.ok) {
          setError(data.error ?? "Import failed.");
          return;
        }
        if (data.playbook?.id) {
          router.push(`/playbooks/${data.playbook.id}`);
          router.refresh();
        }
      } catch {
        setError("Network error while importing.");
      }
    });
  }

  return (
    <div>
      <PageHeader
        kicker="Import"
        title="Load a playbook"
        description="Upload or paste YAML. Light validation checks schema_version, mode, strategy, and execution — then stores the file under data/playbooks/."
        actions={
          <Button
            variant="outline"
            className="border-white/15 bg-white/5"
            render={<Link href="/playbooks" />}
          >
            Back to list
          </Button>
        }
      />

      <form onSubmit={onSubmit} className="pb-rise mx-auto max-w-3xl space-y-6">
        <div className="space-y-2">
          <Label htmlFor="name">Display name (optional)</Label>
          <Input
            id="name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Overrides playbook.name when set"
            className="border-white/15 bg-black/30"
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="file">YAML file</Label>
          <Input
            id="file"
            type="file"
            accept=".yaml,.yml,text/yaml,text/x-yaml"
            onChange={(e) => onFile(e.target.files?.[0] ?? null)}
            className="border-white/15 bg-black/30 file:mr-3 file:rounded-md file:border-0 file:bg-[var(--pb-accent)] file:px-3 file:py-1 file:text-[var(--pb-void)]"
          />
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between gap-3">
            <Label htmlFor="yaml">Or paste YAML</Label>
            <button
              type="button"
              className="text-xs text-[var(--pb-accent)] hover:underline"
              onClick={() => setYaml(SAMPLE)}
            >
              Insert sample
            </button>
          </div>
          <Textarea
            id="yaml"
            value={yaml}
            onChange={(e) => setYaml(e.target.value)}
            rows={18}
            placeholder="schema_version: 1&#10;mode: paper_dry_run&#10;..."
            className="border-white/15 bg-black/40 pb-mono text-xs leading-relaxed"
            required
          />
        </div>

        {error ? (
          <Alert
            variant="destructive"
            className="border-[var(--pb-danger)]/40 bg-[var(--pb-danger)]/10"
          >
            <AlertTitle>Could not import</AlertTitle>
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        ) : null}

        <div className="flex flex-wrap gap-3">
          <Button type="submit" disabled={pending || !yaml.trim()}>
            {pending ? "Validating…" : "Validate & load"}
          </Button>
          <Button
            type="button"
            variant="ghost"
            onClick={() => {
              setYaml("");
              setName("");
              setError(null);
            }}
          >
            Clear
          </Button>
        </div>
      </form>
    </div>
  );
}
