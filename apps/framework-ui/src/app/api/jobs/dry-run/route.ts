import { NextRequest } from "next/server";
import { startSupervisedDryRun } from "@/lib/agent/client";
import { assertSameOriginMutation } from "@/lib/csrf";
import { getOnboardingSession } from "@/lib/agent/session";

export async function POST(request: NextRequest) {
  const blocked = assertSameOriginMutation(request);
  if (blocked) return blocked;

  const session = getOnboardingSession();
  if (!session.activePlaybookId) {
    return Response.json(
      { error: "Activate a playbook before starting a dry-run." },
      { status: 400 },
    );
  }

  let body: { jobs?: string[] } = {};
  try {
    const len = request.headers.get("content-length");
    if (len && len !== "0") {
      body = (await request.json()) as { jobs?: string[] };
    }
  } catch {
    return Response.json({ error: "Expected JSON body." }, { status: 400 });
  }

  const result = await startSupervisedDryRun({
    jobs: body.jobs,
  });

  // Hard guarantee in the UI control plane: never claim unpause / paper_auto.
  return Response.json({
    dryRun: {
      ...result,
      wouldUnpause: false,
      paperAutoEnabled: false,
      paused: true,
    },
  });
}
