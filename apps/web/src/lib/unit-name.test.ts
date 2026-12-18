import { describe, expect, it } from "vitest";
import { unitDisplayName, unitNumber } from "./unit-name";

describe("unit display name", () => {
  it("takes the album number from the code", () => {
    expect(unitNumber("Q2/K4A11")).toBe("11");
    expect(unitNumber("Q2/KPD3")).toBe("3");
    expect(unitNumber("Q2/B1P007")).toBe("7");
    expect(unitNumber("LOBBY")).toBe("LOBBY");
  });

  it("reads like the sales album", () => {
    const apt = (n: string) => `Apartamenti ${n}`;
    expect(unitDisplayName(apt, "Q2/K4A11", "1+1")).toBe("Apartamenti 11 (1+1)");
    expect(unitDisplayName(apt, "Q2/K4A7", "1+1", "E shitur")).toBe("Apartamenti 7 (1+1) · E shitur");
    expect(unitDisplayName(apt, "Q2/K4A2", null)).toBe("Apartamenti 2");
  });
});
