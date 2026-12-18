import { describe, expect, it } from "vitest";
import { DEFAULT_FACADE_STYLE, facadePaint, resolveFacadeStyle, spotlightPath } from "./facade-style";

describe("facade style", () => {
  it("falls back to the default for missing or invalid values", () => {
    expect(resolveFacadeStyle(null)).toEqual(DEFAULT_FACADE_STYLE);
    expect(resolveFacadeStyle({ color: "red", effect: "RAINBOW" as never })).toEqual(DEFAULT_FACADE_STYLE);
    expect(resolveFacadeStyle({ color: "#F59E0B", effect: "OUTLINE" })).toEqual({
      color: "#F59E0B",
      effect: "OUTLINE",
    });
  });

  it("paints nothing until the floor is hovered", () => {
    for (const effect of ["SPOTLIGHT", "GLOW", "FILL", "OUTLINE"] as const) {
      const idle = facadePaint({ color: "#2dd4bf", effect }, false);
      expect(idle.fillOpacity).toBe(0);
      expect(idle.stroke).toBe("transparent");
      expect(idle.filter).toBeUndefined();
    }
  });

  it("uses the chosen colour for the glow and the outline", () => {
    const outline = facadePaint({ color: "#f59e0b", effect: "OUTLINE" }, true);
    expect(outline.stroke).toBe("#f59e0b");
    expect(outline.filter).toContain("#f59e0b");
    expect(facadePaint({ color: "#f59e0b", effect: "FILL" }, true).filter).toBeUndefined();
    expect(facadePaint({ color: "#f59e0b", effect: "GLOW" }, true).gradient).toBe(true);
  });

  it("cuts the lit floor out of the dark layer", () => {
    expect(spotlightPath([])).toBe("M0 0H1V1H0Z");
    expect(
      spotlightPath([
        [
          [0.1, 0.2],
          [0.3, 0.2],
          [0.3, 0.4],
        ],
      ]),
    ).toBe("M0 0H1V1H0ZM0.1 0.2L0.3 0.2L0.3 0.4Z");
  });
});
