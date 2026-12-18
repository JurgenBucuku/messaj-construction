import { describe, expect, it } from "vitest";
import { historyChanges, nextFloorLevel, unitFormDefaults, type StructureUnit } from "@/lib/authoring";

const unit: StructureUnit = {
  id: "u1",
  code: "A-101",
  unit_type: "APARTMENT",
  typology: "2+1",
  net_area: "84.20",
  gross_area: "98.50",
  contract_area: null,
  orientation: "S",
  currency: "EUR",
  list_price: "128333.01",
  status: "AVAILABLE",
  notes: null,
  version: 3,
  entrance_code: "01",
  is_archived: false,
  locked: false,
};

describe("manual authoring helpers", () => {
  it("pre-fills the unit form so an unchanged save keeps the stored price", () => {
    const d = unitFormDefaults(unit);
    expect(d.pricing_method).toBe("FIXED");
    expect(d.fixed_price).toBe("128333.01");
    expect(d.property_type).toBe("APARTMENT");
    expect(d.contract_area).toBe("");
    expect(unitFormDefaults({ ...unit, list_price: null }).pricing_method).toBe("");
    expect(unitFormDefaults(null).pricing_method).toBe("PER_M2");
  });

  it("suggests the next floor level", () => {
    expect(nextFloorLevel([])).toBe(0);
    expect(nextFloorLevel([{ level: -1 }, { level: 3 }])).toBe(4);
  });

  it("lists changed fields with before/after values and hides technical columns", () => {
    expect(
      historyChanges({
        before: { name: { sq: "A", en: "A" }, updated_at: "x" },
        after: { name: { sq: "B", en: "A" }, updated_at: "y" },
      }),
    ).toEqual([{ field: "name", before: "A / A", after: "B / A" }]);
    const created = historyChanges({
      before: null,
      after: { id: "1", code: "A-101", notes: null, is_archived: false },
    });
    expect(created).toEqual([
      { field: "code", before: null, after: "A-101" },
      { field: "is_archived", before: null, after: "false" },
    ]);
  });
});
