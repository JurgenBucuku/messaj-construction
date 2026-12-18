import { api, ApiError } from "@/lib/api";

type Context = RouteContext<"/api/architecture/configuration/[project]">;
const UUID = /^[0-9a-f-]{36}$/i;
const noStore = { "Cache-Control": "private, no-store" };

async function forward(run: () => Promise<unknown>, headers: HeadersInit = noStore) {
  try {
    return Response.json(await run(), { headers });
  } catch (error) {
    if (error instanceof ApiError) {
      return Response.json({ message: error.message }, { status: error.status, headers: noStore });
    }
    throw error;
  }
}

export async function GET(_: Request, ctx: Context) {
  const { project } = await ctx.params;
  if (!UUID.test(project)) return new Response(null, { status: 404, headers: noStore });
  return forward(() => api(`/architecture-configuration/${project}`), {
    ...noStore,
    "Content-Disposition": "attachment; filename=messaj-architecture.json",
  });
}

export async function POST(request: Request, ctx: Context) {
  const { project } = await ctx.params;
  if (!UUID.test(project)) return new Response(null, { status: 404, headers: noStore });
  const base = `/architecture-configuration/${project}`;
  if (request.headers.get("content-type")?.startsWith("multipart/form-data")) {
    if (Number(request.headers.get("content-length")) > 2_200_000) {
      return new Response(null, { status: 413, headers: noStore });
    }
    const body = await request.formData().catch(() => null);
    const file = body?.get("file");
    if (!(file instanceof File)) return new Response(null, { status: 400, headers: noStore });
    if (file.size > 2 * 1024 * 1024) return new Response(null, { status: 413, headers: noStore });
    return forward(() => api(`${base}/preview`, { method: "POST", body }));
  }
  const body = await request.json().catch(() => null);
  if (typeof body?.batch_id !== "string" || !UUID.test(body.batch_id)) {
    return new Response(null, { status: 400, headers: noStore });
  }
  return forward(() =>
    api(`${base}/${body.batch_id}/apply`, {
      method: "POST",
      json: { sha256: body.sha256 },
    }),
  );
}
