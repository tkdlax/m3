/**
 * Refuse cross-site state-changing requests when Sec-Fetch-Site is present
 * and not same-origin / none. Do not compare Origin to Host (proxy breaks that).
 */
export function assertSameOriginMutation(request: Request): Response | null {
  const site = request.headers.get("sec-fetch-site");
  if (site !== null && site !== "same-origin" && site !== "none") {
    return Response.json(
      { error: "Cross-site write refused." },
      { status: 403 },
    );
  }
  return null;
}
