/**
 * The name of a floor as people know it: the floor's own label (e.g. "Kati përdhe''", "Kati 6''")
 * when it has one, otherwise a generic name built from the level ("Përdhe", "Bodrum 1", "Kati 3").
 * Levels are only an ordering; real buildings have half floors and duplex levels that a number
 * cannot name.
 */
export type FloorWords = {
  /** Level 0, e.g. "Përdhe". */
  ground: string;
  /** Prefix for negative levels, e.g. "Bodrum". */
  basement: string;
  /** Prefix for positive levels, e.g. "Kati". */
  floor: string;
};

export type FloorLabel = Record<string, string | null | undefined> | null | undefined;

/** The label in the locale, then in Albanian, then any non-empty value; "" if none. */
export function floorLabelText(label: FloorLabel, locale: string): string {
  if (!label) return "";
  const pick = (v: string | null | undefined) => (typeof v === "string" ? v.trim() : "");
  return pick(label[locale]) || pick(label.sq) || Object.values(label).map(pick).find(Boolean) || "";
}

export function genericFloorName(level: number, words: FloorWords): string {
  if (level === 0) return words.ground;
  return level < 0 ? `${words.basement} ${-level}` : `${words.floor} ${level}`;
}

export function floorName(level: number, label: FloorLabel, locale: string, words: FloorWords): string {
  return floorLabelText(label, locale) || genericFloorName(level, words);
}

/** {level: label} of a building's floors, for pages that only know the level. */
export function floorLabels(floors: { level: number; label?: FloorLabel }[]): Map<number, FloorLabel> {
  const out = new Map<number, FloorLabel>();
  for (const f of floors) if (f.label && !out.has(f.level)) out.set(f.level, f.label);
  return out;
}
