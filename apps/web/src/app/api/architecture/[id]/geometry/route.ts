import { api, ApiError } from "@/lib/api";

type Context = RouteContext<"/api/architecture/[id]/geometry">;

async function forward(ctx: Context, path: string, body?: unknown) {
  const { id } = await ctx.params;
  if (!/^[0-9a-f-]{36}$/i.test(id)) return new Response(null, { status: 404 });
  try {
    const result = await api(
      `/architecture/${id}/${path}`,
      body === undefined ? undefined : { method: "POST", json: body },
    );
    return Response.json(result, { headers: { "Cache-Control": "private, no-store" } });
  } catch (error) {
    if (error instanceof ApiError) return Response.json({ message: error.message }, { status: error.status });
    throw error;
  }
}

export async function GET(request: Request, ctx: Context) {
  // ?source=album: unit polygons proposed from the key plan of the floor's sales-album pages.
  const album = new URL(request.url).searchParams.get("source") === "album";
  return forward(ctx, album ? "album-proposals" : "svg-import");
}

export async function POST(request: Request, ctx: Context) {
  const body = await request.text();
  if (body.length > 1_000_000) return new Response(null, { status: 413 });
  let input: unknown;
  try {
    input = JSON.parse(body);
  } catch {
    return new Response(null, { status: 400 });
  }
  return forward(ctx, "validate-geometry", input);
}
