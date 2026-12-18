import { Layers3, Map as MapIcon, Rows3, Search } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { StatusBar } from "@/components/charts";
import { InventoryExplorer, type PlanUnit } from "@/components/explorer/inventory-explorer";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { FilterForm } from "@/components/ui/filter-form";
import { Field, Input, Select } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { EmptyState, LinkTabs, PageHeader } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { ExportLink } from "@/components/export-link";
import { Link } from "@/i18n/navigation";
import {
  api,
  apiOptional,
  type Building,
  type BuildingStats,
  type Project,
  type Unit,
  UNIT_STATUSES,
  UNIT_TYPES,
} from "@/lib/api";
import type { PublishedAsset } from "@/lib/public-types";
import { perspectivesFor, resolveDrawing } from "@/lib/architecture-resolution";
import { cn, formatArea, formatEuro, localized } from "@/lib/utils";
import { floorLabels, floorName as floorNameOf } from "@/lib/floor-name";

type View = "stack" | "plan" | "table";

async function loadPlanSnapshot(floor: string) {
  const units = await apiOptional<PlanUnit[]>(`/floors/${floor}/plan-details`).catch(() => null);
  return units ? { units, at: Date.now() } : null;
}

export default async function InventoryPage({ params, searchParams }: PageProps<"/[locale]/inventory">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const one = (k: string) => (typeof sp[k] === "string" ? (sp[k] as string) : "");
  const t = await getTranslations();
  const projects = await api<Project[]>("/projects");
  const project = projects.find((p) => p.id === one("project")) ?? projects[0];
  if (!project) return <EmptyState title={t("inventory.noProjects")} />;

  const view: View = (["stack", "plan", "table"] as const).find((v) => v === one("view")) ?? "stack";
  const [buildings, allUnits, stats] = await Promise.all([
    api<Building[]>(`/projects/${project.id}/buildings`),
    api<Unit[]>(`/units?project_id=${project.id}`),
    apiOptional<BuildingStats[]>(`/reports/inventory-stats?project_id=${project.id}`),
  ]);
  const floors = [...new Set(buildings.flatMap((b) => b.floors.map((f) => f.level)))].sort((a, b) => b - a);
  const entrances = [...new Set(buildings.flatMap((b) => b.entrances))];
  const floorParam = one("floor");
  const floor =
    floorParam !== "" && floors.includes(Number(floorParam))
      ? Number(floorParam)
      : (floors.filter((f) => f > 0).at(-1) ?? floors.at(-1) ?? 1);
  const building = one("building");
  // Real floor names (e.g. "Kati 6''") of the chosen building, else of the first that names it.
  const labels = floorLabels(
    [...buildings]
      .sort((a, b) => Number(b.id === building) - Number(a.id === building))
      .flatMap((b) => b.floors),
  );
  const floorWords = { ground: t("plan.ground"), basement: t("plan.basement"), floor: t("inventory.floor") };
  const floorName = (f: number) => floorNameOf(f, labels.get(f), locale, floorWords);
  const unitType = one("unit_type");
  const status = one("status");
  const entrance = one("entrance");
  const q = one("q").toLowerCase();
  const typology = one("typology");
  const typologies = [...new Set(allUnits.map((u) => u.typology).filter(Boolean))].sort() as string[];

  const filtered = allUnits.filter(
    (u) =>
      (!status || u.status === status) &&
      (!entrance || u.entrance_code === entrance) &&
      (!typology || u.typology === typology) &&
      (!building || u.building_id === building) &&
      (!unitType || u.unit_type === unitType) &&
      (!q || u.code.toLowerCase().includes(q)),
  );
  const counts = Object.fromEntries(
    UNIT_STATUSES.map((s) => [s, allUnits.filter((u) => u.status === s).length]),
  );
  // FR-019: the plan view uses the same published architectural assets and polygons as the
  // public website (drafts additionally for editors), keyed by floor and unit ids.
  const planBuilding =
    buildings.find((b) => b.id === building) ??
    buildings.find((b) => b.floors.some((f) => f.level === floor)) ??
    buildings[0];
  const planFloor = planBuilding?.floors.find((f) => f.level === floor);
  const [assets, snapshot] =
    view === "plan"
      ? await Promise.all([
          apiOptional<PublishedAsset[]>(`/architecture/${project.id}/explorer?drafts=true`),
          planFloor ? loadPlanSnapshot(planFloor.id) : Promise.resolve(null),
        ])
      : [null, null];
  const scope = { buildingId: planBuilding?.id, entrance, drafts: true };
  const perspectives = perspectivesFor(assets ?? [], scope);
  const perspective = perspectives.find(({ id }) => id === one("perspective")) ?? perspectives[0];
  const facadeAsset = perspective?.asset ?? null;
  const details = snapshot?.units;
  const primaryPlan = resolveDrawing(assets ?? [], {
    ...scope,
    floorId: planFloor?.id,
    kind: "FLOOR_PLAN_SVG",
  });
  const planResolution =
    !entrance && primaryPlan.status === "unavailable" && planBuilding?.entrances.length === 1
      ? resolveDrawing(assets ?? [], {
          ...scope,
          entrance: planBuilding.entrances[0],
          floorId: planFloor?.id,
          kind: "FLOOR_PLAN_SVG",
        })
      : primaryPlan;
  const planAsset = planFloor ? planResolution.asset : null;
  const scopedDetails = (details ?? []).filter(
    (unit) => !entrance || allUnits.some((item) => item.id === unit.id && item.entrance_code === entrance),
  );
  const unitPlans: Record<string, string> = {};
  for (const unit of allUnits) {
    const { asset } = resolveDrawing(assets ?? [], {
      kind: "UNIT_PLAN",
      unitId: unit.id,
      buildingId: unit.building_id,
      entrance: unit.entrance_code,
    });
    if (asset) unitPlans[unit.id] = asset.id;
  }
  const base = `/inventory?project=${project.id}`;
  const keep = (extra: Record<string, string | number>) => {
    const p = new URLSearchParams({
      project: project.id,
      floor: String(floor),
      status,
      entrance,
      q: one("q"),
      typology,
      building,
      unit_type: unitType,
      view,
      perspective: perspective?.id ?? one("perspective"),
      ...Object.fromEntries(Object.entries(extra).map(([k, v]) => [k, String(v)])),
    });
    for (const [k, v] of [...p.entries()]) if (!v) p.delete(k);
    return `/inventory?${p}`;
  };

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("inventory.eyebrow")}
        title={t("inventory.title")}
        description={t("inventory.subtitle")}
        actions={<ExportLink kind="units" variant="outline" label={t("common.exportCsv")} />}
      />

      <Card>
        <CardContent className="grid gap-5 pt-5">
          <FilterForm action={`/${locale}/inventory`}>
            <input type="hidden" name="view" value={view} />
            <input type="hidden" name="floor" value={floor} />
            <Field label={t("inventory.project")} className="min-w-48">
              <Lookup
                name="project"
                defaultValue={project.id}
                options={projects.map((p) => ({
                  value: p.id,
                  label: localized(p.name, locale),
                  keywords: [p.code],
                }))}
              />
            </Field>
            {buildings.length > 1 && (
              <Field label={t("plan.building")} className="min-w-40">
                <Lookup
                  name="building"
                  defaultValue={building}
                  emptyOption={t("common.all")}
                  options={buildings.map((b) => ({
                    value: b.id,
                    label: localized(b.name, locale) || b.code,
                    keywords: [b.code],
                  }))}
                />
              </Field>
            )}
            <Field label={t("plan.unitType")}>
              <Select name="unit_type" defaultValue={unitType}>
                <option value="">{t("common.all")}</option>
                {UNIT_TYPES.map((ut) => (
                  <option key={ut} value={ut}>
                    {t(`unitType.${ut}`)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t("inventory.entrance")} className="min-w-36">
              <Lookup
                name="entrance"
                defaultValue={entrance}
                emptyOption={t("common.all")}
                options={entrances.map((e) => ({ value: e, label: e }))}
              />
            </Field>
            <Field label={t("inventory.typology")}>
              <Select name="typology" defaultValue={typology}>
                <option value="">{t("common.all")}</option>
                {typologies.map((ty) => (
                  <option key={ty} value={ty}>
                    {ty}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t("inventory.status")}>
              <Select name="status" defaultValue={status}>
                <option value="">{t("common.all")}</option>
                {UNIT_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {t(`status.${s}`)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t("inventory.search")} className="min-w-44 flex-1">
              <span className="relative">
                <Search
                  className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
                  aria-hidden
                />
                <Input name="q" type="search" defaultValue={one("q")} placeholder="A-3.02" className="pl-9" />
              </span>
            </Field>
            {(status || entrance || q || typology || building || unitType) && (
              <Link
                href={`${base}&view=${view}`}
                className={buttonVariants({ variant: "ghost", size: "sm" })}
              >
                {t("common.clear")}
              </Link>
            )}
          </FilterForm>
          <StatusBar counts={counts} />
        </CardContent>
      </Card>

      {stats && stats.length > 0 && (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {stats.map((b) => (
            <div key={b.building_id} className="rounded-lg border border-border bg-card p-4 shadow-card">
              <div className="flex items-baseline justify-between gap-2">
                <p className="font-bold">
                  {b.project_code} · {b.building_code}
                </p>
                <span className="tabular text-xs text-muted-foreground">
                  {b.total} {t("plan.units")}
                </span>
              </div>
              <dl className="mt-3 grid grid-cols-3 gap-2 text-xs">
                {(
                  [
                    ["status.AVAILABLE", b.available],
                    ["status.RESERVED", b.reserved],
                    ["status.CONTRACTED", b.contracted],
                    ["status.SOLD", b.sold],
                    ["status.CLEARING", b.clearing],
                    ["plan.unsold", b.unsold],
                  ] as const
                ).map(([k, v]) => (
                  <div key={k}>
                    <dt className="text-muted-foreground">{t(k)}</dt>
                    <dd className="tabular font-bold">{v}</dd>
                  </div>
                ))}
              </dl>
              <dl className="mt-3 grid grid-cols-2 gap-2 border-t border-border pt-3 text-xs">
                <div>
                  <dt className="text-muted-foreground">{t("plan.availableArea")}</dt>
                  <dd className="tabular font-bold">{formatArea(b.available_area, locale)}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">{t("plan.unsoldArea")}</dt>
                  <dd className="tabular font-bold">{formatArea(b.unsold_area, locale)}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">{t("terms.listPpm2")}</dt>
                  <dd className="tabular font-bold">
                    {b.list_price_per_m2 ? formatEuro(b.list_price_per_m2, locale) : "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">{t("plan.avgNegotiated")}</dt>
                  <dd className="tabular font-bold">
                    {b.negotiated_price_per_m2 ? formatEuro(b.negotiated_price_per_m2, locale) : "—"}
                  </dd>
                </div>
              </dl>
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <LinkTabs
          label={t("inventory.views")}
          active={view}
          tabs={[
            {
              key: "stack",
              label: (
                <>
                  <Layers3 className="size-3.5" aria-hidden /> {t("inventory.stack")}
                </>
              ),
              href: keep({ view: "stack" }),
            },
            {
              key: "plan",
              label: (
                <>
                  <MapIcon className="size-3.5" aria-hidden /> {t("inventory.plan")}
                </>
              ),
              href: keep({ view: "plan" }),
            },
            {
              key: "table",
              label: (
                <>
                  <Rows3 className="size-3.5" aria-hidden /> {t("inventory.table")}
                </>
              ),
              href: keep({ view: "table" }),
              count: filtered.length,
            },
          ]}
        />
        {view === "plan" && (
          <nav aria-label={t("inventory.floor")} className="flex flex-wrap gap-1">
            {[...floors].reverse().map((f) => (
              <Link
                key={f}
                href={keep({ floor: f })}
                scroll={false}
                aria-current={f === floor ? "page" : undefined}
                className={cn(
                  "grid h-8 min-w-8 place-items-center rounded-md border px-2 text-xs font-bold",
                  f === floor
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-border bg-card hover:border-primary/50",
                )}
                title={floorName(f)}
              >
                {f === 0 ? t("plan.groundShort") : f < 0 ? `${t("plan.basementShort")}${-f}` : f}
              </Link>
            ))}
          </nav>
        )}
      </div>

      {filtered.length === 0 ? (
        <EmptyState icon={Search} title={t("inventory.noUnits")} description={t("inventory.noUnitsHint")} />
      ) : view === "stack" ? (
        <StackingPlan
          units={filtered}
          floors={floors}
          locale={locale}
          t={t}
          floorParam={(f) => keep({ view: "plan", floor: f })}
        />
      ) : view === "plan" ? (
        <InventoryExplorer
          facade={facadeAsset}
          plan={planAsset}
          snapshotAt={snapshot?.at ?? null}
          perspectives={perspectives.map(({ id, key, kind }) => ({
            href: keep({ perspective: id }),
            label: `${t(`architecture.${kind}`)} · ${key}`,
            active: id === perspective?.id,
          }))}
          missingPlan={t(
            planResolution.status === "ambiguous" ? "p04.drawingAmbiguous" : "p04.drawingUnavailable",
          )}
          floorTitle={`${floorName(floor)} · ${planBuilding ? localized(planBuilding.name, locale) || planBuilding.code : ""}`}
          floorTargets={Object.fromEntries(
            (planBuilding?.floors ?? []).map((f) => [
              f.id,
              {
                href: keep({ view: "plan", floor: f.level, building: planBuilding!.id }),
                label: `${floorName(f.level)} · ${t("inventory.explorer.tip", { available: f.available, units: f.units })}`,
              },
            ]),
          )}
          unitTargets={Object.fromEntries(
            scopedDetails.map((u) => [
              u.id,
              {
                href: `/inventory/${u.id}`,
                status: u.status,
                label: `${u.code} · ${t(`status.${u.status}`)}`,
              },
            ]),
          )}
          details={scopedDetails}
          unitPlans={unitPlans}
        />
      ) : (
        <Table label={t("inventory.title")}>
          <THead>
            <tr>
              <Th>{t("inventory.unit")}</Th>
              <Th>{t("inventory.floor")}</Th>
              <Th>{t("inventory.typology")}</Th>
              <Th className="text-right">{t("inventory.netArea")}</Th>
              <Th className="text-right">{t("inventory.area")}</Th>
              <Th className="text-right">{t("inventory.price")}</Th>
              <Th className="text-right">€/m²</Th>
              <Th>{t("inventory.status")}</Th>
            </tr>
          </THead>
          <tbody>
            {filtered.map((u) => (
              <Tr key={u.id}>
                <Td>
                  <Link href={`/inventory/${u.id}`} className="font-bold hover:text-primary">
                    {u.code}
                  </Link>
                </Td>
                <Td>{u.floor_level}</Td>
                <Td>{u.typology}</Td>
                <Td numeric>{formatArea(u.net_area, locale)}</Td>
                <Td numeric>{formatArea(u.gross_area, locale)}</Td>
                <Td numeric className="font-semibold">
                  {formatEuro(u.list_price, locale)}
                </Td>
                <Td numeric className="text-muted-foreground">
                  {formatEuro(Number(u.list_price ?? 0) / Number(u.gross_area || 1), locale)}
                </Td>
                <Td>
                  <Badge status={u.status}>{t(`status.${u.status}`)}</Badge>
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}

/** Stacking plan: every floor as a row, every unit as a status-coloured cell. */
function StackingPlan({
  units,
  floors,
  locale,
  t,
  floorParam,
}: {
  units: Unit[];
  floors: number[];
  locale: string;
  t: Awaited<ReturnType<typeof getTranslations>>;
  floorParam: (f: number) => string;
}) {
  const bg: Record<string, string> = {
    AVAILABLE: "bg-status-available/20 border-status-available/50 hover:bg-status-available/35",
    RESERVED: "bg-status-reserved/20 border-status-reserved/60 hover:bg-status-reserved/35",
    CONTRACTED: "bg-status-contracted/20 border-status-contracted/50 hover:bg-status-contracted/35",
    SOLD: "bg-status-sold/20 border-status-sold/50 hover:bg-status-sold/35",
    BLOCKED: "bg-status-blocked/20 border-status-blocked/50 hover:bg-status-blocked/35",
  };
  const bar: Record<string, string> = {
    AVAILABLE: "bg-status-available",
    RESERVED: "bg-status-reserved",
    CONTRACTED: "bg-status-contracted",
    SOLD: "bg-status-sold",
    BLOCKED: "bg-status-blocked",
  };
  return (
    <Card className="bg-blueprint overflow-x-auto p-4 sm:p-6">
      <div className="grid min-w-[640px] gap-2">
        {floors.map((f) => {
          const row = units.filter((u) => u.floor_level === f).sort((a, b) => a.code.localeCompare(b.code));
          if (row.length === 0) return null;
          return (
            <div key={f} className="grid grid-cols-[64px_minmax(0,1fr)] items-stretch gap-3">
              <Link
                href={floorParam(f)}
                className="grid place-items-center rounded-md bg-muted text-xs font-bold text-muted-foreground hover:bg-secondary hover:text-secondary-foreground"
                title={t("inventory.openFloor")}
              >
                {t("inventory.floorShort")} {f}
              </Link>
              <div
                className="grid gap-2"
                style={{ gridTemplateColumns: `repeat(${row.length}, minmax(84px, 1fr))` }}
              >
                {row.map((u) => (
                  <Link
                    key={u.id}
                    href={`/inventory/${u.id}`}
                    title={`${u.code} · ${t(`status.${u.status}`)} · ${formatEuro(u.list_price, locale)}`}
                    className={cn(
                      "group relative overflow-hidden rounded-md border px-2.5 py-2 transition-all hover:-translate-y-0.5 hover:shadow-md",
                      bg[u.status],
                    )}
                  >
                    <span className={cn("absolute inset-x-0 top-0 h-1", bar[u.status])} aria-hidden />
                    <b className="block text-[13px]">{u.code}</b>
                    <span className="block text-[11px] text-foreground/70">
                      {u.typology} · {formatArea(u.gross_area, locale)}
                    </span>
                    <span className="tabular block text-[11px] font-semibold">
                      {formatEuro(u.list_price, locale)}
                    </span>
                    <span className="sr-only">{t(`status.${u.status}`)}</span>
                  </Link>
                ))}
              </div>
            </div>
          );
        })}
        <div
          className="mt-1 h-3 rounded-b-xl bg-[linear-gradient(90deg,transparent,var(--border),transparent)]"
          aria-hidden
        />
      </div>
    </Card>
  );
}
