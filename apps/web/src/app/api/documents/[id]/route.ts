import { cookies } from "next/headers";
import { AUTH_COOKIE, PASSIVE_SESSION_HEADERS } from "@/lib/auth-cookie";

const API_URL = process.env.API_URL ?? "http://localhost:8410/api/v1";
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * Streams a private document (FR-024) through the web server: the browser never gets the
 * API token or a storage URL. The API authorizes the user, verifies the checksum and logs
 * every access; quarantined or rejected files are refused there (409).
 */
export async function GET(request: Request, ctx: RouteContext<"/api/documents/[id]">) {
  const { id } = await ctx.params;
  if (!UUID.test(id)) return new Response("Not found", { status: 404 });
  const token = (await cookies()).get(AUTH_COOKIE)?.value;
  if (!token) return new Response("Unauthorized", { status: 401 });
  const disposition =
    new URL(request.url).searchParams.get("disposition") === "inline" ? "inline" : "attachment";
  const res = await fetch(`${API_URL}/documents/${id}/content?disposition=${disposition}`, {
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
      "Content-Disposition": res.headers.get("content-disposition") ?? disposition,
      "Cache-Control": "private, no-store",
      "X-Content-Type-Options": "nosniff",
    },
  });
}
