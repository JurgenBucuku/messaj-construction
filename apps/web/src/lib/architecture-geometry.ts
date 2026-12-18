import type { Point } from "./public-types";

const clamp = (value: number) => Math.max(0, Math.min(1, value));

export function normalizedPoint(
  x: number,
  y: number,
  viewport: { left: number; top: number; width: number; height: number },
): Point {
  return [clamp((x - viewport.left) / viewport.width), clamp((y - viewport.top) / viewport.height)];
}

export function moveRegion(from: Point, to: Point, points: Point[]): Point[] {
  const xs = points.map((p) => p[0]);
  const ys = points.map((p) => p[1]);
  const dx = Math.min(1 - Math.max(...xs), Math.max(-Math.min(...xs), to[0] - from[0]));
  const dy = Math.min(1 - Math.max(...ys), Math.max(-Math.min(...ys), to[1] - from[1]));
  return points.map(([x, y]) => [clamp(x + dx), clamp(y + dy)]);
}
