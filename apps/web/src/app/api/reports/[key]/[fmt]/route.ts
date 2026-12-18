import { cookies } from "next/headers";
import { AUTH_COOKIE, PASSIVE_SESSION_HEADERS } from "@/lib/auth-cookie";

const API_URL = process.env.API_URL ?? "http://localhost:8410/api/v1";
const FORMATS = new Set(["xlsx", "pdf", "csv"]);
const FILTERS = [
  "project_id",
  "building_id",
  "entrance",
  "floor",
  "customer_id",
  "agent_id",
  "unit_type",
  "unit_status",
  "contract_type",
  "contract_status",
  "payment_method",
  "status",
  "date_from",
  "date_to",
];

/** Reports Center export (FR-020): forwards the same filters as the preview, server-side. */
export async function GET(request: Request, ctx: RouteContext<"/api/reports/[key]/[fmt]">) {
  const { key, fmt } = await ctx.params;
  if (!/^[a-z_]{2,40}$/.test(key) || !FORMATS.has(fmt)) return new Response("Not found", { status: 404 });
  const token = (await cookies()).get(AUTH_COOKIE)?.value;
  if (!token) return new Response("Unauthorized", { status: 401 });
  const incoming = new URL(request.url).searchParams;
  const qs = new URLSearchParams();
  for (const k of FILTERS) {
    const v = incoming.get(k);
    if (v) qs.set(k, v);
  }
  const locale = incoming.get("locale") === "en" ? "en" : "sq";
  const res = await fetch(`${API_URL}/reports/center/${key}/export.${fmt}?${qs}`, {
    headers: { Authorization: `Bearer ${token}`, "Accept-Language": locale, ...PASSIVE_SESSION_HEADERS },
    cache: "no-store",
  });
  if (!res.ok) return new Response(await res.text(), { status: res.status });
  return new Response(res.body, {
    status: 200,
    headers: {
      "Content-Type": res.headers.get("content-type") ?? "application/octet-stream",
      "Content-Disposition":
        res.headers.get("content-disposition") ?? `attachment; filename="messaj-${key}.${fmt}"`,
      "Cache-Control": "private, no-store",
    },
  });
}
