import { getTranslations, setRequestLocale } from "next-intl/server";
import { ArchitectureEditor } from "@/components/architecture-editor";
import { StudioScope } from "@/components/studio/scope";
import { Badge } from "@/components/ui/badge";
import { EmptyState, PageHeader } from "@/components/ui/layout";
import { Link } from "@/i18n/navigation";
import { getMe } from "@/lib/session";
import { localized } from "@/lib/utils";
import { assetPerms } from "@/lib/studio";
import { floorPlanLinks, loadProject, param } from "@/lib/studio-data";

/** Facade Polygon Editor: one polygon per floor on the building render, linked to floor ids. */
export default async function FacadeEditor({ params, searchParams }: PageProps<"/[locale]/studio/facade">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const [t, me, ctx] = await Promise.all([getTranslations(), getMe(), loadProject(sp)]);
  const { projects, project, buildings, units, assets } = ctx;
  const building = buildings.find((b) => b.id === param(sp, "building")) ?? buildings[0] ?? null;
  const entrance = building?.entrances.find((code) => code === param(sp, "entrance"));
  const plans = project
    ? floorPlanLinks(assets, project.id, (a) => `${a.filename} · v${a.version}`, entrance)
    : {};
  return (
    <div className="bn-enter grid gap-5">
      <PageHeader
        eyebrow={t("studio.eyebrow")}
        title={t("studio.nav.facade")}
        description={t("studio.facade.hint")}
      />
      <StudioScope
        action="/studio/facade"
        locale={locale}
        projects={projects}
        project={project}
        buildings={buildings}
        building={building}
      />
      {!project || !building ? (
        <EmptyState title={t("studio.scope.none")} />
      ) : (
        <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
          <ArchitectureEditor
            key={building.id}
            title={`${t("studio.nav.facade")} · ${building.code}`}
            assets={assets}
            buildings={buildings}
            units={units}
            perms={assetPerms(me)}
            kinds={["RENDER"]}
            initial={{ building: building.id, asset: param(sp, "asset"), entrance }}
            floorPlans={plans}
          />
          <aside
            className="grid content-start gap-2 rounded-xl border border-border bg-card p-4"
            aria-label={t("studio.facade.floors")}
          >
            <h2 className="font-display text-lg">{t("studio.facade.floors")}</h2>
            <p className="text-xs text-muted-foreground">{t("studio.facade.floorsHint")}</p>
            <ul className="grid gap-1.5 text-sm">
              {building.floors.map((f) => {
                const plan = plans[f.id];
                return (
                  <li key={f.id} className="flex items-center justify-between gap-2" data-floor={f.level}>
                    <span>
                      {localized(f.label, locale) || `${t("studio.scope.floor")} ${f.level}`}
                      <span className="ml-1 text-xs text-muted-foreground">({f.level})</span>
                    </span>
                    {plan ? (
                      <Link
                        href={plan.href}
                        className="flex items-center gap-1.5 text-xs font-semibold text-primary hover:underline"
                      >
                        {t("studio.facade.plan")}
                        <Badge tone={plan.published ? "success" : "warning"}>
                          {t(plan.published ? "architecture.published" : "architecture.draft")}
                        </Badge>
                      </Link>
                    ) : (
                      <Link
                        href={`/studio/floor-plans?project=${project.id}&building=${building.id}&floor=${f.id}`}
                        className="text-xs font-semibold text-warning hover:underline"
                      >
                        {t("studio.facade.attach")}
                      </Link>
                    )}
                  </li>
                );
              })}
            </ul>
          </aside>
        </div>
      )}
    </div>
  );
}
