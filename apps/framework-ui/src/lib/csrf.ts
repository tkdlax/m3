/**
 * Refuse cross-site state-changing requests.
 * Prefer Sec-Fetch-Site (same-origin | none). Do not compare Origin to Host
 * (Cursor-hosted proxies break that). When Sec-Fetch-Site is absent, refuse
 * if Origin is missing or the literal "null".
 */
export function assertSameOriginMutation(request: Request): Response | null {
  const site = request.headers.get("sec-fetch-site");
  if (site !== null) {
    if (site !== "same-origin" && site !== "none") {
      return Response.json(
        { error: "Cross-site write refused." },
        { status: 403 },
      );
    }
    return null;
  }

  const origin = request.headers.get("origin");
  if (origin === null || origin === "null") {
    return Response.json(
      { error: "Cross-site write refused (missing Origin)." },
      { status: 403 },
    );
  }
  return null;
}
