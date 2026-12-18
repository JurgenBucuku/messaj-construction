import { getTranslations, setRequestLocale } from "next-intl/server";
import { AssetTable } from "@/components/studio/asset-table";
import { StudioScope } from "@/components/studio/scope";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import { api, apiOptional, type AssetHistory, type Project, type StudioAsset } from "@/lib/api";
import { param } from "@/lib/studio-data";
import { formatDateTime } from "@/lib/utils";

/** Every version of every drawing (superseded and archived included) and its audit trail. */
export default async function StudioVersions({
  params,
  searchParams,
}: PageProps<"/[locale]/studio/versions">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const [t, projects] = await Promise.all([getTranslations(), api<Project[]>("/projects")]);
  const project = projects.find((p) => p.id === param(sp, "project")) ?? projects[0] ?? null;
  const assetId = param(sp, "asset");
  const [rows, history, selected] = await Promise.all([
    project ? api<StudioAsset[]>(`/studio/assets?project_id=${project.id}`) : Promise.resolve([]),
    assetId ? apiOptional<AssetHistory>(`/architecture/${assetId}/history`) : Promise.resolve(null),
    assetId ? apiOptional<StudioAsset>(`/studio/assets/${assetId}`) : Promise.resolve(null),
  ]);
  // Group by scope + kind so each drawing's version chain reads top to bottom.
  const sorted = [...rows].sort((a, b) =>
    [a.kind, a.building, a.floor ?? -99, a.unit ?? "", -a.version].join("|") <
    [b.kind, b.building, b.floor ?? -99, b.unit ?? "", -b.version].join("|")
      ? -1
      : 1,
  );
  return (
    <div className="bn-enter grid gap-5">
      <PageHeader
        eyebrow={t("studio.eyebrow")}
        title={t("studio.nav.versions")}
        description={t("studio.versions.hint")}
      />
      <StudioScope action="/studio/versions" locale={locale} projects={projects} project={project} />
      {selected && history && (
        <Card data-testid="asset-history">
          <CardHeader>
            <div>
              <CardTitle>
                {t("studio.versions.historyOf", { file: selected.filename, version: selected.version })}
              </CardTitle>
              <CardDescription>{t("studio.versions.historyHint")}</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Link
              href={`/studio/reviews/${selected.id}`}
              className="mb-3 inline-block text-sm text-primary underline"
            >
              {t("p04.lifecycle.title")}
            </Link>
            <Table label={t("studio.assets.history")}>
              <THead>
                <tr>
                  <Th>{t("studio.versions.when")}</Th>
                  <Th>{t("studio.versions.action")}</Th>
                  <Th>{t("studio.versions.who")}</Th>
                  <Th>{t("studio.versions.changes")}</Th>
                </tr>
              </THead>
              <tbody>
                {history.map((h, i) => (
                  <Tr key={i}>
                    <Td className="text-xs whitespace-nowrap">{formatDateTime(h.at, locale)}</Td>
                    <Td className="font-semibold">{t(`studio.versions.actions.${h.action}` as never)}</Td>
                    <Td className="text-xs">
                      {h.actor ?? "—"}
                      {h.role && (
                        <span className="block text-muted-foreground">{t(`roles.${h.role}` as never)}</span>
                      )}
                    </Td>
                    <Td className="text-xs">
                      {h.fields.join(", ")}
                      {h.reason && <span className="block text-muted-foreground">{h.reason}</span>}
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          </CardContent>
        </Card>
      )}
      <AssetTable rows={sorted} locale={locale} label={t("studio.nav.versions")} />
    </div>
  );
}
