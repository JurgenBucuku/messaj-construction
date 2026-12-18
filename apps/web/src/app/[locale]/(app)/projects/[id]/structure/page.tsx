import { Building2, Combine, History, Layers, Pencil, Plus, Tag } from "lucide-react";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ArchiveButton, ProjectFields, SplitButton, UnitFields } from "@/components/authoring/forms";
import { HistoryPanel } from "@/components/history-panel";
import { guardSection } from "@/components/no-access";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldRow, Input, Textarea } from "@/components/ui/form";
import { EmptyState, PageHeader } from "@/components/ui/layout";
import { Modal } from "@/components/ui/modal";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import {
  createBuilding,
  createEntrance,
  createFloor,
  createUnit,
  mergeUnits,
  renameUnitCode,
  updateBuilding,
  updateFloor,
  updateProject,
  updateUnit,
} from "@/lib/actions";
import { api, ApiError, type Project } from "@/lib/api";
import { nextFloorLevel, type HistoryEvent, type StructureBuilding } from "@/lib/authoring";
import { AUTHORING_PERMISSIONS } from "@/lib/rbac";
import { can, getMe } from "@/lib/session";
import { formatArea, formatEuro, localized } from "@/lib/utils";

const HISTORY_TYPES = ["projects", "buildings", "entrances", "floors", "units"];

/**
 * Manual, step-by-step authoring of a project's hierarchy: buildings -> entrances/floors ->
 * units. Every form uses the same server-side validation as the Excel import (ADR 0014);
 * every change is audited and shown in the history panel.
 */
export default async function ProjectStructure({
  params,
  searchParams,
}: PageProps<"/[locale]/projects/[id]/structure">) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("projects");
  if (denied) return denied;
  const me = await getMe();
  const t = await getTranslations();
  if (!can(me, AUTHORING_PERMISSIONS.structure)) {
    return <EmptyState title={t("access.title")} description={t("authoring.noPermission")} />;
  }
  const mayUnits = can(me, AUTHORING_PERMISSIONS.units);
  const mayHistory = can(me, AUTHORING_PERMISSIONS.history);
  const sp = await searchParams;
  const [type, entityId] = String(sp.history ?? "").split(":");
  const historyType = HISTORY_TYPES.includes(type) ? type : "";
  let project: Project;
  let buildings: StructureBuilding[];
  try {
    [project, buildings] = await Promise.all([
      api<Project>(`/projects/${id}`),
      api<StructureBuilding[]>(`/projects/${id}/structure`),
    ]);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) notFound();
    throw e;
  }
  const qs = new URLSearchParams(historyType ? { entity_type: historyType } : {});
  if (historyType && entityId) qs.set("entity_id", entityId);
  const events = mayHistory ? await api<HistoryEvent[]>(`/projects/${id}/history?${qs}`) : [];
  const labels: Record<string, string> = { [project.id]: project.code };
  for (const b of buildings) {
    labels[b.id] = b.code;
    for (const e of b.entrances) labels[e.id] = `${b.code} · ${e.code}`;
    for (const f of b.floors) {
      labels[f.id] = `${b.code} · ${localized(f.label, locale) || f.level}`;
      for (const u of f.units) labels[u.id] = u.code;
    }
  }
  const historyHref = (kind: string, target: string) =>
    `/projects/${id}/structure?history=${kind}:${target}#history`;
  const historyLink = (kind: string, target: string) =>
    !mayHistory ? null : (
      <Link href={historyHref(kind, target)} className={buttonVariants({ variant: "ghost", size: "sm" })}>
        <History aria-hidden /> {t("authoring.history")}
      </Link>
    );
  const name = localized(project.name, locale);

  return (
    <div className="bn-enter grid gap-6">
      <Link
        href={`/projects/${id}`}
        className="text-xs font-semibold text-muted-foreground hover:text-foreground"
      >
        ← {name}
      </Link>
      <PageHeader
        eyebrow={`${project.code} · ${t(`projects.status.${project.status}` as never)}`}
        title={t("authoring.title")}
        description={t("authoring.subtitle")}
        actions={
          <>
            {!project.is_published && <Badge tone="warning">{t("authoring.draft")}</Badge>}
            <Modal
              title={t("authoring.editProject")}
              description={project.code}
              wide
              trigger={
                <Button variant="outline">
                  <Pencil aria-hidden /> {t("authoring.editProject")}
                </Button>
              }
            >
              <ActionForm action={updateProject} submitLabel={t("common.save")}>
                <input type="hidden" name="id" value={project.id} />
                <ProjectFields project={project} />
              </ActionForm>
            </Modal>
            <Link href={`/projects/import?project=${id}`} className={buttonVariants({ variant: "outline" })}>
              {t("projects.importCenter")}
            </Link>
          </>
        }
      />

      <Card>
        <CardHeader>
          <div>
            <CardTitle className="flex items-center gap-2">
              <Building2 className="size-4" aria-hidden /> {t("authoring.addBuilding")}
            </CardTitle>
            <CardDescription>{t("authoring.steps")}</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <ActionForm action={createBuilding} submitLabel={t("authoring.addBuilding")}>
            <input type="hidden" name="project_id" value={id} />
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label={t("authoring.buildingCode")} required hint={t("authoring.codeHint", { max: 16 })}>
                <Input name="building_code" required maxLength={16} placeholder="A" />
              </Field>
              <Field label={t("authoring.nameSq")}>
                <Input name="name_sq" maxLength={200} />
              </Field>
              <Field label={t("authoring.nameEn")}>
                <Input name="name_en" maxLength={200} />
              </Field>
            </div>
          </ActionForm>
        </CardContent>
      </Card>

      {buildings.length === 0 && <EmptyState icon={Building2} title={t("authoring.noBuildings")} />}

      {buildings.map((b) => {
        const activeEntrances = b.entrances.filter((e) => !e.is_archived).map((e) => e.code);
        const floorOptions = b.floors
          .filter((f) => !f.is_archived)
          .map((f) => ({ id: f.id, label: localized(f.label, locale) || String(f.level) }));
        return (
          <Card key={b.id} data-building={b.code} className={b.is_archived ? "opacity-70" : undefined}>
            <CardHeader>
              <div>
                <CardTitle className="flex flex-wrap items-center gap-2">
                  {b.code} · {localized(b.name, locale)}
                  {b.is_archived && <Badge tone="neutral">{t("authoring.archived")}</Badge>}
                </CardTitle>
                <CardDescription>
                  {t("authoring.buildingSummary", {
                    floors: b.floors.length,
                    units: b.floors.reduce((n, f) => n + f.units.length, 0),
                  })}
                </CardDescription>
              </div>
              <div className="flex flex-wrap gap-1">
                <Modal
                  title={t("authoring.renameBuilding")}
                  description={b.code}
                  trigger={
                    <Button size="sm" variant="ghost">
                      <Pencil aria-hidden /> {t("common.edit")}
                    </Button>
                  }
                >
                  <ActionForm action={updateBuilding} submitLabel={t("common.save")}>
                    <input type="hidden" name="id" value={b.id} />
                    <FieldRow>
                      <Field label={t("authoring.nameSq")}>
                        <Input name="name_sq" maxLength={200} defaultValue={b.name.sq ?? ""} />
                      </Field>
                      <Field label={t("authoring.nameEn")}>
                        <Input name="name_en" maxLength={200} defaultValue={b.name.en ?? ""} />
                      </Field>
                    </FieldRow>
                  </ActionForm>
                </Modal>
                {historyLink("buildings", b.id)}
                <ArchiveButton kind="buildings" id={b.id} archived={b.is_archived} label={b.code} />
              </div>
            </CardHeader>
            <CardContent className="grid gap-6">
              <section className="grid gap-3" aria-label={t("projects.entrances")}>
                <h3 className="text-sm font-bold">{t("projects.entrances")}</h3>
                <ul className="flex flex-wrap gap-2">
                  {b.entrances.map((e) => (
                    <li
                      key={e.id}
                      className="flex items-center gap-1 rounded-full border border-border py-0.5 pr-1 pl-3 text-sm"
                    >
                      <b>{e.code}</b>
                      {e.is_archived && <Badge tone="neutral">{t("authoring.archived")}</Badge>}
                      <ArchiveButton kind="entrances" id={e.id} archived={e.is_archived} label={e.code} />
                    </li>
                  ))}
                  {b.entrances.length === 0 && (
                    <li className="text-sm text-muted-foreground">{t("authoring.noEntrances")}</li>
                  )}
                </ul>
                {!b.is_archived && (
                  <ActionForm action={createEntrance} submitLabel={t("authoring.addEntrance")} inline>
                    <input type="hidden" name="building_id" value={b.id} />
                    <Input
                      name="entrance_code"
                      required
                      maxLength={8}
                      placeholder="01"
                      aria-label={t("authoring.entranceCode")}
                      className="mr-2 h-8 w-28"
                    />
                  </ActionForm>
                )}
              </section>

              {!b.is_archived && (
                <section className="grid gap-3 rounded-lg border border-dashed border-border p-4">
                  <h3 className="flex items-center gap-2 text-sm font-bold">
                    <Layers className="size-4" aria-hidden /> {t("authoring.addFloor")}
                  </h3>
                  <ActionForm action={createFloor} submitLabel={t("authoring.addFloor")}>
                    <input type="hidden" name="building_id" value={b.id} />
                    <div className="grid gap-4 sm:grid-cols-3">
                      <Field label={t("authoring.floorLevel")} required hint={t("authoring.floorLevelHint")}>
                        <Input
                          name="floor_level"
                          type="number"
                          required
                          min={-10}
                          max={200}
                          step={1}
                          defaultValue={nextFloorLevel(b.floors)}
                        />
                      </Field>
                      <Field label={t("authoring.labelSq")}>
                        <Input name="label_sq" maxLength={100} />
                      </Field>
                      <Field label={t("authoring.labelEn")}>
                        <Input name="label_en" maxLength={100} />
                      </Field>
                    </div>
                  </ActionForm>
                </section>
              )}

              {b.floors.map((f) => {
                const floorName = localized(f.label, locale) || String(f.level);
                const free = f.units.filter((u) => !u.is_archived && !u.locked);
                const codeOf = new Map(f.units.map((u) => [u.id, u.code]));
                const mergedTargets = new Set(
                  f.units.map((u) => u.merged_into_id).filter((v): v is string => !!v),
                );
                return (
                  <section
                    key={f.id}
                    data-floor={f.level}
                    className="grid gap-3 border-t border-border pt-4"
                    aria-label={floorName}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="flex items-center gap-2 font-bold">
                        {floorName}
                        <span className="text-xs font-normal text-muted-foreground">
                          {t("authoring.level")} {f.level}
                        </span>
                        {f.is_archived && <Badge tone="neutral">{t("authoring.archived")}</Badge>}
                      </h3>
                      <div className="flex flex-wrap gap-1">
                        {mayUnits && !f.is_archived && !b.is_archived && (
                          <Modal
                            title={t("authoring.addUnit")}
                            description={`${b.code} · ${floorName}`}
                            wide
                            trigger={
                              <Button size="sm">
                                <Plus aria-hidden /> {t("authoring.addUnit")}
                              </Button>
                            }
                          >
                            <ActionForm action={createUnit} submitLabel={t("authoring.addUnit")}>
                              <input type="hidden" name="floor_id" value={f.id} />
                              <UnitFields unit={null} entrances={activeEntrances} />
                            </ActionForm>
                          </Modal>
                        )}
                        {mayUnits && !f.is_archived && !b.is_archived && free.length >= 2 && (
                          <Modal
                            title={t("authoring.mergeTitle", { floor: `${b.code} · ${floorName}` })}
                            description={t("authoring.mergeHint")}
                            wide
                            trigger={
                              <Button size="sm" variant="outline">
                                <Combine aria-hidden /> {t("authoring.mergeUnits")}
                              </Button>
                            }
                          >
                            <ActionForm action={mergeUnits} submitLabel={t("authoring.mergeUnits")}>
                              <fieldset className="grid gap-2">
                                <legend className="mb-1 text-sm font-semibold">
                                  {t("authoring.mergeSelect")}
                                </legend>
                                <div className="grid gap-1 sm:grid-cols-2">
                                  {free.map((u) => (
                                    <label
                                      key={u.id}
                                      className="flex items-center gap-2 rounded-md border border-border px-3 py-2 text-sm"
                                    >
                                      <input type="checkbox" name="unit_ids" value={u.id} />
                                      <b>{u.code}</b>
                                      <span className="text-muted-foreground">
                                        {u.typology ?? ""} · {formatArea(u.net_area, locale)}
                                        {u.entrance_code ? ` · ${u.entrance_code}` : ""}
                                      </span>
                                    </label>
                                  ))}
                                </div>
                              </fieldset>
                              <FieldRow>
                                <Field
                                  label={t("authoring.mergeCode")}
                                  required
                                  hint={t("authoring.mergeCodeHint")}
                                >
                                  <Input name="code" required maxLength={32} />
                                </Field>
                                <Field label={t("inventory.typology")}>
                                  <Input name="typology" maxLength={16} placeholder="3+1" />
                                </Field>
                              </FieldRow>
                              <Field label={t("authoring.notes")} hint={t("authoring.mergeNotesHint")}>
                                <Textarea name="notes" maxLength={2000} />
                              </Field>
                              <Field label={t("authoring.reason")} required hint={t("common.auditedHint")}>
                                <Textarea name="reason" required minLength={3} maxLength={500} />
                              </Field>
                            </ActionForm>
                          </Modal>
                        )}
                        <Link
                          href={`/projects/${id}?building=${b.id}&floor=${f.id}#architecture`}
                          className={buttonVariants({ variant: "ghost", size: "sm" })}
                        >
                          {t("authoring.floorPlan")}
                        </Link>
                        <Modal
                          title={t("authoring.renameFloor")}
                          description={`${b.code} · ${t("authoring.level")} ${f.level}`}
                          trigger={
                            <Button size="sm" variant="ghost">
                              <Pencil aria-hidden /> {t("common.edit")}
                            </Button>
                          }
                        >
                          <ActionForm action={updateFloor} submitLabel={t("common.save")}>
                            <input type="hidden" name="id" value={f.id} />
                            <FieldRow>
                              <Field label={t("authoring.labelSq")}>
                                <Input name="label_sq" maxLength={100} defaultValue={f.label?.sq ?? ""} />
                              </Field>
                              <Field label={t("authoring.labelEn")}>
                                <Input name="label_en" maxLength={100} defaultValue={f.label?.en ?? ""} />
                              </Field>
                            </FieldRow>
                          </ActionForm>
                        </Modal>
                        {historyLink("floors", f.id)}
                        <ArchiveButton kind="floors" id={f.id} archived={f.is_archived} label={floorName} />
                      </div>
                    </div>
                    {f.units.length === 0 ? (
                      <p className="text-sm text-muted-foreground">{t("authoring.noUnits")}</p>
                    ) : (
                      <Table label={`${b.code} · ${floorName}`}>
                        <THead>
                          <tr>
                            <Th>{t("authoring.unitCode")}</Th>
                            <Th>{t("property.kind")}</Th>
                            <Th>{t("inventory.typology")}</Th>
                            <Th>{t("inventory.entrance")}</Th>
                            <Th className="text-right">{t("inventory.netArea")}</Th>
                            <Th className="text-right">{t("inventory.area")}</Th>
                            <Th className="text-right">{t("inventory.price")}</Th>
                            <Th>{t("common.status")}</Th>
                            <Th>{t("common.actions")}</Th>
                          </tr>
                        </THead>
                        <tbody>
                          {f.units.map((u) => (
                            <Tr
                              key={u.id}
                              data-unit={u.code}
                              className={u.is_archived ? "opacity-60" : undefined}
                            >
                              <Td>
                                <Link href={`/inventory/${u.id}`} className="font-bold hover:underline">
                                  {u.code}
                                </Link>
                              </Td>
                              <Td>{t(`unitType.${u.unit_type}` as never)}</Td>
                              <Td>{u.typology ?? "—"}</Td>
                              <Td>{u.entrance_code ?? "—"}</Td>
                              <Td numeric>{formatArea(u.net_area, locale)}</Td>
                              <Td numeric>{formatArea(u.gross_area, locale)}</Td>
                              <Td numeric>{u.list_price ? formatEuro(u.list_price, locale) : "—"}</Td>
                              <Td>
                                <Badge status={u.status}>{t(`status.${u.status}` as never)}</Badge>{" "}
                                {u.merged_into_id ? (
                                  <Badge tone="neutral">
                                    {t("authoring.mergedInto", {
                                      code: codeOf.get(u.merged_into_id) ?? "—",
                                    })}
                                  </Badge>
                                ) : (
                                  u.is_archived && <Badge tone="neutral">{t("authoring.archived")}</Badge>
                                )}
                              </Td>
                              <Td>
                                <div className="flex flex-wrap gap-1">
                                  {mayUnits && !u.is_archived && (
                                    <Modal
                                      title={t("authoring.editUnit", { code: u.code })}
                                      description={t("authoring.editUnitHint")}
                                      wide
                                      trigger={
                                        <Button size="sm" variant="ghost">
                                          <Pencil aria-hidden /> {t("common.edit")}
                                        </Button>
                                      }
                                    >
                                      {u.locked ? (
                                        <UnitFields unit={u} entrances={activeEntrances} />
                                      ) : (
                                        <ActionForm action={updateUnit} submitLabel={t("common.save")}>
                                          <input type="hidden" name="id" value={u.id} />
                                          <input type="hidden" name="version" value={u.version} />
                                          <UnitFields
                                            unit={u}
                                            entrances={activeEntrances}
                                            floors={floorOptions.map((o) => ({
                                              ...o,
                                              current: o.id === f.id,
                                            }))}
                                          />
                                        </ActionForm>
                                      )}
                                    </Modal>
                                  )}
                                  {mayUnits && !u.is_archived && (
                                    <Modal
                                      title={t("authoring.changeCode", { code: u.code })}
                                      description={t("authoring.changeCodeHint")}
                                      trigger={
                                        <Button size="sm" variant="ghost">
                                          <Tag aria-hidden /> {t("authoring.changeCodeShort")}
                                        </Button>
                                      }
                                    >
                                      <ActionForm action={renameUnitCode} submitLabel={t("common.save")}>
                                        <input type="hidden" name="id" value={u.id} />
                                        <input type="hidden" name="version" value={u.version} />
                                        <Field label={t("authoring.newCode")} required>
                                          <Input
                                            name="code"
                                            required
                                            maxLength={32}
                                            defaultValue={u.code}
                                            className="uppercase"
                                          />
                                        </Field>
                                        <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                                          <Textarea name="reason" required minLength={3} />
                                        </Field>
                                      </ActionForm>
                                    </Modal>
                                  )}
                                  {historyLink("units", u.id)}
                                  {mayUnits && !u.locked && !u.is_archived && mergedTargets.has(u.id) && (
                                    <SplitButton id={u.id} code={u.code} />
                                  )}
                                  {mayUnits &&
                                    !u.locked &&
                                    !u.merged_into_id &&
                                    !(mergedTargets.has(u.id) && !u.is_archived) && (
                                      <ArchiveButton
                                        kind="units"
                                        id={u.id}
                                        archived={u.is_archived}
                                        label={u.code}
                                      />
                                    )}
                                </div>
                              </Td>
                            </Tr>
                          ))}
                        </tbody>
                      </Table>
                    )}
                  </section>
                );
              })}
            </CardContent>
          </Card>
        );
      })}

      {mayHistory && (
        <div id="history" className="grid scroll-mt-20 gap-2">
          {historyType && (
            <Link href={`/projects/${id}/structure#history`} className="text-xs font-semibold text-primary">
              {t("authoring.allHistory")}
            </Link>
          )}
          <HistoryPanel
            events={events}
            labels={labels}
            title={
              historyType && entityId
                ? t("authoring.historyOf", { label: labels[entityId] ?? entityId })
                : t("authoring.projectHistory")
            }
          />
        </div>
      )}
    </div>
  );
}
