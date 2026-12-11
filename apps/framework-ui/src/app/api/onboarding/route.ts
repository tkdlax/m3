import { getOnboardingState } from "@/lib/agent/client";

export async function GET() {
  const state = await getOnboardingState();
  return Response.json(state);
}
