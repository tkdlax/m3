import { NextRequest } from "next/server";
import { activatePlaybookBudget, MOCK_TARGET_BUDGET_USD } from "@/lib/agent/client";
import { assertSameOriginMutation } from "@/lib/csrf";
import { activatePlaybook, getPlaybook } from "@/lib/playbooks";

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ id: string }> },
) {
  const blocked = assertSameOriginMutation(request);
  if (blocked) return blocked;

  try {
    const { id } = await context.params;
    const playbook = await getPlaybook(id);
    if (!playbook) {
      return Response.json({ error: "Playbook not found." }, { status: 404 });
    }

    let body: { cashBudgetUsd?: number } = {};
    try {
      if (request.headers.get("content-length") !== "0") {
        body = (await request.json()) as { cashBudgetUsd?: number };
      }
    } catch {
      return Response.json({ error: "Expected JSON body." }, { status: 400 });
    }

    const budget =
      typeof body.cashBudgetUsd === "number"
        ? body.cashBudgetUsd
        : MOCK_TARGET_BUDGET_USD;

    const local = await activatePlaybook(id, budget);
    if (!local.ok) {
      return Response.json({ error: local.error }, { status: 400 });
    }

    const result = await activatePlaybookBudget({
      playbookId: id,
      playbookName: playbook.name,
      budgetUsd: budget,
    });

    if (!result.ok) {
      return Response.json({ error: result.message, result }, { status: 400 });
    }

    return Response.json({
      playbook: local.playbook,
      activation: result,
    });
  } catch (err) {
    const message =
      err instanceof Error ? err.message : "Activate failed unexpectedly.";
    return Response.json({ error: message }, { status: 500 });
  }
}
