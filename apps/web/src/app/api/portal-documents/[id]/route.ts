import { cookies } from "next/headers";
import { AUTH_COOKIE, PASSIVE_SESSION_HEADERS } from "@/lib/auth-cookie";

const API_URL = process.env.API_URL ?? "http://localhost:8410/api/v1";
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * Customer Portal download: streams one of the customer's own, customer-visible documents.
 * The API checks ownership and visibility and logs the access; no storage URL is exposed.
 */
export async function GET(request: Request, ctx: RouteContext<"/api/portal-documents/[id]">) {
  const { id } = await ctx.params;
  if (!UUID.test(id)) return new Response("Not found", { status: 404 });
  const token = (await cookies()).get(AUTH_COOKIE)?.value;
  if (!token) return new Response("Unauthorized", { status: 401 });
  const res = await fetch(`${API_URL}/portal/documents/${id}/download`, {
    headers: {
      Authorization: `Bearer ${token}`,
      ...PASSIVE_SESSION_HEADERS,
      "X-Forwarded-For": request.headers.get("x-forwarded-for") ?? "",
      "User-Agent": request.headers.get("user-agent") ?? "messaj-web",
    },
    cache: "no-store",
  });
  if (!res.ok) return new Response(await res.text(), { status: res.status });
  return new Response(res.body, {
    status: 200,
    headers: {
      "Content-Type": res.headers.get("content-type") ?? "application/octet-stream",
      "Content-Disposition": res.headers.get("content-disposition") ?? "attachment",
      "Cache-Control": "private, no-store",
      "X-Content-Type-Options": "nosniff",
    },
  });
}
