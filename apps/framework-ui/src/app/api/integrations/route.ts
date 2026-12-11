import { getAlpacaStatus } from "@/lib/agent/client";
import { integrations as staticIntegrations } from "@/lib/mock-data";

export async function GET() {
  const alpaca = await getAlpacaStatus();
  const rest = staticIntegrations.filter((i) => i.id !== "alpaca");
  return Response.json({
    integrations: [
      {
        id: alpaca.id,
        name: alpaca.name,
        configured: alpaca.configured,
        detail: alpaca.detail,
        verify: `verify-paper: ${alpaca.verifyPaper.toUpperCase()} · ${alpaca.verifyDetail}`,
        tradingPaused: alpaca.tradingPaused,
        paperBaseUrl: alpaca.paperBaseUrl,
        keyPresent: alpaca.keyPresent,
        secretPresent: alpaca.secretPresent,
        source: alpaca.source,
      },
      ...rest.map((i) => ({ ...i, source: "mock" as const })),
    ],
  });
}
