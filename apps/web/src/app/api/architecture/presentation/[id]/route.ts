import { API_URL } from "@/lib/api";

export async function GET(request: Request, ctx: RouteContext<"/api/architecture/presentation/[id]">) {
  const { id } = await ctx.params;
  const headers = new Headers({ "Cache-Control": "no-store" });
  if (!/^[0-9a-f-]{36}$/i.test(id)) return new Response(null, { status: 404, headers });
  const locale = new URL(request.url).searchParams.get("locale") === "en" ? "en" : "sq";
  const response = await fetch(`${API_URL}/public/units/${id}/presentation.pdf`, {
    cache: "no-store",
    headers: { "Accept-Language": locale },
  });
  for (const key of [
    "content-type",
    "content-disposition",
    "content-language",
    "x-content-type-options",
    "content-security-policy",
  ]) {
    const value = response.headers.get(key);
    if (value) headers.set(key, value);
  }
  return new Response(response.body, { status: response.status, headers });
}
