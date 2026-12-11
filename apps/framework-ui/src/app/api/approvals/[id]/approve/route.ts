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
  if (!id) {
    return Response.json({ error: "approval id required" }, { status: 400 });
  }

  const result = await decideApproval(id, "approve");
  if (!result.ok) {
    return Response.json(
      {
        error: result.error ?? "Approve failed (agent unreachable or refused).",
        source: result.source,
      },
      { status: result.source === "live" ? 400 : 503 },
    );
  }
  return Response.json({ approval: result.row, source: "live" });
}
