import { cookies } from "next/headers";
import { AUTH_COOKIE, PASSIVE_SESSION_HEADERS } from "@/lib/auth-cookie";
import { API_URL } from "@/lib/api";

/**
 * Project Import Center proxy: streams uploads (up to the API's per-type limits, e.g. CAD
 * or video files larger than the Server Action limit) and downloads with the staff session.
 * Only the listed API paths are reachable; the API enforces every permission.
 */
const U = "[0-9a-f-]{36}";
const GET_PATHS = [
  /^imports\/template\.xlsx$/,
  new RegExp(`^imports/${U}/report\.csv$`),
  new RegExp(`^projects/${U}/readiness\.(pdf|xlsx|csv)$`),
  new RegExp(`^contract-templates/${U}/(file|preview)$`),
  new RegExp(`^floors/${U}/album$`),
];
const POST_PATHS = [
  /^architecture$/,
  /^imports\/inventory$/,
  /^contract-templates$/,
  new RegExp(`^projects/${U}/assets/(manifest|suggest)$`),
  new RegExp(`^floors/${U}/album/(files|map|publish)$`),
];

async function forward(request: Request, path: string[], method: "GET" | "POST") {
  const joined = path.join("/");
  const allowed = (method === "GET" ? GET_PATHS : POST_PATHS).some((rx) => rx.test(joined));
  if (!allowed) return new Response(null, { status: 404 });
  const jar = await cookies();
  const token = jar.get(AUTH_COOKIE)?.value;
  if (!token) return new Response(null, { status: 401 });
  const query = new URL(request.url).search;
  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
    ...(request.method === "GET" ? PASSIVE_SESSION_HEADERS : {}),
    "Accept-Language": jar.get("NEXT_LOCALE")?.value ?? request.headers.get("accept-language") ?? "sq",
  };
  const type = request.headers.get("content-type");
  if (type) headers["content-type"] = type;
  const res = await fetch(`${API_URL}/${joined}${query}`, {
    method,
    headers,
    body: method === "POST" ? request.body : undefined,
    cache: "no-store",
    // @ts-expect-error -- Node fetch needs duplex for streamed request bodies
    duplex: method === "POST" ? "half" : undefined,
  });
  const out = new Headers();
  for (const key of ["content-type", "content-disposition", "cache-control", "x-content-type-options"]) {
    const value = res.headers.get(key);
    if (value) out.set(key, value);
  }
  return new Response(res.body, { status: res.status, headers: out });
}

export async function GET(request: Request, ctx: RouteContext<"/api/onboarding/[...path]">) {
  return forward(request, (await ctx.params).path, "GET");
}

export async function POST(request: Request, ctx: RouteContext<"/api/onboarding/[...path]">) {
  return forward(request, (await ctx.params).path, "POST");
}
