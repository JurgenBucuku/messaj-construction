"use client";
import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { useLocale, useTranslations } from "next-intl";
import { ActionForm } from "./ui/action-form";
import { Field, Input, Select } from "./ui/form";
import { Lookup } from "./ui/lookup";
import { Button } from "./ui/button";
import { Badge } from "./ui/badge";
import { Modal } from "./ui/modal";
import { ERP_COLORS } from "./public/explorer";
import { FacadeBackdrop } from "./public/facade-backdrop";
import { Link } from "@/i18n/navigation";
import {
  approveAsset,
  rejectAsset,
  archiveAsset,
  editPublishedCopy,
  inheritGeometry,
  publishAsset,
  reorderArchitecture,
  saveArchitecture,
  saveFacadeStyle,
  submitAsset,
  uploadArchitecture,
} from "@/lib/actions";
import type { AssetWorkflow, Building } from "@/lib/api";
import { resolveDrawing } from "@/lib/architecture-resolution";
import { moveRegion, normalizedPoint } from "@/lib/architecture-geometry";
import {
  FACADE_EFFECTS,
  FACADE_SWATCHES,
  facadePaint,
  resolveFacadeStyle,
  spotlightPath,
  type FacadeEffect,
  type FacadeStyle,
} from "@/lib/facade-style";
import type { Point, Regions, TooltipMode } from "@/lib/public-types";
import { localized } from "@/lib/utils";

type Shapes = Record<string, Point[]>;
type Unit = {
  id: string;
  building_id: string;
  floor_id: string;
  code: string;
  entrance_code: string | null;
  status: string;
  typology?: string | null;
  unit_type?: string;
};
export type Draft = {
  id: string;
  filename: string;
  kind: string;
  version: number;
  revision: number;
  published: boolean;
  width: number | null;
  height: number | null;
  polygons: Shapes;
  regions?: Regions | null;
  /** Facade hover look (colour + effect); null = default. */
  style?: FacadeStyle | null;
  view_key?: string;
  /** Facade renders: a DUSK/NIGHT picture uses the zones of the DAY render (none of its own). */
  lighting?: "DAY" | "DUSK" | "NIGHT";
  position: number;
  building_id: string;
  floor_id: string | null;
  common_entrances?: boolean;
  unit_id?: string | null;
  entrance_id: string | null;
  entrance_code: string | null;
  review_status?: string;
  review_note?: string | null;
  alignment?: string | null;
  processing_status?: string;
  document_purpose?: string | null;
};
/** What the current role may do (mirror of architectural_assets:*; the API enforces). */
export type AssetPerms = {
  upload: boolean;
  map: boolean;
  edit: boolean;
  submit: boolean;
  publish: boolean;
  /** Publishes own photos and plans in one step (no second reviewer). */
  publishOwn: boolean;
  archive: boolean;
};
/** Mirror of the API: only these kinds can be published in one step. */
const DIRECT_PUBLISH = ["RENDER", "SECTION", "GALLERY", "FLOOR_PLAN_SVG", "UNIT_PLAN"];
/** Floor plan linked to a facade floor (clicking the floor in preview opens it). */
export type LinkedPlan = { id: string; label: string; published: boolean; href: string };

const ALL_KINDS = [
  "RENDER",
  "SECTION",
  "FLOOR_PLAN_SVG",
  "UNIT_PLAN",
  "GALLERY",
  "ATTACHMENT",
  "CAD",
  "VIDEO",
];
const MAPPED = ["RENDER", "SECTION", "FLOOR_PLAN_SVG"];
const isBuildingView = (kind: string) => kind === "RENDER" || kind === "SECTION";
const EDITABLE = ["DRAFT", "REJECTED", "PENDING_REVIEW"];
const MIN_ZOOM = 0.5;
const MAX_ZOOM = 8;
const ALIGNMENT_CHECK = ["SAME_DIMENSIONS", "INHERITED", "REALIGNMENT_REQUIRED"];
const ACCEPT: Record<string, string> = {
  RENDER: "image/png,image/jpeg,image/webp,image/svg+xml",
  SECTION: "image/png,image/jpeg,image/webp,image/svg+xml",
  FLOOR_PLAN_SVG: "image/png,image/jpeg,image/webp,image/svg+xml,application/pdf",
  UNIT_PLAN: "image/png,image/jpeg,image/webp,image/svg+xml,application/pdf",
  GALLERY: "image/png,image/jpeg,image/webp,image/svg+xml",
  ATTACHMENT: "application/pdf,image/png,image/jpeg,image/webp,image/svg+xml",
  CAD: ".dwg,.dxf",
  VIDEO: ".mp4,video/mp4",
};
export const REVIEW_TONE: Record<string, "success" | "info" | "danger" | "neutral" | "warning"> = {
  PUBLISHED: "success",
  PENDING_REVIEW: "info",
  REJECTED: "danger",
  ARCHIVED: "neutral",
  SUPERSEDED: "neutral",
  DRAFT: "warning",
};

function TechnicalReviewerField({ asset }: { asset: Draft }) {
  const t = useTranslations("p04.lifecycle");
  const [workflow, setWorkflow] = useState<AssetWorkflow | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    fetch(`/api/architecture/${asset.id}/workflow`, { signal: controller.signal })
      .then((response) => (response.ok ? response.json() : null))
      .then((result) => {
        if (!controller.signal.aborted) setWorkflow(result);
      })
      .catch(() => {});
    return () => controller.abort();
  }, [asset.id, asset.revision]);
  const required = workflow?.required || asset.document_purpose === "CONSTRUCTION";
  const candidates = workflow?.engineers ?? [];
  if (!required && !candidates.length) return null;
  return (
    <Field label={t("engineer")} required={required}>
      <Lookup
        name="technical_reviewer_id"
        defaultValue=""
        required={required}
        placeholder={t(candidates.length ? "chooseEngineer" : "noEngineer")}
        options={candidates.map(({ id, name }) => ({ value: id, label: name }))}
      />
    </Field>
  );
}

/**
 * Architectural asset editor, shared by the project page and the Architectural Studio
 * (facade editor, floor plan editor, apartment plans, technical documents). Uploads create
 * drafts; polygons are saved as drafts and published only through review.
 */
export function ArchitectureEditor({
  assets,
  buildings,
  units,
  perms,
  kinds = ALL_KINDS,
  initial = {},
  floorPlans = {},
  title,
  structureHref,
}: {
  assets: Draft[];
  buildings: Building[];
  units: Unit[];
  perms: AssetPerms;
  /** Asset types handled by this editor (upload choices and version list). */
  kinds?: string[];
  initial?: {
    building?: string;
    entrance?: string;
    floor?: string;
    unit?: string;
    asset?: string;
    kind?: string;
    viewKey?: string;
  };
  /** Facade editor: floor id -> its detailed floor plan, for the click preview. */
  floorPlans?: Record<string, LinkedPlan>;
  title?: string;
  /** Where floors and units are added, linked when a drawing has nothing to map to. */
  structureHref?: string;
}) {
  const t = useTranslations("architecture");
  const p04 = useTranslations("p04");
  const ts = useTranslations("status");
  const locale = useLocale();
  const [building, setBuilding] = useState(
    buildings.some((x) => x.id === initial.building) ? initial.building! : (buildings[0]?.id ?? ""),
  );
  const [kind, setKind] = useState(initial.kind && kinds.includes(initial.kind) ? initial.kind : kinds[0]);
  const [entrance, setEntrance] = useState(initial.entrance ?? "");
  const [floor, setFloor] = useState(initial.floor ?? "");
  // A deep link (building/floor/kind) opens that floor's drawing, not just the newest asset.
  const [id, setId] = useState(
    () =>
      initial.asset ??
      assets.find(
        (a) =>
          kinds.includes(a.kind) &&
          (!initial.building || a.building_id === initial.building) &&
          (!initial.kind || a.kind === initial.kind) &&
          (!initial.floor || a.floor_id === initial.floor),
      )?.id ??
      "",
  );
  const [hasUnsaved, setUnsaved] = useState(false);
  const b = buildings.find((x) => x.id === building);
  const list = assets.filter(
    (a) =>
      kinds.includes(a.kind) &&
      (!building || a.building_id === building) &&
      (!initial.unit || a.unit_id === initial.unit) &&
      (!initial.entrance ||
        a.entrance_code === initial.entrance ||
        (!a.entrance_code && a.common_entrances)) &&
      (!initial.floor || !a.floor_id || a.floor_id === initial.floor),
  );
  const preferred = resolveDrawing(list, {
    kind,
    buildingId: building,
    entrance: initial.entrance,
    floorId: initial.floor,
    drafts: true,
  }).asset;
  const current = list.find((x) => x.id === id) ?? preferred ?? (initial.entrance ? undefined : list[0]);
  const navigate = (next: () => void) => {
    if (!hasUnsaved || window.confirm(p04("discard"))) {
      setUnsaved(false);
      next();
    }
  };
  // A freshly uploaded version (newest first) becomes the selected one after the refresh.
  const [newest, setNewest] = useState(list[0]?.id);
  if (list[0]?.id !== newest) {
    setNewest(list[0]?.id);
    if (list[0]) setId(list[0].id);
  }
  const choose = (
    key: string,
    values: { id: string; label: string }[],
    value: string,
    onChange: (v: string) => void,
    empty = false,
  ) => (
    <Field label={t(key)}>
      <Lookup
        name={key}
        value={value}
        onChange={onChange}
        emptyOption={empty ? "—" : undefined}
        options={values.map((o) => ({ value: o.id, label: o.label }))}
      />
    </Field>
  );
  // The floor's real name first ("Kati 6''"), the level only to tell same-named floors apart.
  const floorNames = (b?.floors ?? []).map((f) => localized(f.label, locale).trim());
  const floorLabel = (f: { level: number; label: Record<string, string> | null }) => {
    const name = localized(f.label, locale).trim();
    if (!name) return String(f.level);
    // Building B names its floors one below the level ("Kati 3" is level 4): show the name as
    // the client writes it, and the level only when two floors share a name.
    return floorNames.filter((n) => n === name).length > 1 ? `${name} · ${String(f.level)}` : name;
  };
  const floorOptions = (b?.floors ?? []).map((f) => ({ id: f.id, label: floorLabel(f) }));
  const unitChoices = units.filter(
    (u) => u.floor_id === floor && (!entrance || u.entrance_code === entrance),
  );
  const options = (a: Draft) =>
    isBuildingView(a.kind)
      ? (buildings.find((x) => x.id === a.building_id)?.floors ?? [])
          .filter(
            (f) =>
              !a.entrance_code ||
              units.some((u) => u.floor_id === f.id && u.entrance_code === a.entrance_code),
          )
          .map((f) => ({
            id: f.id,
            label: floorLabel(f),
          }))
      : units
          .filter(
            (u) => u.floor_id === a.floor_id && (!a.entrance_code || u.entrance_code === a.entrance_code),
          )
          .map((u) => ({ id: u.id, label: u.code + " · " + ts(u.status) }));
  return (
    <section className="grid content-start gap-4 rounded-xl border border-border bg-card p-5">
      <h2 className="font-display text-2xl">{title ?? t("title")}</h2>
      {current ? (
        <>
          {choose(
            "version",
            list.map((a) => ({
              id: a.id,
              label:
                a.filename +
                " · v" +
                a.version +
                (a.lighting && a.lighting !== "DAY" ? " · " + p04(`lighting_${a.lighting}`) : "") +
                " · " +
                t(`status.${a.review_status ?? (a.published ? "PUBLISHED" : "DRAFT")}` as never),
            })),
            current.id,
            (value) => navigate(() => setId(value)),
          )}
          <GeometryEditor
            key={current.id + "-" + current.revision}
            asset={current}
            options={options(current)}
            perms={perms}
            units={units}
            floorPlans={floorPlans}
            onDirtyChange={setUnsaved}
            structureHref={structureHref}
            onOpenDraft={(draftId) => setId(draftId)}
          />
          {perms.upload && <NewVersion asset={current} />}
        </>
      ) : (
        <p className="rounded-lg border border-dashed border-border p-5 text-sm text-muted-foreground">
          {t("empty")}
        </p>
      )}
      {perms.upload && (
        <details
          className="group rounded-lg border border-border p-3"
          open={!current}
          data-testid="upload-panel"
        >
          <summary className="cursor-pointer text-sm font-semibold select-none">{t("uploadNew")}</summary>
          <div className="mt-3">
            <ActionForm action={uploadArchitecture} submitLabel={t("upload")}>
              <div className="grid gap-3 sm:grid-cols-3">
                {choose(
                  "building_id",
                  buildings.map((x) => ({ id: x.id, label: x.code })),
                  building,
                  (v) => {
                    navigate(() => {
                      setBuilding(v);
                      setEntrance("");
                      setFloor("");
                      setId("");
                    });
                  },
                )}
                {choose(
                  "entrance",
                  (b?.entrances ?? []).map((v) => ({ id: v, label: v })),
                  entrance,
                  setEntrance,
                  true,
                )}
                {kinds.length > 1 ? (
                  choose(
                    "kind",
                    kinds.map((v) => ({ id: v, label: t(v) })),
                    kind,
                    (value) =>
                      navigate(() => {
                        setKind(value);
                        setId("");
                      }),
                  )
                ) : (
                  <input type="hidden" name="kind" value={kind} />
                )}
                {["FLOOR_PLAN_SVG", "UNIT_PLAN", "ATTACHMENT", "CAD"].includes(kind) &&
                  choose("floor_id", floorOptions, floor, setFloor, true)}
                {(kind === "UNIT_PLAN" || (kind === "ATTACHMENT" && floor)) && (
                  <Field label={t("unit_id")}>
                    <Lookup
                      required={kind === "UNIT_PLAN"}
                      name="unit_id"
                      defaultValue={initial.unit ?? (kind === "UNIT_PLAN" ? (unitChoices[0]?.id ?? "") : "")}
                      emptyOption={kind === "ATTACHMENT" ? "—" : undefined}
                      options={unitChoices.map((u) => ({ value: u.id, label: u.code }))}
                    />
                  </Field>
                )}
                {MAPPED.includes(kind) && !entrance && (
                  <label className="flex items-center gap-2 self-end pb-2 text-sm">
                    <input type="checkbox" name="common_entrances" value="true" /> {p04("commonEntrances")}
                  </label>
                )}
                {(MAPPED.includes(kind) || kind === "ATTACHMENT" || kind === "UNIT_PLAN") && (
                  <Field label={p04("viewKey")} hint={p04("viewKeyHint")}>
                    <Input
                      name="view_key"
                      defaultValue={initial.viewKey ?? "default"}
                      pattern={"[a-z0-9][a-z0-9\\-]{0,47}"}
                      required
                    />
                  </Field>
                )}
                {kind === "RENDER" && (
                  <Field label={p04("lighting")} hint={p04("lightingHint")}>
                    <Select name="lighting" defaultValue="DAY">
                      {(["DAY", "DUSK", "NIGHT"] as const).map((value) => (
                        <option key={value} value={value}>
                          {p04(`lighting_${value}`)}
                        </option>
                      ))}
                    </Select>
                  </Field>
                )}
                {["ATTACHMENT", "UNIT_PLAN"].includes(kind) && (
                  <Field label={p04("documentPurpose")} hint={p04("documentPurposeHint")}>
                    <Select name="document_purpose" defaultValue="">
                      <option value="">{p04("TECHNICAL")}</option>
                      {["CONSTRUCTION", "CUSTOMER_RESTRICTED", "PUBLIC"].map((purpose) => (
                        <option key={purpose} value={purpose}>
                          {p04(purpose as never)}
                        </option>
                      ))}
                    </Select>
                  </Field>
                )}
                {kind === "ATTACHMENT" && (
                  <Field label={p04("documentVersion")}>
                    <Lookup
                      name="document_for_id"
                      defaultValue=""
                      emptyOption="—"
                      options={assets
                        .filter(
                          (a) =>
                            a.building_id === building &&
                            ["RENDER", "SECTION", "FLOOR_PLAN_SVG", "UNIT_PLAN"].includes(a.kind),
                        )
                        .map((a) => ({ value: a.id, label: `${a.filename} · v${a.version}` }))}
                    />
                  </Field>
                )}
                {["RENDER", "FLOOR_PLAN_SVG", "UNIT_PLAN"].includes(kind) &&
                  assets.some((a) => a.kind === "CAD" && a.building_id === building) && (
                    <Field label={t("source")} hint={t("sourceHint")}>
                      <Lookup
                        name="source_asset_id"
                        defaultValue=""
                        emptyOption="—"
                        options={assets
                          .filter((a) => a.kind === "CAD" && a.building_id === building)
                          .map((a) => ({ value: a.id, label: `${a.filename} · v${a.version}` }))}
                      />
                    </Field>
                  )}
                <Field label={t("file")} hint={t(`accept.${kind}` as never)}>
                  <Input name="file" type="file" accept={ACCEPT[kind]} required />
                </Field>
              </div>
            </ActionForm>
          </div>
        </details>
      )}
    </section>
  );
}

function GeometryEditor({
  asset: a,
  options,
  perms,
  units,
  floorPlans,
  onDirtyChange,
  structureHref,
  onOpenDraft,
}: {
  asset: Draft;
  options: { id: string; label: string }[];
  perms: AssetPerms;
  units: Unit[];
  floorPlans: Record<string, LinkedPlan>;
  onDirtyChange: (dirty: boolean) => void;
  onOpenDraft: (id: string) => void;
  structureHref?: string;
}) {
  const t = useTranslations("architecture");
  const ts = useTranslations("status");
  const tr = useTranslations("studio.review");
  const p04 = useTranslations("p04");
  const [history, setHistory] = useState<Regions[]>(() => [
    a.regions ??
      Object.fromEntries(Object.entries(a.polygons).map(([id, points]) => [id, { target_id: id, points }])),
  ]);
  const [index, setIndex] = useState(0);
  const shapes = history[index];
  // Facade look (colour + effect). Saved with the draft; shown live in the preview.
  const savedStyle = resolveFacadeStyle(a.style);
  const [style, setStyle] = useState<FacadeStyle>(savedStyle);
  const styleChanged = style.color !== savedStyle.color || style.effect !== savedStyle.effect;
  const changeStyle = (next: Partial<FacadeStyle>) => {
    setStyle({ ...style, ...next });
    onDirtyChange(true);
  };
  const gradient = `facade-style-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  // Facade preview: the floor under the pointer (kept after leaving so the dimming fades out).
  const [lit, setLit] = useState<{ id: string; on: boolean }>({ id: "", on: false });
  const [target, setTarget] = useState(options[0]?.id ?? "");
  const [region, setRegion] = useState("");
  const [mode, setMode] = useState("draw");
  const [zoom, setZoom] = useState(1);
  const [picked, setPicked] = useState("");
  useLayoutEffect(() => {
    zoomRef.current = zoom;
    const anchor = zoomAnchor.current;
    const box = viewport.current;
    if (anchor && box) {
      box.scrollLeft = anchor.cx * anchor.ratio - anchor.ox;
      box.scrollTop = anchor.cy * anchor.ratio - anchor.oy;
    }
    zoomAnchor.current = null;
  }, [zoom]);
  useEffect(() => {
    const box = viewport.current;
    if (!box) return;
    // A native, non-passive listener: React's onWheel cannot cancel the page scroll.
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const current = zoomRef.current;
      const next = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, current * (e.deltaY < 0 ? 1.15 : 1 / 1.15)));
      if (next === current) return;
      const rect = box.getBoundingClientRect();
      const ox = e.clientX - rect.left;
      const oy = e.clientY - rect.top;
      zoomAnchor.current = { cx: box.scrollLeft + ox, cy: box.scrollTop + oy, ox, oy, ratio: next / current };
      zoomRef.current = next;
      setZoom(next);
    };
    box.addEventListener("wheel", onWheel, { passive: false });
    return () => box.removeEventListener("wheel", onWheel);
  }, [a.id, a.width, a.height]);
  const svg = useRef<SVGSVGElement>(null);
  const viewport = useRef<HTMLDivElement>(null);
  // Mouse-wheel zoom keeps the point under the cursor fixed: the handler records the anchor,
  // the layout effect restores the scroll position once the new zoom has been rendered.
  const zoomRef = useRef(zoom);
  const zoomAnchor = useRef<{ cx: number; cy: number; ox: number; oy: number; ratio: number } | null>(null);
  const pan = useRef<{ x: number; y: number; left: number; top: number } | null>(null);
  const [vertex, setVertex] = useState<number | null>(null);
  const [drag, setDrag] = useState<Point | null>(null);
  const vertexDrag = useRef<{ pointerId: number; x: number; y: number } | null>(null);
  const move = useRef<{ id: string; origin: Point; points: Point[] } | null>(null);
  const clipboard = useRef<Point[] | null>(null);
  const [moving, setMoving] = useState<{ id: string; points: Point[] } | null>(null);
  const [validation, setValidation] = useState<{
    mapped: string[];
    expected: Record<string, string>;
    missing: string[];
    issues: { problem: string; region?: string; other_region?: string }[];
  } | null>(null);
  const [proposals, setProposals] = useState<
    { element_id: string; status: string; target_id?: string; points?: Point[] }[] | null
  >(null);
  const [asyncState, setAsyncState] = useState("");
  const status = a.review_status ?? (a.published ? "PUBLISHED" : "DRAFT");
  const mapped = MAPPED.includes(a.kind) && (a.lighting ?? "DAY") === "DAY";
  const editable = !a.published && EDITABLE.includes(status);
  const mayChange = editable && (mapped ? perms.map : perms.edit);
  const editing = mapped && mayChange && mode !== "preview" && mode !== "pan";
  const preview = mode === "preview" || !mayChange;
  const dirty = index > 0 || styleChanged;
  const directPublish =
    perms.publishOwn && DIRECT_PUBLISH.includes(a.kind) && a.document_purpose !== "CONSTRUCTION";
  useEffect(() => {
    if (!dirty) return;
    const beforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    const confirmNavigation = (e: MouseEvent) => {
      const link = (
        e.target instanceof Element ? e.target.closest("a[href]") : null
      ) as HTMLAnchorElement | null;
      if (
        !link ||
        link.download ||
        link.target === "_blank" ||
        e.ctrlKey ||
        e.metaKey ||
        e.shiftKey ||
        e.altKey
      )
        return;
      const next = new URL(link.href);
      if (next.pathname === location.pathname && next.search === location.search) return;
      if (!window.confirm(p04("discard"))) {
        e.preventDefault();
        e.stopPropagation();
      }
    };
    const confirmFilter = (e: Event) => {
      const form = e.target;
      if (
        form instanceof HTMLFormElement &&
        form.hasAttribute("data-query-form") &&
        !window.confirm(p04("discard"))
      ) {
        e.preventDefault();
        e.stopPropagation();
      }
    };
    window.addEventListener("beforeunload", beforeUnload);
    document.addEventListener("click", confirmNavigation, true);
    document.addEventListener("submit", confirmFilter, true);
    return () => {
      window.removeEventListener("beforeunload", beforeUnload);
      document.removeEventListener("click", confirmNavigation, true);
      document.removeEventListener("submit", confirmFilter, true);
    };
  }, [dirty, p04]);
  const statusById = Object.fromEntries(units.map((u) => [u.id, u.status]));
  const selectedKey = region || Object.keys(shapes).find((id) => shapes[id].target_id === target) || target;
  const selectedTarget = shapes[selectedKey] ? shapes[selectedKey].target_id : target || null;
  const linkedUnit = units.find((unit) => unit.id === selectedTarget);
  const point = (x: number, y: number): Point => {
    return normalizedPoint(x, y, svg.current!.getBoundingClientRect());
  };
  const commitRegions = (next: Regions) => {
    setHistory([...history.slice(0, index + 1), next]);
    setIndex(index + 1);
    onDirtyChange(true);
    setValidation(null);
  };
  const changeHistory = (next: number) => {
    if (next < 0 || next >= history.length) return;
    vertexDrag.current = null;
    move.current = null;
    setDrag(null);
    setMoving(null);
    setVertex(null);
    if (region && !history[next][region]) setRegion("");
    setIndex(next);
    onDirtyChange(next > 0);
    setValidation(null);
  };
  const historyShortcut = (event: KeyboardEvent<HTMLDivElement>) => {
    if (
      !mapped ||
      !mayChange ||
      event.defaultPrevented ||
      event.nativeEvent.isComposing ||
      !(event.ctrlKey || event.metaKey) ||
      event.altKey ||
      (event.target instanceof Element &&
        event.target.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])'))
    )
      return;
    const key = event.key.toLowerCase();
    if (key === "c" && shapes[selectedKey] && !window.getSelection()?.toString()) {
      // Copy the selected zone; Ctrl+V then pastes it as an unmapped copy.
      event.preventDefault();
      clipboard.current = shapes[selectedKey].points;
    } else if (key === "v" && clipboard.current) {
      event.preventDefault();
      duplicate(clipboard.current);
    } else if (key === "z") {
      event.preventDefault();
      svg.current?.focus({ preventScroll: true });
      changeHistory(index + (event.shiftKey ? 1 : -1));
    }
  };
  const commit = (pts: Point[], id = selectedKey, entity = selectedTarget) => {
    const previous = shapes[id];
    if (
      (!previous && !pts.length) ||
      (previous?.target_id === entity &&
        previous.points.length === pts.length &&
        previous.points.every(([x, y], i) => x === pts[i][0] && y === pts[i][1]))
    )
      return;
    const next = { ...shapes };
    if (pts.length) next[id] = { ...next[id], target_id: entity, points: pts };
    else delete next[id];
    commitRegions(next);
  };
  const pts = shapes[selectedKey]?.points ?? [];
  /**
   * Add an unmapped copy of a zone and select it in move mode. Floors are stacked, so the copy
   * lands one zone-height below the source (above it when there is no room, else slightly
   * offset); pasting again keeps stepping in the same direction.
   */
  const duplicate = (source: Point[]) => {
    const ys = source.map((p) => p[1]);
    const height = Math.max(Math.max(...ys) - Math.min(...ys), 0.025);
    const same = (moved: Point[]) => moved.every(([x, y], i) => x === source[i][0] && y === source[i][1]);
    const moved = [
      [0, height],
      [0, -height],
      [0.025, 0.025],
    ]
      .map(([dx, dy]) => moveRegion([0, 0], [dx, dy], source))
      .find((candidate) => !same(candidate));
    if (!moved) return;
    const id = crypto.randomUUID();
    clipboard.current = moved;
    commit(moved, id, null);
    setRegion(id);
    setTarget("");
    setVertex(null);
    setMode("move");
  };
  const label = (id: string | null) => options.find((o) => o.id === id)?.label ?? id ?? p04("unmapped");
  const check = async (kind: "validation" | "import" | "album") => {
    setAsyncState(kind);
    try {
      const response = await fetch(
        `/api/architecture/${a.id}/geometry${kind === "album" ? "?source=album" : ""}`,
        kind === "validation"
          ? {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ revision: a.revision, regions: shapes }),
            }
          : undefined,
      );
      const result = await response.json();
      if (!response.ok) throw new Error(result.message ?? p04("requestFailed"));
      if (kind === "validation") setValidation(result);
      else setProposals(result.proposals);
      setAsyncState("");
    } catch (error) {
      setAsyncState(error instanceof Error ? error.message : p04("requestFailed"));
    }
  };
  // Preview: facade floors highlight on hover; floor plans show inventory availability.
  const fill = (id: string) => {
    if (!preview) return id === selectedKey ? "#14b8a655" : "#2563eb44";
    const entity = shapes[id]?.target_id;
    if (a.kind === "FLOOR_PLAN_SVG")
      return (ERP_COLORS[entity ? statusById[entity] : ""] ?? "#6b7280") + "88";
    return "transparent";
  };
  const toolbar = (key: string, click: () => void, disabled = false, shortcuts?: string) => (
    <Button
      type="button"
      variant="outline"
      size="sm"
      onClick={click}
      disabled={disabled}
      aria-keyshortcuts={shortcuts}
    >
      {t(key)}
    </Button>
  );
  const plan = isBuildingView(a.kind) && picked ? floorPlans[picked] : undefined;
  const facadePreview = preview && isBuildingView(a.kind);
  // A live facade keeps its geometry; its look can still be changed by those who publish.
  const restyle = isBuildingView(a.kind) && !mayChange && a.published && perms.publishOwn;
  const spotPath = spotlightPath(shapes[lit.id] ? [shapes[lit.id].points] : []);
  return (
    <div className="grid content-start gap-3" data-asset-editor={a.id} onKeyDown={historyShortcut}>
      <div
        className="sticky top-[4.5rem] z-20 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border border-border bg-card/95 px-3 py-2 text-sm shadow-card backdrop-blur"
        data-testid="editor-actions"
      >
        <Badge tone={REVIEW_TONE[status] ?? "neutral"}>{t(`status.${status}` as never)}</Badge>
        {a.processing_status && a.processing_status !== "READY" && (
          <Badge tone="warning">{t(`processing.${a.processing_status}` as never)}</Badge>
        )}
        {a.alignment && (
          <span className="text-xs text-muted-foreground" data-alignment={a.alignment}>
            {t(`alignment.${a.alignment}` as never)}
          </span>
        )}
        {a.review_note && (
          <span className="rounded bg-muted px-2 py-0.5 text-xs">
            {t("reviewNote")}: {a.review_note}
          </span>
        )}
        {dirty && (
          <span role="status" className="text-xs font-semibold text-warning">
            {t("unsaved")}
          </span>
        )}
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {a.published && perms.map && mapped && (
            <ActionForm
              action={async (state, data) => {
                const result = await editPublishedCopy(state, data);
                // The draft may already exist (the button then reopens it): go to it either way.
                if (result.ok && result.id) onOpenDraft(result.id);
                return result;
              }}
              submitLabel={t("editCopy")}
              inline
            >
              <input type="hidden" name="id" value={a.id} />
            </ActionForm>
          )}
          {editable && perms.map && a.alignment === "SAME_DIMENSIONS" && (
            <ActionForm action={inheritGeometry} submitLabel={t("inherit")} submitVariant="outline" inline>
              <input type="hidden" name="id" value={a.id} />
            </ActionForm>
          )}
          {mayChange && (mapped || a.kind === "GALLERY") && (
            <ActionForm
              action={async (state, data) => {
                const result = await saveArchitecture(state, data);
                if (result.ok) onDirtyChange(false);
                return result;
              }}
              submitLabel={t("saveDraft")}
              inline={a.kind !== "GALLERY"}
            >
              <input type="hidden" name="id" value={a.id} />
              <input type="hidden" name="revision" value={a.revision} />
              <input type="hidden" name="regions" value={JSON.stringify(shapes)} />
              {isBuildingView(a.kind) && <input type="hidden" name="style" value={JSON.stringify(style)} />}
              {a.kind === "GALLERY" && (
                <Field label={t("position")}>
                  <Input type="number" name="position" defaultValue={a.position} min="0" max="10000" />
                </Field>
              )}
            </ActionForm>
          )}
          {directPublish && ["DRAFT", "REJECTED", "PENDING_REVIEW"].includes(status) && !a.published && (
            <Modal
              title={t("publishNow")}
              description={a.filename + " · v" + a.version}
              trigger={
                <Button type="button" size="sm" disabled={dirty} title={dirty ? t("saveFirst") : undefined}>
                  {t("publishNow")}
                </Button>
              }
            >
              <ActionForm action={publishAsset} submitLabel={t("publishNow")}>
                <input type="hidden" name="id" value={a.id} />
                <input type="hidden" name="revision" value={a.revision} />
                <p className="text-xs text-muted-foreground">{t("publishNowHint")}</p>
                <Field label={t("submitNote")}>
                  <Input name="note" maxLength={500} />
                </Field>
                {mapped &&
                  options
                    .filter((o) => !Object.values(shapes).some((shape) => shape.target_id === o.id))
                    .map((o) => (
                      <Field key={o.id} label={p04("exclusionReason", { entity: o.label })}>
                        <Input
                          name={`exclude:${o.id}`}
                          minLength={3}
                          maxLength={200}
                          defaultValue={isBuildingView(a.kind) ? p04("notVisibleDefault") : ""}
                        />
                      </Field>
                    ))}
                {mapped && ALIGNMENT_CHECK.includes(a.alignment ?? "") && (
                  <label className="flex items-start gap-2 text-sm">
                    <input type="checkbox" name="confirm_alignment" required className="mt-1" />
                    {t("confirmAlignment")}
                  </label>
                )}
              </ActionForm>
            </Modal>
          )}
          {perms.submit && !directPublish && ["DRAFT", "REJECTED"].includes(status) && a.kind !== "CAD" && (
            <Modal
              title={t("submit")}
              description={a.filename + " · v" + a.version}
              trigger={
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={dirty}
                  title={dirty ? t("saveFirst") : undefined}
                >
                  {t("submit")}
                </Button>
              }
            >
              <ActionForm action={submitAsset} submitLabel={t("submit")}>
                <input type="hidden" name="id" value={a.id} />
                <Field label={t("submitNote")}>
                  <Input name="note" maxLength={500} />
                </Field>
                <TechnicalReviewerField key={a.id} asset={a} />
                {mapped && ALIGNMENT_CHECK.includes(a.alignment ?? "") && (
                  <label className="flex items-start gap-2 text-sm">
                    <input type="checkbox" name="confirm_alignment" required className="mt-1" />
                    {t("confirmAlignment")}
                  </label>
                )}
              </ActionForm>
            </Modal>
          )}
          {perms.publish && status === "PENDING_REVIEW" && !a.published && (
            <>
              <Modal
                title={tr("approve")}
                description={a.filename + " · v" + a.version}
                trigger={
                  <Button type="button" size="sm">
                    {tr("approve")}
                  </Button>
                }
              >
                <ActionForm action={approveAsset} submitLabel={tr("approve")}>
                  <input type="hidden" name="id" value={a.id} />
                  <input type="hidden" name="revision" value={a.revision} />
                  <Field label={tr("approveNote")}>
                    <Input name="note" maxLength={500} />
                  </Field>
                </ActionForm>
              </Modal>
              <Modal
                title={tr("reject")}
                description={a.filename + " · v" + a.version}
                trigger={
                  <Button type="button" size="sm" variant="outline">
                    {tr("reject")}
                  </Button>
                }
              >
                <ActionForm action={rejectAsset} submitLabel={tr("reject")} submitVariant="outline">
                  <input type="hidden" name="id" value={a.id} />
                  <Field label={tr("rejectNote")} required>
                    <Input name="note" maxLength={500} required />
                  </Field>
                </ActionForm>
              </Modal>
            </>
          )}
          {perms.archive && status !== "ARCHIVED" && (!a.published || perms.publish) && (
            <Modal
              title={t("archive")}
              description={a.filename + " · v" + a.version}
              trigger={
                <Button type="button" size="sm" variant="ghost">
                  {t("archive")}
                </Button>
              }
            >
              <ActionForm action={archiveAsset} submitLabel={t("archive")} submitVariant="outline">
                <input type="hidden" name="id" value={a.id} />
                <Field label={t("archiveNote")}>
                  <Input name="note" maxLength={500} />
                </Field>
              </ActionForm>
            </Modal>
          )}
        </div>
      </div>
      {mapped && !options.length && (
        <p
          role="alert"
          data-testid="no-targets"
          className="rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm"
        >
          {t(a.kind === "RENDER" ? "noFloors" : "noUnits")}{" "}
          {structureHref && (
            <Link href={structureHref} className="font-semibold text-primary underline">
              {t("openStructure")}
            </Link>
          )}
        </p>
      )}
      {mapped && (
        <div className="flex flex-wrap items-end gap-2">
          <Field label={t(isBuildingView(a.kind) ? "floor_id" : "unit_id")}>
            <Lookup
              className="min-w-56"
              value={target}
              onChange={(v) => {
                setTarget(v);
                setRegion("");
                setVertex(null);
              }}
              options={options.map((o) => {
                const drawn = Object.values(shapes).some((s) => s.target_id === o.id);
                return {
                  value: o.id,
                  label: o.label + (drawn ? " ✓" : ""),
                  description: drawn ? t("hasPolygon") : undefined,
                };
              })}
            />
          </Field>
          {toolbar("pan", () => setMode("pan"))}
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              const box = viewport.current;
              const heightFit =
                box && a.width && a.height ? (box.clientHeight * a.width) / (box.clientWidth * a.height) : 1;
              setZoom(Math.min(1, heightFit || 1));
              viewport.current?.scrollTo(0, 0);
            }}
          >
            {p04("fit")}
          </Button>
          {toolbar("zoomIn", () => setZoom(Math.min(MAX_ZOOM, zoom + 0.5)))}
          {toolbar("zoomOut", () => setZoom(Math.max(MIN_ZOOM, zoom - 0.5)))}
          {toolbar("preview", () => setMode(mode === "preview" ? "draw" : "preview"))}
          {mayChange && (
            <>
              {toolbar("draw", () => setMode("draw"))}
              <Button
                type="button"
                variant="outline"
                size="sm"
                aria-pressed={mode === "move"}
                onClick={() => setMode("move")}
              >
                {p04("move")}
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={!pts.length}
                aria-keyshortcuts="Control+C Control+V"
                onClick={() => duplicate(pts)}
              >
                {p04("duplicate")}
              </Button>
              {toolbar("close", () => setMode("edit"), pts.length < 3)}
              {/* The handler runs on click, never during render. */}
              {/* eslint-disable-next-line react-hooks/refs */}
              {toolbar("undo", () => changeHistory(index - 1), index === 0, "Control+Z Meta+Z")}
              {toolbar(
                "redo",
                // The handler runs on click, never during render.
                // eslint-disable-next-line react-hooks/refs
                () => changeHistory(index + 1),
                index === history.length - 1,
                "Control+Shift+Z Meta+Shift+Z",
              )}
              {toolbar(
                "insert",
                () => {
                  if (vertex !== null) {
                    const n = pts[(vertex + 1) % pts.length];
                    const v = pts[vertex];
                    commit([
                      ...pts.slice(0, vertex + 1),
                      [(v[0] + n[0]) / 2, (v[1] + n[1]) / 2],
                      ...pts.slice(vertex + 1),
                    ]);
                  }
                },
                !editing || vertex === null || !pts[vertex] || pts.length < 2,
              )}
              {toolbar(
                "remove",
                () => {
                  commit(pts.filter((_, i) => i !== vertex));
                  setVertex(null);
                },
                !editing || vertex === null,
              )}
              {toolbar(
                "delete",
                () => {
                  commit([]);
                  setVertex(null);
                },
                !editing || !pts.length,
              )}
            </>
          )}
        </div>
      )}
      {mapped && mayChange && (
        <p className="text-xs text-muted-foreground" data-testid="copy-hint">
          {p04("copyHint")}
        </p>
      )}
      <div className={mapped ? "grid min-w-0 gap-3 xl:grid-cols-[minmax(0,1fr)_14rem]" : "grid min-w-0"}>
        {a.width && a.height ? (
          <div
            ref={viewport}
            className="min-w-0 max-h-[72vh] self-start overflow-auto rounded border bg-muted"
            style={{
              touchAction: mode === "pan" ? "none" : undefined,
              cursor: mode === "pan" ? "grab" : undefined,
            }}
            onPointerDown={(e) => {
              if (mode === "pan") {
                e.currentTarget.setPointerCapture(e.pointerId);
                pan.current = {
                  x: e.clientX,
                  y: e.clientY,
                  left: e.currentTarget.scrollLeft,
                  top: e.currentTarget.scrollTop,
                };
              }
            }}
            onPointerMove={(e) => {
              const p = pan.current;
              if (p) {
                e.currentTarget.scrollLeft = p.left - e.clientX + p.x;
                e.currentTarget.scrollTop = p.top - e.clientY + p.y;
              }
            }}
            onPointerUp={() => {
              pan.current = null;
            }}
            onPointerCancel={() => {
              pan.current = null;
            }}
          >
            <svg
              ref={svg}
              viewBox="0 0 1 1"
              preserveAspectRatio="none"
              style={{ width: zoom * 100 + "%", aspectRatio: a.width + "/" + a.height }}
              className="block"
              data-mode={preview ? "preview" : mode}
              tabIndex={mapped && mayChange ? 0 : undefined}
              aria-label={a.filename}
              onKeyDown={(e) => {
                if (e.target !== e.currentTarget || !editing || !pts.length) return;
                if (e.key === "Delete" || e.key === "Backspace") {
                  // Same as "Delete polygon"; Undo brings it back.
                  e.preventDefault();
                  commit([]);
                  setVertex(null);
                  return;
                }
                if (mode === "pan" || preview || (mode === "draw" && pts.length < 3)) return;
                // Shift = a larger step; with a vertex picked the arrows move that vertex only.
                const step = e.shiftKey ? 0.01 : 0.002;
                const dirs: Record<string, Point> = {
                  ArrowLeft: [-step, 0],
                  ArrowRight: [step, 0],
                  ArrowUp: [0, -step],
                  ArrowDown: [0, step],
                };
                const delta = dirs[e.key];
                if (!delta) return;
                e.preventDefault();
                if (vertex !== null && pts[vertex]) {
                  commit(
                    pts.map((p, j) =>
                      j === vertex
                        ? [
                            Math.max(0, Math.min(1, p[0] + delta[0])),
                            Math.max(0, Math.min(1, p[1] + delta[1])),
                          ]
                        : p,
                    ),
                  );
                } else {
                  commit(moveRegion([0, 0], delta, pts));
                }
              }}
              onPointerDownCapture={(event) => {
                if (mapped && mayChange && !(event.target instanceof SVGCircleElement)) {
                  event.currentTarget.focus({ preventScroll: true });
                }
              }}
              onClick={(e) => {
                if (editing && mode === "draw" && selectedKey) commit([...pts, point(e.clientX, e.clientY)]);
              }}
            >
              <image
                href={"/api/architecture/" + a.id + "?draft"}
                width="1"
                height="1"
                preserveAspectRatio="none"
              />
              {facadePreview && (
                <FacadeBackdrop gradientId={gradient} style={style} spotPath={spotPath} spotOn={lit.on} />
              )}
              {Object.entries(shapes).map(([id, { points, target_id: entity }]) => {
                const paint = facadePreview ? facadePaint(style, lit.on && lit.id === id) : null;
                return (
                  <polygon
                    key={id}
                    data-target={entity ?? undefined}
                    data-region={id}
                    points={(moving?.id === id ? moving.points : points)
                      .map((p, i) =>
                        id === selectedKey && i === vertex && drag ? drag.join(",") : p.join(","),
                      )
                      .join(" ")}
                    fill={paint ? (paint.gradient ? `url(#${gradient})` : style.color) : fill(id)}
                    fillOpacity={paint?.fillOpacity}
                    stroke={paint ? paint.stroke : id === selectedKey && !preview ? "#f59e0b" : "white"}
                    strokeWidth={paint ? paint.strokeWidth : 2}
                    style={paint?.filter ? { filter: paint.filter } : undefined}
                    vectorEffect="non-scaling-stroke"
                    className={
                      paint
                        ? "cursor-pointer transition-[fill-opacity] duration-150 motion-reduce:transition-none"
                        : preview
                          ? "cursor-pointer transition-[fill,stroke] hover:fill-[#14b8a666] hover:stroke-white"
                          : undefined
                    }
                    onPointerEnter={paint ? () => setLit({ id, on: true }) : undefined}
                    onPointerLeave={paint ? () => setLit({ id, on: false }) : undefined}
                    onClick={(e) => {
                      if (preview) {
                        e.stopPropagation();
                        setPicked(entity ?? "");
                      } else if (mode !== "draw" || id !== selectedKey) {
                        e.stopPropagation();
                        setRegion(id);
                        setTarget(entity ?? "");
                        setVertex(null);
                        // Picking another zone means "adjust it": show its points, arrows move it.
                        if (mode === "draw") setMode("edit");
                      }
                    }}
                    onPointerDown={(e) => {
                      if (!mayChange || mode !== "move") return;
                      e.stopPropagation();
                      e.currentTarget.setPointerCapture(e.pointerId);
                      move.current = { id, origin: point(e.clientX, e.clientY), points };
                      setRegion(id);
                      setVertex(null);
                      setMoving({ id, points });
                    }}
                    onPointerMove={(e) => {
                      const start = move.current;
                      if (start?.id === id)
                        setMoving({
                          id,
                          points: moveRegion(start.origin, point(e.clientX, e.clientY), start.points),
                        });
                    }}
                    onPointerUp={(e) => {
                      const start = move.current;
                      if (start?.id !== id) return;
                      commit(moveRegion(start.origin, point(e.clientX, e.clientY), start.points), id, entity);
                      move.current = null;
                      setMoving(null);
                    }}
                    onPointerCancel={() => {
                      move.current = null;
                      setMoving(null);
                    }}
                  >
                    {/* One text child: a split <title> does not hydrate. */}
                    <title>
                      {label(entity) +
                        (a.kind === "FLOOR_PLAN_SVG" && entity && statusById[entity]
                          ? " · " + ts(statusById[entity])
                          : "")}
                    </title>
                  </polygon>
                );
              })}
              {editing &&
                mode !== "move" &&
                pts.map((p, i) => (
                  <circle
                    key={i}
                    tabIndex={0}
                    role="button"
                    aria-label={t("vertex", { n: i + 1 })}
                    onFocus={() => setVertex(i)}
                    onKeyDown={(e) => {
                      const d = e.shiftKey ? 0.01 : 0.001;
                      const dirs: Record<string, Point> = {
                        ArrowLeft: [-d, 0],
                        ArrowRight: [d, 0],
                        ArrowUp: [0, -d],
                        ArrowDown: [0, d],
                      };
                      const v = dirs[e.key];
                      if (v) {
                        e.preventDefault();
                        commit(
                          pts.map((p, j) =>
                            j === i
                              ? [Math.max(0, Math.min(1, p[0] + v[0])), Math.max(0, Math.min(1, p[1] + v[1]))]
                              : p,
                          ),
                        );
                      }
                    }}
                    cx={i === vertex && drag ? drag[0] : p[0]}
                    cy={i === vertex && drag ? drag[1] : p[1]}
                    r=".008"
                    fill={vertex === i ? "orange" : "white"}
                    stroke="#134e4a"
                    strokeWidth=".002"
                    style={{ touchAction: "none" }}
                    onClick={(e) => e.stopPropagation()}
                    onPointerDown={(e) => {
                      e.currentTarget.setPointerCapture(e.pointerId);
                      vertexDrag.current = { pointerId: e.pointerId, x: e.clientX, y: e.clientY };
                      setVertex(i);
                      setDrag(p);
                    }}
                    onPointerMove={(e) => {
                      if (vertexDrag.current?.pointerId === e.pointerId) setDrag(point(e.clientX, e.clientY));
                    }}
                    onPointerUp={(e) => {
                      const start = vertexDrag.current;
                      if (
                        start?.pointerId === e.pointerId &&
                        (start.x !== e.clientX || start.y !== e.clientY)
                      ) {
                        commit(pts.map((v, j) => (j === i ? point(e.clientX, e.clientY) : v)));
                      }
                      vertexDrag.current = null;
                      setDrag(null);
                    }}
                    onPointerCancel={() => {
                      vertexDrag.current = null;
                      setDrag(null);
                    }}
                  />
                ))}
            </svg>
          </div>
        ) : (
          <a
            className="text-sm font-semibold text-primary underline"
            href={"/api/architecture/" + a.id + "?draft"}
          >
            {a.filename}
          </a>
        )}
        {mapped && (
          <aside
            className="grid content-start gap-3 rounded-lg border border-border p-3 text-sm"
            aria-label={p04("properties")}
          >
            <h3 className="font-semibold">{p04("properties")}</h3>
            {Object.keys(shapes).length > 0 && (
              <Field label={p04("region")}>
                <Lookup
                  value={shapes[selectedKey] ? selectedKey : ""}
                  onChange={(key) => {
                    setRegion(key);
                    setTarget(shapes[key]?.target_id ?? "");
                    setVertex(null);
                    setMode("edit");
                  }}
                  placeholder="—"
                  options={Object.entries(shapes).map(([key, value], i) => ({
                    value: key,
                    label: `${i + 1} · ${label(value.target_id)}`,
                  }))}
                />
              </Field>
            )}
            <dl className="grid gap-1 text-xs">
              <dt>{p04("region")}</dt>
              <dd className="break-all text-muted-foreground">{shapes[selectedKey] ? selectedKey : "—"}</dd>
              <dt>{p04("mapping")}</dt>
              <dd className="text-muted-foreground">{label(selectedTarget)}</dd>
              <dt>{p04("viewKey")}</dt>
              <dd className="text-muted-foreground">
                {a.view_key ?? "default"} · v{a.version}
              </dd>
              <dt>{p04("vertices")}</dt>
              <dd className="text-muted-foreground">{pts.length}</dd>
              {a.entrance_code && (
                <>
                  <dt>{t("entrance")}</dt>
                  <dd>{a.entrance_code}</dd>
                </>
              )}
              {linkedUnit?.typology && (
                <>
                  <dt>{p04("typology")}</dt>
                  <dd>{linkedUnit.typology}</dd>
                </>
              )}
            </dl>
            {mayChange && Boolean(shapes[selectedKey]) && (
              <Field label={p04("mapRegion")}>
                <Lookup
                  value={selectedTarget ?? ""}
                  onChange={(v) => commit(pts, selectedKey, v || null)}
                  emptyOption={p04("unmapped")}
                  options={options.map((option) => ({ value: option.id, label: option.label }))}
                />
              </Field>
            )}
            {shapes[selectedKey] && (
              <Field label={p04("tooltip")}>
                <Select
                  value={shapes[selectedKey].tooltip_mode ?? "STANDARD"}
                  disabled={!mayChange}
                  onChange={(event) =>
                    commitRegions({
                      ...shapes,
                      [selectedKey]: {
                        ...shapes[selectedKey],
                        tooltip_mode: event.target.value as TooltipMode,
                      },
                    })
                  }
                >
                  <option value="STANDARD">{p04("tooltipStandard")}</option>
                  <option value="CODE_ONLY">{p04("tooltipCode")}</option>
                </Select>
              </Field>
            )}
            {isBuildingView(a.kind) && (mayChange || restyle) && (
              <div
                role="group"
                aria-label={p04("styleTitle")}
                data-testid="facade-style"
                className="grid gap-2 border-t border-border pt-3"
              >
                <h3 className="font-semibold">{p04("styleTitle")}</h3>
                <div className="grid gap-1.5">
                  <span className="text-xs font-semibold">{p04("styleColor")}</span>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {FACADE_SWATCHES.map((color) => (
                      <button
                        key={color}
                        type="button"
                        aria-label={color}
                        aria-pressed={style.color.toLowerCase() === color}
                        data-color={color}
                        onClick={() => changeStyle({ color })}
                        className="size-6 rounded-full border border-border ring-offset-2 ring-offset-card aria-pressed:ring-2 aria-pressed:ring-foreground"
                        style={{ background: color }}
                      />
                    ))}
                    <input
                      type="color"
                      aria-label={p04("styleColorCustom")}
                      title={p04("styleColorCustom")}
                      value={style.color}
                      onChange={(event) => changeStyle({ color: event.target.value })}
                      className="size-6 cursor-pointer rounded border border-border bg-transparent p-0"
                    />
                  </div>
                </div>
                <Field label={p04("styleEffect")}>
                  <Select
                    value={style.effect}
                    onChange={(event) => changeStyle({ effect: event.target.value as FacadeEffect })}
                  >
                    {FACADE_EFFECTS.map((effect) => (
                      <option key={effect} value={effect}>
                        {p04(`effect.${effect}`)}
                      </option>
                    ))}
                  </Select>
                </Field>
                <p className="text-xs text-muted-foreground">{p04(`effectHint.${style.effect}`)}</p>
                {!preview && (
                  <Button type="button" variant="outline" size="sm" onClick={() => setMode("preview")}>
                    {p04("styleTry")}
                  </Button>
                )}
                {restyle && styleChanged && (
                  <ActionForm
                    action={async (state, data) => {
                      const result = await saveFacadeStyle(state, data);
                      if (result.ok) onDirtyChange(false);
                      return result;
                    }}
                    submitLabel={p04("styleSave")}
                  >
                    <input type="hidden" name="id" value={a.id} />
                    <input type="hidden" name="revision" value={a.revision} />
                    <input type="hidden" name="style" value={JSON.stringify(style)} />
                  </ActionForm>
                )}
                <p className="text-xs text-muted-foreground">
                  {p04(restyle ? "styleHintLive" : "styleHint")}
                </p>
              </div>
            )}
            {linkedUnit && (
              <Link href={`/inventory/${linkedUnit.id}`} className="text-primary underline">
                {linkedUnit.code}
              </Link>
            )}
            {selectedTarget && isBuildingView(a.kind) && floorPlans[selectedTarget] && (
              <Link href={floorPlans[selectedTarget].href} className="text-primary underline">
                {t("openFloorPlan")}
              </Link>
            )}
          </aside>
        )}
      </div>
      {mapped && mayChange && (
        <section
          aria-label={p04("validation")}
          className="grid gap-3 rounded-lg border border-border p-3 text-sm"
        >
          <h3 className="font-semibold">{p04("validation")}</h3>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={asyncState === "validation"}
              onClick={() => void check("validation")}
            >
              {p04("validate")}
            </Button>
            {a.filename.toLowerCase().endsWith(".svg") && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={asyncState === "import"}
                onClick={() => void check("import")}
              >
                {p04("importSvg")}
              </Button>
            )}
            {a.kind === "FLOOR_PLAN_SVG" && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={asyncState === "album"}
                title={p04("albumHint")}
                onClick={() => void check("album")}
              >
                {p04("fromAlbum")}
              </Button>
            )}
          </div>
          {asyncState && !["validation", "import", "album"].includes(asyncState) && (
            <p role="alert">{asyncState}</p>
          )}
          {validation && (
            <div role="status" className="space-y-1">
              <p>
                {p04("coverageCount", {
                  mapped: validation.mapped.length,
                  total: Object.keys(validation.expected).length,
                })}
              </p>
              {validation.missing.length > 0 && (
                <p>
                  {p04("missing")} {validation.missing.map((id) => validation.expected[id]).join(", ")}
                </p>
              )}
              {validation.issues.map(({ problem, region, other_region }, i) => (
                <p key={i} className="text-destructive">
                  {p04.has(`geometry.${problem}`) ? p04(`geometry.${problem}`) : problem}{" "}
                  {region && label(shapes[region]?.target_id ?? region)}
                  {other_region && ` · ${label(shapes[other_region]?.target_id ?? other_region)}`}
                </p>
              ))}
              {validation.issues.length === 0 && validation.missing.length === 0 && (
                <p>{p04("completeMapping")}</p>
              )}
            </div>
          )}
          {proposals && (
            <div className="space-y-2" aria-label={p04("svgPreview")}>
              <ul className="max-h-40 overflow-auto" aria-label={p04("svgPreview")}>
                {proposals.map((proposal, i) => (
                  <li key={i} className="flex gap-2">
                    <b>{proposal.element_id}</b> ·{" "}
                    {proposal.target_id
                      ? label(proposal.target_id)
                      : p04.has(`geometry.${proposal.status}`)
                        ? p04(`geometry.${proposal.status}`)
                        : proposal.status}
                  </li>
                ))}
              </ul>
              <Button
                type="button"
                size="sm"
                disabled={!proposals.some((proposal) => proposal.points)}
                onClick={() => {
                  const next = { ...shapes };
                  for (const proposal of proposals) {
                    if (proposal.points)
                      next[crypto.randomUUID()] = {
                        target_id: proposal.target_id ?? null,
                        points: proposal.points,
                      };
                  }
                  commitRegions(next);
                  setProposals(null);
                }}
              >
                {p04("applySvg")}
              </Button>
            </div>
          )}
        </section>
      )}
      {mapped && preview && (
        <div
          className="grid gap-2 rounded-lg border border-border bg-muted/40 p-3 text-sm"
          data-testid="preview-panel"
        >
          <p className="text-xs text-muted-foreground">
            {t(isBuildingView(a.kind) ? "previewFacade" : "previewPlan")}
          </p>
          {a.kind === "FLOOR_PLAN_SVG" && (
            <ul className="flex flex-wrap gap-3 text-xs" aria-label={t("legend")}>
              {Object.entries(ERP_COLORS).map(([k, c]) => (
                <li key={k} className="flex items-center gap-1.5">
                  <span className="size-3 rounded-sm" style={{ background: c }} aria-hidden />
                  {ts(k)}
                </li>
              ))}
            </ul>
          )}
          {picked && (
            <p data-picked={picked}>
              <b>{label(picked)}</b>
              {a.kind === "FLOOR_PLAN_SVG" && statusById[picked] && <> · {ts(statusById[picked])}</>}
              {isBuildingView(a.kind) &&
                (plan ? (
                  <>
                    {" → "}
                    <Link href={plan.href} className="font-semibold text-primary underline">
                      {t("openFloorPlan")}: {plan.label}
                    </Link>{" "}
                    <Badge tone={plan.published ? "success" : "warning"}>
                      {t(plan.published ? "published" : "draft")}
                    </Badge>
                  </>
                ) : (
                  <> · {t("noFloorPlan")}</>
                ))}
            </p>
          )}
        </div>
      )}
      {a.published && a.kind === "GALLERY" && perms.publish && (
        <ActionForm action={reorderArchitecture} submitLabel={t("save")}>
          <input type="hidden" name="id" value={a.id} />
          <input type="hidden" name="revision" value={a.revision} />
          <Field label={t("position")}>
            <Input type="number" name="position" defaultValue={a.position} min="0" max="10000" />
          </Field>
        </ActionForm>
      )}
    </div>
  );
}

/**
 * "Edit" path for a published (or any) drawing: upload a new version for the same building,
 * kind, entrance, floor and unit. The live version stays published until the new one is
 * approved; with unchanged dimensions its polygons can be inherited in one click.
 */
function NewVersion({ asset: a }: { asset: Draft }) {
  const t = useTranslations("architecture");
  const status = a.review_status ?? (a.published ? "PUBLISHED" : "DRAFT");
  const readOnly = a.published || !EDITABLE.includes(status);
  return (
    <div
      className="flex flex-wrap items-center gap-3 rounded-lg border border-dashed border-border p-3 text-sm"
      data-new-version={a.id}
    >
      <p className="min-w-0 flex-1 text-muted-foreground">
        {t(readOnly ? "newVersionReadOnly" : "newVersionHint")}
      </p>
      <Modal
        title={t("newVersion")}
        description={a.filename + " · v" + a.version}
        trigger={
          <Button type="button" variant={readOnly ? "default" : "outline"} size="sm">
            {t("newVersion")}
          </Button>
        }
      >
        <ActionForm action={uploadArchitecture} submitLabel={t("upload")}>
          <input type="hidden" name="building_id" value={a.building_id} />
          <input type="hidden" name="kind" value={a.kind} />
          {a.entrance_code && <input type="hidden" name="entrance" value={a.entrance_code} />}
          {a.floor_id && <input type="hidden" name="floor_id" value={a.floor_id} />}
          {a.unit_id && <input type="hidden" name="unit_id" value={a.unit_id} />}
          <p className="text-sm text-muted-foreground">{t("newVersionSteps", { version: a.version + 1 })}</p>
          <Field label={t("file")} hint={t(`accept.${a.kind}` as never)}>
            <Input name="file" type="file" accept={ACCEPT[a.kind]} required />
          </Field>
        </ActionForm>
      </Modal>
    </div>
  );
}
