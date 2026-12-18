# PDF operator strings are long by nature.
# ruff: noqa: E501
"""Dependency-free PDF derivatives of approved architectural drawings.

Input is only what the upload sanitizer accepts (``assets.inspect_file``): a restricted SVG
vocabulary (rect, line, polyline, polygon, circle, ellipse, path, text, groups, transforms)
or a PNG/JPEG/WebP raster. The drawing is placed on an A3 page in its original proportions
(uniform scaling, never stretched) under a header with MESSAJ CONSTRUCTION branding and the asset's
project / building / entrance / floor / unit, version and publication date.

No scale or measurement is added. When the drawing is a staging illustration the page says
so. Anything outside the supported vocabulary raises ``UnsupportedDrawing`` instead of
producing a silently wrong PDF.
"""

from __future__ import annotations

import io
import math
import re
import zlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from xml.etree.ElementTree import Element

from defusedxml.ElementTree import fromstring
from PIL import Image

NS = "{http://www.w3.org/2000/svg}"
A3 = (841.89, 1190.55)  # points, portrait
MARGIN = 36.0
HEADER = 64.0
FOOTER = 26.0


class UnsupportedDrawing(ValueError):
    """The drawing uses something this converter does not render faithfully."""


@dataclass
class PdfMeta:
    title: str
    lines: list[str]  # header lines under the title (already localized / bilingual)
    footer: str
    illustrative: bool = False
    internal: bool = False
    presentation_notice: str | None = None
    created_at: datetime | None = None


# ---------------------------------------------------------------------------- colours
NAMED = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "red": (255, 0, 0),
    "green": (0, 128, 0),
    "blue": (0, 0, 255),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
    "orange": (255, 165, 0),
    "yellow": (255, 255, 0),
    "transparent": None,
    "none": None,
}


def _color(value: str | None) -> tuple[float, float, float] | None:
    if value is None:
        return None
    v = value.strip().lower()
    if v in NAMED:
        c = NAMED[v]
        return None if c is None else (c[0] / 255, c[1] / 255, c[2] / 255)
    if v.startswith("#"):
        h = v[1:]
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        if len(h) == 8:  # #rrggbbaa: alpha handled by opacity attributes only
            h = h[:6]
        if len(h) == 6 and re.fullmatch(r"[0-9a-f]{6}", h):
            return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255)
    m = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", v)
    if m:
        return (int(m[1]) / 255, int(m[2]) / 255, int(m[3]) / 255)
    raise UnsupportedDrawing(f"colour {value!r}")


def _alpha_hex(value: str | None) -> float:
    if value and re.fullmatch(r"#[0-9a-fA-F]{8}", value.strip()):
        return int(value.strip()[7:9], 16) / 255
    return 1.0


def _num(v: str | None, default: float = 0.0) -> float:
    if v is None or v == "":
        return default
    m = re.match(r"\s*(-?[\d.]+(?:e-?\d+)?)", v)
    if not m:
        raise UnsupportedDrawing(f"number {v!r}")
    return float(m[1])


def _f(v: float) -> str:
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


# ---------------------------------------------------------------------------- transforms
Matrix = tuple[float, float, float, float, float, float]


def _transform(value: str | None) -> Matrix | None:
    if not value:
        return None
    total: Matrix = (1, 0, 0, 1, 0, 0)
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", value):
        a = [float(x) for x in re.split(r"[\s,]+", args.strip()) if x]
        if name == "translate":
            m: Matrix = (1, 0, 0, 1, a[0], a[1] if len(a) > 1 else 0)
        elif name == "scale":
            m = (a[0], 0, 0, a[1] if len(a) > 1 else a[0], 0, 0)
        elif name == "rotate":
            r = math.radians(a[0])
            c, s = math.cos(r), math.sin(r)
            if len(a) == 3:
                cx, cy = a[1], a[2]
                m = (c, s, -s, c, cx - c * cx + s * cy, cy - s * cx - c * cy)
            else:
                m = (c, s, -s, c, 0, 0)
        elif name == "matrix" and len(a) == 6:
            m = (a[0], a[1], a[2], a[3], a[4], a[5])
        else:
            raise UnsupportedDrawing(f"transform {name}")
        total = _mul(total, m)
    return total


def _mul(p: Matrix, q: Matrix) -> Matrix:
    a, b, c, d, e, f = p
    A, B, C, D, E, F = q  # noqa: N806
    return (
        a * A + c * B,
        b * A + d * B,
        a * C + c * D,
        b * C + d * D,
        a * E + c * F + e,
        b * E + d * F + f,
    )


# ---------------------------------------------------------------------------- paths
def _arc(
    x1: float, y1: float, rx: float, ry: float, phi: float, fa: int, fs: int, x2: float, y2: float
) -> list[tuple[float, ...]]:
    """SVG elliptical arc -> cubic Bézier segments (SVG implementation notes, F.6)."""
    if rx == 0 or ry == 0:
        return [(x1, y1, x2, y2, x2, y2)]
    rx, ry = abs(rx), abs(ry)
    cp, sp = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = x1p**2 / rx**2 + y1p**2 / ry**2
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx**2 * ry**2 - rx**2 * y1p**2 - ry**2 * x1p**2
    den = rx**2 * y1p**2 + ry**2 * x1p**2
    co = math.sqrt(max(0.0, num / den)) if den else 0.0
    if fa == fs:
        co = -co
    cxp, cyp = co * rx * y1p / ry, -co * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2

    def ang(ux: float, uy: float, vx: float, vy: float) -> float:
        a = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        return a

    t1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dt = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not fs and dt > 0:
        dt -= 2 * math.pi
    elif fs and dt < 0:
        dt += 2 * math.pi
    n = max(1, math.ceil(abs(dt) / (math.pi / 2)))
    step = dt / n
    k = 4 / 3 * math.tan(step / 4)
    out = []
    t = t1
    for _ in range(n):
        c1, s1 = math.cos(t), math.sin(t)
        c2, s2 = math.cos(t + step), math.sin(t + step)
        pts = [
            (c1 - k * s1, s1 + k * c1),
            (c2 + k * s2, s2 - k * c2),
            (c2, s2),
        ]
        seg: list[float] = []
        for ux, uy in pts:
            px, py = ux * rx, uy * ry
            seg += [cp * px - sp * py + cx, sp * px + cp * py + cy]
        out.append(tuple(seg))
        t += step
    return out


_TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _path_ops(d: str) -> str:
    toks = _TOKEN.findall(d)
    if not toks:
        return ""
    ops: list[str] = []
    i, cmd = 0, ""
    x = y = sx = sy = 0.0
    lc: tuple[float, float] | None = None  # last cubic control (for S)
    lq: tuple[float, float] | None = None  # last quadratic control (for T)

    def nums(n: int) -> list[float]:
        nonlocal i
        vals = [float(v) for v in toks[i : i + n]]
        if len(vals) < n:
            raise UnsupportedDrawing("path data")
        i += n
        return vals

    def cubic(c1x: float, c1y: float, c2x: float, c2y: float, ex: float, ey: float) -> None:
        ops.append(f"{_f(c1x)} {_f(c1y)} {_f(c2x)} {_f(c2y)} {_f(ex)} {_f(ey)} c")

    while i < len(toks):
        if re.fullmatch(r"[A-Za-z]", toks[i]):
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                ops.append("h")
                x, y = sx, sy
                lc = lq = None
                continue
        rel = cmd.islower()
        c = cmd.upper()
        ox, oy = (x, y) if rel else (0.0, 0.0)
        if c == "M":
            px, py = nums(2)
            x, y = ox + px, oy + py
            sx, sy = x, y
            ops.append(f"{_f(x)} {_f(y)} m")
            cmd = "l" if rel else "L"  # implicit lineto
            lc = lq = None
        elif c == "L":
            px, py = nums(2)
            x, y = ox + px, oy + py
            ops.append(f"{_f(x)} {_f(y)} l")
            lc = lq = None
        elif c == "H":
            (px,) = nums(1)
            x = ox + px
            ops.append(f"{_f(x)} {_f(y)} l")
            lc = lq = None
        elif c == "V":
            (py,) = nums(1)
            y = oy + py
            ops.append(f"{_f(x)} {_f(y)} l")
            lc = lq = None
        elif c == "C":
            v = nums(6)
            c1 = (ox + v[0], oy + v[1])
            c2 = (ox + v[2], oy + v[3])
            e = (ox + v[4], oy + v[5])
            cubic(*c1, *c2, *e)
            x, y = e
            lc, lq = c2, None
        elif c == "S":
            v = nums(4)
            c1 = (2 * x - lc[0], 2 * y - lc[1]) if lc else (x, y)
            c2 = (ox + v[0], oy + v[1])
            e = (ox + v[2], oy + v[3])
            cubic(*c1, *c2, *e)
            x, y = e
            lc, lq = c2, None
        elif c in "QT":
            if c == "Q":
                v = nums(4)
                q = (ox + v[0], oy + v[1])
                e = (ox + v[2], oy + v[3])
            else:
                v = nums(2)
                q = (2 * x - lq[0], 2 * y - lq[1]) if lq else (x, y)
                e = (ox + v[0], oy + v[1])
            cubic(
                x + 2 / 3 * (q[0] - x),
                y + 2 / 3 * (q[1] - y),
                e[0] + 2 / 3 * (q[0] - e[0]),
                e[1] + 2 / 3 * (q[1] - e[1]),
                *e,
            )
            x, y = e
            lq, lc = q, None
        elif c == "A":
            rx, ry, phi, fa, fs, px, py = nums(7)
            ex, ey = ox + px, oy + py
            for seg in _arc(x, y, rx, ry, phi, int(fa), int(fs), ex, ey):
                cubic(*seg)
            x, y = ex, ey
            lc = lq = None
        else:
            raise UnsupportedDrawing(f"path command {cmd}")
    return "\n".join(ops)


def _ellipse(cx: float, cy: float, rx: float, ry: float) -> str:
    k = 0.5522847498
    return "\n".join(
        [
            f"{_f(cx + rx)} {_f(cy)} m",
            f"{_f(cx + rx)} {_f(cy + k * ry)} {_f(cx + k * rx)} {_f(cy + ry)} {_f(cx)} {_f(cy + ry)} c",
            f"{_f(cx - k * rx)} {_f(cy + ry)} {_f(cx - rx)} {_f(cy + k * ry)} {_f(cx - rx)} {_f(cy)} c",
            f"{_f(cx - rx)} {_f(cy - k * ry)} {_f(cx - k * rx)} {_f(cy - ry)} {_f(cx)} {_f(cy - ry)} c",
            f"{_f(cx + k * rx)} {_f(cy - ry)} {_f(cx + rx)} {_f(cy - k * ry)} {_f(cx + rx)} {_f(cy)} c",
            "h",
        ]
    )


# ---------------------------------------------------------------------------- renderer
@dataclass
class _Style:
    fill: str | None = "black"
    stroke: str | None = None
    stroke_width: float = 1.0
    opacity: float = 1.0
    fill_opacity: float = 1.0
    stroke_opacity: float = 1.0
    dash: str | None = None
    evenodd: bool = False
    font_size: float = 16.0
    bold: bool = False
    anchor: str = "start"


@dataclass
class _Canvas:
    ops: list[str] = field(default_factory=list)
    alphas: dict[str, tuple[float, float]] = field(default_factory=dict)

    def gs(self, alpha_fill: float, alpha_stroke: float) -> None:
        if alpha_fill >= 0.999 and alpha_stroke >= 0.999:
            return
        pair = (round(alpha_fill, 3), round(alpha_stroke, 3))
        key = next((k for k, v in self.alphas.items() if v == pair), f"GS{len(self.alphas) + 1}")
        self.alphas[key] = pair
        self.ops.append(f"/{key} gs")


def _inherit(el: Element, parent: _Style) -> _Style:
    s = _Style(**parent.__dict__)
    a = el.attrib
    if "fill" in a:
        s.fill = a["fill"]
        if _alpha_hex(a["fill"]) < 1:
            s.fill_opacity *= _alpha_hex(a["fill"])
    if "stroke" in a:
        s.stroke = a["stroke"]
    if "stroke-width" in a:
        s.stroke_width = _num(a["stroke-width"], 1)
    if "opacity" in a:
        s.opacity = parent.opacity * _num(a["opacity"], 1)
    if "fill-opacity" in a:
        s.fill_opacity = _num(a["fill-opacity"], 1)
    if "stroke-opacity" in a:
        s.stroke_opacity = _num(a["stroke-opacity"], 1)
    if "stroke-dasharray" in a:
        s.dash = a["stroke-dasharray"]
    if "fill-rule" in a:
        s.evenodd = a["fill-rule"] == "evenodd"
    if "font-size" in a:
        s.font_size = _num(a["font-size"], 16)
    if "font-weight" in a:
        s.bold = a["font-weight"] in ("bold", "600", "700", "800", "900")
    if "text-anchor" in a:
        s.anchor = a["text-anchor"]
    return s


def _pdf_string(text: str) -> str:
    raw = text.encode("cp1252", errors="replace").decode("latin-1")
    return "(" + raw.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def _paint(c: _Canvas, s: _Style, geometry: str, closed_fill: bool = True) -> None:
    fill = _color(s.fill) if closed_fill else None
    stroke = _color(s.stroke)
    if fill is None and stroke is None:
        return
    c.ops.append("q")
    c.gs(s.opacity * s.fill_opacity, s.opacity * s.stroke_opacity)
    if fill is not None:
        c.ops.append(f"{_f(fill[0])} {_f(fill[1])} {_f(fill[2])} rg")
    if stroke is not None:
        c.ops.append(f"{_f(stroke[0])} {_f(stroke[1])} {_f(stroke[2])} RG {_f(s.stroke_width)} w")
        if s.dash:
            parts = [_f(_num(p)) for p in re.split(r"[\s,]+", s.dash.strip()) if p]
            c.ops.append(f"[{' '.join(parts)}] 0 d")
    c.ops.append(geometry)
    star = "*" if s.evenodd else ""
    c.ops.append(
        ("B" + star)
        if fill is not None and stroke is not None
        else ("f" + star)
        if fill is not None
        else "S"
    )
    c.ops.append("Q")


def _render(el: Element, c: _Canvas, parent: _Style) -> None:
    tag = el.tag.removeprefix(NS)
    if tag in ("title", "desc", "tspan"):
        return
    s = _inherit(el, parent)
    a = el.attrib
    m = _transform(a.get("transform"))
    if m:
        c.ops.append("q")
        c.ops.append(" ".join(_f(v) for v in m) + " cm")
    if tag in ("svg", "g"):
        for child in el:
            _render(child, c, s)
    elif tag == "rect":
        x, y, w, h = (_num(a.get(k)) for k in ("x", "y", "width", "height"))
        if w > 0 and h > 0:
            _paint(c, s, f"{_f(x)} {_f(y)} {_f(w)} {_f(h)} re")
    elif tag == "line":
        x1, y1, x2, y2 = (_num(a.get(k)) for k in ("x1", "y1", "x2", "y2"))
        _paint(c, s, f"{_f(x1)} {_f(y1)} m {_f(x2)} {_f(y2)} l", closed_fill=False)
    elif tag in ("polygon", "polyline"):
        nums = [float(v) for v in re.split(r"[\s,]+", a.get("points", "").strip()) if v]
        if len(nums) >= 4:
            pts = list(zip(nums[0::2], nums[1::2], strict=False))
            geo = f"{_f(pts[0][0])} {_f(pts[0][1])} m " + " ".join(
                f"{_f(px)} {_f(py)} l" for px, py in pts[1:]
            )
            _paint(
                c,
                s,
                geo + (" h" if tag == "polygon" else ""),
                closed_fill=tag == "polygon" or s.fill not in (None, "none"),
            )
    elif tag == "circle":
        r = _num(a.get("r"))
        if r > 0:
            _paint(c, s, _ellipse(_num(a.get("cx")), _num(a.get("cy")), r, r))
    elif tag == "ellipse":
        rx, ry = _num(a.get("rx")), _num(a.get("ry"))
        if rx > 0 and ry > 0:
            _paint(c, s, _ellipse(_num(a.get("cx")), _num(a.get("cy")), rx, ry))
    elif tag == "path":
        geo = _path_ops(a.get("d", ""))
        if geo:
            _paint(c, s, geo)
    elif tag == "text":
        text = "".join(el.itertext()).strip()
        fill = _color(s.fill)
        if text and fill is not None:
            x, y, size = _num(a.get("x")), _num(a.get("y")), s.font_size
            width = len(text) * size * (0.56 if s.bold else 0.52)  # Helvetica average advance
            if s.anchor == "middle":
                x -= width / 2
            elif s.anchor == "end":
                x -= width
            c.ops.append("q")
            c.gs(s.opacity * s.fill_opacity, 1)
            c.ops.append(f"{_f(fill[0])} {_f(fill[1])} {_f(fill[2])} rg")
            # y axis is flipped for the drawing: flip glyphs back so text reads upright.
            c.ops.append(
                f"BT /{'F2' if s.bold else 'F1'} {_f(size)} Tf 1 0 0 -1 {_f(x)} {_f(y)} Tm {_pdf_string(text)} Tj ET"
            )
            c.ops.append("Q")
    else:
        raise UnsupportedDrawing(f"element {tag}")
    if m:
        c.ops.append("Q")


# ---------------------------------------------------------------------------- document
def _page_for(w: float, h: float) -> tuple[float, float]:
    pw, ph = A3
    return (ph, pw) if w >= h else (pw, ph)


def _frame(
    meta: PdfMeta, page: tuple[float, float], w: float, h: float
) -> tuple[list[str], float, float, float]:
    """Header/footer operators and the placement (scale, x, y_top) of the drawing."""
    pw, ph = page
    ops = [
        "q 0.059 0.165 0.137 rg",
        f"{_f(MARGIN)} {_f(ph - MARGIN - 4)} 120 4 re f Q",
        f"BT /F2 18 Tf 0.059 0.165 0.137 rg {_f(MARGIN)} {_f(ph - MARGIN - 26)} Td (MESSAJ CONSTRUCTION) Tj ET",
        f"BT /F2 12 Tf 0.141 0.188 0.180 rg {_f(MARGIN + 92)} {_f(ph - MARGIN - 26)} Td {_pdf_string(meta.title)} Tj ET",
    ]
    lines = meta.lines[:5] if meta.presentation_notice else meta.lines[:2]
    for k, line in enumerate(lines):
        ops.append(
            f"BT /F1 9 Tf 0.35 0.4 0.39 rg {_f(MARGIN)} {_f(ph - MARGIN - 42 - 11 * k)} Td {_pdf_string(line)} Tj ET"
        )
    notes = []
    if meta.illustrative:
        notes.append(
            "ILUSTRIM STAGING - jo vizatim i verifikuar / STAGING ILLUSTRATION - not a verified drawing"
        )
    notes.append(meta.presentation_notice or "Pa shkalle te verifikuar / No verified scale")
    if meta.internal:
        notes.append("Dokument i brendshem / Internal - authorized staff only")
    ops.append(
        f"BT /F1 8 Tf 0.71 0.40 0.23 rg {_f(MARGIN)} {_f(MARGIN + 10)} Td {_pdf_string(' · '.join(notes))} Tj ET"
    )
    ops.append(
        f"BT /F1 8 Tf 0.35 0.4 0.39 rg {_f(MARGIN)} {_f(MARGIN)} Td {_pdf_string(meta.footer)} Tj ET"
    )
    header = max(HEADER, 49 + 11 * len(lines)) if meta.presentation_notice else HEADER
    aw, ah = pw - 2 * MARGIN, ph - 2 * MARGIN - header - FOOTER
    scale = min(aw / w, ah / h)
    x = MARGIN + (aw - w * scale) / 2
    top = ph - MARGIN - header - (ah - h * scale) / 2
    return ops, scale, x, top


def _document(
    page: tuple[float, float],
    content: bytes,
    alphas: dict[str, tuple[float, float]],
    meta: PdfMeta,
    image: tuple[bytes, int, int] | None = None,
) -> bytes:
    objs: list[bytes] = []

    def add(body: bytes) -> int:
        objs.append(body)
        return len(objs)

    catalog = add(b"")  # placeholders filled below
    pages = add(b"")
    f1 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    f2 = add(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    )
    gs = {
        k: add(f"<< /Type /ExtGState /ca {_f(fa)} /CA {_f(sa)} >>".encode())
        for k, (fa, sa) in alphas.items()
    }
    xobj = ""
    if image:
        data, iw, ih = image
        im = add(
            f"<< /Type /XObject /Subtype /Image /Width {iw} /Height {ih} /ColorSpace /DeviceRGB "
            f"/BitsPerComponent 8 /Filter /DCTDecode /Length {len(data)} >>\nstream\n".encode()
            + data
            + b"\nendstream"
        )
        xobj = f"/XObject << /Im1 {im} 0 R >>"
    packed = zlib.compress(content)
    stream = add(
        f"<< /Length {len(packed)} /Filter /FlateDecode >>\nstream\n".encode()
        + packed
        + b"\nendstream"
    )
    gsd = " ".join(f"/{k} {v} 0 R" for k, v in gs.items())
    res = f"<< /Font << /F1 {f1} 0 R /F2 {f2} 0 R >> /ExtGState << {gsd} >> {xobj} >>"
    page_obj = add(
        f"<< /Type /Page /Parent {pages} 0 R /MediaBox [0 0 {_f(page[0])} {_f(page[1])}] "
        f"/Resources {res} /Contents {stream} 0 R >>".encode()
    )
    objs[catalog - 1] = f"<< /Type /Catalog /Pages {pages} 0 R >>".encode()
    objs[pages - 1] = f"<< /Type /Pages /Kids [{page_obj} 0 R] /Count 1 >>".encode()
    creation = (
        f" /CreationDate ({meta.created_at.astimezone(UTC):D:%Y%m%d%H%M%SZ})"
        if meta.created_at
        else ""
    )
    info = add(
        f"<< /Title {_pdf_string('MESSAJ CONSTRUCTION - ' + meta.title)} /Producer (MESSAJ CONSTRUCTION) /Creator (MESSAJ CONSTRUCTION)"
        f"{creation} >>".encode()
    )
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for n, body in enumerate(objs, start=1):
        offsets.append(out.tell())
        out.write(f"{n} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objs) + 1} /Root {catalog} 0 R /Info {info} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return out.getvalue()


def svg_to_pdf(svg: bytes, meta: PdfMeta) -> bytes:
    """Vector PDF of a sanitized SVG drawing (proportions preserved, nothing added inside)."""
    root = fromstring(svg, forbid_dtd=True)
    if root.tag != NS + "svg" or "viewBox" not in root.attrib:
        raise UnsupportedDrawing("svg root")
    vx, vy, vw, vh = (float(v) for v in re.split(r"[\s,]+", root.attrib["viewBox"].strip()))
    page = _page_for(vw, vh)
    ops, scale, x, top = _frame(meta, page, vw, vh)
    canvas = _Canvas()
    # Map viewBox (y down) into the drawing area (y up).
    canvas.ops.append(
        f"q {_f(scale)} 0 0 {_f(-scale)} {_f(x - vx * scale)} {_f(top + vy * scale)} cm"
    )
    canvas.ops.append(f"{_f(vx)} {_f(vy)} {_f(vw)} {_f(vh)} re W n")  # clip to the viewBox
    for child in root:
        _render(child, canvas, _Style())
    canvas.ops.append("Q")
    content = "\n".join(ops + canvas.ops).encode("latin-1")
    return _document(page, content, canvas.alphas, meta)


def svg_drawing_pdf(svg: bytes) -> bytes:
    """The bare drawing as a one-page PDF (page = viewBox, no header/frame), for analysis."""
    root = fromstring(svg, forbid_dtd=True)
    if root.tag != NS + "svg" or "viewBox" not in root.attrib:
        raise UnsupportedDrawing("svg root")
    vx, vy, vw, vh = (float(v) for v in re.split(r"[\s,]+", root.attrib["viewBox"].strip()))
    scale = min(1.0, 14000 / max(vw, vh))  # PDF pages stay below 14 400 pt
    canvas = _Canvas()
    canvas.ops.append(
        f"q {_f(scale)} 0 0 {_f(-scale)} {_f(-vx * scale)} {_f((vy + vh) * scale)} cm"
    )
    canvas.ops.append(f"{_f(vx)} {_f(vy)} {_f(vw)} {_f(vh)} re W n")
    for child in root:
        _render(child, canvas, _Style())
    canvas.ops.append("Q")
    meta = PdfMeta(title="drawing", lines=[], footer="")
    return _document(
        (vw * scale, vh * scale), "\n".join(canvas.ops).encode("latin-1"), canvas.alphas, meta
    )


def summary_pdf(meta: PdfMeta) -> bytes:
    """Apartment presentation when no eligible drawing can be included."""
    ops, _, _, _ = _frame(meta, A3, 1, 1)
    return _document(A3, "\n".join(ops).encode("latin-1"), {}, meta)


def raster_to_pdf(data: bytes, meta: PdfMeta) -> bytes:
    """PDF with the raster drawing embedded at its native aspect ratio (JPEG, quality 92)."""
    with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        buf = io.BytesIO()
        rgb.save(buf, "JPEG", quality=92)
    page = _page_for(w, h)
    ops, scale, x, top = _frame(meta, page, w, h)
    ops.append(f"q {_f(w * scale)} 0 0 {_f(h * scale)} {_f(x)} {_f(top - h * scale)} cm /Im1 Do Q")
    return _document(page, "\n".join(ops).encode("latin-1"), {}, meta, (buf.getvalue(), w, h))


def to_pdf(data: bytes, content_type: str, meta: PdfMeta) -> bytes:
    if content_type == "application/pdf":
        return data  # an approved original PDF is served as is
    if content_type == "image/svg+xml":
        return svg_to_pdf(data, meta)
    if content_type in ("image/png", "image/jpeg", "image/webp"):
        return raster_to_pdf(data, meta)
    raise UnsupportedDrawing(content_type)


def page_count(data: bytes) -> int | None:
    """Pages of a PDF (best effort, for metadata only)."""
    n = len(re.findall(rb"/Type\s*/Page(?!s)", data))
    return n or None


__all__ = [
    "PdfMeta",
    "UnsupportedDrawing",
    "page_count",
    "raster_to_pdf",
    "summary_pdf",
    "svg_to_pdf",
    "to_pdf",
]
