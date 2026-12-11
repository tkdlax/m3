import { NextRequest } from "next/server";
import { decideApproval } from "@/lib/agent/client";
import { assertSameOriginMutation } from "@/lib/csrf";

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ id: string }> },
) {
  const blocked = assertSameOriginMutation(request);
  if (blocked) return blocked;
  const { id } = await context.params;
  const result = await decideApproval(id, "approved");
  if (!result.ok) {
    return Response.json(
      { error: result.error ?? "Approve failed (agent unreachable).", result },
      { status: 502 },
    );
  }
  return Response.json({ ok: true, source: result.source });
}
