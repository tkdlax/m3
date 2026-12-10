import { getPlaybook } from "@/lib/playbooks";

export async function GET(
  _request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  const playbook = await getPlaybook(id);
  if (!playbook) {
    return Response.json({ error: "Playbook not found." }, { status: 404 });
  }
  return Response.json({ playbook });
}
