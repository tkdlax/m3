import { NextRequest } from "next/server";
import { listApprovals } from "@/lib/agent/client";
import { approvals as seed } from "@/lib/mock-data";

export async function GET(request: NextRequest) {
  const status = request.nextUrl.searchParams.get("status") || "pending";
  const live = await listApprovals({
    status: status === "all" ? "all" : status,
  });

  if (live.source === "live") {
    const rows =
      status === "all"
        ? live.rows
        : live.rows.filter((r) => r.status === status);
    return Response.json({
      approvals: rows,
      source: "live",
    });
  }

  const rows =
    status === "all" ? seed : seed.filter((r) => r.status === status);
  return Response.json({
    approvals: rows.map((r) => ({ ...r, source: "mock" as const })),
    source: "mock",
    note:
      live.error ||
      "AGENT_API_URL unset or unreachable — showing sample approvals.",
  });
}
