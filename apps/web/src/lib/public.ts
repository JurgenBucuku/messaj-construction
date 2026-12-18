import "server-only";
import { getLocale } from "next-intl/server";
import { API_URL } from "./api";

export * from "./public-types";

/** Public website API: no token is ever sent; the API returns no private data.
 * Returns null when the API is down, the item is unpublished or the site is switched off. */
export async function publicApi<T>(path: string): Promise<T | null> {
  try {
    const res = await fetch(`${API_URL}/public${path}`, {
      cache: "no-store",
      headers: { "Accept-Language": await getLocale() },
    });
    return res.ok ? ((await res.json()) as T) : null;
  } catch {
    return null;
  }
}
