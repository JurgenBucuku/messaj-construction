"use client";
import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useState,
  type CSSProperties,
  type PointerEvent as ReactPointerEvent,
} from "react";
import { useLocale, useTranslations } from "next-intl";
import { Link, usePathname, useRouter } from "@/i18n/navigation";
import type { Point } from "@/lib/public-types";
import { StreetView, type StreetPicture } from "./street-view";
import "./explore-scene.css";

const CLASSES = [
  "apt",
  "aptDetail",
  "aptName",
  "aptPrice",
  "arrows",
  "brand",
  "btn",
  "chip",
  "circle",
  "cta",
  "drawer",
  "drawerHead",
  "empty",
  "eyebrow",
  "facts",
  "filters",
  "floor",
  "frame",
  "hint",
  "lang",
  "layer",
  "list",
  "mark",
  "modes",
  "nav",
  "note",
  "overlay",
  "panel",
  "pill",
  "planLink",
  "rail",
  "railLabel",
  "root",
  "scene",
  "shade",
  "solid",
  "stage",
  "stat",
  "stats",
  "sub",
  "tip",
  "title",
  "top",
  "twinkle",
  "views",
] as const;
/** Class names of explore-scene.css (global CSS, every class prefixed "xs-"). */
const s = Object.fromEntries(CLASSES.map((k) => [k, `xs-${k}`])) as Record<(typeof CLASSES)[number], string>;

export type Lighting = "DAY" | "DUSK" | "NIGHT";
type SceneUnit = {
  id: string;
  name: string;
  code: string;
  kind: string;
  detail: string;
  price: string;
  href: string;
};
type ScenePlan = {
  key: string;
  label: string;
  src: string;
  width: number;
  height: number;
  zones: { unit: string; points: Point[] }[];
};
type SceneFloor = {
  level: number;
  short: string;
  name: string;
  facts: string;
  planHref: string;
  filters: string[];
  plans: ScenePlan[];
  units: SceneUnit[];
};
export type SceneBuilding = {
  code: string;
  name: string;
  width: number;
  height: number;
  images: Record<Lighting, string | null>;
  style: string | null;
  zones: { floor: number; points: Point[] }[];
  summary: string;
  typologies: string;
  areaRange: string;
  tiles: { value: string; label: string }[];
  apartmentsHref: string;
  floors: SceneFloor[];
};

const MODES: Lighting[] = ["DUSK", "DAY", "NIGHT"];
const LOCALES = ["sq", "en"] as const;

/** Deterministic pseudo-random numbers (same stars on the server and in the browser). */
function seeded(seed: number) {
  return () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };
}

const ModeIcon = ({ mode }: { mode: Lighting }) =>
  mode === "DUSK" ? (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      aria-hidden
    >
      <path d="M3 18h18M7 18a5 5 0 0 1 10 0M12 4v3M4.9 9.9l1.4 1.4M19.1 9.9l-1.4 1.4" />
    </svg>
  ) : mode === "DAY" ? (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      aria-hidden
    >
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  ) : (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />
    </svg>
  );
const Chevron = ({ left = false }: { left?: boolean }) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
    <path d={left ? "M15 18l-6-6 6-6" : "M9 18l6-6-6-6"} />
  </svg>
);

/**
 * Full-screen building explorer (public site). The render fills the viewport (object-fit: cover)
 * and the floor zones are drawn in an SVG with the image's viewBox and `slice`, so they stay on
 * the picture at every size. Lighting crossfades between the day render and its dusk/night
 * pictures (same camera); a building without them darkens the day picture instead.
 */
export function ExploreScene({
  projectName,
  projectHref,
  bookHref,
  phase,
  illustrative,
  buildings,
  initial,
  street,
  startStreet,
}: {
  projectName: string;
  projectHref: string;
  bookHref: string;
  phase: string;
  illustrative: boolean;
  buildings: SceneBuilding[];
  initial: number;
  /** Eye-level pictures of the complex (none: no street view). */
  street: StreetPicture[];
  startStreet: boolean;
}) {
  const t = useTranslations("public.immersive");
  const locale = useLocale();
  const router = useRouter();
  const pathname = usePathname();
  const [mode, setMode] = useState<Lighting>("DUSK");
  const [index, setIndex] = useState(initial);
  const [hovered, setHovered] = useState<number | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [filter, setFilter] = useState("");
  const [tip, setTip] = useState<{ x: number; y: number } | null>(null);
  // Floor plan view over the facade (opened from the floor panel).
  const [plan, setPlan] = useState(false);
  const [view, setView] = useState(0);
  const [unitHover, setUnitHover] = useState<string | null>(null);
  const [walk, setWalk] = useState(street.length > 0 && startStreet);
  const building = buildings[index];
  const closeStreet = useCallback(() => setWalk(false), []);
  const floorOf = useCallback(
    (level: number | null) => building.floors.find((f) => f.level === level) ?? null,
    [building],
  );
  const open = floorOf(selected);
  const hoverFloor = floorOf(hovered);
  const stars = useMemo(() => {
    const r = seeded(9);
    return Array.from({ length: 26 }, () => ({
      left: `${r() * 100}%`,
      top: `${r() * 30}%`,
      animationDelay: `${r() * 3}s`,
      animationDuration: `${2 + r() * 3}s`,
    }));
  }, []);

  const goTo = useCallback(
    (next: number) => {
      const i = (next + buildings.length) % buildings.length;
      setIndex(i);
      setSelected(null);
      setHovered(null);
      setTip(null);
      const url = new URL(window.location.href);
      url.searchParams.set("building", buildings[i].code);
      window.history.replaceState(window.history.state, "", url);
    },
    [buildings],
  );
  const choose = useCallback(
    (level: number) => {
      setSelected((current) => (current === level && !plan ? null : level));
      setFilter("");
      setView(0);
    },
    [plan],
  );
  const planOpen = plan && !!open;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target?.closest("input, textarea, select, [contenteditable=true]")) return;
      if (e.key === "1") setMode("DUSK");
      else if (e.key === "2") setMode("DAY");
      else if (e.key === "3") setMode("NIGHT");
      else if (walk)
        return; // the street view has its own keys (← → move between places, Esc leaves)
      else if (plan && (e.key === "ArrowRight" || e.key === "ArrowLeft")) {
        const count = building.floors.find((f) => f.level === selected)?.plans.length ?? 0;
        if (count > 1) setView((v) => (v + (e.key === "ArrowRight" ? 1 : count - 1)) % count);
      } else if (e.key === "ArrowRight") goTo(index + 1);
      else if (e.key === "ArrowLeft") goTo(index - 1);
      else if (e.key === "Escape") {
        if (plan) setPlan(false);
        else setSelected(null);
      } else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
        e.preventDefault();
        const order = building.floors; // highest first
        const at = order.findIndex((f) => f.level === selected);
        const next =
          at < 0
            ? e.key === "ArrowUp"
              ? order.length - 1
              : 0
            : Math.max(0, Math.min(order.length - 1, at + (e.key === "ArrowUp" ? -1 : 1)));
        setSelected(order[next].level);
        setHovered(plan ? null : order[next].level);
        setFilter("");
        setView(0);
        setTip(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [building, goTo, index, selected, plan, walk]);
  // The camera moves in on the selected floor while its plan is open.
  const focus = useMemo(() => {
    const pts = building.zones.filter((z) => z.floor === selected).flatMap((z) => z.points);
    if (!pts.length) return "50% 60%";
    const x = pts.reduce((sum, p) => sum + p[0], 0) / pts.length;
    const y = pts.reduce((sum, p) => sum + p[1], 0) / pts.length;
    return `${x * 100}% ${y * 100}%`;
  }, [building, selected]);

  const move = (e: ReactPointerEvent) => setTip({ x: e.clientX, y: e.clientY - 8 });
  const shown = open ? open.units.filter((u) => !filter || u.kind === filter) : [];
  const switchLocale = (next: string) => {
    const query = typeof window === "undefined" ? "" : window.location.search;
    router.replace(`${pathname}${query}`, { locale: next });
  };

  return (
    <div
      className={s.root}
      data-mode={mode}
      data-plan={(planOpen && !walk) || undefined}
      data-street={walk || undefined}
    >
      <div className={s.stage}>
        {buildings.map((b, i) => (
          <div
            key={b.code}
            className={s.scene}
            data-active={i === index || undefined}
            aria-hidden={i !== index}
          >
            <div className={s.frame} style={i === index ? { transformOrigin: focus } : undefined}>
              {MODES.map((m) => {
                const src = b.images[m] ?? b.images.DAY;
                return (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    key={m}
                    src={src ?? ""}
                    alt={m === mode && i === index ? `${projectName} · ${b.name}` : ""}
                    className={s.layer}
                    data-on={m === mode || undefined}
                    data-fallback={!b.images[m] && m !== "DAY" ? m : undefined}
                    fetchPriority={i === index && m === "DUSK" ? "high" : undefined}
                    loading={i === index ? "eager" : "lazy"}
                    decoding="async"
                  />
                );
              })}
              <div className={s.twinkle} aria-hidden>
                {stars.map((style, n) => (
                  <i key={n} style={style} />
                ))}
              </div>
              <svg
                className={s.overlay}
                viewBox={`0 0 ${b.width} ${b.height}`}
                preserveAspectRatio="xMidYMid slice"
                role="group"
                aria-label={t("chooseFloor")}
              >
                {b.zones.map((z, n) => {
                  const floor = b.floors.find((f) => f.level === z.floor);
                  return (
                    <polygon
                      key={n}
                      points={z.points.map(([x, y]) => `${x * b.width},${y * b.height}`).join(" ")}
                      className={s.floor}
                      data-hover={(i === index && hovered === z.floor) || undefined}
                      data-selected={(i === index && selected === z.floor) || undefined}
                      tabIndex={i === index ? 0 : -1}
                      role="button"
                      aria-label={floor ? `${floor.name} · ${floor.facts}` : undefined}
                      aria-pressed={selected === z.floor}
                      onPointerEnter={(e) => {
                        setHovered(z.floor);
                        if (e.pointerType !== "touch") move(e);
                      }}
                      onPointerMove={(e) => e.pointerType !== "touch" && move(e)}
                      onPointerLeave={() => {
                        setHovered(null);
                        setTip(null);
                      }}
                      onFocus={() => setHovered(z.floor)}
                      onBlur={() => setHovered(null)}
                      onClick={() => choose(z.floor)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          choose(z.floor);
                        }
                      }}
                    />
                  );
                })}
              </svg>
            </div>
          </div>
        ))}
      </div>
      <div className={s.shade} aria-hidden />
      {street.length > 0 && <StreetView views={street} mode={mode} active={walk} onClose={closeStreet} />}

      <header className={s.top}>
        {walk && (
          <button type="button" className={`${s.chip} xs-stBack`} onClick={closeStreet}>
            <Chevron left />
            <span>{t("backToBuildings")}</span>
          </button>
        )}
        <Link href="/residences" className={s.brand} hidden={walk}>
          <svg
            className={s.mark}
            viewBox="0 0 32 32"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.4"
            aria-hidden
          >
            <path d="M6 27V11l10-6 10 6v16" />
            <path d="M11 27v-9h10v9" />
            <path d="M6 27h20" />
          </svg>
          <span>
            <b>Messaj Construction</b>
            <small>Residence</small>
          </span>
        </Link>
        <div className={`${s.pill} ${s.modes}`} role="group" aria-label={t("lighting")}>
          {MODES.map((m) => (
            <button key={m} type="button" aria-pressed={mode === m} onClick={() => setMode(m)}>
              <ModeIcon mode={m} />
              <span>{t(m)}</span>
            </button>
          ))}
        </div>
        <div className="xs-top-right">
          {street.length > 0 && (
            <div className={s.pill}>
              <button
                type="button"
                aria-pressed={walk}
                onClick={() => {
                  setWalk(!walk);
                  setPlan(false);
                  setSelected(null);
                  setTip(null);
                }}
              >
                {/* a road running away into the distance */}
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinecap="round"
                  aria-hidden
                >
                  <path d="M9 4L4 20M15 4l5 16M12 5v2M12 10.5v3M12 17v3" />
                </svg>
                <span className="xs-stLabel">{t("street")}</span>
              </button>
            </div>
          )}
          <div className={`${s.pill} ${s.lang}`} role="group" aria-label={t("language")}>
            {LOCALES.map((l) => (
              <button key={l} type="button" aria-pressed={locale === l} onClick={() => switchLocale(l)}>
                {l.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
      </header>

      <aside className={s.panel}>
        <div className={s.nav}>
          <Link href={projectHref} className={s.chip}>
            <Chevron left />
            <span>{t("allBuildings")}</span>
          </Link>
          {buildings.length > 1 && (
            <div className={s.arrows}>
              <button
                type="button"
                className={s.circle}
                aria-label={t("previous")}
                onClick={() => goTo(index - 1)}
              >
                <Chevron left />
              </button>
              <button
                type="button"
                className={s.circle}
                aria-label={t("next")}
                onClick={() => goTo(index + 1)}
              >
                <Chevron />
              </button>
            </div>
          )}
        </div>
        <p className={s.eyebrow}>{projectName}</p>
        <h1 className={s.title}>{building.name}</h1>
        <p className={s.sub}>{building.summary}</p>
        {(building.typologies || building.areaRange) && (
          <p className={s.facts}>
            <span>{building.typologies}</span>
            <span>{building.areaRange}</span>
          </p>
        )}
        <dl className={s.stats}>
          {building.tiles.map((tile) => (
            <div key={tile.label} className={s.stat}>
              <dd>{tile.value}</dd>
              <dt>{tile.label}</dt>
            </div>
          ))}
        </dl>
        <div className={s.cta}>
          <Link href={building.apartmentsHref} className={s.btn}>
            <span>{t("seeApartments")}</span>
            <Chevron />
          </Link>
          <Link href={bookHref} className={`${s.btn} ${s.solid}`}>
            <span>{t("book")}</span>
            <Chevron />
          </Link>
        </div>
        <p className={s.note}>
          {phase}
          {illustrative && ` · ${t("illustrative")}`}
        </p>
      </aside>

      <nav className={s.rail} aria-label={t("chooseFloor")}>
        <p className={s.railLabel}>{t("chooseFloor")}</p>
        <ol>
          {building.floors.map((f) => (
            <li key={f.level}>
              <button
                type="button"
                title={f.name}
                aria-label={`${f.name} · ${f.facts}`}
                aria-pressed={selected === f.level}
                data-hover={hovered === f.level || undefined}
                onMouseEnter={() => setHovered(f.level)}
                onMouseLeave={() => setHovered(null)}
                onClick={() => choose(f.level)}
              >
                {f.short}
              </button>
            </li>
          ))}
        </ol>
      </nav>

      <section
        className={s.drawer}
        data-open={open ? true : undefined}
        aria-live="polite"
        aria-hidden={!open}
      >
        {open && (
          <>
            <div className={s.drawerHead}>
              <div>
                <h2>{open.name}</h2>
                <p>{open.facts}</p>
              </div>
              <button
                type="button"
                className={s.circle}
                aria-label={t("close")}
                onClick={() => setSelected(null)}
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
                  <path d="M6 6l12 12M18 6L6 18" />
                </svg>
              </button>
            </div>
            {open.filters.length > 1 && (
              <div className={s.filters} role="group">
                {["", ...open.filters].map((f) => (
                  <button
                    key={f || "all"}
                    type="button"
                    aria-pressed={filter === f}
                    onClick={() => setFilter(f)}
                  >
                    {f || t("all")}
                  </button>
                ))}
              </div>
            )}
            <ul className={s.list}>
              {shown.length === 0 && <li className={s.empty}>{t("none")}</li>}
              {shown.map((u) => (
                <li key={u.id}>
                  <Link
                    href={u.href}
                    className={s.apt}
                    data-hover={unitHover === u.id || undefined}
                    onMouseEnter={() => setUnitHover(u.id)}
                    onMouseLeave={() => setUnitHover(null)}
                  >
                    <span className={s.aptName}>{u.name}</span>
                    <span className={s.aptPrice}>{u.price}</span>
                    <span className={s.aptDetail}>
                      {u.detail} · {u.code}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
            {open.plans.length ? (
              <button
                type="button"
                className={`${s.btn} ${s.solid} ${s.planLink}`}
                onClick={() => {
                  setPlan(!plan);
                  setHovered(null);
                  setTip(null);
                }}
              >
                <span>{plan ? t("planBack") : t("openPlan")}</span>
                <Chevron left={plan} />
              </button>
            ) : (
              <Link href={open.planHref} className={`${s.btn} ${s.solid} ${s.planLink}`}>
                <span>{t("openPlan")}</span>
                <Chevron />
              </Link>
            )}
          </>
        )}
      </section>

      {buildings.length > 1 && (
        <div className={s.views} role="group" aria-label={t("buildings")}>
          {buildings.map((b, i) => (
            <button key={b.code} type="button" aria-pressed={i === index} onClick={() => goTo(i)}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={b.images[mode] ?? b.images.DAY ?? ""}
                alt=""
                data-fallback={!b.images[mode] && mode !== "DAY" ? mode : undefined}
                loading="lazy"
              />
              <span>{b.name}</span>
            </button>
          ))}
        </div>
      )}
      <p className={s.hint}>{t("hint")}</p>

      {planOpen && open && (
        <FloorPlan
          floor={open}
          building={building}
          mode={mode}
          view={Math.min(view, Math.max(0, open.plans.length - 1))}
          onView={setView}
          filter={filter}
          unitHover={unitHover}
          onUnitHover={setUnitHover}
          onOpen={(href) => router.push(href)}
          onClose={() => setPlan(false)}
        />
      )}

      {tip && hoverFloor && !planOpen && (
        <div className={s.tip} style={{ left: tip.x, top: tip.y }} role="tooltip">
          <b>{hoverFloor.name}</b>
          <span>{hoverFloor.facts}</span>
        </div>
      )}
    </div>
  );
}

/**
 * The floor plan of the selected floor over the darkened facade: cropped to the units (no paper
 * margins or title block), drawn as a blueprint (or the original drawing), revealed by a scan
 * line, the units lighting up from left to right. A layout filter dims the other units.
 */
function FloorPlan({
  floor,
  building,
  mode,
  view,
  onView,
  filter,
  unitHover,
  onUnitHover,
  onOpen,
  onClose,
}: {
  floor: SceneFloor;
  building: SceneBuilding;
  mode: Lighting;
  view: number;
  onView: (view: number) => void;
  filter: string;
  unitHover: string | null;
  onUnitHover: (id: string | null) => void;
  onOpen: (href: string) => void;
  onClose: () => void;
}) {
  const t = useTranslations("public.immersive");
  const [paper, setPaper] = useState(false);
  const clip = `xs-crop-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const [tip, setTip] = useState<{ x: number; y: number } | null>(null);
  const current = floor.plans[view];
  const units = useMemo(() => new Map(floor.units.map((u) => [u.id, u])), [floor]);
  const crop = useMemo(() => {
    if (!current) return "0 0 1 1";
    const pts = current.zones.flatMap((z) => z.points);
    if (!pts.length) return `0 0 ${current.width} ${current.height}`;
    const pad = 0.02;
    const x0 = Math.max(0, Math.min(...pts.map((p) => p[0])) - pad);
    const x1 = Math.min(1, Math.max(...pts.map((p) => p[0])) + pad);
    const y0 = Math.max(0, Math.min(...pts.map((p) => p[1])) - pad * 2);
    const y1 = Math.min(1, Math.max(...pts.map((p) => p[1])) + pad * 2);
    return `${x0 * current.width} ${y0 * current.height} ${(x1 - x0) * current.width} ${(y1 - y0) * current.height}`;
  }, [current]);
  // Units light up from left to right once the drawing is revealed.
  const delays = useMemo(() => {
    if (!current) return new Map<string, number>();
    const order = current.zones
      .map((z, n) => ({ n, x: z.points.reduce((sum, p) => sum + p[0], 0) / z.points.length }))
      .sort((a, b) => a.x - b.x);
    return new Map(order.map((o, rank) => [String(o.n), 650 + rank * 28]));
  }, [current]);
  const hovered = unitHover ? units.get(unitHover) : undefined;
  const image = building.images[mode] ?? building.images.DAY ?? "";

  return (
    <section className="xs-plan" aria-label={`${floor.name} · ${building.name}`}>
      <div className="xs-planHead">
        <button type="button" className="xs-chip" onClick={onClose}>
          <Chevron left />
          <span>{t("planBack")}</span>
        </button>
        <div className="xs-planTitle">
          <p>{building.name}</p>
          <h2>{floor.name}</h2>
        </div>
        <div className="xs-planTools">
          {floor.plans.length > 1 && (
            <div className="xs-pill" role="group" aria-label={t("planViews")}>
              {floor.plans.map((p, n) => (
                <button key={p.key} type="button" aria-pressed={n === view} onClick={() => onView(n)}>
                  {p.label}
                </button>
              ))}
            </div>
          )}
          <div className="xs-pill" role="group" aria-label={t("planStyle")}>
            <button type="button" aria-pressed={!paper} onClick={() => setPaper(false)}>
              {t("blueprint")}
            </button>
            <button type="button" aria-pressed={paper} onClick={() => setPaper(true)}>
              {t("paper")}
            </button>
          </div>
        </div>
      </div>
      <div className="xs-planCanvas" data-paper={paper || undefined}>
        {current ? (
          <>
            <svg
              key={`${floor.level}.${current.key}`}
              className="xs-planSvg"
              viewBox={crop}
              preserveAspectRatio="xMidYMid meet"
              role="group"
              aria-label={floor.name}
            >
              {/* Only the cropped area: the paper margins and title block stay hidden. */}
              <clipPath id={clip}>
                <rect
                  x={crop.split(" ")[0]}
                  y={crop.split(" ")[1]}
                  width={crop.split(" ")[2]}
                  height={crop.split(" ")[3]}
                />
              </clipPath>
              <image
                href={current.src}
                width={current.width}
                height={current.height}
                className="xs-planImage"
                clipPath={`url(#${clip})`}
              />
              {current.zones.map((z, n) => {
                const unit = units.get(z.unit);
                if (!unit) return null;
                const match = !filter || unit.kind === filter;
                return (
                  <polygon
                    key={n}
                    points={z.points.map(([x, y]) => `${x * current.width},${y * current.height}`).join(" ")}
                    className="xs-unit"
                    style={{ animationDelay: `${delays.get(String(n)) ?? 0}ms` } as CSSProperties}
                    data-hover={unitHover === z.unit || undefined}
                    data-dim={!match || undefined}
                    data-match={(filter && match) || undefined}
                    tabIndex={0}
                    role="link"
                    aria-label={`${unit.name} · ${unit.detail}`}
                    onPointerEnter={(e) => {
                      onUnitHover(z.unit);
                      setTip({ x: e.clientX, y: e.clientY - 10 });
                    }}
                    onPointerMove={(e) => setTip({ x: e.clientX, y: e.clientY - 10 })}
                    onPointerLeave={() => {
                      onUnitHover(null);
                      setTip(null);
                    }}
                    onFocus={() => onUnitHover(z.unit)}
                    onBlur={() => onUnitHover(null)}
                    onClick={() => onOpen(unit.href)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        onOpen(unit.href);
                      }
                    }}
                  />
                );
              })}
            </svg>
            <span key={`scan.${floor.level}.${current.key}`} className="xs-scan" aria-hidden />
          </>
        ) : (
          <p className="xs-empty">{t("planSoon")}</p>
        )}
      </div>
      <figure className="xs-locator" aria-label={t("locator")}>
        <svg viewBox={`0 0 ${building.width} ${building.height}`} preserveAspectRatio="xMidYMid slice">
          <image
            href={image}
            width={building.width}
            height={building.height}
            preserveAspectRatio="xMidYMid slice"
          />
          {building.zones.map((z, n) => (
            <polygon
              key={n}
              points={z.points.map(([x, y]) => `${x * building.width},${y * building.height}`).join(" ")}
              data-on={z.floor === floor.level || undefined}
            />
          ))}
        </svg>
        <figcaption>{floor.short}</figcaption>
      </figure>
      <p className="xs-planHint">{t("planHint")}</p>
      {tip && hovered && (
        <div className="xs-tip" style={{ left: tip.x, top: tip.y }} role="tooltip">
          <b>{hovered.name}</b>
          <span>
            {hovered.detail} · {hovered.price}
          </span>
        </div>
      )}
    </section>
  );
}
