import { describe, expect, it } from "vitest";
import { resolveDrawing, viewKeyLabel, viewsFor } from "../src/lib/architecture-resolution";

const context = { kind: "FLOOR_PLAN_SVG", buildingId: "building", floorId: "floor" };
const plan = { kind: context.kind, building_id: "building", floor_id: "floor", published: true };
const east = { ...plan, entrance: "East" };
const west = { ...plan, entrance: "West" };

describe("architectural drawing selection", () => {
  it("matches the selected entrance and keeps another entrance unavailable", () => {
    expect(resolveDrawing([west, east], { ...context, entrance: "East" }).asset).toBe(east);
    expect(resolveDrawing([west], { ...context, entrance: "East" }).status).toBe("unavailable");
    expect(resolveDrawing([west, east], context).status).toBe("ambiguous");
  });

  it("requires explicit applicability for a building-level fallback", () => {
    expect(resolveDrawing([plan], { ...context, entrance: "East" }).asset).toBeNull();
    const shared = { ...plan, common_entrances: true };
    expect(resolveDrawing([shared], { ...context, entrance: "East" }).asset).toBe(shared);
  });

  it("lists the views of a floor with two plans, default first", () => {
    const lower = { ...plan, view_key: "niveli-poshte" };
    const upper = { ...plan, view_key: "niveli-siper" };
    expect(viewsFor([upper, lower], context).map((v) => v.key)).toEqual(["niveli-poshte", "niveli-siper"]);
    expect(viewsFor([upper, plan], context).map((v) => v.asset)).toEqual([plan, upper]);
    expect(resolveDrawing([upper, lower], { ...context, viewKey: "niveli-siper" }).asset).toBe(upper);
    expect(viewKeyLabel("niveli-0_poshte")).toBe("Niveli 0 poshte");
  });

  it("prefers the current approved drawing over the same view's newer draft", () => {
    const draft = { ...east, published: false, version: 2 };
    const active = { ...east, version: 1 };
    expect(resolveDrawing([draft, active], { ...context, entrance: "East", drafts: true }).asset).toBe(
      active,
    );
  });
});
