/**
 * Manual project authoring helpers (pure, unit-tested). The API validates every value with
 * the same rules as the Excel import; these helpers only prepare forms and display history.
 */
import type { I18n } from "./api";

export type StructureUnit = {
  id: string;
  code: string;
  unit_type: string;
  typology: string | null;
  net_area: string;
  gross_area: string;
  contract_area: string | null;
  orientation: string | null;
  currency: string;
  list_price: string | null;
  status: string;
  notes: string | null;
  version: number;
  entrance_code: string | null;
  is_archived: boolean;
  locked: boolean;
  /** Set on an archived unit that was combined into another one (undo with "Split"). */
  merged_into_id?: string | null;
};

export type StructureFloor = {
  id: string;
  level: number;
  label: I18n | null;
  is_archived: boolean;
  units: StructureUnit[];
};

export type StructureBuilding = {
  id: string;
  code: string;
  name: I18n;
  floor_count: number;
  is_archived: boolean;
  entrances: { id: string; code: string; is_archived: boolean }[];
  floors: StructureFloor[];
};

export type HistoryEvent = {
  id: number;
  occurred_at: string;
  actor_id: string | null;
  actor_name: string | null;
  actor_role: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  reason: string | null;
};

/** Import Units-sheet field names; the edit form is pre-filled with the stored values. */
export function unitFormDefaults(u: StructureUnit | null) {
  return {
    entrance_code: u?.entrance_code ?? "",
    property_type: u?.unit_type ?? "APARTMENT",
    typology: u?.typology ?? "",
    net_area: u?.net_area ?? "",
    gross_area: u?.gross_area ?? "",
    contract_area: u?.contract_area ?? "",
    orientation: u?.orientation ?? "",
    currency: u?.currency ?? "EUR",
    // A stored price is edited as a fixed price, so saving unchanged keeps it to the cent.
    pricing_method: u ? (u.list_price ? "FIXED" : "") : "PER_M2",
    price_per_m2: "",
    fixed_price: u?.list_price ?? "",
    notes: u?.notes ?? "",
  };
}

/** Suggested level for the next floor: one above the highest, or 0 for an empty building. */
export function nextFloorLevel(floors: { level: number }[]): number {
  return floors.length ? Math.max(...floors.map((f) => f.level)) + 1 : 0;
}

/** Fields that are technical noise in a history row. */
const HIDDEN = new Set(["id", "created_at", "updated_at", "version", "company_id", "building_id"]);

function show(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") {
    const o = value as Record<string, unknown>;
    if ("sq" in o || "en" in o) return [o.sq, o.en].filter((v) => v !== undefined && v !== "").join(" / ");
    return JSON.stringify(value);
  }
  return String(value);
}

/** One line per changed field: field, value before, value after (create = after only). */
export function historyChanges(e: Pick<HistoryEvent, "before" | "after">) {
  const before = e.before ?? {};
  const after = e.after ?? {};
  const keys = [...new Set([...Object.keys(before), ...Object.keys(after)])].filter((k) => !HIDDEN.has(k));
  return keys
    .filter((k) => !(e.before === null && (after[k] === null || after[k] === undefined)))
    .filter((k) => JSON.stringify(before[k]) !== JSON.stringify(after[k]))
    .map((k) => ({
      field: k,
      before: e.before === null ? null : show(before[k]),
      after: e.after === null ? null : show(after[k]),
    }));
}
