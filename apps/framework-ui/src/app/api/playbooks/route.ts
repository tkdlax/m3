import { NextRequest } from "next/server";
import { assertSameOriginMutation } from "@/lib/csrf";
import { importPlaybookYaml, listPlaybooks } from "@/lib/playbooks";

export async function GET() {
  const playbooks = await listPlaybooks();
  return Response.json({ playbooks });
}

export async function POST(request: NextRequest) {
  const blocked = assertSameOriginMutation(request);
  if (blocked) return blocked;

  let body: { yaml?: string; name?: string; id?: string };
  try {
    body = (await request.json()) as {
      yaml?: string;
      name?: string;
      id?: string;
    };
  } catch {
    return Response.json({ error: "Expected JSON body." }, { status: 400 });
  }

  if (!body.yaml || typeof body.yaml !== "string") {
    return Response.json({ error: "yaml string is required." }, { status: 400 });
  }

  const result = await importPlaybookYaml(body.yaml, {
    name: body.name,
    id: body.id,
  });

  if (!result.ok) {
    return Response.json({ error: result.error }, { status: 400 });
  }

  return Response.json({ playbook: result.playbook }, { status: 201 });
}
