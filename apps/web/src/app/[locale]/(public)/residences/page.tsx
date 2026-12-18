import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import {
  filterProjects,
  ProjectFilterForm,
  ProjectGrid,
  projectFilters,
} from "@/components/public/project-grid";
import { publicApi, type PublicProject } from "@/lib/public";

export async function generateMetadata({ params }: PageProps<"/[locale]/residences">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "public.projects" });
  return {
    title: t("allTitle"),
    description: t("subtitle"),
    alternates: {
      canonical: `/${locale}/residences`,
      languages: { sq: "/sq/residences", en: "/en/residences" },
    },
  };
}

/** All published projects (CMS order: featured first, then featured order), with filters. */
export default async function ProjectsPage({ params, searchParams }: PageProps<"/[locale]/residences">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, projects, sp] = await Promise.all([
    getTranslations("public"),
    publicApi<PublicProject[]>("/projects"),
    searchParams,
  ]);
  const filters = projectFilters(sp);
  const list = projects ?? [];
  return (
    <div className="mx-auto max-w-7xl px-5 pt-14 pb-20 sm:px-8">
      <p className="text-[11px] font-extrabold tracking-[0.2em] text-primary uppercase dark:text-secondary-foreground">
        {t("projects.eyebrow")}
      </p>
      <h1 className="font-display mt-2 text-5xl font-medium">{t("projects.allTitle")}</h1>
      <p className="mt-3 max-w-2xl text-muted-foreground">{t("projects.subtitle")}</p>
      {projects ? (
        <>
          <ProjectFilterForm projects={list} filters={filters} action={`/${locale}/residences`} />
          <p className="mt-4 text-sm text-muted-foreground" role="status">
            {t("projects.count", { count: filterProjects(list, filters).length })}
          </p>
          <ProjectGrid projects={filterProjects(list, filters)} locale={locale} />
        </>
      ) : (
        <p className="mt-10 rounded-xl border border-border bg-muted/50 p-6 text-sm text-muted-foreground">
          {t("unavailable")}
        </p>
      )}
    </div>
  );
}
