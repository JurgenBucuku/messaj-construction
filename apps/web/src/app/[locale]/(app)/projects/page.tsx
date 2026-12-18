import { ArrowUpRight, MapPin, Plus } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ProjectFields } from "@/components/authoring/forms";
import { StatusBar } from "@/components/charts";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Modal } from "@/components/ui/modal";
import { createProject } from "@/lib/actions";
import { AUTHORING_PERMISSIONS } from "@/lib/rbac";
import { CoverImage, PageHeader } from "@/components/ui/layout";
import { redirect } from "@/i18n/navigation";
import { can, getMe } from "@/lib/session";
import { Link } from "@/i18n/navigation";
import { api, projectCovers, type InventorySummary, type Project } from "@/lib/api";
import { formatArea, localized, pct } from "@/lib/utils";

export default async function ProjectsPage({ params }: PageProps<"/[locale]/projects">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await getMe();
  if (me.project_restricted) redirect({ href: "/inventory", locale });
  const t = await getTranslations("projects");
  const ta = await getTranslations("authoring");
  const projects = await api<Project[]>("/projects");
  const [inventories, covers] = await Promise.all([
    Promise.all(projects.map((p) => api<InventorySummary>(`/projects/${p.id}/inventory`))),
    projectCovers(),
  ]);

  return (
    <div className="bn-enter grid gap-7">
      <PageHeader
        eyebrow={t("eyebrow")}
        title={t("title")}
        description={t("subtitle")}
        actions={
          <>
            {can(me, AUTHORING_PERMISSIONS.structure) && (
              <Modal
                title={ta("newProject")}
                description={ta("newProjectHint")}
                wide
                trigger={
                  <Button>
                    <Plus aria-hidden /> {ta("newProject")}
                  </Button>
                }
              >
                <ActionForm action={createProject} submitLabel={ta("createProject")}>
                  <ProjectFields />
                </ActionForm>
              </Modal>
            )}
            <Link href="/projects/import" className={buttonVariants({ variant: "outline" })}>
              {t("importCenter")}
            </Link>
          </>
        }
      />
      <div className="grid gap-5">
        {projects.map((p, i) => {
          const inv = inventories[i];
          const counts = Object.fromEntries(inv.by_status.map((b) => [b.status, b.units]));
          const available = counts.AVAILABLE ?? 0;
          const sold = (counts.SOLD ?? 0) + (counts.CONTRACTED ?? 0);
          return (
            <Link
              key={p.id}
              href={`/projects/${p.id}`}
              className="group grid overflow-hidden rounded-[20px] border border-border bg-card shadow-card transition-all hover:shadow-xl md:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]"
            >
              <div className="relative min-h-64 overflow-hidden md:min-h-80">
                <CoverImage
                  src={covers.get(p.id) ?? null}
                  alt={localized(p.name, locale)}
                  className="absolute inset-0 size-full object-cover transition-transform duration-[1.2s] group-hover:scale-105"
                />
                <div className="absolute inset-0 bg-[linear-gradient(0deg,rgb(6_22_29/0.6),transparent_45%)]" />
                <span className="glass absolute top-4 left-4 rounded-full px-3 py-1 text-[11px] font-bold tracking-[0.12em] text-white uppercase">
                  {p.code} · {t(`status.${p.status}`)}
                </span>
                {p.is_published === false && (
                  <Badge tone="warning" className="absolute top-4 right-4">
                    {ta("draft")}
                  </Badge>
                )}
              </div>
              <div className="flex flex-col gap-5 p-6 sm:p-8">
                <div>
                  <p className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
                    <MapPin className="size-3.5" aria-hidden /> {p.address}
                  </p>
                  <h2 className="font-display mt-2 text-[32px] leading-tight font-medium">
                    {localized(p.name, locale)}
                  </h2>
                  <p className="mt-2 text-sm text-muted-foreground">{localized(p.description, locale)}</p>
                </div>
                <StatusBar counts={counts} />
                <dl className="grid grid-cols-3 gap-3 border-t border-border pt-4">
                  {[
                    [t("units"), inv.total_units],
                    [t("available"), available],
                    [t("sold"), `${pct(sold, inv.total_units)}%`],
                    [t("unsoldArea"), formatArea(inv.unsold_area, locale)],
                    [t("delivery"), p.completion_label ?? "—"],
                  ].map(([k, v]) => (
                    <div key={String(k)}>
                      <dt className="text-[11px] text-muted-foreground">{k}</dt>
                      <dd className="tabular text-lg font-bold">{v}</dd>
                    </div>
                  ))}
                </dl>
                <span className="mt-auto inline-flex items-center gap-1.5 text-sm font-bold text-primary dark:text-secondary-foreground">
                  {t("open")}{" "}
                  <ArrowUpRight
                    className="size-4 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5"
                    aria-hidden
                  />
                </span>
              </div>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
