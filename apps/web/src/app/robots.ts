import type { MetadataRoute } from "next";
import { NAV_SECTIONS } from "@/lib/rbac";
export default function robots(): MetadataRoute.Robots {
  const origin = process.env.PUBLIC_SITE_URL ?? "http://localhost:3410";
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      disallow: [
        "/api/",
        ...["sq", "en"].flatMap((lang) =>
          ["login", "portal", ...NAV_SECTIONS.map((s) => s.key)].map((s) => "/" + lang + "/" + s),
        ),
      ],
    },
    sitemap: new URL("/sitemap.xml", origin).href,
  };
}
