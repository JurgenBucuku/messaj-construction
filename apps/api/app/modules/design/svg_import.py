"""Extract explicitly identified, closed SVG outlines for a manual mapping preview."""

import re
from collections import Counter
from xml.etree.ElementTree import Element

from defusedxml.ElementTree import fromstring

from app.modules.design import geometry, pdf

_NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
_PATH_TOKEN = re.compile(rf"[A-DF-Za-df-z]|{_NUMBER}")
_SEPARATORS = re.compile(r"^[\s,]*$")
_TRANSFORM = re.compile(r"(?:\s*(?:translate|scale|rotate|matrix)\s*\([^()]+\)\s*,?)+")
_IDENTITY: pdf.Matrix = (1, 0, 0, 1, 0, 0)


def _tokens(value: str, pattern: re.Pattern[str]) -> list[str]:
    out = []
    end = 0
    for token in pattern.finditer(value):
        if not _SEPARATORS.fullmatch(value[end : token.start()]):
            raise ValueError("unsupported_geometry")
        out.append(token[0])
        end = token.end()
        if len(out) > 1000:
            raise ValueError("complexity")
    if not _SEPARATORS.fullmatch(value[end:]):
        raise ValueError("unsupported_geometry")
    return out


def _outline(node: Element) -> geometry.Ring:
    if node.tag.endswith("}polygon"):
        numbers = [float(number) for number in _tokens(node.get("points", ""), re.compile(_NUMBER))]
        return list(zip(numbers[::2], numbers[1::2], strict=True))
    if not node.tag.endswith("}path"):
        raise ValueError("unsupported_geometry")
    tokens = _tokens(node.get("d", ""), _PATH_TOKEN)
    if not tokens or tokens[0] != "M" or tokens[-1].upper() != "Z":
        raise ValueError("unsupported_geometry")
    points: geometry.Ring = []
    command = "L"
    index = 1
    while index < len(tokens) - 1:
        if tokens[index].isalpha():
            command = tokens[index]
            index += 1
        if command not in ("L", "H", "V"):
            raise ValueError("unsupported_geometry")
        if command == "L":
            if index + 1 >= len(tokens) - 1:
                raise ValueError("unsupported_geometry")
            point = float(tokens[index]), float(tokens[index + 1])
            index += 2
        else:
            if not points or index >= len(tokens) - 1:
                raise ValueError("unsupported_geometry")
            n = float(tokens[index])
            point = (n, points[-1][1]) if command == "H" else (points[-1][0], n)
            index += 1
        points.append(point)
    return points


def proposals(data: bytes, expected: dict[str, str]) -> list[dict[str, object]]:
    root = fromstring(data, forbid_dtd=True)
    vx, vy, w, h = (float(value) for value in root.attrib["viewBox"].replace(",", " ").split())
    target_ids = {label.casefold(): key for key, label in expected.items()}
    ids = Counter(node.get("id", "").casefold() for node in root.iter() if node.get("id"))
    out: list[dict[str, object]] = []
    pending = [(root, _IDENTITY, True)]
    while pending and len(out) < 500:
        node, parent_transform, supported = pending.pop()
        try:
            raw_transform = node.get("transform")
            if raw_transform and not _TRANSFORM.fullmatch(raw_transform):
                raise ValueError("unsupported_transform")
            transform = pdf._transform(raw_transform) or _IDENTITY
            matrix = pdf._mul(parent_transform, transform)
        except (ValueError, IndexError, pdf.UnsupportedDrawing):
            supported = False
            matrix = parent_transform
        pending.extend((child, matrix, supported) for child in reversed(list(node)))
        label = node.get("id")
        if not label or node.tag not in (
            "{http://www.w3.org/2000/svg}path",
            "{http://www.w3.org/2000/svg}polygon",
        ):
            continue
        code = re.sub(r"^(?:unit|floor)[-_]", "", label.casefold())
        target = target_ids.get(label.casefold()) or target_ids.get(code)
        if not target and re.fullmatch(r"-?\d+", code):
            target = target_ids.get(str(int(code)))
        if ids[label.casefold()] > 1:
            out.append({"element_id": label, "status": "duplicate_id"})
            continue
        try:
            if not supported:
                raise ValueError("unsupported_transform")
            a, b, c, d, tx, ty = matrix
            points = _outline(node)
            if len(points) > 1 and points[0] == points[-1]:
                points.pop()
            normalized = [
                ((a * x + c * y + tx - vx) / w, (b * x + d * y + ty - vy) / h) for x, y in points
            ]
            issue = geometry.ring_problem(normalized)
            if issue:
                raise ValueError(issue)
        except ValueError as exc:
            reason = str(exc)
            known = {
                "unsupported_geometry",
                "unsupported_transform",
                "complexity",
                "bounds",
                "vertex_count",
                "duplicate_vertex",
                "backtracking_edge",
                "self_intersection",
                "zero_area",
            }
            out.append(
                {
                    "element_id": label,
                    "status": reason if reason in known else "unsupported_geometry",
                }
            )
            continue
        out.append(
            {
                "element_id": label,
                "status": "matched" if target else "unmatched",
                "target_id": target,
                "points": normalized,
            }
        )
    return out
