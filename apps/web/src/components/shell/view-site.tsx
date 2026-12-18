"use client";

import { ExternalLink } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { getPathname, usePathname } from "@/i18n/navigation";

export type SiteProject = { id: string; slug: string | null; published: boolean };

/**
 * "View site" in the top bar, like WordPress: opens the public page of the project being worked
 * on (from ?project=, ?project_id= or /projects/{id}) in a new tab, else the public home. The public pages read
 * the API without cache, so what is published shows at once; drafts stay private.
 */
export function ViewSite({ projects }: { projects: SiteProject[] }) {
  const t = useTranslations("app.viewSite");
  const locale = useLocale();
  const query = useSearchParams();
  const path = usePathname();
  const id =
    query.get("project") ?? query.get("project_id") ?? /^\/projects\/([0-9a-f-]{36})/.exec(path)?.[1] ?? null;
  const project = projects.find((p) => p.id === id);
  const live = project?.published && project.slug;
  const href = live
    ? getPathname({ locale, href: `/residences/${project.slug}` })
    : getPathname({ locale, href: "/" });
  const title = project && !live ? t("unpublished") : live ? t("project") : t("home");
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener"
      title={title}
      aria-label={title}
      className="flex h-9 items-center gap-1.5 rounded-full border border-border bg-card px-3 text-xs font-semibold hover:border-primary hover:text-primary"
    >
      <ExternalLink className="size-4" aria-hidden />
      <span className="hidden md:inline">{t("label")}</span>
    </a>
  );
}
