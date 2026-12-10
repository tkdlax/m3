import { getAlpacaStatus, getPortfolio } from "@/lib/agent/client";

export async function GET() {
  const [alpaca, portfolio] = await Promise.all([
    getAlpacaStatus(),
    getPortfolio(),
  ]);
  return Response.json({
    verifyPaper: portfolio.verifyPaper,
    detail: portfolio.verifyDetail,
    accountId: portfolio.accountId,
    alpaca,
    source: portfolio.source,
  });
}
