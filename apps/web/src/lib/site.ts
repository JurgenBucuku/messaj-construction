import "server-only";
import { api } from "./api";
import { publicApi, type LandingCopy, type SiteCopy } from "./public";
import { can, getMeOptional } from "./session";

/**
 * Homepage CMS content for a locale. `preview` shows the unpublished draft, but only to
 * staff holding public:manage (the draft API enforces the same permission).
 */
export async function siteCopy(
  locale: string,
  preview = false,
): Promise<{ copy: LandingCopy; preview: boolean }> {
  if (preview) {
    const me = await getMeOptional();
    if (me && can(me, "public:manage")) {
      const draft = await api<SiteCopy | null>("/website/draft").catch(() => null);
      return { copy: draft?.[locale as "sq" | "en"] ?? {}, preview: true };
    }
  }
  const published = await publicApi<Partial<SiteCopy>>("/website");
  return { copy: published?.[locale as "sq" | "en"] ?? {}, preview: false };
}
