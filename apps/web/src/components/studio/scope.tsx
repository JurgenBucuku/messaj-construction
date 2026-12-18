import { getTranslations } from "next-intl/server";
import { FilterForm } from "@/components/ui/filter-form";
import { Field } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import type { Building, Project } from "@/lib/api";
import { localized } from "@/lib/utils";

/** Project / building / floor scope picker (GET form; selects submit on change). */
export async function StudioScope({
  action,
  locale,
  projects,
  project,
  buildings,
  building,
  floor,
  withFloor = false,
  entrance,
  withEntrance = false,
}: {
  action: string;
  locale: string;
  projects: Project[];
  project: Project | null;
  buildings?: Building[];
  building?: Building | null;
  floor?: string;
  withFloor?: boolean;
  entrance?: string;
  withEntrance?: boolean;
}) {
  const t = await getTranslations("studio.scope");
  return (
    <FilterForm action={action} className="rounded-xl border border-border bg-card p-4">
      <Field label={t("project")}>
        <Lookup
          name="project"
          className="min-w-56"
          defaultValue={project?.id ?? projects[0]?.id ?? ""}
          options={projects.map((p) => ({ value: p.id, label: `${p.code} · ${localized(p.name, locale)}` }))}
        />
      </Field>
      {buildings && (
        <Field label={t("building")}>
          <Lookup
            name="building"
            className="min-w-40"
            defaultValue={building?.id ?? buildings[0]?.id ?? ""}
            options={buildings.map((b) => ({ value: b.id, label: b.code }))}
          />
        </Field>
      )}
      {withEntrance && building && building.entrances.length > 0 && (
        <Field label={(await getTranslations("architecture"))("entrance")}>
          <Lookup
            name="entrance"
            className="min-w-32"
            defaultValue={entrance ?? ""}
            emptyOption="—"
            options={building.entrances.map((code) => ({ value: code, label: code }))}
          />
        </Field>
      )}
      {withFloor && building && (
        <Field label={t("floor")}>
          <Lookup
            name="floor"
            className="min-w-40"
            defaultValue={floor ?? ""}
            emptyOption={t("allFloors")}
            options={building.floors.map((f) => ({
              value: f.id,
              label: localized(f.label, locale) || `${t("floor")} ${f.level}`,
              description: String(f.level),
            }))}
          />
        </Field>
      )}
    </FilterForm>
  );
}
