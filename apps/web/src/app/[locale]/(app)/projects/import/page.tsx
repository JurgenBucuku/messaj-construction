import {
  ArrowLeft,
  Building2,
  Download,
  FileSpreadsheet,
  FileText,
  House,
  Images,
  LayoutGrid,
  PencilRuler,
  ScrollText,
  type LucideIcon,
} from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { guardSection } from "@/components/no-access";
import {
  BulkAssets,
  type OnbBuilding,
  type OnbUnit,
  type UploadTask,
} from "@/components/onboarding/bulk-assets";
import { ProjectPicker } from "@/components/onboarding/project-picker";
import { InventoryUpload, TemplateUpload } from "@/components/onboarding/uploaders";
import { AlbumAutoMap } from "@/components/onboarding/album-automap";
import { FloorAlbum } from "@/components/onboarding/floor-album";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/form";
import { EmptyState, LinkTabs, PageHeader } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import {
  activateTemplate,
  applyImport,
  cancelImport,
  reimportInventory,
  publishAsset,
  rejectAsset,
  submitAsset,
} from "@/lib/actions";
import { api, apiOptional, type Building, type Project, type Unit } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { formatDateTime, localized } from "@/lib/utils";

const TABS = ["start", "readiness", "inventory", "assets", "templates", "history"] as const;
/** Single-purpose uploads: what the person wants to bring in, and which asset kinds it makes. */
const TASKS: Record<UploadTask, { kinds: string[]; icon: LucideIcon }> = {
  GALLERY: { kinds: ["GALLERY"], icon: Images },
  RENDER: { kinds: ["RENDER"], icon: Building2 },
  FLOOR_PLAN_SVG: { kinds: ["FLOOR_PLAN_SVG"], icon: LayoutGrid },
  UNIT_PLAN: { kinds: ["UNIT_PLAN"], icon: House },
  DOCS: { kinds: ["ATTACHMENT", "CAD"], icon: FileText },
};
const TASK_KEYS = Object.keys(TASKS) as UploadTask[];
/** Order in which a project is normally filled: facade → floor plans → apartments → photos → documents. */
const HUB_ORDER: UploadTask[] = ["RENDER", "FLOOR_PLAN_SVG", "UNIT_PLAN", "GALLERY", "DOCS"];

function HubCard({
  href,
  icon: Icon,
  title,
  desc,
  status,
  cta,
}: {
  href: string;
  icon: LucideIcon;
  title: string;
  desc: string;
  status?: string;
  cta: string;
}) {
  return (
    <Link
      href={href}
      className="group grid content-start gap-3 rounded-2xl border border-border bg-card p-5 shadow-card transition-colors hover:border-primary"
    >
      <span className="grid size-10 place-items-center rounded-xl bg-primary/10 text-primary dark:text-secondary-foreground">
        <Icon className="size-5" aria-hidden />
      </span>
      <div>
        <h3 className="font-display text-lg font-semibold">{title}</h3>
        <p className="mt-1 text-sm text-muted-foreground">{desc}</p>
      </div>
      {status && <p className="text-xs font-semibold text-muted-foreground">{status}</p>}
      <span className="mt-1 text-sm font-bold text-primary group-hover:underline dark:text-secondary-foreground">
        {cta} →
      </span>
    </Link>
  );
}
type Issue = {
  sheet: string;
  row: number;
  field: string;
  level: "error" | "warning";
  code: string;
  params: Record<string, unknown>;
};
type PlanItem = {
  row?: number;
  code?: string;
  level?: number;
  action: string;
  changes?: string[];
  project?: string;
  building?: string;
};
type Batch = {
  id: string;
  status: string;
  filename: string;
  created_at: string;
  applied_at: string | null;
  summary: Record<string, unknown> & {
    errors?: number;
    warnings?: number;
    same_file_applied_before?: string | null;
  };
  issues?: Issue[];
  plan?: Record<string, PlanItem[]>;
};
type Readiness = {
  ready: boolean;
  missing: string[];
  items: {
    key: string;
    status: string;
    done: number | null;
    total: number | null;
    required: boolean;
    params: Record<string, unknown>;
  }[];
};
type Template = {
  id: string;
  code: string;
  contract_type: string;
  locale: string;
  version: number;
  status: string;
  filename: string;
  placeholders: string[];
  created_at: string;
};
type Draft = {
  id: string;
  kind: string;
  filename: string;
  version: number;
  published: boolean;
  review_status: string;
  review_note: string | null;
  processing_status: string;
  building_id: string;
  floor_id: string | null;
  created_at: string;
};

const STATUS_TONE: Record<string, "success" | "warning" | "neutral" | "info" | "danger"> = {
  PUBLISHED: "success",
  READY: "success",
  VALIDATED: "info",
  MAPPED: "info",
  UPLOADED: "warning",
  PROCESSING: "warning",
  MISSING: "neutral",
  REJECTED: "danger",
};
const PARAM_DEFAULTS = {
  value: "",
  places: "",
  max: "",
  exact: "",
  price: "",
  current: "",
  status: "",
  fields: "",
};

/**
 * Project Import Center: readiness, inventory workbook import (upload → validate → preview
 * → confirm), bulk architectural uploads with mapping review, contract templates, history.
 * Everything is enforced by the API; this page only hides what the role cannot do.
 */
export default async function ImportCenterPage({
  params,
  searchParams,
}: PageProps<"/[locale]/projects/import">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("projects");
  if (denied) return denied;
  const sp = await searchParams;
  const one = (k: string) => (typeof sp[k] === "string" ? (sp[k] as string) : "");
  const [t, me, projects] = await Promise.all([getTranslations(), getMe(), api<Project[]>("/projects")]);
  const project = projects.find((p) => p.id === one("project")) ?? null;
  const asked = TABS.find((x) => x === one("tab")) ?? "start";
  // Without a project only the project-independent pages exist; with one, it opens on "start".
  const tab = !project && ["start", "readiness", "assets"].includes(asked) ? "inventory" : asked;
  const task = TASK_KEYS.find((k) => k === one("type"));
  const canImport = can(me, "inventory:import");
  const editor = can(me, "architectural_assets:view");
  const canTemplates = can(me, "contracts:generate");
  const manageTemplates = can(me, "settings:manage");
  const publisher = can(me, "architectural_assets:publish");
  const submitter = can(me, "architectural_assets:submit_review");
  const publishOwn = can(me, "architectural_assets:publish_own");
  const qs = (extra: Record<string, string>) =>
    `/projects/import?${new URLSearchParams({ ...(project ? { project: project.id } : {}), ...extra })}`;

  const [readiness, batch, history, buildings, units, drafts, tpls] = await Promise.all([
    project && tab === "readiness" ? apiOptional<Readiness>(`/projects/${project.id}/readiness`) : null,
    one("batch") ? apiOptional<Batch>(`/imports/${one("batch")}`) : null,
    tab === "history" || tab === "inventory"
      ? api<Batch[]>(`/imports${project ? `?project_id=${project.id}` : ""}`)
      : [],
    project && tab === "assets" ? api<Building[]>(`/projects/${project.id}/buildings`) : [],
    project && tab === "assets" ? api<Unit[]>(`/units?project_id=${project.id}`) : [],
    project && (tab === "assets" || tab === "start") && editor
      ? apiOptional<Draft[]>(`/architecture/${project.id}`)
      : null,
    tab === "templates" && canTemplates ? api<Template[]>("/contract-templates") : [],
  ]);
  const shownDrafts = drafts && task ? drafts.filter((a) => TASKS[task].kinds.includes(a.kind)) : drafts;
  const assetStatus = (kinds: string[]) => {
    const mine = (drafts ?? []).filter((a) => kinds.includes(a.kind));
    const published = mine.filter((a) => a.published).length;
    const waiting = mine.filter(
      (a) => !a.published && !["ARCHIVED", "SUPERSEDED"].includes(a.review_status),
    ).length;
    return published + waiting === 0
      ? t("onboarding.hub.statusNone")
      : t("onboarding.hub.status", { published, drafts: waiting });
  };
  const issueText = (i: Issue) =>
    t(`onboarding.issue.${i.code}` as never, { ...PARAM_DEFAULTS, ...i.params } as never);

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("onboarding.eyebrow")}
        title={t("onboarding.title")}
        description={t("onboarding.subtitle")}
        actions={
          project ? (
            <Link href={`/projects/${project.id}`} className={buttonVariants({ variant: "outline" })}>
              {t("onboarding.openProject")}
            </Link>
          ) : undefined
        }
      />
      <Card>
        <CardContent className="grid gap-4 pt-5">
          <ProjectPicker
            action={`/${locale}/projects/import`}
            label={t("onboarding.project")}
            newLabel={t("onboarding.newProject")}
            projects={projects.map((p) => ({ id: p.id, label: `${p.code} · ${localized(p.name, locale)}` }))}
            value={project?.id ?? ""}
          />
          <LinkTabs
            label={t("onboarding.title")}
            active={tab}
            tabs={TABS.filter(
              (k) => project || k === "inventory" || k === "templates" || k === "history",
            ).map((k) => ({
              key: k,
              label: t(`onboarding.tab.${k}`),
              href: qs({ tab: k }),
            }))}
          />
        </CardContent>
      </Card>

      {/* ------------------------------------------------------------ start: what do you want to bring in? */}
      {tab === "start" && project && (
        <div className="grid gap-4" data-testid="import-hub">
          <div>
            <h2 className="font-display text-2xl font-medium">{t("onboarding.hub.title")}</h2>
            <p className="mt-1 text-sm text-muted-foreground">{t("onboarding.hub.hint")}</p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {canImport && (
              <HubCard
                href={qs({ tab: "inventory" })}
                icon={FileSpreadsheet}
                title={t("onboarding.hub.inventory.title")}
                desc={t("onboarding.hub.inventory.desc")}
                cta={t("onboarding.hub.inventory.cta")}
              />
            )}
            {editor &&
              HUB_ORDER.map((k) => (
                <HubCard
                  key={k}
                  href={qs({ tab: "assets", type: k })}
                  icon={TASKS[k].icon}
                  title={t(`onboarding.task.${k}.title` as never)}
                  desc={t(`onboarding.task.${k}.what` as never)}
                  status={assetStatus(TASKS[k].kinds)}
                  cta={t(`onboarding.task.${k}.cta` as never)}
                />
              ))}
            {canTemplates && (
              <HubCard
                href={qs({ tab: "templates" })}
                icon={ScrollText}
                title={t("onboarding.hub.templates.title")}
                desc={t("onboarding.hub.templates.desc")}
                cta={t("onboarding.hub.templates.cta")}
              />
            )}
          </div>
          <p className="text-sm text-muted-foreground">
            {t("onboarding.hub.readinessHint")}{" "}
            <Link href={qs({ tab: "readiness" })} className="font-semibold text-primary underline">
              {t("onboarding.tab.readiness")}
            </Link>
          </p>
        </div>
      )}

      {/* ------------------------------------------------------------ readiness */}
      {tab === "readiness" && project && readiness && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                {t("onboarding.readiness.title")}
                <Badge tone={readiness.ready ? "success" : "warning"}>
                  {readiness.ready ? t("onboarding.readiness.ready") : t("onboarding.readiness.notReady")}
                </Badge>
              </CardTitle>
              <CardDescription>{t("onboarding.readiness.hint")}</CardDescription>
            </div>
            <div className="flex flex-wrap gap-2">
              {(["pdf", "xlsx", "csv"] as const).map((f) => (
                <a
                  key={f}
                  href={`/api/onboarding/projects/${project.id}/readiness.${f}`}
                  className={buttonVariants({ variant: "outline", size: "sm" })}
                >
                  <Download aria-hidden /> {f.toUpperCase()}
                </a>
              ))}
            </div>
          </CardHeader>
          <CardContent className="grid gap-4">
            <Table label={t("onboarding.readiness.title")}>
              <THead>
                <tr>
                  <Th>{t("onboarding.readiness.item")}</Th>
                  <Th>{t("onboarding.readiness.status")}</Th>
                  <Th className="text-right">{t("onboarding.readiness.progress")}</Th>
                  <Th>{t("onboarding.readiness.required")}</Th>
                </tr>
              </THead>
              <tbody>
                {readiness.items.map((i, k) => (
                  <Tr key={`${i.key}-${k}`}>
                    <Td className="font-medium">
                      {t(`onboarding.item.${i.key}` as never)}
                      {typeof i.params.building === "string" ? ` · ${i.params.building}` : ""}
                      {Array.isArray(i.params.missing_fields) && i.params.missing_fields.length > 0 && (
                        <span className="block text-[11px] text-muted-foreground">
                          {t("onboarding.readiness.missingFields")}:{" "}
                          {(i.params.missing_fields as string[]).join(", ")}
                        </span>
                      )}
                    </Td>
                    <Td>
                      <Badge tone={STATUS_TONE[i.status] ?? "neutral"}>
                        {t(`onboarding.state.${i.status}` as never)}
                      </Badge>
                    </Td>
                    <Td className="tabular text-right">
                      {i.done ?? "—"}
                      {i.total !== null ? ` / ${i.total}` : ""}
                    </Td>
                    <Td>{i.required ? "✓" : ""}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            {readiness.missing.length > 0 && (
              <div className="rounded-xl border border-warning/40 bg-warning-soft p-4 text-sm">
                <b>{t("onboarding.readiness.missing")}:</b>{" "}
                {readiness.missing.map((m) => t(`onboarding.item.${m}` as never)).join(", ")}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* ------------------------------------------------------------ inventory */}
      {tab === "inventory" && (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)]">
          <Card>
            <CardHeader>
              <div>
                <CardTitle className="flex items-center gap-2">
                  <FileSpreadsheet className="size-4" aria-hidden /> {t("onboarding.inventory.title")}
                </CardTitle>
                <CardDescription>{t("onboarding.inventory.hint")}</CardDescription>
              </div>
            </CardHeader>
            <CardContent className="grid gap-4">
              <div className="flex flex-wrap gap-2">
                <a
                  href="/api/onboarding/imports/template.xlsx"
                  className={buttonVariants({ variant: "outline", size: "sm" })}
                >
                  <Download aria-hidden /> {t("onboarding.inventory.template")}
                </a>
                <a
                  href="/api/onboarding/imports/template.xlsx?sample=true"
                  className={buttonVariants({ variant: "ghost", size: "sm" })}
                >
                  <Download aria-hidden /> {t("onboarding.inventory.sample")}
                </a>
              </div>
              {canImport ? (
                <InventoryUpload projectId={project?.id} />
              ) : (
                <p className="text-sm text-muted-foreground">{t("onboarding.noPermission")}</p>
              )}
              <ol className="grid gap-1 text-xs text-muted-foreground">
                {(["upload", "validate", "map", "preview", "confirm", "publish"] as const).map((s, k) => (
                  <li key={s}>
                    {k + 1}. {t(`onboarding.step.${s}`)}
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <div>
                <CardTitle>{t("onboarding.inventory.preview")}</CardTitle>
                <CardDescription>
                  {batch
                    ? `${batch.filename} · ${formatDateTime(batch.created_at, locale)}`
                    : t("onboarding.inventory.noBatch")}
                </CardDescription>
              </div>
              {batch && (
                <Badge
                  tone={
                    batch.status === "APPLIED" ? "success" : batch.status === "VALIDATED" ? "info" : "neutral"
                  }
                >
                  {t(`onboarding.batch.${batch.status}` as never)}
                </Badge>
              )}
            </CardHeader>
            {batch && (
              <CardContent className="grid gap-4" data-testid="import-preview">
                <div className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-5">
                  {(["projects", "buildings", "entrances", "floors", "units"] as const).map((k) => {
                    const c = (batch.summary[k] ?? {}) as Record<string, number>;
                    return (
                      <div key={k} className="rounded-lg border border-border p-3" data-summary={k}>
                        <p className="text-[11px] text-muted-foreground">{t(`onboarding.entity.${k}`)}</p>
                        <p className="tabular font-semibold">
                          +{c.create ?? 0} · ~{c.update ?? 0} · ={c.unchanged ?? 0}
                        </p>
                      </div>
                    );
                  })}
                </div>
                <p className="text-xs text-muted-foreground">{t("onboarding.inventory.legend")}</p>
                {batch.summary.same_file_applied_before && (
                  <p className="rounded-md bg-muted p-2 text-xs">{t("onboarding.inventory.sameFile")}</p>
                )}
                <p className="text-sm">
                  <b className={batch.summary.errors ? "text-destructive" : "text-success"}>
                    {t("onboarding.inventory.errors", { count: batch.summary.errors ?? 0 })}
                  </b>
                  {" · "}
                  {t("onboarding.inventory.warnings", { count: batch.summary.warnings ?? 0 })}
                </p>
                {(batch.issues ?? []).length > 0 && (
                  <div className="max-h-80 overflow-auto rounded-lg border border-border">
                    <Table label={t("onboarding.inventory.issues")}>
                      <THead>
                        <tr>
                          <Th>{t("onboarding.inventory.sheet")}</Th>
                          <Th>{t("onboarding.inventory.row")}</Th>
                          <Th>{t("onboarding.inventory.field")}</Th>
                          <Th>{t("onboarding.inventory.message")}</Th>
                        </tr>
                      </THead>
                      <tbody>
                        {(batch.issues ?? []).slice(0, 300).map((i, k) => (
                          <Tr key={k} data-issue={i.code}>
                            <Td>{i.sheet}</Td>
                            <Td className="tabular">{i.row || "—"}</Td>
                            <Td className="font-mono text-xs">{i.field}</Td>
                            <Td>
                              <Badge tone={i.level === "error" ? "danger" : "warning"}>
                                {t(`onboarding.level.${i.level}`)}
                              </Badge>{" "}
                              {issueText(i)}
                            </Td>
                          </Tr>
                        ))}
                      </tbody>
                    </Table>
                  </div>
                )}
                <details className="rounded-lg border border-border p-3 text-sm">
                  <summary className="cursor-pointer font-semibold">
                    {t("onboarding.inventory.mapping")}
                  </summary>
                  <ul className="mt-2 grid max-h-64 gap-1 overflow-auto text-xs">
                    {(batch.plan?.units ?? []).slice(0, 500).map((u, k) => (
                      <li key={k}>
                        <Badge
                          tone={
                            u.action === "create" ? "success" : u.action === "update" ? "warning" : "neutral"
                          }
                        >
                          {t(`onboarding.action.${u.action}` as never)}
                        </Badge>{" "}
                        {u.project}/{u.building}/{u.code}
                        {u.changes && u.changes.length > 0 ? ` (${u.changes.join(", ")})` : ""}
                      </li>
                    ))}
                  </ul>
                </details>
                <div className="flex flex-wrap gap-2">
                  {batch.status === "VALIDATED" && canImport && (
                    <>
                      <ActionForm
                        action={applyImport}
                        submitLabel={t("onboarding.inventory.confirm")}
                        confirm={t("onboarding.inventory.confirmText")}
                      >
                        <input type="hidden" name="id" value={batch.id} />
                      </ActionForm>
                      <ActionForm
                        action={cancelImport}
                        submitLabel={t("onboarding.inventory.cancel")}
                        submitVariant="outline"
                        inline
                      >
                        <input type="hidden" name="id" value={batch.id} />
                      </ActionForm>
                    </>
                  )}
                  {batch.status !== "VALIDATED" && canImport && (
                    <ActionForm
                      action={reimportInventory}
                      submitLabel={t("onboarding.inventory.reimport")}
                      submitVariant="outline"
                      inline
                    >
                      <input type="hidden" name="id" value={batch.id} />
                      {project && <input type="hidden" name="project_id" value={project.id} />}
                    </ActionForm>
                  )}
                  <a
                    href={`/api/onboarding/imports/${batch.id}/report.csv`}
                    className={buttonVariants({ variant: "ghost" })}
                  >
                    <Download aria-hidden /> {t("onboarding.inventory.report")}
                  </a>
                </div>
              </CardContent>
            )}
          </Card>
        </div>
      )}

      {/* ------------------------------------------------------------ assets */}
      {tab === "assets" && project && (
        <div className="grid gap-6">
          {can(me, "architectural_assets:upload") &&
            can(me, "architectural_assets:map") &&
            buildings.length > 0 && (
              <FloorAlbum
                key={project.id}
                projectId={project.id}
                canPublish={publishOwn}
                initialFloor={one("floor") || undefined}
                buildings={buildings.map((b) => ({
                  id: b.id,
                  code: b.code,
                  floors: b.floors.map((f) => ({ id: f.id, level: f.level, label: f.label })),
                }))}
              />
            )}
          {(can(me, "architectural_assets:map") || can(me, "architectural_assets:publish_own")) && (
            <AlbumAutoMap
              projectId={project.id}
              canMap={can(me, "architectural_assets:map")}
              canPublish={can(me, "architectural_assets:publish_own")}
            />
          )}
          <div className="grid gap-2">
            <p className="text-sm font-semibold">{t("onboarding.task.choose")}</p>
            <LinkTabs
              label={t("onboarding.task.choose")}
              active={task ?? "mixed"}
              tabs={[
                ...HUB_ORDER.map((k) => ({
                  key: k,
                  label: t(`onboarding.task.${k}.short` as never),
                  href: qs({ tab: "assets", type: k }),
                })),
                { key: "mixed", label: t("onboarding.task.mixed.short"), href: qs({ tab: "assets" }) },
              ]}
            />
          </div>
          <Card>
            <CardHeader>
              <div>
                {task && (
                  <Link
                    href={qs({ tab: "start" })}
                    className="mb-2 inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline dark:text-secondary-foreground"
                  >
                    <ArrowLeft className="size-3.5" aria-hidden /> {t("onboarding.task.back")}
                  </Link>
                )}
                <CardTitle>
                  {task ? t(`onboarding.task.${task}.title` as never) : t("onboarding.task.mixed.title")}
                </CardTitle>
                <CardDescription>
                  {task ? t(`onboarding.task.${task}.what` as never) : t("onboarding.assets.hint")}
                </CardDescription>
              </div>
              {!task && (
                <Link
                  href={`/projects/${project.id}#architecture`}
                  className={buttonVariants({ variant: "outline", size: "sm" })}
                >
                  <PencilRuler aria-hidden /> {t("onboarding.assets.editor")}
                </Link>
              )}
            </CardHeader>
            <CardContent className="grid gap-4">
              {task && (
                <ol className="grid gap-2 text-sm" data-testid="task-steps">
                  {(["s1", "s2", "s3"] as const).map((s, n) => (
                    <li key={s} className="flex items-start gap-3">
                      <span className="grid size-6 shrink-0 place-items-center rounded-full bg-primary text-xs font-bold text-primary-foreground">
                        {n + 1}
                      </span>
                      <span className="pt-0.5">{t(`onboarding.task.${task}.${s}` as never)}</span>
                    </li>
                  ))}
                </ol>
              )}
              {editor ? (
                <BulkAssets
                  projectId={project.id}
                  task={task}
                  buildings={buildings.map((b): OnbBuilding => ({
                    id: b.id,
                    code: b.code,
                    entrances: b.entrances,
                    floors: b.floors.map((f) => ({ id: f.id, level: f.level })),
                  }))}
                  units={units.map((u): OnbUnit => ({
                    id: u.id,
                    code: u.code,
                    building_id: u.building_id,
                    floor_id: u.floor_id,
                    entrance_code: u.entrance_code,
                  }))}
                />
              ) : (
                <p className="text-sm text-muted-foreground">{t("onboarding.noPermission")}</p>
              )}
            </CardContent>
          </Card>
          {shownDrafts && (
            <Card id="uploaded" className="scroll-mt-20">
              <CardHeader>
                <div>
                  <CardTitle>
                    {task ? t("onboarding.task.uploadedTitle") : t("onboarding.assets.review")}
                  </CardTitle>
                  <CardDescription>
                    {task
                      ? t(`onboarding.task.${task}.uploadedHint` as never)
                      : t("onboarding.assets.reviewHint")}
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent>
                {shownDrafts.length === 0 ? (
                  <EmptyState title={t("onboarding.assets.none")} />
                ) : (
                  <Table label={t("onboarding.assets.review")}>
                    <THead>
                      <tr>
                        <Th>{t("onboarding.assets.col.file")}</Th>
                        <Th>{t("onboarding.assets.col.kind")}</Th>
                        <Th>{t("onboarding.assets.version")}</Th>
                        <Th>{t("onboarding.assets.col.status")}</Th>
                        <Th />
                      </tr>
                    </THead>
                    <tbody>
                      {shownDrafts.slice(0, 200).map((a) => (
                        <Tr key={a.id} data-asset={a.filename}>
                          <Td className="break-all">{a.filename}</Td>
                          <Td>{t(`onboarding.assets.kind.${a.kind}` as never)}</Td>
                          <Td className="tabular">v{a.version}</Td>
                          <Td>
                            <Badge
                              tone={
                                a.published
                                  ? "success"
                                  : a.review_status === "REJECTED"
                                    ? "danger"
                                    : a.review_status === "PENDING_REVIEW"
                                      ? "info"
                                      : "neutral"
                              }
                            >
                              {t(`onboarding.review.${a.review_status}` as never)}
                            </Badge>
                            {a.processing_status !== "READY" && (
                              <span className="mt-1 block text-[11px] text-warning">
                                {t(`onboarding.processing.${a.processing_status}` as never)}
                              </span>
                            )}
                            {a.review_note && (
                              <span className="mt-1 block text-[11px] text-muted-foreground">
                                {a.review_note}
                              </span>
                            )}
                          </Td>
                          <Td>
                            {!a.published &&
                              publishOwn &&
                              ["GALLERY", "UNIT_PLAN"].includes(a.kind) &&
                              ["DRAFT", "REJECTED"].includes(a.review_status) && (
                                <ActionForm
                                  action={publishAsset}
                                  submitLabel={t("onboarding.assets.publishNow")}
                                  inline
                                >
                                  <input type="hidden" name="id" value={a.id} />
                                </ActionForm>
                              )}
                            {!a.published &&
                              publishOwn &&
                              ["RENDER", "FLOOR_PLAN_SVG"].includes(a.kind) &&
                              ["DRAFT", "REJECTED", "PENDING_REVIEW"].includes(a.review_status) && (
                                <Link
                                  href={
                                    a.kind === "RENDER"
                                      ? `/studio/facade?project=${project.id}&building=${a.building_id}&asset=${a.id}`
                                      : `/studio/floor-plans?project=${project.id}&building=${a.building_id}&floor=${a.floor_id}&asset=${a.id}`
                                  }
                                  className={buttonVariants({ size: "sm" })}
                                >
                                  <PencilRuler aria-hidden />{" "}
                                  {t(
                                    `onboarding.task.${a.kind === "RENDER" ? "RENDER" : "FLOOR_PLAN_SVG"}.draw` as never,
                                  )}
                                </Link>
                              )}
                            {!a.published &&
                              submitter &&
                              !(
                                publishOwn &&
                                ["GALLERY", "UNIT_PLAN", "RENDER", "FLOOR_PLAN_SVG"].includes(a.kind)
                              ) &&
                              a.kind !== "CAD" &&
                              ["DRAFT", "REJECTED"].includes(a.review_status) && (
                                <ActionForm
                                  action={submitAsset}
                                  submitLabel={t("onboarding.assets.submit")}
                                  submitVariant="outline"
                                  inline
                                >
                                  <input type="hidden" name="id" value={a.id} />
                                </ActionForm>
                              )}
                            {!a.published && publisher && a.review_status === "PENDING_REVIEW" && (
                              <Link
                                href={`/studio/reviews/${a.id}`}
                                className="mr-2 text-sm font-semibold text-primary underline-offset-4 hover:underline"
                              >
                                {t("studio.review.open")}
                              </Link>
                            )}
                            {!a.published && publisher && a.review_status === "PENDING_REVIEW" && (
                              <ActionForm
                                action={rejectAsset}
                                submitLabel={t("onboarding.assets.reject")}
                                submitVariant="outline"
                                inline
                              >
                                <input type="hidden" name="id" value={a.id} />
                                <Input
                                  name="note"
                                  placeholder={t("onboarding.assets.rejectNote")}
                                  maxLength={500}
                                />
                              </ActionForm>
                            )}
                          </Td>
                        </Tr>
                      ))}
                    </tbody>
                  </Table>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      )}

      {/* ------------------------------------------------------------ templates */}
      {tab === "templates" && (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)]">
          <Card>
            <CardHeader>
              <div>
                <CardTitle>{t("onboarding.templates.title")}</CardTitle>
                <CardDescription>{t("onboarding.templates.hint")}</CardDescription>
              </div>
            </CardHeader>
            <CardContent>
              {manageTemplates ? (
                <TemplateUpload />
              ) : (
                <p className="text-sm text-muted-foreground">{t("onboarding.noPermission")}</p>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <div>
                <CardTitle>{t("onboarding.templates.versions")}</CardTitle>
              </div>
            </CardHeader>
            <CardContent>
              {!canTemplates ? (
                <p className="text-sm text-muted-foreground">{t("onboarding.noPermission")}</p>
              ) : tpls.length === 0 ? (
                <EmptyState title={t("onboarding.templates.none")} />
              ) : (
                <Table label={t("onboarding.templates.versions")}>
                  <THead>
                    <tr>
                      <Th>{t("onboarding.templates.type")}</Th>
                      <Th>{t("onboarding.assets.version")}</Th>
                      <Th>{t("onboarding.assets.col.status")}</Th>
                      <Th>{t("onboarding.templates.placeholders")}</Th>
                      <Th />
                    </tr>
                  </THead>
                  <tbody>
                    {tpls.map((x) => (
                      <Tr key={x.id} data-template={x.code}>
                        <Td>
                          {t(`onboarding.templates.types.${x.contract_type}` as never)} ·{" "}
                          {x.locale.toUpperCase()}
                          <span className="block text-[11px] text-muted-foreground">{x.filename}</span>
                        </Td>
                        <Td className="tabular">v{x.version}</Td>
                        <Td>
                          <Badge
                            tone={
                              x.status === "ACTIVE" ? "success" : x.status === "DRAFT" ? "info" : "neutral"
                            }
                          >
                            {t(`onboarding.templates.status.${x.status}` as never)}
                          </Badge>
                        </Td>
                        <Td className="text-[11px]">{x.placeholders.join(", ")}</Td>
                        <Td className="flex flex-wrap gap-1">
                          <a
                            href={`/api/onboarding/contract-templates/${x.id}/preview`}
                            className={buttonVariants({ variant: "ghost", size: "sm" })}
                          >
                            {t("onboarding.templates.preview")}
                          </a>
                          {manageTemplates && x.status !== "ACTIVE" && (
                            <ActionForm
                              action={activateTemplate}
                              submitLabel={t("onboarding.templates.activate")}
                              submitVariant="outline"
                              inline
                            >
                              <input type="hidden" name="id" value={x.id} />
                            </ActionForm>
                          )}
                        </Td>
                      </Tr>
                    ))}
                  </tbody>
                </Table>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* ------------------------------------------------------------ history */}
      {tab === "history" && (
        <Card>
          <CardContent className="pt-5">
            {history.length === 0 ? (
              <EmptyState title={t("onboarding.history.none")} />
            ) : (
              <Table label={t("onboarding.tab.history")}>
                <THead>
                  <tr>
                    <Th>{t("onboarding.history.file")}</Th>
                    <Th>{t("onboarding.assets.col.status")}</Th>
                    <Th>{t("onboarding.history.created")}</Th>
                    <Th>{t("onboarding.history.result")}</Th>
                    <Th />
                  </tr>
                </THead>
                <tbody>
                  {history.map((b) => (
                    <Tr key={b.id}>
                      <Td>{b.filename}</Td>
                      <Td>
                        <Badge tone={b.status === "APPLIED" ? "success" : "neutral"}>
                          {t(`onboarding.batch.${b.status}` as never)}
                        </Badge>
                      </Td>
                      <Td>{formatDateTime(b.created_at, locale)}</Td>
                      <Td className="text-xs">
                        {t("onboarding.inventory.errors", { count: b.summary.errors ?? 0 })} ·{" "}
                        {t("onboarding.inventory.warnings", { count: b.summary.warnings ?? 0 })}
                      </Td>
                      <Td>
                        <div className="flex flex-wrap items-center gap-3">
                          <Link
                            href={qs({ tab: "inventory", batch: b.id })}
                            className="text-sm font-semibold text-primary hover:underline dark:text-secondary-foreground"
                          >
                            {t("onboarding.history.open")}
                          </Link>
                          {canImport && b.status !== "VALIDATED" && (
                            <ActionForm
                              action={reimportInventory}
                              submitLabel={t("onboarding.inventory.reimport")}
                              submitVariant="outline"
                              inline
                            >
                              <input type="hidden" name="id" value={b.id} />
                              {project && <input type="hidden" name="project_id" value={project.id} />}
                            </ActionForm>
                          )}
                        </div>
                      </Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
