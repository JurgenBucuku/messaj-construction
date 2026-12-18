import { cookies } from "next/headers";
import { api, ApiError, type Me } from "@/lib/api";
import { AUTH_COOKIE } from "@/lib/auth-cookie";

const headers = { "Cache-Control": "private, no-store" };

async function session(activity: boolean) {
  try {
    const result = await api<Pick<Me, "session_remaining_ms">>(
      activity ? "/auth/session/activity" : "/auth/me",
      activity ? { method: "POST" } : undefined,
    );
    return Response.json({ remainingMs: result.session_remaining_ms }, { headers });
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      (await cookies()).delete(AUTH_COOKIE);
      return new Response(null, { status: 401, headers });
    }
    return new Response(null, { status: 503, headers });
  }
}

export function GET() {
  return session(false);
}

export function POST(request: Request) {
  if (request.headers.get("content-type") !== "application/json") {
    return new Response(null, { status: 415, headers });
  }
  return session(true);
}
