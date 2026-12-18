"use client";

import { AlertTriangle, CheckCircle2, FileText, Layers, Sparkles, Upload, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Select } from "@/components/ui/form";
import { Link, useRouter } from "@/i18n/navigation";
import { viewKeyLabel } from "@/lib/architecture-resolution";
import { floorName, type FloorLabel } from "@/lib/floor-name";
import { apiMessage, DropZone, Progress, xhrUpload } from "./uploaders";

export type AlbumBuilding = {
  id: string;
  code: string;
  floors: { id: string; level: number; label: FloorLabel }[];
};

type Region = { target_id: string | null; points: [number, number][] };
type Report = {
  floor: { id: string; level: number };
  view?: string;
  views?: string[];
  building: { id: string; code: string; project_id: string };
  plan: {
    id: string;
    filename: string;
    width: number | null;
    height: number | null;
    published: boolean;
    review_status: string;
    alignment_required: boolean;
    regions: Record<string, Region>;
    issues: number;
  } | null;
  units: {
    id: string;
    code: string;
    polygon: boolean;
    unit_plan: { id: string; published: boolean } | null;
  }[];
  ready: boolean;
  drafts: number;
  status?: string;
  unmatched?: string[];
  published?: number;
  failed?: { filename: string; code: string }[];
};
type Item = {
  filename: string;
  page: number | null;
  status: "floor_plan" | "unit_plan" | "no_unit" | "other_floor";
  unit_code?: string;
  number?: string | null;
  level?: number;
};
type Queued = {
  file: File;
  state: "idle" | "uploading" | "done" | "error";
  pct: number;
  items: Item[];
  message?: string;
};

const ACCEPT = ".pdf,.svg,.png,.jpg,.jpeg,.webp";
const VIEW = /^[a-z0-9][a-z0-9-]{0,47}$/;
const NEW_VIEW = "+new";

/**
 * One floor from its sales album, without a manifest: choose the floor, drop the floor plan and
 * the album pages (one PDF per flat or the whole album), "Link and draw", check, "Publish".
 * Each page names its flat ("AP. 30 … KATI +3"); its key plan draws the floor plan's polygons.
 * Everything stays a draft until published, with the usual coverage checks.
 */
export function FloorAlbum({
  projectId,
  buildings,
  canPublish,
  initialFloor,
}: {
  projectId: string;
  buildings: AlbumBuilding[];
  canPublish: boolean;
  initialFloor?: string;
}) {
  const t = useTranslations("onboarding.floorAlbum");
  const locale = useLocale();
  const router = useRouter();
  const words = { ground: t("ground"), basement: t("basement"), floor: t("floor") };
  const start = buildings.find((b) => b.floors.some((f) => f.id === initialFloor)) ?? buildings[0];
  const [buildingId, setBuildingId] = useState(start?.id ?? "");
  const [floorId, setFloorId] = useState(
    initialFloor && start?.floors.some((f) => f.id === initialFloor) ? initialFloor : "",
  );
  const [queue, setQueue] = useState<Queued[]>([]);
  const [loaded, setReport] = useState<Report | null>(null);
  // A floor can have several plans (a duplex: one per level), each its own view.
  const [viewPick, setViewPick] = useState("default");
  const [newView, setNewView] = useState("");
  const view = viewPick === NEW_VIEW ? newView.trim() : viewPick;
  const viewOk = VIEW.test(view);
  const report = loaded && loaded.floor.id === floorId && (loaded.view ?? "default") === view ? loaded : null;
  const [views, setViews] = useState<string[]>(["default"]);
  const [busy, setBusy] = useState<"" | "upload" | "map" | "publish">("");
  const [error, setError] = useState("");
  const [ignoreLevel, setIgnoreLevel] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const building = buildings.find((b) => b.id === buildingId);
  const floors = [...(building?.floors ?? [])].sort((a, b) => a.level - b.level);
  const floorTitle = (f: { level: number; label: FloorLabel }) => floorName(f.level, f.label, locale, words);

  const show = useCallback((r: Report) => {
    setReport(r);
    setViews(r.views?.length ? r.views : ["default"]);
  }, []);

  const load = useCallback(
    (id: string, v: string) => {
      if (!id || !VIEW.test(v)) return;
      void fetch(`/api/onboarding/floors/${id}/album?view=${encodeURIComponent(v)}`).then(async (res) => {
        if (res.ok) show((await res.json()) as Report);
      });
    },
    [show],
  );

  useEffect(() => load(floorId, viewPick === NEW_VIEW ? "" : viewPick), [floorId, viewPick, load]);

  const patch = (i: number, p: Partial<Queued>) =>
    setQueue((q) => q.map((r, k) => (k === i ? { ...r, ...p } : r)));

  const post = async (op: "map" | "publish", json?: object) => {
    const query = op === "map" ? `?view=${encodeURIComponent(view)}` : "";
    const res = await fetch(`/api/onboarding/floors/${floorId}/album/${op}${query}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(json ?? {}),
    });
    const body = await res.json().catch(() => null);
    if (!res.ok) throw new Error(apiMessage(body, t("failed")));
    return body as Report;
  };

  /** Upload what is queued, then draw the polygons from the album pages. */
  const linkAndDraw = async () => {
    setError("");
    setBusy("upload");
    for (let i = 0; i < queue.length; i++) {
      if (queue[i].state === "done") continue;
      patch(i, { state: "uploading", pct: 0 });
      const data = new FormData();
      data.set("file", queue[i].file);
      if (ignoreLevel) data.set("ignore_level", "true");
      data.set("view_key", view);
      const r = await xhrUpload(`floors/${floorId}/album/files`, data, (pct) => patch(i, { pct }));
      patch(
        i,
        r.ok
          ? { state: "done", pct: 100, items: (r.body as { items: Item[] }).items }
          : { state: "error", message: apiMessage(r.body, t("failed")) },
      );
    }
    setBusy("map");
    try {
      const r = await post("map");
      show(r);
      // A new view now exists: keep it selected as one of the floor's views.
      if (viewPick === NEW_VIEW) setViewPick(r.view ?? view);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("failed"));
      load(floorId, view);
    } finally {
      setBusy("");
      router.refresh();
    }
  };

  const publish = async () => {
    setError("");
    setBusy("publish");
    try {
      show(await post("publish", { confirm_alignment: confirm, view }));
    } catch (e) {
      setError(e instanceof Error ? e.message : t("failed"));
    } finally {
      setBusy("");
      router.refresh();
    }
  };

  const items = queue.flatMap((q) => q.items);
  const skipped = items.filter((i) => i.status === "no_unit" || i.status === "other_floor");
  const linked = report?.units.filter((u) => u.polygon && u.unit_plan) ?? [];
  const noPolygon = report?.units.filter((u) => !u.polygon) ?? [];
  const noPlan = report?.units.filter((u) => !u.unit_plan) ?? [];
  const plan = report?.plan;
  const editor = plan
    ? `/studio/floor-plans?project=${projectId}&building=${buildingId}&floor=${floorId}&asset=${plan.id}`
    : "";
  const codes = Object.fromEntries((report?.units ?? []).map((u) => [u.id, u.code]));
  const pending = queue.some((q) => q.state !== "done");

  return (
    <Card id="floor-album" data-testid="floor-album">
      <CardHeader>
        <div>
          <CardTitle className="flex items-center gap-2">
            <Layers className="size-4" aria-hidden /> {t("title")}
          </CardTitle>
          <CardDescription>{t("hint")}</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="grid gap-5">
        {/* 1. Floor */}
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label={t("building")}>
            <Select
              value={buildingId}
              onChange={(e) => {
                setBuildingId(e.target.value);
                setFloorId("");
                setQueue([]);
              }}
              disabled={!!busy}
            >
              {buildings.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.code}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t("floorPick")}>
            <Select
              value={floorId}
              onChange={(e) => {
                setFloorId(e.target.value);
                setQueue([]);
                setViewPick("default");
                setViews(["default"]);
              }}
              disabled={!!busy}
            >
              <option value="">{t("chooseFloor")}</option>
              {floors.map((f) => (
                <option key={f.id} value={f.id}>
                  {floorTitle(f)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t("view")} hint={viewPick === NEW_VIEW ? t("viewHint") : undefined}>
            <div className="grid gap-2">
              <Select
                value={viewPick}
                onChange={(e) => {
                  setViewPick(e.target.value);
                  setQueue([]);
                }}
                disabled={!!busy || !floorId}
              >
                {views.map((v) => (
                  <option key={v} value={v}>
                    {v === "default" ? t("viewMain") : viewKeyLabel(v)}
                  </option>
                ))}
                <option value={NEW_VIEW}>{t("viewNew")}</option>
              </Select>
              {viewPick === NEW_VIEW && (
                <input
                  className="h-10 rounded-md border border-input bg-background px-3 text-sm"
                  value={newView}
                  onChange={(e) => setNewView(e.target.value.toLowerCase())}
                  placeholder="niveli-0-siper"
                  aria-label={t("viewCode")}
                  aria-invalid={!!newView && !viewOk}
                />
              )}
            </div>
          </Field>
        </div>

        {floorId && (
          <>
            {/* 2. Files */}
            <DropZone
              accept={ACCEPT}
              multiple
              disabled={!!busy}
              onFiles={(files) =>
                setQueue((q) => [
                  ...q,
                  ...files.map((file) => ({ file, state: "idle" as const, pct: 0, items: [] })),
                ])
              }
              label={t("drop")}
              hint={t("dropHint")}
            />
            {queue.length > 0 && (
              <ul
                className="grid max-h-56 gap-1 overflow-auto rounded-lg border border-border p-2 text-sm"
                aria-label={t("files")}
              >
                {queue.map((q, i) => (
                  <li key={`${q.file.name}-${i}`} className="flex flex-wrap items-center gap-2">
                    <FileText className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                    <span className="min-w-0 truncate font-medium">{q.file.name}</span>
                    {q.state === "uploading" && <Progress value={q.pct} label={q.file.name} />}
                    {q.state === "error" && <span className="text-xs text-destructive">{q.message}</span>}
                    {q.items.map((it, k) => (
                      <Badge
                        key={k}
                        tone={it.status === "floor_plan" || it.status === "unit_plan" ? "success" : "warning"}
                      >
                        {it.status === "unit_plan"
                          ? it.unit_code
                          : t(`item.${it.status}`, {
                              number: it.number ?? "?",
                              level: String(it.level ?? ""),
                            })}
                      </Badge>
                    ))}
                    {q.state === "idle" && !busy && (
                      <button
                        type="button"
                        className="ml-auto text-muted-foreground hover:text-foreground"
                        aria-label={t("remove", { name: q.file.name })}
                        onClick={() => setQueue((all) => all.filter((_, k) => k !== i))}
                      >
                        <X className="size-4" aria-hidden />
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
            <div className="flex flex-wrap items-center gap-3">
              <Button
                type="button"
                disabled={!!busy || !viewOk || (!pending && !plan)}
                onClick={() => void linkAndDraw()}
              >
                <Sparkles aria-hidden />
                {busy === "upload" ? t("uploading") : busy === "map" ? t("drawing") : t("linkAndDraw")}
              </Button>
              <label className="flex items-center gap-2 text-xs text-muted-foreground">
                <input
                  type="checkbox"
                  checked={ignoreLevel}
                  onChange={(e) => setIgnoreLevel(e.target.checked)}
                />
                {t("ignoreLevel")}
              </label>
            </div>
            {skipped.length > 0 && (
              <p className="flex items-start gap-2 text-sm text-warning" role="status">
                <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
                {t("skipped", { count: skipped.length })}
              </p>
            )}
          </>
        )}
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}

        {/* 3. Preview */}
        {report && plan && (
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_18rem]" aria-live="polite">
            <figure className="grid gap-2">
              <div className="relative overflow-hidden rounded-lg border border-border bg-white">
                {/* eslint-disable-next-line @next/next/no-img-element -- authenticated draft drawing */}
                <img
                  src={`/api/architecture/${plan.id}?draft=1&r=${Object.keys(plan.regions).length}`}
                  alt={plan.filename}
                  className="block h-auto w-full"
                />
                <svg
                  viewBox="0 0 1 1"
                  preserveAspectRatio="none"
                  className="absolute inset-0 size-full"
                  role="group"
                  aria-label={t("preview")}
                >
                  {Object.entries(plan.regions).map(([key, region]) => (
                    <a
                      key={key}
                      href={`/${locale}${editor}`}
                      aria-label={codes[region.target_id ?? ""] ?? key}
                    >
                      <title>{codes[region.target_id ?? ""] ?? key}</title>
                      <polygon
                        points={region.points.map(([x, y]) => `${x},${y}`).join(" ")}
                        className="fill-primary/25 stroke-primary transition-colors hover:fill-warning/40"
                        strokeWidth={0.002}
                        vectorEffect="non-scaling-stroke"
                      />
                    </a>
                  ))}
                </svg>
              </div>
              <figcaption className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <Badge tone={plan.published ? "success" : "info"}>
                  {plan.published ? t("published") : t("draft")}
                </Badge>
                {plan.filename}
                <Link
                  href={editor}
                  className="ml-auto font-semibold text-primary hover:underline dark:text-secondary-foreground"
                >
                  {t("openEditor")}
                </Link>
              </figcaption>
            </figure>
            <div className="grid content-start gap-3 text-sm">
              <p className="flex items-center gap-2 font-semibold">
                <CheckCircle2 className="size-4 text-success" aria-hidden />
                {t("linked", { linked: linked.length, total: report.units.length })}
              </p>
              {noPolygon.length > 0 && (
                <p className="flex items-start gap-2 text-warning">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
                  <span>
                    {t("noPolygon", { count: noPolygon.length })}{" "}
                    <span className="font-mono text-xs">{noPolygon.map((u) => u.code).join(", ")}</span>
                  </span>
                </p>
              )}
              {noPlan.length > 0 && (
                <p className="flex items-start gap-2 text-warning">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
                  <span>
                    {t("noPlan", { count: noPlan.length })}{" "}
                    <span className="font-mono text-xs">{noPlan.map((u) => u.code).join(", ")}</span>
                  </span>
                </p>
              )}
              {!!report.unmatched?.length && (
                <p className="text-xs text-muted-foreground">
                  {t("unmatched", { labels: report.unmatched.join(", ") })}
                </p>
              )}
              {report.status === "no_album" && <p className="text-warning">{t("noAlbum")}</p>}
              {canPublish && report.drafts > 0 && (
                <div className="grid gap-2 rounded-lg border border-border p-3">
                  {plan.alignment_required && (
                    <label className="flex items-start gap-2 text-xs">
                      <input
                        type="checkbox"
                        checked={confirm}
                        onChange={(e) => setConfirm(e.target.checked)}
                      />
                      {t("confirmAlignment")}
                    </label>
                  )}
                  <Button
                    type="button"
                    disabled={!!busy || (plan.alignment_required && !confirm)}
                    onClick={() => void publish()}
                  >
                    <Upload aria-hidden />{" "}
                    {busy === "publish" ? t("publishing") : t("publish", { count: report.drafts })}
                  </Button>
                  {!report.ready && !plan.published && (
                    <p className="text-xs text-muted-foreground">{t("notReady")}</p>
                  )}
                </div>
              )}
              {report.published !== undefined && (
                <p className="text-success">{t("publishedCount", { count: report.published })}</p>
              )}
              {!!report.failed?.length && (
                <p className="text-xs text-destructive">
                  {t("failedCount", { count: report.failed.length })}{" "}
                  {report.failed.map((f) => f.filename).join(", ")}
                </p>
              )}
            </div>
          </div>
        )}
        {report && !plan && floorId && <p className="text-sm text-muted-foreground">{t("noPlanYet")}</p>}
      </CardContent>
    </Card>
  );
}
