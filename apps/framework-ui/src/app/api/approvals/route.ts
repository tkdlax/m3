import { listApprovals } from "@/lib/agent/client";

export async function GET(request: Request) {
  const url = new URL(request.url);
  const status = url.searchParams.get("status") ?? "pending";
  const { rows, source } = await listApprovals({ status });
  return Response.json({ approvals: rows, source });
}
