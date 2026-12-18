import type { MetadataRoute } from "next";
import { API_URL } from "@/lib/api";
import type { PublicProject } from "@/lib/public-types";

export const dynamic = "force-dynamic";

/** Public pages only: published projects come from the public API (drafts never appear).
 * Login, portal and ERP routes are excluded here and disallowed in robots.txt. */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const origin = process.env.PUBLIC_SITE_URL ?? "http://localhost:3410";
  const res = await fetch(API_URL + "/public/projects", { cache: "no-store" });
  if (res.status === 404) return [];
  if (!res.ok) throw Error("Public project catalogue unavailable");
  const projects: PublicProject[] = await res.json();
  const routes = [
    "",
    "/residences",
    "/apartments",
    "/about",
    "/contact",
    ...projects.map((p) => "/residences/" + encodeURIComponent(p.slug)),
  ];
  return routes.map((route) => ({
    url: new URL("/sq" + route, origin).href,
    alternates: {
      languages: Object.fromEntries(["sq", "en"].map((l) => [l, new URL(`/${l}${route}`, origin).href])),
    },
  }));
}
