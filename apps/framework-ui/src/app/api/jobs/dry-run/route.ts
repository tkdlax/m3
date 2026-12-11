import { NextRequest } from "next/server";
import {
  isAgentApiConfigured,
  startSupervisedDryRun,
} from "@/lib/agent/client";
import { assertSameOriginMutation } from "@/lib/csrf";
import { getOnboardingSession } from "@/lib/agent/session";

export async function POST(request: NextRequest) {
  const blocked = assertSameOriginMutation(request);
  if (blocked) return blocked;

  const session = getOnboardingSession();
  // Setup flow requires activate first; Jobs page may hit a live agent directly.
  if (!session.activePlaybookId && !isAgentApiConfigured()) {
    return Response.json(
      { error: "Activate a playbook before starting a dry-run." },
      { status: 400 },
    );
  }

  let body: { jobs?: string[]; force?: boolean } = {};
  try {
    const len = request.headers.get("content-length");
    if (len && len !== "0") {
      body = (await request.json()) as { jobs?: string[]; force?: boolean };
    }
  } catch {
    return Response.json({ error: "Expected JSON body." }, { status: 400 });
  }

  const result = await startSupervisedDryRun({
    jobs: body.jobs,
    force: body.force === true,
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
