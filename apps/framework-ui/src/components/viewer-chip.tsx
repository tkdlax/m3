import { headers } from "next/headers";
import { connection } from "next/server";
import { getIdentity } from "../../cursor/identity";

export async function ViewerChip() {
  await connection();
  const h = await headers();
  const request = new Request("http://localhost", { headers: h });
  const identity = await getIdentity(request);

  if (!identity.verified) {
    return (
      <p className="text-xs text-[var(--pb-muted)]">
        Cursor sign-in required when published (private/team).
      </p>
    );
  }

  const label = identity.name || identity.email || identity.sub;
  return (
    <p className="text-xs text-[var(--pb-muted)]">
      Viewing as{" "}
      <span className="text-[var(--pb-ink)]">{label}</span>
      {identity.simulated ? (
        <span className="ml-1 text-[var(--pb-warn)]">(local sim)</span>
      ) : null}
    </p>
  );
}
