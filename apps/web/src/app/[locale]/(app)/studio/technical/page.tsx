import { getTranslations, setRequestLocale } from "next-intl/server";
import { ArchitectureEditor } from "@/components/architecture-editor";
import { AssetTable } from "@/components/studio/asset-table";
import { StudioScope } from "@/components/studio/scope";
import { ActionForm } from "@/components/ui/action-form";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/layout";
import { acknowledgeConstruction } from "@/lib/actions";
import { api, apiOptional, type ConstructionRelease, type StudioAsset } from "@/lib/api";
import { getMe } from "@/lib/session";
import { assetPerms } from "@/lib/studio";
import { loadProject, param } from "@/lib/studio-data";
import { formatDateTime } from "@/lib/utils";

/** DWG/DXF sources and technical PDFs: stored unchanged, private, never rendered as CAD. */
export default async function StudioTechnical({
  params,
  searchParams,
}: PageProps<"/[locale]/studio/technical">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const [t, me, ctx] = await Promise.all([getTranslations(), getMe(), loadProject(sp)]);
  const { projects, project, buildings, units, assets } = ctx;
  const building = buildings.find((b) => b.id === param(sp, "building")) ?? buildings[0] ?? null;
  const [rows, releases] = project
    ? await Promise.all([
        api<StudioAsset[]>(`/studio/assets?project_id=${project.id}&kind=CAD&kind=ATTACHMENT`),
        apiOptional<ConstructionRelease[]>(`/architecture-construction/${project.id}`),
      ])
    : [[], null];
  const site = me.role === "SITE_ARCHITECT";
  return (
    <div className="bn-enter grid gap-5">
      <PageHeader
        eyebrow={t("studio.eyebrow")}
        title={t("studio.nav.technical")}
        description={t("studio.technical.hint")}
      />
      <StudioScope
        action="/studio/technical"
        locale={locale}
        projects={projects}
        project={project}
        buildings={buildings}
        building={building}
      />
      {releases && (
        <Card id="releases" className="scroll-mt-20">
          <CardHeader>
            <CardTitle>{t("p04.lifecycle.releases")}</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3">
            {!releases.length && (
              <p className="text-sm text-muted-foreground">{t("p04.lifecycle.noReleases")}</p>
            )}
            {releases.map((release) => (
              <article key={release.id} className="grid gap-2 rounded-lg border border-border p-3 text-sm">
                <p className="font-semibold">
                  {release.filename} · v{release.version}
                </p>
                <p className="text-xs text-muted-foreground">
                  {release.id} · {formatDateTime(release.issued_at, locale)}
                </p>
                <p>
                  {release.issuer} → {release.recipient}
                </p>
                <p>{release.note}</p>
                {release.superseded_by_id && (
                  <p>{t("p04.lifecycle.supersededBy", { id: release.superseded_by_id })}</p>
                )}
                {release.acknowledged_at && (
                  <p>
                    {t("p04.lifecycle.receivedAt", { date: formatDateTime(release.acknowledged_at, locale) })}
                  </p>
                )}
                {release.active && (
                  <a
                    href={`/api/architecture/${release.asset_id}?draft`}
                    className="w-fit text-primary underline"
                  >
                    {t("p04.lifecycle.exactFile")}
                  </a>
                )}
                {site && release.active && !release.acknowledged_at && (
                  <ActionForm action={acknowledgeConstruction} submitLabel={t("p04.lifecycle.acknowledge")}>
                    <input type="hidden" name="id" value={release.id} />
                  </ActionForm>
                )}
              </article>
            ))}
          </CardContent>
        </Card>
      )}
      {!site && (
        <p
          className="rounded-lg border border-warning/40 bg-warning-soft p-3 text-sm text-warning"
          role="note"
        >
          {t("studio.technical.noConversion")}
        </p>
      )}
      {!site && project && building && (
        <ArchitectureEditor
          key={building.id}
          title={t("studio.nav.technical")}
          assets={assets}
          buildings={buildings}
          units={units}
          perms={assetPerms(me)}
          kinds={["CAD", "ATTACHMENT"]}
          initial={{ building: building.id, asset: param(sp, "asset") }}
        />
      )}
      {!site && <AssetTable rows={rows} locale={locale} label={t("studio.nav.technical")} />}
    </div>
  );
}
