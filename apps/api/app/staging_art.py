# Drawing code: coordinate-heavy SVG strings and conventional W/H/X0/Y0 geometry names.
# ruff: noqa: E501, N806
"""Deterministic STAGING illustrations: facades, floor plans, unit plans and gallery images.

Development/staging only (used by ``app.seed``). Every drawing is plainly labelled as a
fictional illustration and carries no dimensions: these are not architectural measurements
and never replace the architect's published assets. The polygons returned with a facade or
a floor plan are computed from the very same geometry that is drawn, normalised to 0..1, so
they stay aligned with the image at any size.

Only the SVG vocabulary accepted by the upload sanitizer is used (no scripts, no URLs, no
gradients/filters), so the seeded files go through exactly the same validation as uploads.
"""

from __future__ import annotations

from dataclasses import dataclass
from xml.sax.saxutils import escape

Point = tuple[float, float]

LABEL_SQ = "ILUSTRIM STAGING · JO I VERIFIKUAR"
LABEL_EN = "STAGING ILLUSTRATION · NOT VERIFIED"


@dataclass(frozen=True)
class Palette:
    sky: str
    ground: str
    wall: str
    side: str
    glass: str
    trim: str
    accent: str
    plant: str
    paper: str = "#fbfaf7"
    ink: str = "#24302e"


PALETTES: dict[str, Palette] = {
    "OBR": Palette(
        "#dfe8ec", "#cfc6b4", "#ecdfcb", "#c9b79c", "#58798a", "#7d6249", "#b5653a", "#4f7a52"
    ),
    "GPK": Palette(
        "#e3efe9", "#b7c8a3", "#f1f2ec", "#d0d5c7", "#46707a", "#2f5d4b", "#2f7d5b", "#3d7046"
    ),
    "CTG": Palette(
        "#dcebf5", "#e3d9c3", "#f7f7f4", "#d6dbe0", "#3f6f93", "#5d7487", "#2b6c9e", "#5b8a5a"
    ),
}
DEFAULT_PALETTE = PALETTES["OBR"]


def palette(code: str) -> Palette:
    return PALETTES.get(code, DEFAULT_PALETTE)


@dataclass(frozen=True)
class UnitSpec:
    key: str  # polygon key (the unit id)
    code: str
    typology: str | None
    unit_type: str
    entrance: str | None


def _f(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _pts(points: list[Point]) -> str:
    return " ".join(f"{_f(x)},{_f(y)}" for x, y in points)


def _norm(points: list[Point], w: float, h: float) -> list[list[float]]:
    return [[round(x / w, 5), round(y / h, 5)] for x, y in points]


def _rect(x: float, y: float, w: float, h: float, fill: str, **extra: str | float) -> str:
    attrs = "".join(f' {k.replace("_", "-")}="{v}"' for k, v in extra.items())
    return f'<rect x="{_f(x)}" y="{_f(y)}" width="{_f(w)}" height="{_f(h)}" fill="{fill}"{attrs}/>'


def _text(
    x: float, y: float, s: str, size: float, fill: str, anchor: str = "middle", weight: str = "400"
) -> str:
    return (
        f'<text x="{_f(x)}" y="{_f(y)}" font-size="{_f(size)}" fill="{fill}" '
        f'font-family="Inter, Arial, sans-serif" font-weight="{weight}" '
        f'text-anchor="{anchor}">{escape(s)}</text>'
    )


def _svg(w: int, h: int, body: list[str], title: str) -> bytes:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">'
        f"<title>{escape(title)}</title>" + "".join(body) + "</svg>"
    ).encode()


def _badge(w: float, h: float, ink: str = "#ffffff", bg: str = "#000000") -> list[str]:
    return [
        _rect(16, h - 46, 600, 30, bg, opacity="0.55", rx="6"),
        _text(28, h - 26, f"{LABEL_SQ} — {LABEL_EN}", 11, ink, "start", "600"),
    ]


# ---------------------------------------------------------------------------- facade
def facade(
    levels: list[int], pal: Palette, *, width: float = 520, mirror: bool = False, dusk: bool = False
) -> tuple[bytes, dict[int, list[list[float]]], int, int]:
    """Building elevation with a receding side face. Returns (svg, {level: polygon}, w, h).

    Only levels >= 0 are visible on a facade; each polygon covers the whole floor band
    (front and side face), i.e. a hexagon, not a rectangular strip.
    """
    W, H = 1200, 900
    ground = 790.0
    rows = sorted(lv for lv in set(levels) if lv >= 0)
    base = 0 not in rows  # unmapped lobby band when the ground floor holds no inventory
    n = len(rows) + (1 if base else 0)
    fh = min(92.0, 600.0 / max(n, 1))
    x0 = (W - width - 180) / 2
    x1 = x0 + width
    dx, dy = 180.0, 62.0

    def mx(x: float) -> float:
        return W - x if mirror else x

    def poly(points: list[Point]) -> list[Point]:
        return [(mx(x), y) for x, y in points]

    sky = "#3a4160" if dusk else pal.sky
    lit = "#f2c879"
    body: list[str] = [
        _rect(0, 0, W, H, sky),
        _rect(0, ground - 150, W, 150, "#ffffff", opacity="0.10" if dusk else "0.35"),
        f'<path d="M0 {_f(ground - 40)} Q 220 {_f(ground - 140)} 470 {_f(ground - 70)} T 1200 {_f(ground - 90)} V {_f(ground)} H 0 Z" fill="{pal.plant}" opacity="0.25"/>',
        _rect(0, ground, W, H - ground, pal.ground),
        _rect(0, ground + 18, W, 22, "#ffffff", opacity="0.35"),
    ]
    if not dusk:
        body.append(f'<circle cx="{_f(mx(1040))}" cy="120" r="46" fill="#fff6d8" opacity="0.8"/>')
    polygons: dict[int, list[list[float]]] = {}
    bands: list[int | None] = ([None] if base else []) + rows
    for i, level in enumerate(bands):
        yb = ground - i * fh
        yt = yb - fh
        front = [(x0, yb), (x1, yb), (x1, yt), (x0, yt)]
        side = [(x1, yb), (x1 + dx, yb - dy), (x1 + dx, yt - dy), (x1, yt)]
        body.append(f'<polygon points="{_pts(poly(front))}" fill="{pal.wall}"/>')
        body.append(f'<polygon points="{_pts(poly(side))}" fill="{pal.side}"/>')
        ground_floor = level in (None, 0)
        if ground_floor:
            for k in range(5):
                gx = x0 + 18 + k * (width - 36) / 5
                body.append(
                    _rect(
                        mx(gx + (width - 36) / 5 - 8) if mirror else gx,
                        yt + fh * 0.18,
                        (width - 36) / 5 - 8,
                        fh * 0.72,
                        lit if dusk else pal.glass,
                        opacity="0.85",
                    )
                )
            body.append(
                _rect(
                    mx(x0 + width / 2 + 60) if mirror else x0 + width / 2 - 60,
                    yt + fh * 0.08,
                    120,
                    8,
                    pal.trim,
                )
            )
        else:
            k = 6
            ww = width / k * 0.56
            for j in range(k):
                wx = x0 + (j + 0.22) * width / k
                glow = dusk and (j * 7 + i * 3) % 5 < 3
                body.append(
                    _rect(
                        mx(wx + ww) if mirror else wx,
                        yt + fh * 0.16,
                        ww,
                        fh * 0.6,
                        lit if glow else pal.glass,
                        opacity="0.9",
                    )
                )
            # balcony slab + translucent railing
            body.append(_rect(mx(x1 + 8) if mirror else x0 - 8, yb - 7, width + 16, 7, pal.trim))
            body.append(
                _rect(
                    mx(x1 + 4) if mirror else x0 - 4,
                    yb - fh * 0.34,
                    width + 8,
                    fh * 0.27,
                    "#ffffff",
                    opacity="0.28",
                )
            )
            for j in range(3):
                sx = x1 + dx * (0.14 + 0.3 * j)
                sw = dx * 0.18
                win = [
                    (sx, yt + fh * 0.2 - dy * (sx - x1) / dx),
                    (sx + sw, yt + fh * 0.2 - dy * (sx + sw - x1) / dx),
                    (sx + sw, yt + fh * 0.76 - dy * (sx + sw - x1) / dx),
                    (sx, yt + fh * 0.76 - dy * (sx - x1) / dx),
                ]
                body.append(
                    f'<polygon points="{_pts(poly(win))}" fill="{lit if dusk and j == 1 else pal.glass}" opacity="0.8"/>'
                )
        body.append(
            f'<line x1="{_f(mx(x0))}" y1="{_f(yt)}" x2="{_f(mx(x1))}" y2="{_f(yt)}" stroke="{pal.trim}" stroke-width="2.5"/>'
        )
        if level is not None:
            hexagon = [
                (x0, yb),
                (x1, yb),
                (x1 + dx, yb - dy),
                (x1 + dx, yt - dy),
                (x1, yt),
                (x0, yt),
            ]
            polygons[level] = _norm(poly(hexagon), W, H)
    top = ground - len(bands) * fh
    body.append(
        f'<polygon points="{_pts(poly([(x0 - 6, top), (x1 + 6, top), (x1 + 6, top - 16), (x0 - 6, top - 16)]))}" fill="{pal.trim}"/>'
    )
    body.append(
        f'<polygon points="{_pts(poly([(x1 + 6, top), (x1 + dx, top - dy), (x1 + dx, top - dy - 16), (x1 + 6, top - 16)]))}" fill="{pal.trim}" opacity="0.8"/>'
    )
    for tx in (x0 - 90, x1 + dx + 70, x0 - 40):
        body.append(
            f'<ellipse cx="{_f(mx(tx))}" cy="{_f(ground + 6)}" rx="46" ry="9" fill="#000000" opacity="0.12"/>'
        )
        body.append(_rect(mx(tx) - 4, ground - 70, 8, 72, pal.trim))
        body.append(
            f'<circle cx="{_f(mx(tx))}" cy="{_f(ground - 92)}" r="44" fill="{pal.plant}" opacity="0.92"/>'
        )
    body += _badge(W, H)
    return _svg(W, H, body, f"{LABEL_EN} — facade"), polygons, W, H


# ---------------------------------------------------------------------------- rooms
def _beds(typology: str | None) -> int:
    try:
        return max(0, min(4, int((typology or "1+1").split("+")[0])))
    except ValueError:
        return 1


def _rooms(
    x: float,
    y: float,
    w: float,
    h: float,
    outer: str,
    u: UnitSpec,
    pal: Palette,
    scale: float = 1.0,
) -> list[str]:
    """Residential unit interior: balcony on the outer side, rooms, walls, doors, windows."""
    out: list[str] = [_rect(x, y, w, h, pal.paper)]
    bd = h * 0.15
    iy, ih = (y + bd, h - bd) if outer == "top" else (y, h - bd)
    by = y if outer == "top" else y + h - bd
    out.append(_rect(x, by, w, bd, pal.side, opacity="0.55"))
    edge = by if outer == "top" else by + bd
    out.append(
        f'<line x1="{_f(x + 4)}" y1="{_f(edge)}" x2="{_f(x + w - 4)}" y2="{_f(edge)}" stroke="{pal.trim}" stroke-width="2" stroke-dasharray="5 4"/>'
    )
    beds = _beds(u.typology)
    outer_cells = [("living", 2.2)] + [("bed", 1.0)] * min(beds, 2)
    inner_cells = [("kitchen", 1.1), ("bath", 0.7), ("hall", 0.8)] + [("bed", 1.0)] * max(
        beds - 2, 0
    )
    if beds >= 3:
        inner_cells.append(("bath", 0.6))
    names = {
        "living": "Ndenja · Living",
        "bed": "Dhomë · Bed",
        "kitchen": "Kuzhina · Kitchen",
        "bath": "Banjo · Bath",
        "hall": "Hyrja · Hall",
    }
    orow_h = ih * 0.55
    oy = iy if outer == "top" else iy + ih - orow_h
    ny = iy + orow_h if outer == "top" else iy
    nrow_h = ih - orow_h
    fs = max(7.0, min(11.0 * scale, w / 14))
    for cells, ry, rh, is_outer in (
        (outer_cells, oy, orow_h, True),
        (inner_cells, ny, nrow_h, False),
    ):
        total = sum(c[1] for c in cells)
        cx = x
        for name, weight in cells:
            cw = w * weight / total
            out.append(
                _rect(
                    cx,
                    ry,
                    cw,
                    rh,
                    "#ffffff" if name != "bath" else "#eef3f4",
                    stroke=pal.ink,
                    stroke_width=_f(1.6 * scale),
                )
            )
            if is_outer:  # window towards the balcony
                wy = ry if outer == "top" else ry + rh
                out.append(
                    _rect(
                        cx + cw * 0.22,
                        wy - 3 * scale,
                        cw * 0.56,
                        6 * scale,
                        "#ffffff",
                        stroke=pal.glass,
                        stroke_width=_f(1.2 * scale),
                    )
                )
                out.append(
                    f'<line x1="{_f(cx + cw * 0.22)}" y1="{_f(wy)}" x2="{_f(cx + cw * 0.78)}" y2="{_f(wy)}" stroke="{pal.glass}" stroke-width="{_f(scale)}"/>'
                )
            if name == "living":
                out.append(
                    _text(
                        cx + cw / 2,
                        ry + rh / 2 - 2 * scale,
                        u.code,
                        15 * scale,
                        pal.ink,
                        weight="700",
                    )
                )
                if u.typology:
                    out.append(
                        _text(
                            cx + cw / 2, ry + rh / 2 + 14 * scale, u.typology, 11 * scale, pal.ink
                        )
                    )
            elif cw > 46 * scale and rh > 30 * scale:
                out.append(
                    _text(cx + cw / 2, ry + rh / 2 + 3, names[name].split(" · ")[0], fs, "#5b6664")
                )
            # interior door between the rows
            dyr = ny if outer == "top" else ny + nrow_h
            if not is_outer and name in ("bed", "bath", "kitchen") and cw > 26 * scale:
                r = min(14 * scale, cw * 0.35)
                sgn = 1 if outer == "top" else -1
                out.append(
                    f'<path d="M{_f(cx + 6)} {_f(dyr)} h{_f(r)} A{_f(r)} {_f(r)} 0 0 {1 if sgn > 0 else 0} {_f(cx + 6)} {_f(dyr + sgn * r)} Z" fill="#ffffff" stroke="{pal.ink}" stroke-width="{_f(0.8 * scale)}"/>'
                )
            if name == "hall":  # entrance door on the corridor side
                dy_ = ry + rh if outer == "top" else ry
                r = min(20 * scale, cw * 0.6)
                sgn = -1 if outer == "top" else 1
                out.append(_rect(cx + cw / 2 - r / 2, dy_ - 3, r, 6, "#ffffff"))
                out.append(
                    f'<path d="M{_f(cx + cw / 2 - r / 2)} {_f(dy_)} h{_f(r)} A{_f(r)} {_f(r)} 0 0 {0 if sgn < 0 else 1} {_f(cx + cw / 2 - r / 2)} {_f(dy_ + sgn * r)} Z" fill="none" stroke="{pal.accent}" stroke-width="{_f(1.2 * scale)}"/>'
                )
            cx += cw
    out.append(_rect(x, y, w, h, "none", stroke=pal.ink, stroke_width=_f(4 * scale)))
    return out


def _commercial(
    x: float, y: float, w: float, h: float, u: UnitSpec, pal: Palette, scale: float = 1.0
) -> list[str]:
    out = [_rect(x, y, w, h, pal.paper)]
    for k in range(4):  # glazed shopfront on the street side (bottom)
        gx = x + 10 + k * (w - 20) / 4
        out.append(
            _rect(
                gx + 4,
                y + h - 4,
                (w - 20) / 4 - 8,
                8,
                "#ffffff",
                stroke=pal.glass,
                stroke_width=_f(1.5 * scale),
            )
        )
    out.append(
        _rect(
            x + w - 70 * scale,
            y + 10,
            60 * scale,
            50 * scale,
            "#eef3f4",
            stroke=pal.ink,
            stroke_width=_f(1.5 * scale),
        )
    )
    out.append(_text(x + w - 40 * scale, y + 40 * scale, "WC", 10 * scale, "#5b6664"))
    out.append(_text(x + w / 2, y + h / 2, u.code, 16 * scale, pal.ink, weight="700"))
    out.append(
        _text(
            x + w / 2, y + h / 2 + 18 * scale, "Njësi tregtare · Commercial", 10 * scale, "#5b6664"
        )
    )
    out.append(_rect(x, y, w, h, "none", stroke=pal.ink, stroke_width=_f(4 * scale)))
    return out


def _bay(
    x: float, y: float, w: float, h: float, u: UnitSpec, pal: Palette, scale: float = 1.0
) -> list[str]:
    storage = u.unit_type == "STORAGE"
    return [
        _rect(
            x,
            y,
            w,
            h,
            pal.paper if storage else "#f1f1ee",
            stroke=pal.ink,
            stroke_width=_f(1.6 * scale),
        ),
        _text(
            x + w / 2,
            y + h / 2,
            "S" if storage else "P",
            20 * scale,
            pal.side if not storage else pal.trim,
            weight="700",
        ),
        _text(x + w / 2, y + h / 2 + 18 * scale, u.code, 9 * scale, pal.ink),
    ]


def _core(x: float, y: float, w: float, h: float, pal: Palette) -> list[str]:
    out = [_rect(x, y, w, h, "#e7e9e6", stroke=pal.ink, stroke_width="3")]
    sh = h * 0.58
    for k in range(9):  # stair treads
        ty = y + 8 + k * (sh - 16) / 9
        out.append(
            f'<line x1="{_f(x + 8)}" y1="{_f(ty)}" x2="{_f(x + w - 8)}" y2="{_f(ty)}" stroke="{pal.ink}" stroke-width="1"/>'
        )
    out.append(_text(x + w / 2, y + sh + 4, "Shkallë · Stairs", 9, "#5b6664"))
    ex, ey, ew, eh = x + w * 0.2, y + sh + 14, w * 0.6, h - sh - 24
    out.append(_rect(ex, ey, ew, eh, "#ffffff", stroke=pal.ink, stroke_width="1.5"))
    out.append(
        f'<path d="M{_f(ex)} {_f(ey)} L{_f(ex + ew)} {_f(ey + eh)} M{_f(ex + ew)} {_f(ey)} L{_f(ex)} {_f(ey + eh)}" stroke="{pal.ink}" stroke-width="1"/>'
    )
    out.append(_text(x + w / 2, ey + eh + 12, "Ashensor · Lift", 9, "#5b6664"))
    return out


# ---------------------------------------------------------------------------- floor plans
def floor_plan(
    units: list[UnitSpec], pal: Palette, title: str
) -> tuple[bytes, dict[str, list[list[float]]], int, int]:
    """Illustrative floor plan; every unit is a closed polygon keyed by ``UnitSpec.key``."""
    W, H = 1200, 800
    X0, X1, Y0, Y1 = 60.0, 1140.0, 90.0, 710.0
    body: list[str] = [_rect(0, 0, W, H, "#f7f6f2")]
    body.append(_text(X0, 56, title, 22, pal.ink, "start", "700"))
    body.append(_text(X1, 56, f"{LABEL_SQ} · pa shkallë", 12, pal.accent, "end", "600"))
    body.append(_text(X1, 74, f"{LABEL_EN} · not to scale", 12, pal.accent, "end", "600"))
    body.append(_rect(X0 - 8, Y0 - 8, X1 - X0 + 16, Y1 - Y0 + 16, "#e2e0d8", rx="4"))
    polys: dict[str, list[list[float]]] = {}
    units = sorted(units, key=lambda u: u.code)

    def place(u: UnitSpec, x: float, y: float, w: float, h: float, drawing: list[str]) -> None:
        body.extend(drawing)
        polys[u.key] = _norm([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], W, H)

    if units and all(u.unit_type in ("PARKING", "STORAGE") for u in units):
        aisle_t, aisle_b = 340.0, 460.0
        body.append(_rect(X0, aisle_t, X1 - X0, aisle_b - aisle_t, "#d9dad5"))
        for k in range(4):
            ax = X0 + 160 + k * 230
            body.append(
                f'<polygon points="{_pts([(ax, 392), (ax + 40, 400), (ax, 408)])}" fill="#ffffff"/>'
            )
        body.append(
            _rect(
                X1 - 150,
                aisle_t + 10,
                140,
                aisle_b - aisle_t - 20,
                "#c9cbc5",
                stroke=pal.ink,
                stroke_width="1.5",
            )
        )
        for k in range(6):
            body.append(
                f'<line x1="{_f(X1 - 150 + k * 24)}" y1="{_f(aisle_t + 10)}" x2="{_f(X1 - 140 + k * 24)}" y2="{_f(aisle_b - 10)}" stroke="{pal.ink}" stroke-width="0.8"/>'
            )
        body.append(_text(X1 - 80, aisle_b + 22, "Rampa · Ramp", 11, "#5b6664"))
        body += _core(X0 + 10, aisle_t + 6, 110, aisle_b - aisle_t - 12, pal)
        top = (len(units) + 1) // 2
        rows = [(units[:top], Y0, aisle_t - 20), (units[top:], aisle_b + 20, Y1)]
        for row, ry0, ry1 in rows:
            if not row:
                continue
            bw = (X1 - X0) / len(row)
            for k, u in enumerate(row):
                bx = X0 + k * bw
                place(
                    u, bx + 3, ry0, bw - 6, ry1 - ry0, _bay(bx + 3, ry0, bw - 6, ry1 - ry0, u, pal)
                )
    elif units and all(u.unit_type == "COMMERCIAL" for u in units):
        core_w = 130.0
        body += _core(X1 - core_w, 160, core_w, 480, pal)
        uw = (X1 - X0 - core_w - 10) / len(units)
        for k, u in enumerate(units):
            ux = X0 + k * uw
            place(u, ux, 160, uw - 4, 480, _commercial(ux, 160, uw - 4, 480, u, pal))
        body.append(_rect(X0, 670, X1 - X0, 30, "#d9dad5"))
        body.append(_text((X0 + X1) / 2, 690, "Rruga · Street", 12, "#5b6664"))
    else:
        corridor_t, corridor_b = 372.0, 428.0
        body.append(_rect(X0, corridor_t, X1 - X0, corridor_b - corridor_t, "#ecebe5"))
        groups: dict[str, list[UnitSpec]] = {}
        for u in units:
            groups.setdefault(u.entrance or "", []).append(u)
        sx = X0
        total = max(len(units), 1)
        for ent, group in groups.items():
            sw = (X1 - X0) * len(group) / total
            core_w = min(120.0, sw * 0.24)
            top_n = (len(group) + 1) // 2
            upper, bottom = group[:top_n], group[top_n:]
            core_x = sx + sw / 2 - core_w / 2
            body += _core(core_x, Y0, core_w, corridor_t - Y0, pal)
            left = upper[: (len(upper) + 1) // 2]
            right = upper[len(left) :]
            for seg, a, b in ((left, sx, core_x), (right, core_x + core_w, sx + sw)):
                if not seg:
                    continue
                uw = (b - a) / len(seg)
                for k, u in enumerate(seg):
                    ux = a + k * uw
                    place(
                        u,
                        ux,
                        Y0,
                        uw,
                        corridor_t - Y0,
                        _rooms(ux, Y0, uw, corridor_t - Y0, "top", u, pal),
                    )
            if bottom:
                uw = sw / len(bottom)
                for k, u in enumerate(bottom):
                    ux = sx + k * uw
                    place(
                        u,
                        ux,
                        corridor_b,
                        uw,
                        Y1 - corridor_b,
                        _rooms(ux, corridor_b, uw, Y1 - corridor_b, "bottom", u, pal),
                    )
            label = f"Hyrja {ent} · Entrance {ent}" if ent else "Korridor · Corridor"
            body.append(_text(sx + sw / 2, corridor_t + 33, label, 12, "#5b6664", weight="600"))
            sx += sw
    return _svg(W, H, body, title), polys, W, H


def unit_plan(u: UnitSpec, pal: Palette, title: str) -> bytes:
    W, H = 900, 640
    body: list[str] = [_rect(0, 0, W, H, "#f7f6f2")]
    body.append(_text(60, 58, title, 22, pal.ink, "start", "700"))
    body.append(_text(840, 50, f"{LABEL_SQ} · pa shkallë", 11, pal.accent, "end", "600"))
    body.append(_text(840, 68, f"{LABEL_EN} · not to scale", 11, pal.accent, "end", "600"))
    if u.unit_type in ("PARKING", "STORAGE"):
        body += _bay(300, 150, 300, 400, u, pal, 2.0)
    elif u.unit_type == "COMMERCIAL":
        body += _commercial(80, 110, 740, 460, u, pal, 1.6)
    else:
        body += _rooms(80, 100, 740, 470, "top", u, pal, 1.7)
    body.append(
        _text(
            W / 2,
            H - 22,
            "Plani i njësisë është ilustrues · Unit plan is illustrative",
            11,
            "#5b6664",
        )
    )
    return _svg(W, H, body, title)


# ---------------------------------------------------------------------------- gallery
def gallery(kind: str, pal: Palette, levels: list[int], variant: int) -> tuple[bytes, int, int]:
    """Project-specific gallery illustrations: dusk exterior, courtyard, interior."""
    if kind == "exterior":
        svg, _p, w, h = facade(levels, pal, width=440 + 40 * variant, mirror=True, dusk=True)
        return svg, w, h
    W, H = 1200, 800
    body: list[str] = []
    if kind == "courtyard":
        body += [_rect(0, 0, W, H, pal.sky), _rect(0, 330, W, H - 330, pal.ground)]
        for k in range(5):  # surrounding buildings
            bx = 40 + k * 240 + 30 * (variant % 2)
            bh = 150 + ((k * 37 + variant * 23) % 90)
            body.append(_rect(bx, 330 - bh, 200, bh, pal.wall if k % 2 else pal.side))
            for r in range(int(bh // 40)):
                body.append(
                    _rect(bx + 20, 330 - bh + 14 + r * 40, 160, 16, pal.glass, opacity="0.7")
                )
        body.append(
            f'<polygon points="{_pts([(520, 330), (680, 330), (900, H), (300, H)])}" fill="#ffffff" opacity="0.55"/>'
        )
        if variant % 3 == 2:  # pool for the coastal project
            body.append(
                f'<polygon points="{_pts([(760, 430), (1060, 430), (1150, 600), (820, 600)])}" fill="{pal.glass}" opacity="0.65"/>'
            )
        for k in range(9):
            tx = 80 + k * 135 + (variant * 17) % 40
            ty = 420 + (k % 3) * 110
            r = 24 + (k % 3) * 16
            body.append(
                f'<ellipse cx="{_f(tx)}" cy="{_f(ty + r)}" rx="{_f(r)}" ry="{_f(r / 4)}" fill="#000000" opacity="0.12"/>'
            )
            body.append(f'<circle cx="{_f(tx)}" cy="{_f(ty)}" r="{_f(r)}" fill="{pal.plant}"/>')
        for k in range(3):
            body.append(_rect(380 + k * 170, 560 + k * 40, 70, 12, pal.trim, rx="3"))
    else:  # interior
        body += [
            _rect(0, 0, W, H, "#efe9df"),
            f'<polygon points="{_pts([(0, 560), (W, 560), (W, H), (0, H)])}" fill="{pal.side}"/>',
        ]
        body.append(_rect(380, 120, 700, 360, pal.sky))
        for k in range(6):  # skyline / sea outside the window
            body.append(
                _rect(
                    400 + k * 110,
                    330 - (k * 31 + variant * 13) % 120,
                    80,
                    150 + (k * 31 + variant * 13) % 120,
                    pal.glass,
                    opacity="0.35",
                )
            )
        body.append(_rect(380, 120, 700, 360, "none", stroke=pal.trim, stroke_width="10"))
        body.append(
            f'<line x1="730" y1="120" x2="730" y2="480" stroke="{pal.trim}" stroke-width="6"/>'
        )
        body.append(
            f'<ellipse cx="560" cy="690" rx="300" ry="60" fill="{pal.accent}" opacity="0.25"/>'
        )
        body.append(_rect(150, 500, 420, 110, pal.accent, rx="18"))
        body.append(_rect(150, 460, 420, 60, pal.accent, rx="18", opacity="0.85"))
        body.append(f'<ellipse cx="700" cy="640" rx="110" ry="26" fill="{pal.trim}"/>')
        body.append(_rect(1000, 300, 8, 300, pal.ink))
        body.append('<circle cx="1004" cy="290" r="34" fill="#f6e3b4"/>')
        body.append(f'<circle cx="90" cy="470" r="60" fill="{pal.plant}"/>')
        body.append(_rect(70, 520, 40, 80, pal.trim))
    body += _badge(W, H)
    return _svg(W, H, body, f"{LABEL_EN} — {kind}"), W, H
