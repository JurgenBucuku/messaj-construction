import { api, ApiError } from "@/lib/api";

type Context = RouteContext<"/api/projects/[id]/architecture/[op]">;

/** Project-wide album actions: auto-map (polygons on drafts) and publish-ready (complete floors). */
const OPS = new Set(["auto-map", "publish-ready"]);

export async function POST(request: Request, ctx: Context) {
  const { id, op } = await ctx.params;
  if (!/^[0-9a-f-]{36}$/i.test(id) || !OPS.has(op)) return new Response(null, { status: 404 });
  const body =
    op === "auto-map" ? { overwrite: new URL(request.url).searchParams.get("overwrite") === "1" } : {};
  try {
    const result = await api(`/projects/${id}/architecture/${op}`, { method: "POST", json: body });
    return Response.json(result, { headers: { "Cache-Control": "private, no-store" } });
  } catch (error) {
    if (error instanceof ApiError) return Response.json({ message: error.message }, { status: error.status });
    throw error;
  }
}
