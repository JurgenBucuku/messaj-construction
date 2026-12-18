import { notFound } from "next/navigation";
import { setRequestLocale } from "next-intl/server";
import { publicApi, type PublicProject } from "@/lib/public";
import ExplorePage from "./residences/[slug]/explore/page";

/**
 * Home page: the full-screen building explorer of the featured project (the first project
 * flagged as featured, otherwise the first one). The rest of the site stays under /residences,
 * /apartments, /about and /contact.
 */
export default async function HomePage({ params, searchParams }: PageProps<"/[locale]">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const projects = (await publicApi<PublicProject[]>("/projects")) ?? [];
  const home = projects.find((p) => p.is_featured) ?? projects[0];
  if (!home) notFound();
  return ExplorePage({
    params: Promise.resolve({ locale, slug: home.slug }),
    searchParams,
  } as never);
}
