"""Validation of simple normalized rings and shared architectural boundaries."""

from collections.abc import Iterable
from typing import Annotated

from pydantic import Field

Point = tuple[float, float]
Coordinate = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Points = Annotated[list[tuple[Coordinate, Coordinate]], Field(min_length=3, max_length=200)]
Ring = list[Point]
Edge = tuple[Point, Point]
EPSILON = 1e-10
MAX_VERTICES = 8000


def _edges(points: Ring) -> Iterable[Edge]:
    return zip(points, points[1:] + points[:1], strict=True)


def _area(points: Ring) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in _edges(points))


def _side(a: Point, b: Point, c: Point) -> int:
    cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return int(cross > EPSILON) - int(cross < -EPSILON)


def _on(a: Point, b: Point, c: Point) -> bool:
    return _side(a, b, c) == 0 and all(
        min(x, y) - EPSILON <= z <= max(x, y) + EPSILON for x, y, z in zip(a, b, c, strict=True)
    )


def _crosses(a: Point, b: Point, c: Point, d: Point) -> bool:
    return _side(a, b, c) * _side(a, b, d) < 0 and _side(c, d, a) * _side(c, d, b) < 0


def ring_problem(points: Ring) -> str | None:
    if len(points) < 3 or len(points) > 200:
        return "vertex_count"
    if any(not (0 <= x <= 1 and 0 <= y <= 1) for x, y in points):
        return "bounds"
    if len(set(points)) != len(points):
        return "duplicate_vertex"
    edges = list(_edges(points))
    for i, (a, b) in enumerate(edges):
        _, following = edges[(i + 1) % len(edges)]
        if _on(a, b, following) or _on(b, following, a):
            return "backtracking_edge"
        for c, d in edges[i + 2 : -1 if i == 0 else None]:
            if _crosses(a, b, c, d) or _on(a, b, c) or _on(a, b, d) or _on(c, d, a) or _on(c, d, b):
                return "self_intersection"
    return "zero_area" if abs(_area(points)) <= EPSILON else None


def _inside(point: Point, edges: list[Edge]) -> bool:
    x, y = point
    inside = False
    for a, b in edges:
        if _on(a, b, point):
            return False
        if (a[1] > y) != (b[1] > y) and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            inside = not inside
    return inside


def _same_side_shared_edge(a: Point, b: Point, c: Point, d: Point, same_winding: bool) -> bool:
    if _side(a, b, c) or _side(a, b, d):
        return False
    axis = int(abs(b[0] - a[0]) < abs(b[1] - a[1]))
    x, y = sorted((a[axis], b[axis]))
    z, w = sorted((c[axis], d[axis]))
    same_direction = (b[axis] - a[axis]) * (d[axis] - c[axis]) > 0
    return same_direction == same_winding and min(y, w) - max(x, z) > EPSILON


def interior_overlap(first: Ring, second: Ring) -> bool:
    if any(
        min(max(p[axis] for p in first), max(p[axis] for p in second))
        - max(min(p[axis] for p in first), min(p[axis] for p in second))
        <= EPSILON
        for axis in (0, 1)
    ):
        return False
    left, right = list(_edges(first)), list(_edges(second))
    if any(_inside(p, right) for p in first) or any(_inside(p, left) for p in second):
        return True
    same_winding = (_area(first) > 0) == (_area(second) > 0)
    return any(
        _crosses(a, b, c, d) or _same_side_shared_edge(a, b, c, d, same_winding)
        for a, b in left
        for c, d in right
    )
