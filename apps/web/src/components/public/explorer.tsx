"use client";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Link, useRouter } from "@/i18n/navigation";
import { facadePaint, resolveFacadeStyle, spotlightPath } from "@/lib/facade-style";
import type { PublishedAsset, TooltipMode } from "@/lib/public-types";
import { markFloorArrival, reducedMotion } from "./building-switch";
import { FacadeBackdrop } from "./facade-backdrop";
import { UnitSheet, type UnitSheetData } from "./unit-sheet";

/** `inList: false` keeps a target clickable on the picture but out of the side list. */
type Target = { label: string; href: string; status?: string; inList?: boolean };
export const PUBLIC_COLORS: Record<string, string> = { INQUIRY: "#64748b" };
/** Full inventory lifecycle for the ERP (same hues; clearing and unavailable are distinct). */
export const ERP_COLORS: Record<string, string> = {
  AVAILABLE: "#16a34a",
  RESERVED: "#d97706",
  CONTRACTED: "#2563eb",
  SOLD: "#1e3a8a",
  CLEARING: "#9333ea",
  BLOCKED: "#6b7280",
};

/**
 * Interactive architectural drawing: a published image (facade render or floor plan) with
 * stored, normalised polygons drawn in a 0..1 viewBox stretched over the image, so they
 * stay aligned at every size and zoom level.
 *
 * Facade: polygons are invisible until hovered/focused; the tooltip exists only while a
 * floor is hovered or focused and is removed on leave/blur/Escape. Click opens the floor.
 * Touch: the first tap shows the tooltip, the second opens the floor.
 * Floor plan: availability colours (toggleable), legend, selection, zoom/pan/fullscreen.
 */
export function Drawing({
  asset,
  targets,
  title,
  internal = false,
  colors: palette = PUBLIC_COLORS,
  renderDetail,
  highlighted,
  contextOnly = false,
  sheets,
}: {
  asset: PublishedAsset;
  targets: Record<string, Target>;
  title: string;
  /** ERP: load through the authenticated route (drafts allowed for editors). */
  internal?: boolean;
  colors?: Record<string, string>;
  /** Detail panel for the selected unit (floor plans). */
  renderDetail?: (id: string) => ReactNode;
  highlighted?: string;
  contextOnly?: boolean;
  /** Floor plans: clicking a unit opens its sales sheet (album page) instead of a link. */
  sheets?: Record<string, UnitSheetData>;
}) {
  const STATUS_COLORS = palette;
  const src = `/api/architecture/${asset.id}${internal ? "?draft" : ""}`;
  const t = useTranslations("public.explorer");
  const inquiryLabel = useTranslations("public.status")("INQUIRY");
  const router = useRouter();
  const [hovered, setHovered] = useState<{ id: string; region?: string } | null>(null);
  const hover = hovered?.id ?? "";
  // Last hovered id keeps the "spotlight" hole in place while the dimming fades out.
  const [lastHover, setLastHover] = useState("");
  const gradient = `facade-glow-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const showTip = (id: string, region?: string) => {
    setHovered({ id, region });
    setLastHover(id);
  };
  const clearTip = (id: string) => setHovered((previous) => (previous?.id === id ? null : previous));
  const [selected, setSelected] = useState("");
  const [sheetFor, setSheetFor] = useState("");
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState(false);
  const [colors, setColors] = useState(true);
  const viewport = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const image = useRef<SVGSVGElement>(null);
  const drag = useRef<{ x: number; y: number; left: number; top: number } | null>(null);
  const pointer = useRef("mouse");
  const facade = asset.kind === "RENDER" || asset.kind === "SECTION";
  const shapes = asset.regions
    ? Object.entries(asset.regions).flatMap(([region, { target_id, points, tooltip_mode }]) =>
        target_id && targets[target_id] ? [{ region, id: target_id, pts: points, mode: tooltip_mode }] : [],
      )
    : Object.entries(asset.polygons).flatMap(([id, pts]) =>
        targets[id] ? [{ region: id, id, pts, mode: null as TooltipMode | null }] : [],
      );
  // Facade: the floors are listed from the top floor down; plans keep their drawing order.
  // Plans: units in natural code order (K4A1, K4A2, … K4A10), not drawing order.
  const mapped = [...new Set(shapes.map((shape) => shape.id))].sort((a, b) =>
    facade
      ? Number(b) - Number(a)
      : targets[a].label.localeCompare(targets[b].label, undefined, { numeric: true }),
  );
  // Facade side list: every floor of the building, also those with no zone on the picture
  // (underground parking, a set-back top floor); clicking them still opens their floor plan.
  const listed = (
    facade ? [...new Set([...mapped, ...Object.keys(targets)])].sort((a, b) => Number(b) - Number(a)) : mapped
  ).filter((id) => targets[id]?.inList !== false);
  const selection = selected || highlighted;
  const spotOn = facade && (hover !== "" || !!highlighted);
  const spotId = hover || highlighted || lastHover;
  const style = resolveFacadeStyle(asset.style);
  const spotPath = facade
    ? spotlightPath(shapes.filter(({ id }) => id === spotId).map(({ pts }) => pts))
    : "";
  const active =
    shapes.find(({ region }) => region === hovered?.region) ?? shapes.find(({ id }) => id === hover);
  const tip = active
    ? (() => {
        const xs = active.pts.map((p) => p[0]);
        const ys = active.pts.map((p) => p[1]);
        return { x: (Math.min(...xs) + Math.max(...xs)) / 2, y: Math.min(...ys) };
      })()
    : null;

  // ERP: opening a floor only changes the query string of the same page, so keep the
  // scroll position (the floor plan and its detail panel sit beside the facade).
  // Links with an anchor (#...) keep the default and scroll to it.
  const navigate = (href: string) =>
    router.push(href, internal && !href.includes("#") ? { scroll: false } : undefined);
  // Public facade: the camera moves in on the clicked floor, then the floor plan "arrives".
  const go = (href: string, id?: string) => {
    const svg = image.current;
    if (!facade || internal || !svg || reducedMotion()) return navigate(href);
    markFloorArrival();
    const zone = shapes.filter((shape) => shape.id === id).flatMap((shape) => shape.pts);
    const cx = zone.length ? zone.reduce((s, p) => s + p[0], 0) / zone.length : 0.5;
    const cy = zone.length ? zone.reduce((s, p) => s + p[1], 0) / zone.length : 0.85;
    const stage = viewport.current;
    if (stage) stage.style.overflow = "hidden";
    svg.style.transformOrigin = `${cx * 100}% ${cy * 100}%`;
    const zoom = svg.animate(
      [
        { transform: "scale(1)", filter: "blur(0)", opacity: 1 },
        { transform: "scale(2.6)", filter: "blur(4px)", opacity: 0.5 },
      ],
      { duration: 650, easing: "cubic-bezier(0.65, 0, 0.35, 1)" },
    );
    void zoom.finished
      .then(() => {
        if (stage) stage.style.overflow = "";
      })
      .catch(() => {});
    window.setTimeout(() => navigate(href), 520);
  };

  // Public facade, first time it is on screen: the floors light up from the ground to the roof.
  useEffect(() => {
    const svg = image.current;
    if (!facade || internal || contextOnly || !svg || reducedMotion()) return;
    let wave: Animation[] = [];
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting) return;
        observer.disconnect();
        const polygons = [...svg.querySelectorAll<SVGPolygonElement>("polygon[data-target]")];
        const levels = [...new Set(polygons.map((p) => Number(p.dataset.target)))].sort((a, b) => a - b);
        wave = polygons.map((polygon) =>
          polygon.animate(
            [
              { fillOpacity: 0, stroke: "rgba(255,255,255,0)" },
              { fillOpacity: 0.42, stroke: "rgba(255,255,255,0.95)", offset: 0.35 },
              { fillOpacity: 0, stroke: "rgba(255,255,255,0)" },
            ],
            {
              duration: 1200,
              delay: 400 + levels.indexOf(Number(polygon.dataset.target)) * 120,
              easing: "ease-in-out",
            },
          ),
        );
      },
      { threshold: 0.4 },
    );
    observer.observe(svg);
    return () => {
      observer.disconnect();
      wave.forEach((animation) => animation.cancel());
    };
  }, [facade, internal, contextOnly]);

  const open = (id: string, region: string) => {
    if (pan || contextOnly) return;
    if (pointer.current === "touch" && hovered?.region !== region) {
      showTip(id, region);
      return;
    }
    if (facade) go(targets[id].href, id);
    else {
      setSelected(id);
      if (sheets?.[id]) setSheetFor(id);
    }
  };

  return (
    <div
      ref={box}
      className="grid content-start gap-2 rounded-xl bg-card p-2 [&:fullscreen]:overflow-auto [&:fullscreen]:p-6"
    >
      <div className={contextOnly ? "hidden" : "flex flex-wrap items-center gap-2"}>
        <Button
          size="sm"
          variant="outline"
          aria-label={t("zoomIn")}
          onClick={() => setZoom(Math.min(4, zoom + 0.5))}
        >
          +
        </Button>
        <Button
          size="sm"
          variant="outline"
          aria-label={t("zoomOut")}
          onClick={() => setZoom(Math.max(1, zoom - 0.5))}
        >
          −
        </Button>
        <Button
          size="sm"
          variant="outline"
          onClick={() => {
            setZoom(1);
            viewport.current?.scrollTo(0, 0);
          }}
        >
          {t("reset")}
        </Button>
        <Button size="sm" variant="outline" aria-pressed={pan} onClick={() => setPan(!pan)}>
          {t("pan")}
        </Button>
        {!facade && !contextOnly && (
          <Button size="sm" variant="outline" aria-pressed={colors} onClick={() => setColors(!colors)}>
            {t("colors")}
          </Button>
        )}
        <Button
          size="sm"
          variant="outline"
          onClick={() => {
            if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
            else void box.current?.requestFullscreen?.().catch(() => {});
          }}
        >
          {t("fullscreen")}
        </Button>
        {asset.illustrative && (
          <span className="ml-auto rounded bg-warning-soft px-2 py-1 text-[11px] font-semibold text-warning">
            {t("illustrative")}
          </span>
        )}
      </div>
      {!facade && colors && !contextOnly && (
        <ul className="flex flex-wrap gap-4 text-xs" aria-label={t("legend")}>
          {Object.entries(STATUS_COLORS).map(([s, c]) => (
            <li key={s} className="flex items-center gap-1.5">
              <span className="size-3 rounded-sm" style={{ background: c }} aria-hidden />
              {s === "INQUIRY" ? inquiryLabel : t(s)}
            </li>
          ))}
        </ul>
      )}
      <div className="grid min-w-0 gap-2 @container">
        <div
          className={
            mapped.length > 0 && !contextOnly
              ? "grid min-w-0 gap-3 @2xl:grid-cols-[minmax(0,1fr)_minmax(11rem,0.22fr)]"
              : "grid min-w-0"
          }
        >
          <div
            ref={viewport}
            data-stage
            className="max-h-[78vh] overflow-auto rounded-lg"
            style={{ cursor: pan ? "grab" : undefined, touchAction: pan ? "none" : undefined }}
            onPointerDown={(e) => {
              pointer.current = e.pointerType;
              if (pan) {
                e.currentTarget.setPointerCapture(e.pointerId);
                drag.current = {
                  x: e.clientX,
                  y: e.clientY,
                  left: e.currentTarget.scrollLeft,
                  top: e.currentTarget.scrollTop,
                };
              }
            }}
            onPointerMove={(e) => {
              if (drag.current) {
                e.currentTarget.scrollLeft = drag.current.left + drag.current.x - e.clientX;
                e.currentTarget.scrollTop = drag.current.top + drag.current.y - e.clientY;
              }
            }}
            onPointerUp={() => {
              drag.current = null;
            }}
            onPointerCancel={() => {
              drag.current = null;
            }}
            onKeyDown={(e) => {
              if (e.key === "Escape") setHovered(null);
            }}
          >
            {/* The image keeps its own aspect ratio (no uncontrolled cropping). */}
            <div
              className={facade ? "relative" : "relative rounded-lg bg-white p-[1.5%] ring-1 ring-border"}
              style={{ width: `${zoom * 100}%` }}
            >
              <svg
                ref={image}
                viewBox="0 0 1 1"
                preserveAspectRatio="none"
                aria-label={title}
                role="group"
                style={{ aspectRatio: `${asset.width}/${asset.height}` }}
                className="block w-full"
              >
                <image href={src} width="1" height="1" preserveAspectRatio="none" />
                {facade && (
                  <FacadeBackdrop gradientId={gradient} style={style} spotPath={spotPath} spotOn={spotOn} />
                )}
                {shapes.map(({ region, id, pts }) => {
                  const on = id === hover || selection === id;
                  const paint = facade ? facadePaint(style, on) : null;
                  const color = paint
                    ? paint.gradient
                      ? `url(#${gradient})`
                      : style.color
                    : on
                      ? "#d95a00" // selected / highlighted unit: brand orange on the paper
                      : ((colors ? STATUS_COLORS[targets[id].status ?? ""] : null) ?? "#64748b");
                  return (
                    <polygon
                      key={region}
                      data-target={id}
                      data-highlighted={on || undefined}
                      points={pts.map((p) => p.join(",")).join(" ")}
                      fill={color}
                      fillOpacity={paint ? paint.fillOpacity : on ? 0.45 : colors && !contextOnly ? 0.2 : 0}
                      stroke={paint ? paint.stroke : on ? "#0f766e" : "transparent"}
                      strokeWidth={paint ? paint.strokeWidth : on ? 2.5 : 1}
                      style={paint?.filter ? { filter: paint.filter } : undefined}
                      vectorEffect="non-scaling-stroke"
                      tabIndex={contextOnly ? undefined : 0}
                      role={contextOnly ? undefined : facade ? "link" : "button"}
                      aria-label={contextOnly ? undefined : targets[id].label}
                      aria-pressed={facade || contextOnly ? undefined : selection === id}
                      className={
                        contextOnly
                          ? "pointer-events-none"
                          : "cursor-pointer outline-none transition-[fill-opacity] duration-150 motion-reduce:transition-none"
                      }
                      onPointerEnter={(e) => {
                        if (e.pointerType !== "touch") showTip(id, region);
                      }}
                      onPointerLeave={(e) => {
                        if (e.pointerType !== "touch") clearTip(id);
                      }}
                      onFocus={(event) => {
                        if (pointer.current !== "touch" || event.currentTarget.matches(":focus-visible")) {
                          showTip(id, region);
                        }
                      }}
                      onBlur={() => clearTip(id)}
                      onClick={() => open(id, region)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          pointer.current = "keyboard";
                          open(id, region);
                        }
                      }}
                    />
                  );
                })}
              </svg>
              {tip && active && (
                <div
                  role="tooltip"
                  className="pointer-events-none absolute z-10 max-w-64 -translate-x-1/2 -translate-y-[calc(100%+10px)] rounded-lg bg-[#0f2a23]/95 px-3 py-2 text-xs font-semibold whitespace-nowrap text-white shadow-lg"
                  style={{ left: `${tip.x * 100}%`, top: `${tip.y * 100}%` }}
                >
                  {active.mode === "CODE_ONLY"
                    ? targets[active.id].label.split(" · ", 1)[0]
                    : targets[active.id].label}
                </div>
              )}
            </div>
          </div>
          {!contextOnly && listed.length > 0 && (
            <aside
              className="max-h-64 overflow-auto rounded-lg border border-border bg-card p-2 @2xl:max-h-[78vh]"
              aria-label={t("objectList")}
            >
              <ul className="grid gap-1">
                {listed.map((id) => (
                  <li key={id}>
                    <button
                      type="button"
                      className="w-full rounded-full border border-border bg-background px-4 py-2 text-start text-sm font-semibold transition-colors hover:border-primary hover:bg-primary/10 focus-visible:ring-2 focus-visible:ring-primary data-[active=true]:border-primary data-[active=true]:bg-primary data-[active=true]:text-primary-foreground motion-reduce:transition-none"
                      aria-label={t(facade ? "openTarget" : "selectTarget", { label: targets[id].label })}
                      aria-pressed={facade ? undefined : selection === id}
                      data-active={id === hover || id === selection}
                      onMouseEnter={() => showTip(id)}
                      onMouseLeave={() => clearTip(id)}
                      onFocus={() => showTip(id)}
                      onBlur={() => clearTip(id)}
                      onKeyDown={(event) => {
                        if (event.key === "Escape") setHovered(null);
                      }}
                      onClick={() => {
                        if (facade) go(targets[id].href, id);
                        else {
                          setSelected(id);
                          if (sheets?.[id]) setSheetFor(id);
                        }
                      }}
                    >
                      {targets[id].label}
                    </button>
                  </li>
                ))}
              </ul>
            </aside>
          )}
        </div>
      </div>
      {!facade && !contextOnly && targets[selected] && renderDetail && renderDetail(selected)}
      {!facade && !contextOnly && sheetFor && sheets?.[sheetFor] && (
        <UnitSheet
          key={sheetFor}
          sheet={sheets[sheetFor]}
          onClose={() => setSheetFor("")}
          position={
            <Drawing
              asset={asset}
              title={sheets[sheetFor].code}
              targets={{ [sheetFor]: targets[sheetFor] }}
              highlighted={sheetFor}
              contextOnly
            />
          }
        />
      )}
      {!facade && !contextOnly && targets[selected] && !renderDetail && (
        <Link
          className="font-semibold text-primary underline dark:text-secondary-foreground"
          href={targets[selected].href}
        >
          {targets[selected].label} ↗
        </Link>
      )}
    </div>
  );
}
