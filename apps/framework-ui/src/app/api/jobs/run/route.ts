import { NextRequest } from "next/server";
import { runJobsLive } from "@/lib/agent/client";
import { assertSameOriginMutation } from "@/lib/csrf";

export async function POST(request: NextRequest) {
  const blocked = assertSameOriginMutation(request);
  if (blocked) return blocked;

  let body: { jobs?: string[]; force?: boolean } = {};
  try {
    const len = request.headers.get("content-length");
    if (len && len !== "0") {
      body = (await request.json()) as { jobs?: string[]; force?: boolean };
    }
  } catch {
    return Response.json({ error: "Expected JSON body." }, { status: 400 });
  }

  const jobs = body.jobs?.length ? body.jobs : ["startup", "trading_day"];
  const result = await runJobsLive({ jobs, force: body.force });
  return Response.json({
    result: {
      ...result,
      wouldUnpause: false,
      paperAutoEnabled: false,
      paused: true,
    },
  });
}
