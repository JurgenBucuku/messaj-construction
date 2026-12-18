import { cookies } from "next/headers";
import { AUTH_COOKIE, PASSIVE_SESSION_HEADERS } from "@/lib/auth-cookie";

const API_URL = process.env.API_URL ?? "http://localhost:8410/api/v1";
const KINDS = new Set(["units", "sales", "installments", "customers"]);

/** Streams a CSV report from the API; the httpOnly token never reaches the browser. */
export async function GET(_: Request, ctx: RouteContext<"/api/export/[kind]">) {
  const { kind } = await ctx.params;
  if (!KINDS.has(kind)) return new Response("Not found", { status: 404 });
  const token = (await cookies()).get(AUTH_COOKIE)?.value;
  if (!token) return new Response("Unauthorized", { status: 401 });
  const res = await fetch(`${API_URL}/reports/export/${kind}.csv`, {
    headers: { Authorization: `Bearer ${token}`, ...PASSIVE_SESSION_HEADERS },
    cache: "no-store",
  });
  return new Response(res.body, {
    status: res.status,
    headers: {
      "Content-Type": res.headers.get("content-type") ?? "text/csv; charset=utf-8",
      "Content-Disposition":
        res.headers.get("content-disposition") ?? `attachment; filename="messaj-${kind}.csv"`,
      "Cache-Control": "no-store",
    },
  });
}
