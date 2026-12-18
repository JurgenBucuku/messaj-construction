import { cookies } from "next/headers";
import { AUTH_COOKIE, PASSIVE_SESSION_HEADERS } from "@/lib/auth-cookie";
import { API_URL } from "@/lib/api";

/**
 * PDF of a floor or apartment plan. Public by default (published assets, public information
 * only); `?internal` uses the staff session (published for inventory readers, drafts for
 * editors). Authorization is always decided by the API.
 */
export async function GET(request: Request, ctx: RouteContext<"/api/architecture/[id]/pdf">) {
  const { id } = await ctx.params;
  if (!/^[0-9a-f-]{36}$/i.test(id)) return new Response(null, { status: 404 });
  const internal = new URL(request.url).searchParams.has("internal");
  const token = internal ? (await cookies()).get(AUTH_COOKIE)?.value : null;
  if (internal && !token) return new Response(null, { status: 401 });
  const res = await fetch(`${API_URL}${internal ? "" : "/public"}/architecture/${id}/pdf`, {
    cache: "no-store",
    headers: token ? { Authorization: `Bearer ${token}`, ...PASSIVE_SESSION_HEADERS } : {},
  });
  const headers = new Headers();
  for (const key of ["content-type", "content-disposition", "cache-control", "x-content-type-options"]) {
    const value = res.headers.get(key);
    if (value) headers.set(key, value);
  }
  return new Response(res.body, { status: res.status, headers });
}
