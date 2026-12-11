import { listJobs } from "@/lib/agent/client";

export async function GET() {
  const { rows, source, tradingPaused } = await listJobs();
  return Response.json({ jobs: rows, source, tradingPaused });
}
