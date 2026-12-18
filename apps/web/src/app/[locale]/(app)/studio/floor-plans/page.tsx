import { getTranslations, setRequestLocale } from "next-intl/server";
import { ArchitectureEditor } from "@/components/architecture-editor";
import { StudioScope } from "@/components/studio/scope";
import { ShowMore } from "@/components/ui/show-more";
import { Badge } from "@/components/ui/badge";
import { EmptyState, PageHeader } from "@/components/ui/layout";
import { Link } from "@/i18n/navigation";
import { getMe } from "@/lib/session";
import { assetPerms } from "@/lib/studio";
import { resolveDrawing } from "@/lib/architecture-resolution";
import { loadProject, param } from "@/lib/studio-data";

/** Floor Plan Polygon Editor: unit polygons on a floor plan, linked to inventory unit ids. */
export default async function FloorPlanEditor({
  params,
  searchParams,
}: PageProps<"/[locale]/studio/floor-plans">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const [t, me, ctx] = await Promise.all([getTranslations(), getMe(), loadProject(sp)]);
  const { projects, project, buildings, units, assets } = ctx;
  const building = buildings.find((b) => b.id === param(sp, "building")) ?? buildings[0] ?? null;
  const floor = building?.floors.find((f) => f.id === param(sp, "floor")) ?? building?.floors.at(-1) ?? null;
  const entrance = building?.entrances.find((code) => code === param(sp, "entrance"));
  const onFloor = units.filter(
    (u) => u.floor_id === floor?.id && (!entrance || u.entrance_code === entrance),
  );
  const current = resolveDrawing(assets, {
    kind: "FLOOR_PLAN_SVG",
    buildingId: building?.id,
    floorId: floor?.id,
    entrance,
    drafts: true,
  });
  const unitPlans = assets.filter(
    (a) =>
      a.kind === "UNIT_PLAN" &&
      a.floor_id === floor?.id &&
      !["ARCHIVED", "SUPERSEDED"].includes(a.review_status),
  );
  const mapped = new Set(Object.keys(current.asset?.polygons ?? {}));
  return (
    <div className="bn-enter grid gap-5">
      <PageHeader
        eyebrow={t("studio.eyebrow")}
        title={t("studio.nav.floor")}
        description={t("studio.floor.hint")}
      />
      <StudioScope
        action="/studio/floor-plans"
        locale={locale}
        projects={projects}
        project={project}
        buildings={buildings}
        building={building}
        floor={floor?.id}
        entrance={entrance}
        withFloor
        withEntrance
      />
      {!project || !building || !floor ? (
        <EmptyState title={t("studio.scope.none")} />
      ) : (
        <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
          <ArchitectureEditor
            key={`${floor.id}:${entrance ?? ""}`}
            title={`${t("studio.nav.floor")} · ${building.code} · ${t("studio.scope.floor")} ${floor.level}`}
            assets={assets}
            buildings={buildings}
            units={units}
            perms={assetPerms(me)}
            kinds={["FLOOR_PLAN_SVG", "ATTACHMENT", "CAD"]}
            initial={{
              building: building.id,
              floor: floor.id,
              entrance,
              asset: param(sp, "asset") || current.asset?.id,
            }}
          />
          <aside
            className="sticky top-[4.5rem] grid max-h-[calc(100vh-6rem)] content-start gap-2 overflow-auto rounded-xl border border-border bg-card p-4"
            aria-label={t("studio.floor.units")}
          >
            <h2 className="font-display text-lg">{t("studio.floor.units")}</h2>
            <p className="text-xs text-muted-foreground">{t("studio.floor.unitsHint")}</p>
            <ShowMore className="grid gap-1.5 text-sm">
              {onFloor.map((u) => {
                const plan = unitPlans.find((a) => a.unit_id === u.id);
                return (
                  <li key={u.id} className="flex items-center justify-between gap-2" data-unit={u.code}>
                    <span>
                      {u.code}
                      {u.entrance_code ? ` · ${u.entrance_code}` : ""}
                      <span className="ml-1 text-[11px] text-muted-foreground">
                        {t(`status.${u.status}` as never)}
                      </span>
                    </span>
                    <span className="flex items-center gap-1.5">
                      <Badge tone={mapped.has(u.id) ? "success" : "neutral"}>
                        {t(mapped.has(u.id) ? "studio.floor.mapped" : "studio.floor.unmapped")}
                      </Badge>
                      <Link
                        href={`/studio/apartments?project=${project.id}&building=${building.id}&floor=${floor.id}${plan ? `&asset=${plan.id}` : ""}`}
                        className="text-xs font-semibold text-primary hover:underline"
                      >
                        {t(plan ? "studio.floor.plan" : "studio.floor.attachPlan")}
                      </Link>
                    </span>
                  </li>
                );
              })}
            </ShowMore>
            <p className="mt-2 text-xs text-muted-foreground">{t("studio.floor.pdfHint")}</p>
          </aside>
        </div>
      )}
    </div>
  );
}
