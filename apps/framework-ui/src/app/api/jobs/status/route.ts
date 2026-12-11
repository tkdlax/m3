import { listJobStatuses } from "@/lib/agent/client";
import { jobs as seed } from "@/lib/mock-data";

export async function GET() {
  const live = await listJobStatuses();
  if (live.source === "live") {
    return Response.json({
      jobs: live.rows,
      tradingPaused: live.tradingPaused,
      source: "live",
    });
  }
  return Response.json({
    jobs: seed.map((j) => ({ ...j, source: "mock" as const })),
    tradingPaused: true,
    source: "mock",
    note:
      live.error ||
      "AGENT_API_URL unset or unreachable — showing sample jobs.",
  });
}
