import { getTranslations, setRequestLocale } from "next-intl/server";
import { ArchitectureEditor, REVIEW_TONE, type Draft } from "@/components/architecture-editor";
import { ConfigurationPanel } from "@/components/studio/configuration-panel";
import { Badge } from "@/components/ui/badge";
import { EmptyState, PageHeader } from "@/components/ui/layout";
import { Link } from "@/i18n/navigation";
import { getMe } from "@/lib/session";
import { assetPerms } from "@/lib/studio";
import { floorPlanLinks, loadProject, param } from "@/lib/studio-data";
import { localized } from "@/lib/utils";

const views = ["RENDER", "SECTION", "FLOOR_PLAN_SVG", "UNIT_PLAN", "ATTACHMENT", "CAD", "GALLERY", "VIDEO"];

export default async function ArchitecturalWorkspace({
  params,
  searchParams,
}: PageProps<"/[locale]/studio/workspace">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const search = await searchParams;
  const [t, me, data] = await Promise.all([getTranslations(), getMe(), loadProject(search)]);
  const { project, projects, buildings, units, assets } = data;
  const selected = assets.find((asset) => asset.id === param(search, "asset"));
  const building =
    buildings.find((b) => b.id === (selected?.building_id ?? param(search, "building"))) ?? buildings[0];
  const floor = building?.floors.find((f) => f.id === (selected?.floor_id ?? param(search, "floor")));
  const entrance =
    selected?.entrance_code ?? building?.entrances.find((code) => code === param(search, "entrance"));
  const unit = units.find(
    (row) => row.id === (selected?.unit_id ?? param(search, "unit")) && row.building_id === building?.id,
  );
  const query = param(search, "q").trim().toLowerCase();
  const kind =
    selected?.kind ??
    (views.includes(param(search, "kind")) ? param(search, "kind") : unit ? "UNIT_PLAN" : "");
  const href = (values: Record<string, string> = {}) =>
    `/studio/workspace?${new URLSearchParams({ project: project?.id ?? "", ...(query ? { q: query } : {}), ...values })}`;
  const plans = project
    ? floorPlanLinks(assets, project.id, (a) => `${a.filename} · v${a.version}`, entrance)
    : {};
  const node = (asset: Draft) => (
    <li key={asset.id}>
      <Link
        href={href({ asset: asset.id })}
        aria-current={selected?.id === asset.id ? "page" : undefined}
        className="flex flex-wrap items-center gap-2 rounded p-1 hover:bg-muted aria-[current=page]:bg-muted"
      >
        <span className="min-w-0 break-words">
          {asset.filename} · v{asset.version}
          {asset.lighting && asset.lighting !== "DAY" && ` · ${t(`p04.lighting_${asset.lighting}`)}`}
        </span>
        <Badge tone={REVIEW_TONE[asset.review_status ?? "DRAFT"] ?? "neutral"}>
          {t(`architecture.status.${asset.review_status ?? "DRAFT"}` as never)}
        </Badge>
      </Link>
    </li>
  );
  const matches = (value: string) => !query || value.toLowerCase().includes(query);
  return (
    <div className="grid gap-4">
      <PageHeader title={t("studio.nav.workspace")} description={t("p04.workspaceGuide")} />
      <nav aria-label={t("p04.context")} className="flex flex-wrap gap-2 text-sm text-muted-foreground">
        {[project?.code, building?.code, entrance, floor?.level, unit?.code]
          .filter((part) => part != null)
          .map((part, i) => (
            <span key={i}>
              {i > 0 ? " / " : ""}
              {part}
            </span>
          ))}
      </nav>
      {project && assetPerms(me).map && <ConfigurationPanel key={project.id} project={project.id} />}
      <div className="grid gap-4 lg:grid-cols-[minmax(13rem,17rem)_minmax(0,1fr)]">
        <aside
          className="grid content-start gap-3 rounded-xl border border-border bg-card p-3 text-sm"
          aria-label={t("p04.projectTree")}
        >
          <h2 className="font-semibold">{t("p04.projectTree")}</h2>
          <form method="get" data-query-form action={`/${locale}/studio/workspace`} className="flex gap-1">
            <input type="hidden" name="project" value={project?.id ?? ""} />
            <input
              type="search"
              name="q"
              defaultValue={param(search, "q")}
              aria-label={t("p04.searchTree")}
              className="min-w-0 flex-1 rounded border border-border bg-background px-2"
            />
            <button type="submit" className="rounded px-2 py-1 text-primary">
              {t("p04.search")}
            </button>
          </form>
          {projects.map((item) =>
            item.id !== project?.id ? (
              <Link
                key={item.id}
                href={href({ project: item.id })}
                className="font-medium text-primary hover:underline"
              >
                {item.code} · {localized(item.name, locale)}
              </Link>
            ) : (
              <details key={item.id} open>
                <summary className="cursor-pointer font-semibold">
                  {item.code} · {localized(item.name, locale)}
                </summary>
                {buildings.map((b) => {
                  const buildingAssets = assets.filter(
                    (asset) =>
                      asset.building_id === b.id && matches(`${asset.filename} ${asset.view_key ?? ""}`),
                  );
                  return (
                    <details
                      key={b.id}
                      open={b.id === building?.id || Boolean(query)}
                      className="ms-2 mt-2 border-s border-border ps-2"
                    >
                      <summary className="cursor-pointer font-medium">
                        {t("architecture.building_id")} {b.code}
                      </summary>
                      <ul className="ms-2 grid gap-1">
                        {buildingAssets.filter((asset) => !asset.floor_id && !asset.unit_id).map(node)}
                        <li>
                          <Link
                            href={href({ building: b.id, kind: "RENDER" })}
                            className="text-primary underline"
                          >
                            {t("p04.addView")}
                          </Link>
                        </li>
                      </ul>
                      {[null, ...b.entrances].map((code) => (
                        <details
                          key={code ?? "common"}
                          open={code === (entrance ?? null) || Boolean(query)}
                          className="ms-2 mt-1"
                        >
                          <summary className="cursor-pointer">
                            {code ? `${t("architecture.entrance")} ${code}` : t("p04.buildingLevel")}
                          </summary>
                          {b.floors.map((f) => {
                            const scoped = units.filter(
                              (u) =>
                                u.floor_id === f.id && (u.entrance_code ?? null) === code && matches(u.code),
                            );
                            const drawings = buildingAssets.filter(
                              (a) => a.floor_id === f.id && !a.unit_id && (a.entrance_code ?? null) === code,
                            );
                            if (query && !scoped.length && !drawings.length) return null;
                            return (
                              <details
                                key={f.id}
                                open={floor?.id === f.id || Boolean(query)}
                                className="ms-2"
                              >
                                <summary className="cursor-pointer">
                                  {t("architecture.floor_id")} {f.level}
                                </summary>
                                <ul className="ms-3 grid gap-1">
                                  {drawings.map(node)}
                                  <li>
                                    <Link
                                      href={href({
                                        building: b.id,
                                        entrance: code ?? "",
                                        floor: f.id,
                                        kind: "FLOOR_PLAN_SVG",
                                      })}
                                      className="text-primary underline"
                                    >
                                      {t("p04.addView")}
                                    </Link>
                                  </li>
                                  {scoped.map((u) => (
                                    <li key={u.id}>
                                      <details open={unit?.id === u.id}>
                                        <summary className="cursor-pointer">
                                          {u.code} {u.typology && `· ${u.typology}`}
                                        </summary>
                                        <ul className="ms-3">
                                          {buildingAssets.filter((asset) => asset.unit_id === u.id).map(node)}
                                          <li>
                                            <Link
                                              href={href({
                                                building: b.id,
                                                entrance: code ?? "",
                                                floor: f.id,
                                                unit: u.id,
                                                kind: "UNIT_PLAN",
                                              })}
                                              className="text-primary underline"
                                            >
                                              {t("p04.addView")}
                                            </Link>
                                          </li>
                                        </ul>
                                      </details>
                                    </li>
                                  ))}
                                </ul>
                              </details>
                            );
                          })}
                        </details>
                      ))}
                    </details>
                  );
                })}
              </details>
            ),
          )}
          <Link href="/projects/import" className="text-primary underline">
            {t("p04.importProject")}
          </Link>
        </aside>
        {project && building ? (
          <ArchitectureEditor
            key={href({
              asset: selected?.id ?? "",
              building: building.id,
              floor: floor?.id ?? "",
              entrance: entrance ?? "",
              kind,
            })}
            assets={assets}
            buildings={buildings}
            units={units}
            perms={assetPerms(me)}
            floorPlans={plans}
            initial={{
              asset: selected?.id,
              building: building.id,
              entrance,
              floor: floor?.id,
              unit: unit?.id,
              kind: kind || undefined,
              viewKey: selected?.view_key,
            }}
          />
        ) : (
          <EmptyState title={t("studio.scope.none")} />
        )}
      </div>
    </div>
  );
}
