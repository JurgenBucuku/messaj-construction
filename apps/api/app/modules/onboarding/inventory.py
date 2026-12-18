# ruff: noqa: E501
"""Inventory workbook import: validation (dry run) and transactional, idempotent apply.

Rules
-----
* Natural keys: project code; building code within project; entrance code within building;
  floor level within building; unit code within building. Importing the same workbook twice
  only reports "unchanged" rows, it never duplicates records.
* Decimals are parsed from the exact cell text; more than two decimals is an error (never
  silently rounded). A per-m² price is multiplied by the contractual area (or gross area)
  and rounded half-up to cents, with a warning when rounding changed the value.
* New units may start as AVAILABLE or BLOCKED only. RESERVED / CONTRACTED / SOLD / CLEARING
  need commercial records (customer, agreement, payments) and therefore the separate
  historical-migration workflow: they are rejected here.
* Existing units that are not AVAILABLE/BLOCKED are locked: any change to them is an error.
  Agreements, contracts, payments and statuses of existing units are never touched.
* Nothing is deleted: units missing from the workbook are left as they are.
* New projects are created unpublished (draft) so nothing appears publicly by accident.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import Building, Entrance, Floor, Project, Unit, UnitStatus
from app.modules.catalog import structure
from app.modules.catalog.structure import (
    EDITABLE,
    NEW_UNIT_STATUSES,
    building_name,
    check_existing_unit,
    code_cell,
    floor_label,
    parse_level,
    project_row,
    unit_row,
)
from app.modules.catalog.structure import Issues as Ctx
from app.modules.catalog.structure import dec_str as _s

__all__ = ["EDITABLE", "NEW_UNIT_STATUSES", "SHEETS", "Ctx", "apply", "table", "validate"]

SHEETS: dict[str, list[tuple[str, bool, str]]] = {
    # sheet: [(column, required, description)]
    "Projects": [
        ("project_code", True, "Unique project code, max 16 characters (e.g. NEW1)"),
        ("name_sq", True, "Project name in Albanian"),
        ("name_en", False, "Project name in English (defaults to the Albanian name)"),
        ("city", False, "City"),
        ("address", False, "Public address"),
        ("latitude", False, "Decimal degrees, -90..90"),
        ("longitude", False, "Decimal degrees, -180..180"),
        ("status", False, "PLANNING | IN_SALES | COMPLETED (default PLANNING)"),
    ],
    "Buildings": [
        ("project_code", True, "Project code from the Projects sheet or the ERP"),
        ("building_code", True, "Building code, unique in the project, max 16 characters"),
        ("name_sq", False, "Building name in Albanian"),
        ("name_en", False, "Building name in English"),
    ],
    "Entrances": [
        ("project_code", True, "Project code"),
        ("building_code", True, "Building code"),
        ("entrance_code", True, "Entrance code, unique in the building, max 8 characters"),
    ],
    "Floors": [
        ("project_code", True, "Project code"),
        ("building_code", True, "Building code"),
        ("floor_level", True, "Integer: 0 = ground floor, negative = basement"),
        ("label_sq", False, "Label in Albanian (default 'Kati N')"),
        ("label_en", False, "Label in English (default 'Floor N')"),
    ],
    "Units": [
        ("project_code", True, "Project code"),
        ("building_code", True, "Building code"),
        ("entrance_code", False, "Entrance code (optional; must exist in the building)"),
        ("floor_level", True, "Floor level (must exist in the Floors sheet or the ERP)"),
        ("unit_code", True, "Unique unit code within the building, max 32 characters"),
        ("property_type", True, "APARTMENT | COMMERCIAL | PARKING | GARAGE | STORAGE | OTHER"),
        ("typology", False, "e.g. 1+1, 2+1, 3+1"),
        ("net_area", True, "m², up to 2 decimals"),
        ("gross_area", True, "m², up to 2 decimals"),
        ("contract_area", False, "Contractual/billable m², up to 2 decimals"),
        ("orientation", False, "N | S | E | W | NE | NW | SE | SW"),
        ("currency", False, "ISO code, default EUR"),
        ("pricing_method", False, "PER_M2 | FIXED (empty = no listing price)"),
        ("price_per_m2", False, "Listing price per m² (PER_M2)"),
        ("fixed_price", False, "Fixed listing price (FIXED)"),
        ("status", False, "AVAILABLE | BLOCKED (default AVAILABLE)"),
        ("notes", False, "Internal inventory note"),
    ],
}


def table(rows: list[list[str]], sheet: str) -> list[tuple[int, dict[str, str]]]:
    """Rows of a sheet as dicts keyed by the template column names (header row located by
    the first column name, '#' description rows skipped). Returns (excel row number, data)."""
    first = SHEETS[sheet][0][0]
    header_at = next((i for i, r in enumerate(rows) if r and r[0].strip().lower() == first), None)
    if header_at is None:
        return []
    header = [h.strip().lower() for h in rows[header_at]]
    out = []
    for i, r in enumerate(rows[header_at + 1 :], start=header_at + 2):
        if not r or not any(c.strip() for c in r) or r[0].startswith("#"):
            continue
        out.append(
            (i, {h: (r[k].strip() if k < len(r) else "") for k, h in enumerate(header) if h})
        )
    return out


def validate(
    db: Session, company_id: uuid.UUID, sheets: dict[str, list[list[str]]]
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Dry run. Field rules come from the shared catalog structure service, so a value the
    import rejects is rejected by manual authoring too (ADR 0014)."""
    ctx = Ctx()
    lower = {k.strip().lower(): v for k, v in sheets.items()}
    data = {name: table(lower.get(name.lower(), []), name) for name in SHEETS}
    if not any(data.values()):
        ctx.add("Units", 0, "", "empty")
    for sheet_name, rows in data.items():
        cols = {c for c, _r, _d in SHEETS[sheet_name]}
        for _row, first_row in rows[:1]:
            for unknown in sorted(set(first_row) - cols):
                ctx.add(sheet_name, 0, unknown, "unknown_column", level="warning")

    projects = {
        p.code.upper(): p
        for p in db.scalars(select(Project).where(Project.company_id == company_id))
    }
    plan: dict[str, list[dict[str, Any]]] = {
        k: [] for k in ("projects", "buildings", "entrances", "floors", "units")
    }

    # ---------------------------------------------------------------- projects
    sheet_projects: set[str] = set()
    for row, v in data["Projects"]:
        code, values = project_row(ctx, "Projects", row, v)
        if not code or values is None:
            continue
        if code in sheet_projects:
            ctx.add("Projects", row, "project_code", "duplicate", value=code)
            continue
        sheet_projects.add(code)
        existing = projects.get(code)
        if existing is None:
            action, changes = "create", list(values)
        else:
            current: dict[str, Any] = {
                "name": existing.name,
                "city": existing.city,
                "address": existing.address,
                "latitude": _s(
                    existing.latitude.normalize() if existing.latitude is not None else None
                ),
                "longitude": _s(
                    existing.longitude.normalize() if existing.longitude is not None else None
                ),
                "status": existing.status.value,
            }
            norm = {**values}
            for k in ("latitude", "longitude"):
                if norm[k] is not None:
                    norm[k] = str(Decimal(norm[k]).normalize())
            changes = [k for k in values if norm[k] != current[k] and norm[k] is not None]
            action = "update" if changes else "unchanged"
        plan["projects"].append(
            {"row": row, "code": code, "action": action, "changes": changes, "values": values}
        )

    known_projects = set(projects) | sheet_projects

    # ---------------------------------------------------------------- db hierarchy
    def db_buildings(pcode: str) -> dict[str, Building]:
        p = projects.get(pcode)
        if p is None:
            return {}
        return {
            b.code.upper(): b
            for b in db.scalars(select(Building).where(Building.project_id == p.id))
        }

    cache_b: dict[str, dict[str, Building]] = {}

    def building_of(pcode: str, bcode: str) -> Building | None:
        if pcode not in cache_b:
            cache_b[pcode] = db_buildings(pcode)
        return cache_b[pcode].get(bcode)

    def archived_building(sheet: str, row: int, pcode: str, bcode: str) -> bool:
        b = building_of(pcode, bcode)
        if b is not None and b.is_archived:
            ctx.add(sheet, row, "building_code", "archived", value=f"{pcode}/{bcode}")
            return True
        return False

    sheet_buildings: set[tuple[str, str]] = set()
    for row, v in data["Buildings"]:
        pcode = v.get("project_code", "").upper()
        bcode = code_cell(ctx, "Buildings", row, "building_code", v.get("building_code", ""), 16)
        if not pcode:
            ctx.add("Buildings", row, "project_code", "required")
            continue
        if pcode not in known_projects:
            ctx.add("Buildings", row, "project_code", "unknown_parent", value=pcode)
            continue
        if not bcode:
            continue
        if (pcode, bcode) in sheet_buildings:
            ctx.add("Buildings", row, "building_code", "duplicate", value=bcode)
            continue
        if archived_building("Buildings", row, pcode, bcode):
            continue
        sheet_buildings.add((pcode, bcode))
        name = building_name(bcode, v.get("name_sq") or None, v.get("name_en") or None)
        existing_b = building_of(pcode, bcode)
        action = (
            "create"
            if existing_b is None
            else (
                "unchanged"
                if existing_b.name == name or not (v.get("name_sq") or v.get("name_en"))
                else "update"
            )
        )
        plan["buildings"].append(
            {
                "row": row,
                "project": pcode,
                "code": bcode,
                "action": action,
                "values": {"name": name},
            }
        )

    def building_known(pcode: str, bcode: str) -> bool:
        return (pcode, bcode) in sheet_buildings or building_of(pcode, bcode) is not None

    def db_entrances(b: Building | None) -> dict[str, bool]:
        """Entrance code -> archived."""
        return (
            {}
            if b is None
            else {
                code.upper(): archived
                for code, archived in db.execute(
                    select(Entrance.code, Entrance.is_archived).where(Entrance.building_id == b.id)
                )
            }
        )

    sheet_entrances: set[tuple[str, str, str]] = set()
    for row, v in data["Entrances"]:
        pcode, bcode = v.get("project_code", "").upper(), v.get("building_code", "").upper()
        ecode = code_cell(ctx, "Entrances", row, "entrance_code", v.get("entrance_code", ""), 8)
        if not building_known(pcode, bcode):
            ctx.add("Entrances", row, "building_code", "unknown_parent", value=f"{pcode}/{bcode}")
            continue
        if archived_building("Entrances", row, pcode, bcode) or not ecode:
            continue
        key = (pcode, bcode, ecode)
        if key in sheet_entrances:
            ctx.add("Entrances", row, "entrance_code", "duplicate", value=ecode)
            continue
        known_e = db_entrances(building_of(pcode, bcode))
        if known_e.get(ecode):
            ctx.add("Entrances", row, "entrance_code", "archived", value=ecode)
            continue
        sheet_entrances.add(key)
        plan["entrances"].append(
            {
                "row": row,
                "project": pcode,
                "building": bcode,
                "code": ecode,
                "action": "unchanged" if ecode in known_e else "create",
            }
        )

    def db_levels(b: Building | None) -> dict[int, tuple[bool, dict[str, Any] | None]]:
        """Floor level -> (archived, label)."""
        return (
            {}
            if b is None
            else {
                level: (archived, label)
                for level, archived, label in db.execute(
                    select(Floor.level, Floor.is_archived, Floor.label).where(
                        Floor.building_id == b.id
                    )
                )
            }
        )

    sheet_floors: set[tuple[str, str, int]] = set()
    for row, v in data["Floors"]:
        pcode, bcode = v.get("project_code", "").upper(), v.get("building_code", "").upper()
        level = parse_level(ctx, "Floors", row, v.get("floor_level", ""))
        if not building_known(pcode, bcode):
            ctx.add("Floors", row, "building_code", "unknown_parent", value=f"{pcode}/{bcode}")
            continue
        if archived_building("Floors", row, pcode, bcode) or level is None:
            continue
        key_f = (pcode, bcode, level)
        if key_f in sheet_floors:
            ctx.add("Floors", row, "floor_level", "duplicate", value=level)
            continue
        known_f = db_levels(building_of(pcode, bcode))
        if level in known_f and known_f[level][0]:
            ctx.add("Floors", row, "floor_level", "archived", value=level)
            continue
        sheet_floors.add(key_f)
        label = floor_label(level, v.get("label_sq") or None, v.get("label_en") or None)
        # An existing floor takes the workbook's name when the sheet gives one (e.g. "Kati 6'"),
        # so a corrected workbook can be imported again; a blank label never overwrites it.
        named = bool(v.get("label_sq") or v.get("label_en"))
        renamed = level in known_f and named and (known_f[level][1] or {}) != label
        plan["floors"].append(
            {
                "row": row,
                "project": pcode,
                "building": bcode,
                "level": level,
                "action": "create"
                if level not in known_f
                else "update"
                if renamed
                else "unchanged",
                "changes": ["label"] if renamed else [],
                "values": {"label": label},
            }
        )

    # ---------------------------------------------------------------- units
    unit_cache: dict[tuple[str, str], dict[str, Unit]] = {}

    def units_of(pcode: str, bcode: str) -> dict[str, Unit]:
        if (pcode, bcode) not in unit_cache:
            b = building_of(pcode, bcode)
            unit_cache[(pcode, bcode)] = (
                {}
                if b is None
                else {
                    u.code.upper(): u
                    for u in db.scalars(select(Unit).where(Unit.building_id == b.id))
                }
            )
        return unit_cache[(pcode, bcode)]

    seen_units: set[tuple[str, str, str]] = set()
    for row, v in data["Units"]:
        S = "Units"  # noqa: N806
        pcode, bcode = v.get("project_code", "").upper(), v.get("building_code", "").upper()
        if not pcode or not bcode:
            ctx.add(S, row, "project_code" if not pcode else "building_code", "required")
            continue
        if not building_known(pcode, bcode):
            ctx.add(S, row, "building_code", "unknown_parent", value=f"{pcode}/{bcode}")
            continue
        if archived_building(S, row, pcode, bcode):
            continue
        code, level, ecode, values = unit_row(ctx, S, row, v)
        if level is not None and (pcode, bcode, level) not in sheet_floors:
            known_level = db_levels(building_of(pcode, bcode)).get(level)
            if known_level is None:
                ctx.add(S, row, "floor_level", "unknown_parent", value=level)
            elif known_level[0]:
                ctx.add(S, row, "floor_level", "archived", value=level)
        if ecode and (pcode, bcode, ecode) not in sheet_entrances:
            known_entrance = db_entrances(building_of(pcode, bcode)).get(ecode)
            if known_entrance is None:
                ctx.add(S, row, "entrance_code", "unknown_parent", value=ecode)
            elif known_entrance:
                ctx.add(S, row, "entrance_code", "archived", value=ecode)
        if not code:
            continue
        key_u = (pcode, bcode, code)
        if key_u in seen_units:
            ctx.add(S, row, "unit_code", "duplicate", value=code)
            continue
        seen_units.add(key_u)
        existing_u = units_of(pcode, bcode).get(code)
        if existing_u is None:
            plan["units"].append(
                {
                    "row": row,
                    "project": pcode,
                    "building": bcode,
                    "code": code,
                    "action": "create",
                    "changes": [],
                    "values": values,
                }
            )
            continue
        changes = structure.unit_changes(db, existing_u, values)
        if not check_existing_unit(ctx, S, row, existing_u, changes, values["status"]):
            continue
        plan["units"].append(
            {
                "row": row,
                "project": pcode,
                "building": bcode,
                "code": code,
                "action": "update" if changes else "unchanged",
                "changes": changes,
                "values": values,
            }
        )

    summary: dict[str, Any] = {
        k: {a: sum(1 for x in items if x["action"] == a) for a in ("create", "update", "unchanged")}
        for k, items in plan.items()
    }
    summary["errors"] = ctx.errors
    summary["warnings"] = sum(i["level"] == "warning" for i in ctx.issues)
    return plan, ctx.issues, summary


def apply(db: Session, company_id: uuid.UUID, plan: dict[str, Any]) -> uuid.UUID | None:
    """Write a validated plan (caller re-validated it in the same transaction)."""
    projects = {
        p.code.upper(): p
        for p in db.scalars(select(Project).where(Project.company_id == company_id))
    }
    first_project: uuid.UUID | None = None
    for item in plan["projects"]:
        v = item["values"]
        p = projects.get(item["code"])
        if p is None:
            p = structure.new_project(db, company_id, item["code"], v)
            projects[item["code"]] = p
        if item["action"] in ("create", "update"):
            structure.apply_project_values(p, v)
        db.flush()
        first_project = first_project or p.id

    def project(code: str) -> Project:
        return projects[code]

    buildings: dict[tuple[str, str], Building] = {}

    def building(pcode: str, bcode: str) -> Building:
        if (pcode, bcode) not in buildings:
            b = db.scalar(
                select(Building).where(
                    Building.project_id == project(pcode).id, Building.code == bcode
                )
            )
            if b is None:
                b = Building(
                    project_id=project(pcode).id,
                    code=bcode,
                    name=building_name(bcode, None, None),
                    floor_count=0,
                )
                db.add(b)
                db.flush()
            buildings[(pcode, bcode)] = b
        return buildings[(pcode, bcode)]

    for item in plan["buildings"]:
        b = building(item["project"], item["code"])
        if item["action"] in ("create", "update"):
            b.name = item["values"]["name"]
    for item in plan["entrances"]:
        b = building(item["project"], item["building"])
        if item["action"] == "create":
            db.add(Entrance(building_id=b.id, code=item["code"]))
    db.flush()
    for item in plan["floors"]:
        b = building(item["project"], item["building"])
        if item["action"] == "create":
            db.add(Floor(building_id=b.id, level=item["level"], label=item["values"]["label"]))
        elif item["action"] == "update":
            floor = db.scalar(
                select(Floor).where(Floor.building_id == b.id, Floor.level == item["level"])
            )
            if floor is not None:
                floor.label = item["values"]["label"]
    db.flush()
    for b in buildings.values():
        structure.refresh_floor_count(db, b)

    for item in plan["units"]:
        if item["action"] == "unchanged":
            continue
        v = item["values"]
        b = building(item["project"], item["building"])
        floor = db.scalar(select(Floor).where(Floor.building_id == b.id, Floor.level == v["level"]))
        entrance = (
            db.scalar(
                select(Entrance).where(Entrance.building_id == b.id, Entrance.code == v["entrance"])
            )
            if v["entrance"]
            else None
        )
        assert floor is not None
        fields = structure.unit_columns(floor.id, entrance.id if entrance else None, v)
        if item["action"] == "create":
            db.add(
                Unit(
                    building_id=b.id,
                    code=item["code"],
                    status=UnitStatus(v["status"]),
                    notes=v["notes"],
                    **fields,
                )
            )
        else:
            u = db.scalar(
                select(Unit)
                .where(Unit.building_id == b.id, Unit.code == item["code"])
                .with_for_update()
            )
            assert u is not None and u.status in EDITABLE  # re-checked under lock
            structure.apply_unit_values(u, fields, v["notes"])
            u.version += 1
    db.flush()
    return first_project


def template_rows(sample: bool) -> list[tuple[str, list[list[str]], list[int]]]:
    """Workbook sheets for the downloadable template (sample=True adds fictional records)."""
    intro = [
        ["MESSAJ CONSTRUCTION — Inventory import template / Shablloni i importit të inventarit"],
        ["# Fill one sheet per level: Projects → Buildings → Entrances → Floors → Units."],
        ["# Row 1 of each sheet holds the column names; rows starting with # are ignored."],
        [
            "# Required columns are marked * in the description row. Decimals: up to 2 places, dot separator."
        ],
        [
            "# New units may start as AVAILABLE or BLOCKED. Reserved/sold units need the historical migration workflow."
        ],
        [
            "# Re-importing the same workbook is safe: existing rows are reported as unchanged, never duplicated."
        ],
        [
            "# Reserved, contracted, sold and clearing units are locked and cannot be changed by an import."
        ],
        ["# All example data in the sample workbook is FICTIONAL (demo only)."],
    ]
    sheets: list[tuple[str, list[list[str]], list[int]]] = [("Instructions", intro, [0])]
    examples: dict[str, list[list[str]]] = {
        "Projects": [
            [
                "DEMO1",
                "Rezidenca Demo (fiktive)",
                "Demo Residence (fictional)",
                "Tirana",
                "Rruga Demo 1",
                "41.3275",
                "19.8187",
                "PLANNING",
            ]
        ],
        "Buildings": [["DEMO1", "A", "Objekti A", "Building A"]],
        "Entrances": [["DEMO1", "A", "01"]],
        "Floors": [["DEMO1", "A", str(lv), f"Kati {lv}", f"Floor {lv}"] for lv in (1, 2)],
        "Units": [
            [
                "DEMO1",
                "A",
                "01",
                "1",
                "A-101",
                "APARTMENT",
                "2+1",
                "84.20",
                "98.50",
                "96.00",
                "S",
                "EUR",
                "PER_M2",
                "1450.00",
                "",
                "AVAILABLE",
                "Fictional example",
            ],
            [
                "DEMO1",
                "A",
                "01",
                "1",
                "A-102",
                "APARTMENT",
                "1+1",
                "52.10",
                "61.30",
                "",
                "N",
                "EUR",
                "FIXED",
                "",
                "88900.00",
                "AVAILABLE",
                "",
            ],
        ],
    }
    for name, cols in SHEETS.items():
        rows = [[c for c, _r, _d in cols], ["# " + ("* " if r else "") + d for _c, r, d in cols]]
        if sample:
            rows += examples[name]
        sheets.append((name, rows, [0]))
    sheets.append(
        (
            "Asset Mapping",
            [
                ["filename", "kind", "building_code", "entrance_code", "floor_level", "unit_code"],
                [
                    "# file name as uploaded",
                    "# RENDER | GALLERY | FLOOR_PLAN_SVG | UNIT_PLAN | ATTACHMENT | CAD | VIDEO",
                    "# building",
                    "# optional",
                    "# floor plans / unit plans",
                    "# unit plans",
                ],
                *(
                    [
                        ["Building_A_Facade_North.png", "RENDER", "A", "", "", ""],
                        [
                            "Building_A_Entrance_01_Floor_01.svg",
                            "FLOOR_PLAN_SVG",
                            "A",
                            "01",
                            "1",
                            "",
                        ],
                        ["A-101.pdf", "ATTACHMENT", "A", "01", "1", "A-101"],
                    ]
                    if sample
                    else []
                ),
            ],
            [0],
        )
    )
    return sheets
