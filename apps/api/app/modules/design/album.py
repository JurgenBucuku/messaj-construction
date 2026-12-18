"""Unit polygons on a floor plan from the key plan of a sales-album page.

A sales album has one PDF page per apartment; besides the unit plan and photos it shows a
small key plan of the whole floor ("Pozicionimi i AP. në planimetri"): every apartment of the
floor as a vector outline with its label (``AP_01`` … ``AP_40``). That key plan is the floor
plan in miniature, so stretched over the floor plan's drawing it gives one polygon per unit.

Labels become units by number: ``AP_11`` is the unit of that floor whose code ends in 11
(``Q2/K4A11``). The result is only a proposal: the architect reviews it in the editor, or the
batch saves it on drafts, and publication keeps its usual coverage checks.
"""

import ctypes
import io
import re
from collections import Counter
from dataclasses import dataclass
from statistics import median
from typing import Any

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from PIL import Image
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polygonize, unary_union
from shapely.validation import make_valid

from app.modules.design import geometry, pdf, pdf_render

LABEL = re.compile(r"^(?:AP|APT)[\s._-]*0*(\d{1,4})$", re.IGNORECASE)
MAX_POINTS = 200


class AlbumError(ValueError):
    """The page has no usable key plan (no labels or no outlines around them)."""


@dataclass
class KeyUnit:
    label: str
    number: str
    points: list[tuple[float, float]]  # page units, y down


def unit_number(code: str) -> str:
    """The number people use for a unit: "Q2/K4A11" -> "11", "Q2/KPD3" -> "3" (as the web)."""
    m = re.search(r"(\d+)\D*$", code)
    return str(int(m.group(1))) if m else code


def _words(page: Any) -> list[tuple[str, tuple[float, float, float, float]]]:
    """Words with boxes (left, bottom, right, top) in PDF units."""
    tp = page.get_textpage()
    try:
        text = tp.get_text_range()
        out: list[tuple[str, tuple[float, float, float, float]]] = []
        word, box = "", [0.0, 0.0, 0.0, 0.0]
        for i, ch in enumerate(text):
            if ch.strip():
                left, b, r, t = tp.get_charbox(i)
                if not word:
                    box = [left, b, r, t]
                else:
                    box = [min(box[0], left), min(box[1], b), max(box[2], r), max(box[3], t)]
                word += ch
            elif word:
                out.append((word, (box[0], box[1], box[2], box[3])))
                word = ""
        if word:
            out.append((word, (box[0], box[1], box[2], box[3])))
        return out
    finally:
        tp.close()


def _subpaths(obj: Any, min_points: int = 3) -> list[list[tuple[float, float]]]:
    """Subpaths of a path object in page units (y up); curves keep their end points."""
    a, b, c, d, e, f = obj.get_matrix().get()
    out: list[list[tuple[float, float]]] = []
    current: list[tuple[float, float]] = []
    x, y = ctypes.c_float(), ctypes.c_float()
    for i in range(pdfium_c.FPDFPath_CountSegments(obj.raw)):
        seg = pdfium_c.FPDFPath_GetPathSegment(obj.raw, i)
        if not pdfium_c.FPDFPathSegment_GetPoint(seg, ctypes.byref(x), ctypes.byref(y)):
            continue
        point = (a * x.value + c * y.value + e, b * x.value + d * y.value + f)
        if pdfium_c.FPDFPathSegment_GetType(seg) == pdfium_c.FPDF_SEGMENT_MOVETO and current:
            out.append(current)
            current = []
        current.append(point)
    if current:
        out.append(current)
    return [s for s in out if len(s) >= min_points]


def key_plan(data: bytes) -> list[KeyUnit]:
    """The labelled outlines of the key plan on the first page of an album PDF."""
    try:
        doc = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise AlbumError("unreadable") from exc
    try:
        page = doc[0]
        _w, height = page.get_size()
        labels = [(LABEL.match(text), box) for text, box in _words(page)]
        found = [(m.group(0), str(int(m.group(1))), box) for m, box in labels if m]
        if not found:
            raise AlbumError("no_labels")
        # The key plan writes its labels small; a big "AP_01" on the unit plan itself is not one.
        size = median(box[3] - box[1] for _, _, box in found)
        found = [f for f in found if f[2][3] - f[2][1] <= 1.6 * size]
        page_area = page.get_width() * height
        # The key plan's own area (its labels, with room for the outer outlines): open lines
        # there may close a cell that no single outline does.
        lx0, ly0 = min(f[2][0] for f in found), min(f[2][1] for f in found)
        lx1, ly1 = max(f[2][2] for f in found), max(f[2][3] for f in found)
        pad = 0.3 * max(lx1 - lx0, ly1 - ly0, size)
        region = box(lx0 - pad, ly0 - pad, lx1 + pad, ly1 + pad)
        shapes: list[Polygon] = []
        lines: list[LineString] = []
        for obj in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_PATH], max_depth=0):
            left, b, r, t = obj.get_bounds()
            if (r - left) * (t - b) > page_area / 4:
                continue
            for sub in _subpaths(obj, min_points=2):
                if len(sub) >= 3:
                    poly = make_valid(Polygon(sub))
                    if poly.geom_type == "Polygon" and poly.area > 0:
                        shapes.append(poly)
                line = LineString(sub)
                if line.length > 0 and line.intersects(region):
                    lines.append(line)
        centers = [Point((f[2][0] + f[2][2]) / 2, (f[2][1] + f[2][3]) / 2) for f in found]
        faces: list[Polygon] | None = None
        units: list[KeyUnit] = []
        seen: set[str] = set()
        for (text, number, _box), center in zip(found, centers, strict=True):
            if number in seen:
                continue
            around = [s for s in shapes if s.contains(center)]
            best = min(around, key=lambda s: s.area) if around else None
            if best is None or any(best.contains(c) for c in centers if c is not center):
                # No closed outline of its own (a cell drawn with separate dividing lines):
                # the smallest face of the line network around its label.
                if faces is None:
                    faces = [f for f in polygonize(unary_union(lines)) if f.area > 0]
                cells = [f for f in faces if f.contains(center)]
                if cells:
                    best = min(cells, key=lambda s: s.area)
            if best is None:
                continue
            seen.add(number)
            coords = list(best.exterior.coords)[:-1]
            units.append(KeyUnit(text, number, [(x, height - y) for x, y in coords]))
        if not units:
            raise AlbumError("no_outlines")
        return units
    finally:
        doc.close()


def _plan_image(data: bytes, content_type: str) -> Image.Image:
    if content_type == "image/svg+xml":
        return pdf_render.render(pdf.svg_drawing_pdf(data), 3000)
    with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as im:
        image = im.convert("RGB")
        image.thumbnail((3000, 3000))
        return image


def drawing_box(data: bytes, content_type: str) -> tuple[float, float, float, float]:
    """The drawing's own box on the floor plan, normalised 0..1 (title and margins left out)."""
    image = _plan_image(data, content_type)
    x0, y0, x1, y1 = pdf_render.content_box(image)
    return x0 / image.width, y0 / image.height, x1 / image.width, y1 / image.height


# ------------------------------------------------------------------ fitting on the plan's walls
# The key plan holds only the apartments, the floor plan's drawing much more (ramps, pergolas,
# outside stairs): stretched over the whole drawing, every unit lands shifted. So the key plan
# is moved and scaled, separately along x and y, until its dividing lines lie on the plan's
# long wall lines. The search stays inside the drawing; its box is where it starts.
WALL_RUN = 0.015  # a wall: an unbroken ink run of at least 1.5 % of the image side
WALL_TOLERANCE = 0.008  # a key line counts as on a wall within 0.8 % of the image side (tapering)
FIT_SHRINK = 0.3  # each end moves inwards by at most 30 % of the drawing


def wall_profiles(image: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """Wall strength per column (vertical lines) and per row (horizontal lines), 0..1."""
    ink = np.asarray(image.convert("L")) < 200
    out = []
    for axis in (0, 1):
        length = max(6, round(WALL_RUN * ink.shape[axis]))
        c = np.cumsum(ink, axis=axis, dtype=np.int32)
        c = np.concatenate([np.zeros_like(c.take([0], axis=axis)), c], axis=axis)
        n = c.shape[axis]
        full = c.take(range(length, n), axis=axis) - c.take(range(n - length), axis=axis)
        prof = (full == length).sum(axis=axis).astype(float)
        k = max(1, round(WALL_TOLERANCE * prof.size))
        taper = [(1 - abs(s) / (k + 1), s) for s in range(-k, k + 1)]
        prof = np.max(np.stack([w * np.roll(prof, s) for w, s in taper]), axis=0)
        out.append(prof / (prof.max() or 1))
    return out[0], out[1]


def _key_lines(units: list[KeyUnit], axis: int) -> tuple[np.ndarray, np.ndarray]:
    """Positions of the key plan's straight edges across ``axis``, weighted by their length."""
    lines: dict[float, float] = {}
    for u in units:
        pts = u.points
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1], strict=True):
            along, across = (
                (abs(y1 - y0), abs(x1 - x0)) if axis == 0 else (abs(x1 - x0), abs(y1 - y0))
            )
            if along > 0 and across < 0.05 * along:
                at = round(((x0 + x1) if axis == 0 else (y0 + y1)) / 2, 1)
                lines[at] = lines.get(at, 0.0) + along
    pos = np.array(list(lines), dtype=float)
    weight = np.array(list(lines.values()), dtype=float)
    return pos, weight / (weight.sum() or 1)


def _fit_span(
    prof: np.ndarray, pos: np.ndarray, weight: np.ndarray, k0: float, k1: float, b0: int, b1: int
) -> tuple[float, float]:
    """Pixel span (t0, t1) for the key span (k0, k1) that puts its lines on the walls."""
    if pos.size < 3 or b1 - b0 < 10:
        return b0, b1
    rel = (pos - k0) / ((k1 - k0) or 1)
    reach = FIT_SHRINK * (b1 - b0)
    step = max(1, round((b1 - b0) / 1500))
    ends = np.arange(b1 - reach, b1 + 1, step)
    start = np.clip(np.rint(b0 + rel * (b1 - b0)).astype(int), 0, prof.size - 1)
    best = (float((prof[start] * weight).sum()), float(b0), float(b1))  # no better fit: keep it
    for t0 in np.arange(b0, b0 + reach, step):
        at = np.clip(
            np.rint(t0 + rel[None, :] * (ends[:, None] - t0)).astype(int), 0, prof.size - 1
        )
        scores = (prof[at] * weight[None, :]).sum(axis=1)
        i = int(scores.argmax())
        if scores[i] > best[0]:
            best = (float(scores[i]), float(t0), float(ends[i]))
    return best[1], best[2]


def fit_box(image: Image.Image, units: list[KeyUnit]) -> tuple[float, float, float, float]:
    """Where the key plan lies on the floor plan, normalised 0..1 (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = pdf_render.content_box(image)
    walls = wall_profiles(image)
    xs = [x for u in units for x, _ in u.points]
    ys = [y for u in units for _, y in u.points]
    fx0, fx1 = _fit_span(walls[0], *_key_lines(units, 0), min(xs), max(xs), x0, x1)
    fy0, fy1 = _fit_span(walls[1], *_key_lines(units, 1), min(ys), max(ys), y0, y1)
    w, h = image.size
    return fx0 / w, fy0 / h, fx1 / w, fy1 / h


def _targets(expected: dict[str, str]) -> dict[str, list[str]]:
    """Unit number -> unit ids, the floor's usual code pattern first (K1A1 before HK1A1)."""
    stems = Counter(re.sub(r"\d+\D*$", "", code) for code in expected.values())
    by_number: dict[str, list[str]] = {}
    for unit_id, code in sorted(
        expected.items(), key=lambda kv: -stems[re.sub(r"\d+\D*$", "", kv[1])]
    ):
        by_number.setdefault(unit_number(code), []).append(unit_id)
    return by_number


def proposals(
    album_pdf: bytes, drawing: bytes, content_type: str, expected: dict[str, str]
) -> dict[str, Any]:
    """Proposed regions in the editor's format, plus the labels that found no unit."""
    units = key_plan(album_pdf)
    bx0, by0, bx1, by1 = fit_box(_plan_image(drawing, content_type), units)
    xs = [x for u in units for x, _ in u.points]
    ys = [y for u in units for _, y in u.points]
    kx0, ky0, kx1, ky1 = min(xs), min(ys), max(xs), max(ys)
    sx, sy = (bx1 - bx0) / ((kx1 - kx0) or 1), (by1 - by0) / ((ky1 - ky0) or 1)
    by_number = _targets(expected)
    out: list[dict[str, Any]] = []
    kept: list[Polygon] = []
    unmatched: list[str] = []
    for unit in sorted(units, key=lambda u: int(u.number)):
        ring = Polygon([(bx0 + (x - kx0) * sx, by0 + (y - ky0) * sy) for x, y in unit.points])
        # Neighbours share a wall: cut what the previous outlines already cover, then a hair in.
        for other in kept:
            if ring.intersects(other) and ring.intersection(other).area > 1e-12:
                ring = ring.difference(other)
        shrunk = make_valid(ring.buffer(-0.0002, join_style="mitre"))
        if shrunk.geom_type != "Polygon":
            parts = [g for g in getattr(shrunk, "geoms", []) if g.geom_type == "Polygon"]
            shrunk = max(parts, key=lambda g: g.area) if parts else Polygon()
        ids = by_number.get(unit.number, [])
        entry: dict[str, Any] = {"element_id": unit.label, "label": unit.label}
        if shrunk.is_empty:
            entry["status"] = "zero_area"
            out.append(entry)
            continue
        simple = shrunk.simplify(0.0003)
        points = [(round(x, 6), round(y, 6)) for x, y in list(simple.exterior.coords)[:-1]]
        problem = geometry.ring_problem(points) if len(points) <= MAX_POINTS else "vertex_count"
        if problem:
            entry["status"] = problem
        elif not ids:
            entry.update(status="no_unit", points=points)
            unmatched.append(unit.label)
        else:
            entry.update(status="ok", target_id=ids[0], points=points)
            if len(ids) > 1:
                entry["status"] = "ok_ambiguous"
        kept.append(simple)
        out.append(entry)
    return {"proposals": out, "unmatched": unmatched}


# "PLANIMETRIA E AP. 30__1+1__KATI +3", "Ap__30_ _KATI +3": the page's own apartment and floor.
OWN_NUMBER = re.compile(r"\bAP[\s._]*0*(\d{1,4})(?!\d)", re.IGNORECASE)
OWN_LEVEL = re.compile(r"KATI[\s_]*([+-]?\d{1,2})(?!\d)", re.IGNORECASE)


@dataclass
class PageUnit:
    number: str | None  # None: no apartment title (e.g. the floor plan itself)
    level: int | None  # the floor written on the page, when it says one


def page_unit(data: bytes) -> PageUnit:
    """The apartment a sales-album page is about, from its title and footer.

    The key plan's own labels (whole words ``AP_01`` …) name every flat of the floor, so they
    are left out; what remains ("AP. 30", "Ap__30_") is the page's own apartment.
    """
    try:
        doc = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise AlbumError("unreadable") from exc
    try:
        words = [text for text, _ in _words(doc[0])]
    finally:
        doc.close()
    text = " ".join(w for w in words if not LABEL.match(w))
    numbers = Counter(str(int(m.group(1))) for m in OWN_NUMBER.finditer(text))
    levels = Counter(int(m.group(1)) for m in OWN_LEVEL.finditer(text))
    return PageUnit(
        numbers.most_common(1)[0][0] if numbers else None,
        levels.most_common(1)[0][0] if levels else None,
    )


def split_pages(data: bytes, limit: int = 200) -> list[bytes]:
    """Each page of a PDF as a one-page PDF (an album with one page per apartment)."""
    try:
        doc = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise AlbumError("unreadable") from exc
    try:
        if len(doc) == 1:
            return [data]
        out = []
        for i in range(min(len(doc), limit)):
            single = pdfium.PdfDocument.new()
            try:
                single.import_pages(doc, [i])
                buffer = io.BytesIO()
                single.save(buffer)
                out.append(buffer.getvalue())
            finally:
                single.close()
        return out
    finally:
        doc.close()


def unit_targets(expected: dict[str, str]) -> dict[str, list[str]]:
    """Unit number -> unit ids of a floor (public name for the import's file matching)."""
    return _targets(expected)
