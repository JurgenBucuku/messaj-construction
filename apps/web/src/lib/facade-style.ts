/**
 * Look of a facade floor when the visitor hovers it: a colour plus an effect, chosen by the
 * architect per facade in the editor (stored on the asset, null = default). Shared by the
 * public/ERP explorer and the editor preview so both always agree.
 */
export const FACADE_EFFECTS = ["SPOTLIGHT", "GLOW", "FILL", "OUTLINE"] as const;
export type FacadeEffect = (typeof FACADE_EFFECTS)[number];
export type FacadeStyle = { color: string; effect: FacadeEffect };

export const DEFAULT_FACADE_STYLE: FacadeStyle = { color: "#2dd4bf", effect: "SPOTLIGHT" };
/** Ready-made colours offered next to the free colour picker. */
export const FACADE_SWATCHES = ["#2dd4bf", "#22c55e", "#3b82f6", "#f59e0b", "#ef4444", "#ec4899", "#a855f7"];
/** How much the rest of the building is darkened by the spotlight effect. */
export const FACADE_DIM = 0.42;

const HEX = /^#[0-9a-f]{6}$/i;

/** Always returns a usable style, whatever the API sent (null, partial or invalid values). */
export function resolveFacadeStyle(style?: Partial<FacadeStyle> | null): FacadeStyle {
  const effect = FACADE_EFFECTS.find((candidate) => candidate === style?.effect);
  return {
    color: style?.color && HEX.test(style.color) ? style.color : DEFAULT_FACADE_STYLE.color,
    effect: effect ?? DEFAULT_FACADE_STYLE.effect,
  };
}

/** SVG presentation of one facade floor, hovered (`on`) or not. */
export function facadePaint(style: FacadeStyle, on: boolean) {
  const { color, effect } = style;
  const gradient = effect === "SPOTLIGHT" || effect === "GLOW";
  const glow = effect !== "FILL";
  return {
    /** Fill with the shared gradient (true) or the flat colour (false). */
    gradient,
    fillOpacity: on ? (effect === "OUTLINE" ? 0.08 : gradient ? 0.5 : 0.45) : 0,
    stroke: on ? (effect === "OUTLINE" ? color : "#ffffff") : "transparent",
    strokeWidth: on ? (effect === "OUTLINE" ? 3 : 2.5) : 1,
    filter: on && glow ? `drop-shadow(0 0 7px ${color})` : undefined,
  };
}

/** SVG path that covers the whole drawing except the given polygons (even-odd "spotlight"). */
export function spotlightPath(holes: [number, number][][]): string {
  return (
    "M0 0H1V1H0Z" + holes.map((points) => `M${points.map((point) => point.join(" ")).join("L")}Z`).join("")
  );
}
