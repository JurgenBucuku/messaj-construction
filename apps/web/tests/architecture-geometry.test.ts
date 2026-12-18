import { expect, it } from "vitest";
import { moveRegion, normalizedPoint } from "../src/lib/architecture-geometry";

it("keeps the same normalized point after resize, zoom and viewport scroll", () => {
  expect(normalizedPoint(40, 60, { left: 10, top: 20, width: 120, height: 80 })).toEqual([0.25, 0.5]);
  expect(normalizedPoint(75, 130, { left: 15, top: 50, width: 240, height: 160 })).toEqual([0.25, 0.5]);
});

it("limits whole-region movement without deforming its shape", () => {
  const moved = moveRegion(
    [0.7, 0.3],
    [1, 0],
    [
      [0.5, 0.25],
      [0.75, 0.5],
      [0.5, 0.75],
    ],
  );
  expect(moved).toEqual([
    [0.75, 0],
    [1, 0.25],
    [0.75, 0.5],
  ]);
});
