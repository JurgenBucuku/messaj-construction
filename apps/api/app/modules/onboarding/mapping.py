# ruff: noqa: E501
"""Bulk architectural asset mapping: suggestions from file names or a mapping manifest.

Suggestions are never applied automatically. Each file comes back with a status
(matched / ambiguous / unmatched / invalid) and the reasons; ambiguous or unmatched files
require an explicit manual choice before upload, and uploads are always drafts.
"""

from __future__ import annotations

import re
import uuid
from pathlib import PurePosixPath
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.catalog import Building, Entrance, Floor, Project, Unit

IMAGE = {".svg", ".png", ".jpg", ".jpeg", ".webp"}
EXT_KIND = {".pdf": "ATTACHMENT", ".dwg": "CAD", ".dxf": "CAD", ".mp4": "VIDEO"}
KINDS = {
    "RENDER",
    "SECTION",
    "GALLERY",
    "FLOOR_PLAN_SVG",
    "UNIT_PLAN",
    "ATTACHMENT",
    "CAD",
    "VIDEO",
}


def _norm(code: str) -> str:
    """Unit codes compared case-insensitively and without hyphens (A-201 == A201)."""
    return code.upper().replace("-", "")


class _Index:
    def __init__(self, db: Session, project: Project) -> None:
        self.buildings = {
            b.code.upper(): b
            for b in db.scalars(select(Building).where(Building.project_id == project.id))
        }
        ids = [b.id for b in self.buildings.values()]
        self.floors = {
            (f.building_id, f.level): f
            for f in db.scalars(select(Floor).where(Floor.building_id.in_(ids)))
        }
        self.entrances = {
            (e.building_id, e.code.upper()): e
            for e in db.scalars(select(Entrance).where(Entrance.building_id.in_(ids)))
        }
        self.units: dict[str, list[Unit]] = {}
        for u in db.scalars(select(Unit).where(Unit.building_id.in_(ids))):
            self.units.setdefault(_norm(u.code), []).append(u)
        self.floor_by_id = {f.id: f for f in self.floors.values()}
        self.building_by_id = {b.id: b for b in self.buildings.values()}


def _result(filename: str) -> dict[str, Any]:
    return {
        "filename": filename,
        "kind": None,
        "building_id": None,
        "building_code": None,
        "entrance": None,
        "floor_id": None,
        "floor_level": None,
        "unit_id": None,
        "unit_code": None,
        "status": "unmatched",
        "reasons": [],
        "candidates": [],
    }


def _resolve(
    ix: _Index,
    r: dict[str, Any],
    building: str | None,
    entrance: str | None,
    floor: int | None,
    unit: str | None,
) -> None:
    if unit:
        found = list(ix.units.get(_norm(unit), []))
        if building:
            found = [
                u
                for u in found
                if ix.building_by_id[u.building_id].code.upper() == building.upper()
            ]
        if len(found) == 1:
            u = found[0]
            f = ix.floor_by_id.get(u.floor_id)
            r.update(
                unit_id=u.id,
                unit_code=u.code,
                building_id=u.building_id,
                building_code=ix.building_by_id[u.building_id].code,
                floor_id=u.floor_id,
                floor_level=f.level if f else None,
            )
            return
        if len(found) > 1:
            r["status"] = "ambiguous"
            r["reasons"].append("several_units")
            r["candidates"] = [
                {
                    "unit_id": u.id,
                    "unit_code": u.code,
                    "building_code": ix.building_by_id[u.building_id].code,
                }
                for u in found
            ]
            return
        r["reasons"].append("unknown_unit")
        return
    if building:
        b = ix.buildings.get(building.upper())
        if b is None:
            r["reasons"].append("unknown_building")
            return
        r.update(building_id=b.id, building_code=b.code)
        if entrance:
            e = ix.entrances.get((b.id, entrance.upper()))
            if e is None:
                # tolerate zero padding: "01" vs "1"
                e = next(
                    (
                        x
                        for (bid, code), x in ix.entrances.items()
                        if bid == b.id and code.lstrip("0") == entrance.upper().lstrip("0")
                    ),
                    None,
                )
            if e is None:
                r["reasons"].append("unknown_entrance")
                return
            r["entrance"] = e.code
        if floor is not None:
            f = ix.floors.get((b.id, floor))
            if f is None:
                r["reasons"].append("unknown_floor")
                return
            r.update(floor_id=f.id, floor_level=f.level)


def _finish(r: dict[str, Any]) -> dict[str, Any]:
    if r["status"] == "ambiguous":
        return r
    needs_floor = r["kind"] in ("FLOOR_PLAN_SVG", "UNIT_PLAN")
    ok = (
        r["kind"] in KINDS
        and r["building_id"]
        and (not needs_floor or r["floor_id"])
        and (r["kind"] != "UNIT_PLAN" or r["unit_id"])
    )
    r["status"] = (
        "matched" if ok and not r["reasons"] else ("invalid" if r["kind"] is None else "unmatched")
    )
    return r


def suggest(db: Session, project: Project, filenames: list[str]) -> list[dict[str, Any]]:
    ix = _Index(db, project)
    patterns = [
        (re.compile(rx, re.I), target) for rx, target in get_settings().asset_filename_patterns
    ]
    out = []
    for raw in filenames[:500]:
        name = PurePosixPath(raw.replace("\\", "/")).name[:200]
        r = _result(name)
        ext = PurePosixPath(name).suffix.lower()
        stem = PurePosixPath(name).stem
        if ext not in IMAGE and ext not in EXT_KIND:
            r["status"] = "invalid"
            r["reasons"].append("unsupported_format")
            out.append(r)
            continue
        for rx, target in patterns:
            m = rx.match(stem)
            if not m:
                continue
            g = m.groupdict()
            floor = int(g["floor"]) if g.get("floor") else None
            if target == "FACADE":
                r["kind"] = "RENDER" if ext in IMAGE else EXT_KIND[ext]
            elif target == "GALLERY":
                r["kind"] = "GALLERY" if ext in IMAGE else EXT_KIND[ext]
            elif target == "FLOOR":
                r["kind"] = "FLOOR_PLAN_SVG" if ext in IMAGE else EXT_KIND[ext]
            else:
                r["kind"] = "UNIT_PLAN" if ext in IMAGE else EXT_KIND[ext]
            _resolve(ix, r, g.get("building"), g.get("entrance"), floor, g.get("unit"))
            break
        else:
            r["kind"] = EXT_KIND.get(ext)
            r["reasons"].append("no_pattern")
        out.append(_finish(r))
    return out


def from_manifest(
    db: Session, project: Project, rows: list[dict[str, str]]
) -> list[dict[str, Any]]:
    ix = _Index(db, project)
    out = []
    for v in rows[:2000]:
        r = _result(PurePosixPath(v.get("filename", "").replace("\\", "/")).name[:200])
        kind = (v.get("kind") or "").upper()
        r["kind"] = kind if kind in KINDS else None
        if r["kind"] is None:
            r["reasons"].append("unknown_kind")
        level = v.get("floor_level", "")
        floor = int(level) if re.fullmatch(r"-?\d+", level or "") else None
        _resolve(
            ix,
            r,
            v.get("building_code") or None,
            v.get("entrance_code") or None,
            floor,
            v.get("unit_code") or None,
        )
        out.append(_finish(r))
    return out


def jsonable(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def conv(x: Any) -> Any:
        if isinstance(x, uuid.UUID):
            return str(x)
        if isinstance(x, list):
            return [conv(i) for i in x]
        if isinstance(x, dict):
            return {k: conv(v) for k, v in x.items()}
        return x

    return [conv(r) for r in rows]
