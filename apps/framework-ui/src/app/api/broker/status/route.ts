import { getPortfolio } from "@/lib/agent/client";

export async function GET() {
  const portfolio = await getPortfolio();
  return Response.json({ portfolio });
}
