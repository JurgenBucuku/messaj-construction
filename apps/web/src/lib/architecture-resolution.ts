type DrawingReference = {
  kind: string;
  building_id?: string;
  building?: string;
  entrance?: string | null;
  entrance_code?: string | null;
  floor_id?: string | null;
  floor?: number | null;
  unit_id?: string | null;
  common_entrances?: boolean;
  published?: boolean;
  review_status?: string;
  version?: number;
  view_key?: string;
  /** Facade renders: DAY, or the same camera at DUSK/NIGHT (a picture without zones). */
  lighting?: string;
};

type Context = {
  kind: string;
  buildingId?: string;
  buildingCode?: string;
  entrance?: string | null;
  floorId?: string | null;
  floorLevel?: number | null;
  unitId?: string;
  viewKey?: string;
  /** Default DAY: dusk/night pictures are only found when asked for. */
  lighting?: string;
  drafts?: boolean;
};

export type DrawingResolution<T> =
  { status: "ready"; asset: T } | { status: "unavailable" | "ambiguous"; asset: null };

/** Takes authorized assets from one project. A different entrance is never a fallback. */
export function resolveDrawing<T extends DrawingReference>(
  assets: readonly T[],
  context: Context,
): DrawingResolution<T> {
  const candidates = assets.filter(
    (asset) =>
      asset.kind === context.kind &&
      (!context.buildingId || asset.building_id === context.buildingId) &&
      (!context.buildingCode || asset.building === context.buildingCode) &&
      (context.floorId == null || asset.floor_id === context.floorId) &&
      (context.floorLevel == null || asset.floor === context.floorLevel) &&
      (!context.unitId || asset.unit_id === context.unitId) &&
      (!context.viewKey || (asset.view_key ?? "default") === context.viewKey) &&
      (asset.lighting ?? "DAY") === (context.lighting ?? "DAY") &&
      !["ARCHIVED", "SUPERSEDED"].includes(asset.review_status ?? "") &&
      (context.drafts || asset.published !== false),
  );
  const entrance = (asset: T) => asset.entrance_code ?? asset.entrance ?? null;
  let matching = candidates.filter((asset) => entrance(asset) === (context.entrance || null));
  if (context.entrance && matching.length === 0) {
    matching = candidates.filter((asset) => !entrance(asset) && (asset.common_entrances || context.unitId));
  }
  if (!matching.length) {
    const entranceCount = new Set(candidates.map(entrance).filter(Boolean)).size;
    return { status: !context.entrance && entranceCount > 1 ? "ambiguous" : "unavailable", asset: null };
  }
  const active = matching.filter((asset) => asset.published !== false);
  const pool = active.length ? active : matching;
  const views = new Set(pool.map((asset) => asset.view_key ?? "default"));
  const selectedView = context.viewKey ?? (views.has("default") ? "default" : [...views][0]);
  if (views.size > 1 && !context.viewKey && !views.has("default"))
    return { status: "ambiguous", asset: null };
  const ordered = pool
    .filter((asset) => (asset.view_key ?? "default") === selectedView)
    .sort((a, b) => (b.version ?? 0) - (a.version ?? 0));
  if (ordered.length > 1 && (active.length > 0 || ordered[0].version === ordered[1].version)) {
    return { status: "ambiguous", asset: null };
  }
  return { status: "ready", asset: ordered[0] };
}

/**
 * The views of one drawing slot (e.g. the two plans of a duplex floor) that resolve to a drawing,
 * "default" first. One entry means there is nothing to switch between.
 */
export function viewsFor<T extends DrawingReference>(
  assets: readonly T[],
  context: Omit<Context, "viewKey">,
) {
  const keys = [
    ...new Set(assets.filter((item) => item.kind === context.kind).map((item) => item.view_key ?? "default")),
  ];
  keys.sort((a, b) => (a === "default" ? -1 : b === "default" ? 1 : a.localeCompare(b)));
  return keys.flatMap((key) => {
    const { asset } = resolveDrawing(assets, { ...context, viewKey: key });
    return asset ? [{ key, asset }] : [];
  });
}

/** A readable name for a view key: "niveli-0_poshte" -> "Niveli 0 poshte". */
export function viewKeyLabel(key: string): string {
  const text = key.replace(/[-_.]+/g, " ").trim();
  return text ? text[0].toUpperCase() + text.slice(1) : key;
}

export function perspectivesFor<T extends DrawingReference>(
  assets: readonly T[],
  context: Omit<Context, "kind" | "viewKey">,
) {
  const result: { id: string; key: string; kind: "RENDER" | "SECTION"; asset: T }[] = [];
  for (const kind of ["RENDER", "SECTION"] as const) {
    const keys = [
      ...new Set(assets.filter((item) => item.kind === kind).map((item) => item.view_key ?? "default")),
    ];
    keys.sort((a, b) => (a === "default" ? -1 : b === "default" ? 1 : a.localeCompare(b)));
    for (const key of keys) {
      const { asset } = resolveDrawing(assets, { ...context, kind, viewKey: key });
      if (asset) result.push({ id: `${kind}.${key}`, key, kind, asset });
    }
  }
  return result;
}
