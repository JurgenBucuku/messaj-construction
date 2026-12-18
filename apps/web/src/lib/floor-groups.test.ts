import { describe, expect, it } from "vitest";
import { floorGroups, shortName } from "./floor-groups";

describe("floorGroups", () => {
  it("joins split levels of one storey and keeps the others apart, highest first", () => {
    const names: Record<number, string> = { 0: "Kati përdhe'", 1: "Kati përdhe''", 2: "Kati 1", 3: "Kati 2" };
    const groups = floorGroups(
      [0, 1, 2, 3],
      (l) => names[l],
      (base) => `${base} (dupleks)`,
    );
    expect(groups.map((g) => [g.levels, g.name, g.short])).toEqual([
      [[3], "Kati 2", "K2"],
      [[2], "Kati 1", "K1"],
      [[0, 1], "Kati përdhe (dupleks)", "K0"],
    ]);
    expect(groups[2].level).toBe(0);
  });

  it("names parking and ground floors on the rail", () => {
    expect(shortName("Parkimi Kati -1", -1)).toBe("P-1");
    expect(shortName("Parking level -2", -2)).toBe("P-2");
    expect(shortName("Ground floor (duplex, levels 0' and 0'')", 0)).toBe("K0");
    expect(shortName("Floor 7", 8)).toBe("K7");
  });
});
