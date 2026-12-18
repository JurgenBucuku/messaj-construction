import { getTranslations, setRequestLocale } from "next-intl/server";
import { AssetTable } from "@/components/studio/asset-table";
import { FilterForm } from "@/components/ui/filter-form";
import { Field, Select } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { PageHeader } from "@/components/ui/layout";
import { api, type Project, type StudioAsset } from "@/lib/api";
import { param } from "@/lib/studio-data";
import { localized } from "@/lib/utils";

const KINDS = ["RENDER", "FLOOR_PLAN_SVG", "UNIT_PLAN", "GALLERY", "ATTACHMENT", "CAD", "VIDEO"];
const STATES = ["DRAFT", "PENDING_REVIEW", "REJECTED", "PUBLISHED", "SUPERSEDED", "ARCHIVED"];

export default async function StudioAssets({ params, searchParams }: PageProps<"/[locale]/studio/assets">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const [project, kind, status] = [param(sp, "project"), param(sp, "kind"), param(sp, "status")];
  const q = new URLSearchParams();
  if (project) q.set("project_id", project);
  if (KINDS.includes(kind)) q.set("kind", kind);
  if (STATES.includes(status)) q.set("status", status);
  const [t, projects, rows] = await Promise.all([
    getTranslations(),
    api<Project[]>("/projects"),
    api<StudioAsset[]>(`/studio/assets?${q}`),
  ]);
  return (
    <div className="bn-enter grid gap-5">
      <PageHeader
        eyebrow={t("studio.eyebrow")}
        title={t("studio.nav.assets")}
        description={t("studio.assets.hint")}
      />
      <FilterForm action="/studio/assets" className="rounded-xl border border-border bg-card p-4">
        <Field label={t("studio.scope.project")}>
          <Lookup
            name="project"
            defaultValue={project}
            className="min-w-56"
            emptyOption={t("studio.scope.allProjects")}
            options={projects.map((p) => ({
              value: p.id,
              label: `${p.code} · ${localized(p.name, locale)}`,
            }))}
          />
        </Field>
        <Field label={t("studio.assets.kind")}>
          <Select name="kind" defaultValue={kind}>
            <option value="">{t("studio.scope.all")}</option>
            {KINDS.map((k) => (
              <option key={k} value={k}>
                {t(`architecture.${k}` as never)}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t("studio.assets.status")}>
          <Select name="status" defaultValue={status}>
            <option value="">{t("studio.scope.all")}</option>
            {STATES.map((k) => (
              <option key={k} value={k}>
                {t(`architecture.status.${k}` as never)}
              </option>
            ))}
          </Select>
        </Field>
      </FilterForm>
      <AssetTable rows={rows} locale={locale} label={t("studio.nav.assets")} />
    </div>
  );
}
