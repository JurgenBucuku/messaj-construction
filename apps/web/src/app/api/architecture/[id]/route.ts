import { cookies } from "next/headers";
import { AUTH_COOKIE, PASSIVE_SESSION_HEADERS } from "@/lib/auth-cookie";
import { API_URL } from "@/lib/api";

export async function GET(request: Request, ctx: RouteContext<"/api/architecture/[id]">) {
  const { id } = await ctx.params;
  if (!/^[0-9a-f-]{36}$/i.test(id)) return new Response(null, { status: 404 });
  const draft = new URL(request.url).searchParams.has("draft");
  const token = draft ? (await cookies()).get(AUTH_COOKIE)?.value : null;
  if (draft && !token) return new Response(null, { status: 401 });
  const res = await fetch(API_URL + (draft ? "" : "/public") + "/architecture/" + id + "/file", {
    cache: "no-store",
    headers: token ? { Authorization: "Bearer " + token, ...PASSIVE_SESSION_HEADERS } : {},
  });
  const headers = new Headers();
  for (const key of [
    "content-type",
    "content-disposition",
    "content-security-policy",
    "cache-control",
    "x-content-type-options",
  ]) {
    const value = res.headers.get(key);
    if (value) headers.set(key, value);
  }
  return new Response(res.body, { status: res.status, headers });
}
