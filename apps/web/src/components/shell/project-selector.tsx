"use client";

import { useEffect } from "react";
import { useLocale, useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { getPathname, usePathname } from "@/i18n/navigation";
import {
  activeProjectCookie,
  currentProject,
  hrefForProject,
  isProjectId,
  projectInPath,
  projectParam,
} from "@/lib/active-project";

/**
 * Top-bar project: the "active project" every project page opens on. Choosing one saves it
 * (cookie) and keeps you on the same page for that project; choosing a project inside a page
 * (Studio scope, filters, /projects/{id}) updates it too.
 */
export function ProjectSelector({
  projects,
  saved,
}: {
  projects: { id: string; label: string }[];
  saved: string | null;
}) {
  const t = useTranslations("inventory");
  const path = usePathname();
  const locale = useLocale();
  const query = useSearchParams();
  const known = (id: string) => projects.some((p) => p.id === id);
  const current = currentProject(path, query, saved && known(saved) ? saved : null);

  // Keep the saved project in step with the project the page itself shows.
  useEffect(() => {
    const key = projectParam(path);
    const shown = (key ? query.get(key) : null) ?? projectInPath(path);
    if (isProjectId(shown) && shown !== saved && known(shown)) document.cookie = activeProjectCookie(shown);
    else if (saved && !known(saved)) document.cookie = activeProjectCookie("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, query, saved]);

  if (!projects.length) return null;
  return (
    <select
      aria-label={t("project")}
      className="max-w-36 truncate rounded-md border border-input bg-card px-2 py-1 text-sm sm:max-w-56"
      value={known(current) ? current : ""}
      onChange={({ currentTarget }) => {
        const next = currentTarget.value;
        document.cookie = activeProjectCookie(next);
        // Replace the page and its project-specific form state in one navigation.
        window.location.assign(getPathname({ locale, href: hrefForProject(path, next) }));
      }}
    >
      <option value="">{t("allProjects")}</option>
      {projects.map(({ id, label }) => (
        <option key={id} value={id}>
          {label}
        </option>
      ))}
    </select>
  );
}
