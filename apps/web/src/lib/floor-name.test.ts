import { describe, expect, it } from "vitest";
import { floorLabels, floorName } from "./floor-name";

const sq = { ground: "Përdhe", basement: "Bodrum", floor: "Kati" };

describe("floorName", () => {
  it("prefers the floor's own label in the locale, then Albanian", () => {
    const label = { sq: "Kati 6''", en: "Floor 6''" };
    expect(floorName(7, label, "en", sq)).toBe("Floor 6''");
    expect(floorName(7, { sq: "Kati përdhe''" }, "en", sq)).toBe("Kati përdhe''");
  });

  it("falls back to a generic name from the level", () => {
    expect(floorName(0, null, "sq", sq)).toBe("Përdhe");
    expect(floorName(-2, undefined, "sq", sq)).toBe("Bodrum 2");
    expect(floorName(3, { sq: "  ", en: "" }, "sq", sq)).toBe("Kati 3");
  });

  it("maps levels to labels, first floor wins", () => {
    const map = floorLabels([
      { level: 0, label: { sq: "Përdhe'" } },
      { level: 1, label: null },
      { level: 0, label: { sq: "other" } },
    ]);
    expect(map.get(0)).toEqual({ sq: "Përdhe'" });
    expect(map.has(1)).toBe(false);
  });
});
