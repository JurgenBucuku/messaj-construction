import { api, ApiError } from "@/lib/api";

export async function GET(_: Request, ctx: RouteContext<"/api/architecture/[id]/workflow">) {
  const { id } = await ctx.params;
  const headers = { "Cache-Control": "private, no-store" };
  if (!/^[0-9a-f-]{36}$/i.test(id)) return new Response(null, { status: 404, headers });
  try {
    return Response.json(await api(`/architecture/${id}/workflow`), { headers });
  } catch (error) {
    if (error instanceof ApiError) return new Response(null, { status: error.status, headers });
    throw error;
  }
}
