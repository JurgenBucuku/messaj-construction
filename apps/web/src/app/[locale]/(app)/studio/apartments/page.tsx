import { getTranslations, setRequestLocale } from "next-intl/server";
import { ArchitectureEditor } from "@/components/architecture-editor";
import { StudioScope } from "@/components/studio/scope";
import { EmptyState, PageHeader } from "@/components/ui/layout";
import { getMe } from "@/lib/session";
import { assetPerms } from "@/lib/studio";
import { loadProject, param } from "@/lib/studio-data";

/** Apartment plans: one plan per inventory unit (SVG/image/PDF), reviewed before publication. */
export default async function ApartmentPlans({
  params,
  searchParams,
}: PageProps<"/[locale]/studio/apartments">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const [t, me, ctx] = await Promise.all([getTranslations(), getMe(), loadProject(sp)]);
  const { projects, project, buildings, units, assets } = ctx;
  const building = buildings.find((b) => b.id === param(sp, "building")) ?? buildings[0] ?? null;
  const floor = building?.floors.find((f) => f.id === param(sp, "floor"));
  return (
    <div className="bn-enter grid gap-5">
      <PageHeader
        eyebrow={t("studio.eyebrow")}
        title={t("studio.nav.apartments")}
        description={t("studio.apartments.hint")}
      />
      <StudioScope
        action="/studio/apartments"
        locale={locale}
        projects={projects}
        project={project}
        buildings={buildings}
        building={building}
        floor={floor?.id}
        withFloor
      />
      {!project || !building ? (
        <EmptyState title={t("studio.scope.none")} />
      ) : (
        <ArchitectureEditor
          key={building.id + (floor?.id ?? "")}
          title={t("studio.nav.apartments")}
          assets={assets}
          buildings={buildings}
          units={units}
          perms={assetPerms(me)}
          kinds={["UNIT_PLAN"]}
          initial={{ building: building.id, floor: floor?.id, asset: param(sp, "asset") }}
        />
      )}
    </div>
  );
}
