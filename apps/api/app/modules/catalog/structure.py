"""Project hierarchy service: Project -> Building -> Entrance/Floor -> Unit.

One set of rules for both ways of authoring the hierarchy (ADR 0014):

* the Excel inventory import (`app/modules/onboarding/inventory.py`) validates every sheet
  row with the field parsers below and writes through the same column builders;
* manual, step-by-step authoring from the back-office (`app/modules/catalog/authoring.py`)
  turns each request body into the same raw text row and runs the same parsers, so a value
  the import rejects is rejected manually too, with the same issue code.

Issues use the import's format ``{sheet, row, field, level, code, params}``. Manual calls
raise `ValidationIssues` (HTTP 422) when an issue has level ``error``; warnings (e.g. net
area above gross area, price rounding) are returned to the caller, exactly like the
import's dry run reports them.

Invariants kept here (see also the import's module docstring):

* new units start AVAILABLE or BLOCKED only; statuses are never changed by authoring;
* units that are not AVAILABLE/BLOCKED (reserved, contracted, sold, clearing) are locked;
* nothing is deleted: removal is an archive, allowed only while it is safe;
* new projects are created unpublished (draft);
* every create/update/archive is written to the append-only audit log by the automatic
  audit listener (`app/core/audit.py`), plus an explicit ``archive``/``restore`` event.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.errors import Conflict, DomainError, NotFound, ValidationIssues
from app.models.audit import AuditEvent
from app.models.catalog import (
    Building,
    Entrance,
    Floor,
    Project,
    ProjectStatus,
    Unit,
    UnitStatus,
    UnitType,
)
from app.models.clearing import ClearingUnit
from app.models.documents import Document
from app.models.identity import Company, User
from app.models.sales import Reservation, Sale

NEW_UNIT_STATUSES = {UnitStatus.AVAILABLE.value, UnitStatus.BLOCKED.value}
EDITABLE = {UnitStatus.AVAILABLE, UnitStatus.BLOCKED}
PROJECT_STATUSES = ("PLANNING", "IN_SALES", "COMPLETED")
CENT = Decimal("0.01")
MAX_AREA = Decimal("9999999")


# ------------------------------------------------------------------------------ issues
@dataclass
class Issues:
    issues: list[dict[str, Any]] = field(default_factory=list)

    def add(
        self, sheet: str, row: int, column: str, code: str, level: str = "error", **params: Any
    ) -> None:
        self.issues.append(
            {
                "sheet": sheet,
                "row": row,
                "field": column,
                "level": level,
                "code": code,
                "params": params,
            }
        )

    @property
    def errors(self) -> int:
        return sum(i["level"] == "error" for i in self.issues)

    @property
    def warnings(self) -> list[dict[str, Any]]:
        return [i for i in self.issues if i["level"] == "warning"]

    def raise_errors(self) -> None:
        if self.errors:
            raise ValidationIssues([i for i in self.issues if i["level"] == "error"])


# ------------------------------------------------------------------------------ field parsers
def parse_decimal(
    ctx: Issues,
    sheet: str,
    row: int,
    col: str,
    raw: str,
    required: bool,
    lo: Decimal | None = None,
    hi: Decimal | None = None,
    places: int = 2,
) -> Decimal | None:
    """Decimal from exact text; more than `places` decimals is an error (never rounded)."""
    if raw == "":
        if required:
            ctx.add(sheet, row, col, "required")
        return None
    try:
        value = Decimal(raw.replace(" ", ""))
    except InvalidOperation:
        ctx.add(sheet, row, col, "invalid_decimal", value=raw)
        return None
    if not value.is_finite():
        ctx.add(sheet, row, col, "invalid_decimal", value=raw)
        return None
    # Excel float noise (e.g. 105.49999999999999): snap only when within 1e-9 of a valid value.
    snapped = value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)
    if abs(snapped - value) < Decimal("1e-9"):
        value = snapped
    elif value != snapped:
        ctx.add(sheet, row, col, "too_precise", value=raw, places=places)
        return None
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        ctx.add(sheet, row, col, "range", value=raw)
        return None
    return value


def parse_text(
    ctx: Issues, sheet: str, row: int, col: str, raw: str, required: bool, max_len: int
) -> str | None:
    if raw == "":
        if required:
            ctx.add(sheet, row, col, "required")
        return None
    if len(raw) > max_len:
        ctx.add(sheet, row, col, "too_long", max=max_len)
        return None
    return raw


def parse_level(ctx: Issues, sheet: str, row: int, raw: str) -> int | None:
    try:
        value = Decimal(raw)
    except InvalidOperation:
        value = Decimal("NaN")
    if (
        raw == ""
        or not value.is_finite()
        or value != value.to_integral_value()
        or not -10 <= value <= 200
    ):
        ctx.add(sheet, row, "floor_level", "invalid_int" if raw else "required", value=raw)
        return None
    return int(value)


def dec_str(v: Decimal | None) -> str | None:
    return None if v is None else str(v)


# ------------------------------------------------------------------------------ row validators
def project_row(
    ctx: Issues, sheet: str, row: int, v: dict[str, str]
) -> tuple[str | None, dict[str, Any] | None]:
    """Projects sheet row -> (code, values); values is None when a required field failed."""
    code = parse_text(ctx, sheet, row, "project_code", v.get("project_code", "").upper(), True, 16)
    name_sq = parse_text(ctx, sheet, row, "name_sq", v.get("name_sq", ""), True, 200)
    name_en = parse_text(ctx, sheet, row, "name_en", v.get("name_en", ""), False, 200) or name_sq
    lat = parse_decimal(
        ctx, sheet, row, "latitude", v.get("latitude", ""), False, Decimal(-90), Decimal(90), 6
    )
    lng = parse_decimal(
        ctx, sheet, row, "longitude", v.get("longitude", ""), False, Decimal(-180), Decimal(180), 6
    )
    status: str | None = (v.get("status") or "").upper() or None  # empty = keep current
    if status and status not in PROJECT_STATUSES:
        ctx.add(sheet, row, "status", "invalid_enum", value=v.get("status"))
        status = None
    city = parse_text(ctx, sheet, row, "city", v.get("city", ""), False, 100)
    address = parse_text(ctx, sheet, row, "address", v.get("address", ""), False, 300)
    if not code or not name_sq:
        return code, None
    return code, {
        "name": {"sq": name_sq, "en": name_en},
        "city": city,
        "address": address,
        "latitude": dec_str(lat),
        "longitude": dec_str(lng),
        "status": status,
    }


def code_cell(ctx: Issues, sheet: str, row: int, col: str, raw: str, max_len: int) -> str | None:
    """Natural-key code (building/entrance/unit): upper-cased, required, bounded length."""
    return parse_text(ctx, sheet, row, col, raw.upper(), True, max_len)


def building_name(code: str, name_sq: str | None, name_en: str | None) -> dict[str, str]:
    return {
        "sq": name_sq or f"Objekti {code}",
        "en": name_en or name_sq or f"Building {code}",
    }


def floor_label(level: int, label_sq: str | None, label_en: str | None) -> dict[str, str]:
    return {"sq": label_sq or f"Kati {level}", "en": label_en or f"Floor {level}"}


def unit_row(
    ctx: Issues, sheet: str, row: int, v: dict[str, str], *, new: bool = True
) -> tuple[str | None, int | None, str | None, dict[str, Any]]:
    """Units sheet row -> (unit code, floor level, entrance code, values).

    Parent checks (building/floor/entrance exist) are the caller's: the import resolves them
    against the workbook and the ERP, manual authoring against the ERP only.
    `new=False` (manual edit) skips the status column: authoring never changes a status.
    """
    code = code_cell(ctx, sheet, row, "unit_code", v.get("unit_code", ""), 32)
    level = parse_level(ctx, sheet, row, v.get("floor_level", ""))
    ecode = (v.get("entrance_code") or "").upper() or None
    ptype = (v.get("property_type") or "").upper()
    if ptype not in UnitType.__members__:
        ctx.add(
            sheet,
            row,
            "property_type",
            "invalid_enum" if ptype else "required",
            value=v.get("property_type"),
        )
    net = parse_decimal(ctx, sheet, row, "net_area", v.get("net_area", ""), True, CENT, MAX_AREA)
    gross = parse_decimal(
        ctx, sheet, row, "gross_area", v.get("gross_area", ""), True, CENT, MAX_AREA
    )
    contract = parse_decimal(
        ctx, sheet, row, "contract_area", v.get("contract_area", ""), False, CENT, MAX_AREA
    )
    if net is not None and gross is not None and net > gross:
        ctx.add(sheet, row, "net_area", "net_above_gross", level="warning")
    method = (v.get("pricing_method") or "").upper()
    ppm2 = parse_decimal(
        ctx,
        sheet,
        row,
        "price_per_m2",
        v.get("price_per_m2", ""),
        method == "PER_M2",
        CENT,
        Decimal("1000000"),
    )
    fixed = parse_decimal(
        ctx,
        sheet,
        row,
        "fixed_price",
        v.get("fixed_price", ""),
        method == "FIXED",
        CENT,
        Decimal("999999999999"),
    )
    price: Decimal | None = None
    if method == "PER_M2":
        # A missing price per m² is already reported above (required for this method).
        if ppm2 is not None and (contract or gross):
            exact = ppm2 * (contract or gross or Decimal(0))
            price = exact.quantize(CENT, ROUND_HALF_UP)
            if price != exact:
                ctx.add(
                    sheet,
                    row,
                    "price_per_m2",
                    "rounded",
                    level="warning",
                    exact=str(exact),
                    price=str(price),
                )
    elif method == "FIXED":
        price = fixed
    elif method:
        ctx.add(sheet, row, "pricing_method", "invalid_enum", value=v.get("pricing_method"))
    currency = (v.get("currency") or "EUR").upper()
    if len(currency) != 3 or not currency.isalpha():
        ctx.add(sheet, row, "currency", "invalid_enum", value=v.get("currency"))
    status: str | None = None
    if new:
        status = (v.get("status") or "AVAILABLE").upper()
        if status not in NEW_UNIT_STATUSES:
            known = status in UnitStatus.__members__
            ctx.add(
                sheet,
                row,
                "status",
                "status_requires_migration" if known else "invalid_enum",
                value=status,
            )
    orientation = parse_text(
        ctx, sheet, row, "orientation", (v.get("orientation") or "").upper(), False, 16
    )
    typology = parse_text(ctx, sheet, row, "typology", v.get("typology", ""), False, 16)
    notes = parse_text(ctx, sheet, row, "notes", v.get("notes", ""), False, 2000)
    values: dict[str, Any] = {
        "entrance": ecode,
        "level": level,
        "unit_type": ptype,
        "typology": typology,
        "net_area": dec_str(net),
        "gross_area": dec_str(gross),
        "contract_area": dec_str(contract),
        "orientation": orientation,
        "currency": currency,
        "list_price": dec_str(price),
        "notes": notes,
        "status": status,
    }
    return code, level, ecode, values


def unit_changes(db: Session, u: Unit, values: dict[str, Any]) -> list[str]:
    """Fields of `values` that differ from the stored unit (empty notes never clear notes)."""
    current: dict[str, Any] = {
        "entrance": None,
        "level": db.scalar(select(Floor.level).where(Floor.id == u.floor_id)),
        "unit_type": u.unit_type.value,
        "typology": u.typology,
        "net_area": dec_str(u.net_area),
        "gross_area": dec_str(u.gross_area),
        "contract_area": dec_str(u.contract_area),
        "orientation": u.orientation,
        "currency": u.currency,
        "list_price": dec_str(u.list_price),
        "notes": u.notes,
    }
    if u.entrance_id:
        current["entrance"] = db.scalar(select(Entrance.code).where(Entrance.id == u.entrance_id))
    return [
        k
        for k in current
        if values.get(k) != current[k] and not (k == "notes" and not values.get(k))
    ]


def check_existing_unit(
    ctx: Issues, sheet: str, row: int, u: Unit, changes: list[str], status: str | None
) -> bool:
    """Locked-unit rule shared by import and manual edit. False = the change is rejected."""
    if status is not None and u.status.value != status and status in NEW_UNIT_STATUSES:
        ctx.add(sheet, row, "status", "status_not_changed", level="warning", current=u.status.value)
    if changes and u.status not in EDITABLE:
        ctx.add(
            sheet,
            row,
            "unit_code",
            "locked_unit",
            value=u.code,
            status=u.status.value,
            fields=",".join(changes),
        )
        return False
    if changes and u.is_archived:
        ctx.add(sheet, row, "unit_code", "archived", value=u.code)
        return False
    return True


# ------------------------------------------------------------------------------ writers
def new_project(db: Session, company_id: uuid.UUID, code: str, values: dict[str, Any]) -> Project:
    """Create a project as a draft (unpublished); the slug is the code when it is free."""
    slug = code.lower()
    taken = db.scalar(select(Project.id).where(Project.slug == slug))
    p = Project(
        company_id=company_id,
        code=code,
        name=values["name"],
        status=ProjectStatus(values["status"] or "PLANNING"),
        is_published=False,  # drafts until published from the CMS
        slug=None if taken else slug,
    )
    db.add(p)
    return p


def apply_project_values(p: Project, values: dict[str, Any], *, clear_empty: bool = False) -> None:
    """Import keeps values the workbook leaves empty; manual edit clears them (`clear_empty`)."""
    p.name = values["name"]
    if values["status"]:
        p.status = ProjectStatus(values["status"])
    for k in ("city", "address"):
        if values[k] is not None or clear_empty:
            setattr(p, k, values[k])
    for k in ("latitude", "longitude"):
        if values[k] is not None:
            setattr(p, k, Decimal(values[k]))
        elif clear_empty:
            setattr(p, k, None)


def unit_columns(
    floor_id: uuid.UUID, entrance_id: uuid.UUID | None, values: dict[str, Any]
) -> dict[str, Any]:
    return {
        "floor_id": floor_id,
        "entrance_id": entrance_id,
        "unit_type": UnitType(values["unit_type"]),
        "typology": values["typology"],
        "net_area": Decimal(values["net_area"]),
        "gross_area": Decimal(values["gross_area"]),
        "contract_area": Decimal(values["contract_area"]) if values["contract_area"] else None,
        "orientation": values["orientation"],
        "currency": values["currency"],
        "list_price": Decimal(values["list_price"]) if values["list_price"] else None,
    }


def apply_unit_values(u: Unit, columns: dict[str, Any], notes: str | None) -> None:
    for k, val in columns.items():
        setattr(u, k, val)
    if notes:
        u.notes = notes


def refresh_floor_count(db: Session, b: Building) -> None:
    top = max(db.scalars(select(Floor.level).where(Floor.building_id == b.id)), default=0)
    b.floor_count = max(b.floor_count or 0, top)


# ------------------------------------------------------------------------------ manual authoring
MANUAL = "manual"  # issue "sheet" for manual requests


def raw_row(data: dict[str, Any]) -> dict[str, str]:
    """Request body -> the import's raw text row (None -> "", numbers -> exact text)."""
    out: dict[str, str] = {}
    for k, v in data.items():
        if v is None:
            out[k] = ""
        elif isinstance(v, Decimal):
            out[k] = format(v, "f")
        else:
            out[k] = str(v).strip()
    return out


def _lock(db: Session, model: type[Any], obj_id: uuid.UUID, error: str) -> Any:
    obj = db.scalar(select(model).where(model.id == obj_id).with_for_update())
    if obj is None:
        raise NotFound(error)
    return obj


def company_project(
    db: Session, user: User, project_id: uuid.UUID, *, lock: bool = False
) -> Project:
    q = select(Project).where(Project.id == project_id, Project.company_id == user.company_id)
    if lock:
        q = q.with_for_update()
    p = db.scalar(q)
    if p is None:
        raise NotFound("project.not_found")
    return p


def company_building(db: Session, user: User, building_id: uuid.UUID) -> Building:
    b = db.scalar(
        select(Building)
        .join(Project, Project.id == Building.project_id)
        .where(Building.id == building_id, Project.company_id == user.company_id)
        .with_for_update(of=Building)
    )
    if b is None:
        raise NotFound("building.not_found")
    return b


def _building_of(db: Session, user: User, building_id: uuid.UUID) -> Building:
    b = db.scalar(
        select(Building)
        .join(Project, Project.id == Building.project_id)
        .where(Building.id == building_id, Project.company_id == user.company_id)
    )
    if b is None:
        raise NotFound("building.not_found")
    return b


def floor_building(db: Session, user: User, floor_id: uuid.UUID) -> uuid.UUID:
    building_id = db.scalar(
        select(Floor.building_id)
        .join(Building, Building.id == Floor.building_id)
        .join(Project, Project.id == Building.project_id)
        .where(Floor.id == floor_id, Project.company_id == user.company_id)
    )
    if building_id is None:
        raise NotFound("floor.not_found")
    return building_id


def create_project(
    db: Session, user: User, data: dict[str, Any]
) -> tuple[Project, list[dict[str, Any]]]:
    ctx = Issues()
    code, values = project_row(ctx, MANUAL, 0, raw_row(data))
    # Serialise project creation per company so the code check cannot race.
    db.scalar(select(Company.id).where(Company.id == user.company_id).with_for_update())
    if code and db.scalar(
        select(Project.id).where(
            Project.company_id == user.company_id, func.upper(Project.code) == code
        )
    ):
        ctx.add(MANUAL, 0, "project_code", "exists", value=code)
    ctx.raise_errors()
    assert code and values
    p = new_project(db, user.company_id, code, values)
    apply_project_values(p, values)
    db.commit()
    return p, ctx.warnings


def update_project(
    db: Session, user: User, project_id: uuid.UUID, data: dict[str, Any]
) -> tuple[Project, list[dict[str, Any]]]:
    p = company_project(db, user, project_id, lock=True)
    ctx = Issues()
    # The code is the import's natural key (and the default slug): it is never renamed.
    _code, values = project_row(ctx, MANUAL, 0, raw_row({**data, "project_code": p.code}))
    ctx.raise_errors()
    assert values
    apply_project_values(p, values, clear_empty=True)
    db.commit()
    return p, ctx.warnings


def create_building(
    db: Session, user: User, project_id: uuid.UUID, data: dict[str, Any]
) -> Building:
    p = company_project(db, user, project_id, lock=True)
    ctx = Issues()
    raw = raw_row(data)
    code = code_cell(ctx, MANUAL, 0, "building_code", raw.get("building_code", ""), 16)
    if code and db.scalar(
        select(Building.id).where(Building.project_id == p.id, func.upper(Building.code) == code)
    ):
        ctx.add(MANUAL, 0, "building_code", "exists", value=code)
    ctx.raise_errors()
    assert code
    b = Building(
        project_id=p.id,
        code=code,
        name=building_name(code, raw.get("name_sq") or None, raw.get("name_en") or None),
        floor_count=0,
    )
    db.add(b)
    db.commit()
    return b


def update_building(
    db: Session, user: User, building_id: uuid.UUID, data: dict[str, Any]
) -> Building:
    b = company_building(db, user, building_id)
    raw = raw_row(data)
    b.name = building_name(b.code, raw.get("name_sq") or None, raw.get("name_en") or None)
    db.commit()
    return b


def create_entrance(
    db: Session, user: User, building_id: uuid.UUID, data: dict[str, Any]
) -> Entrance:
    b = company_building(db, user, building_id)
    ctx = Issues()
    code = code_cell(ctx, MANUAL, 0, "entrance_code", raw_row(data).get("entrance_code", ""), 8)
    if b.is_archived:
        ctx.add(MANUAL, 0, "building_code", "archived", value=b.code)
    if code and db.scalar(
        select(Entrance.id).where(Entrance.building_id == b.id, func.upper(Entrance.code) == code)
    ):
        ctx.add(MANUAL, 0, "entrance_code", "exists", value=code)
    ctx.raise_errors()
    assert code
    e = Entrance(building_id=b.id, code=code)
    db.add(e)
    db.commit()
    return e


def create_floor(db: Session, user: User, building_id: uuid.UUID, data: dict[str, Any]) -> Floor:
    b = company_building(db, user, building_id)
    ctx = Issues()
    raw = raw_row(data)
    level = parse_level(ctx, MANUAL, 0, raw.get("floor_level", ""))
    if b.is_archived:
        ctx.add(MANUAL, 0, "building_code", "archived", value=b.code)
    if level is not None and db.scalar(
        select(Floor.id).where(Floor.building_id == b.id, Floor.level == level)
    ):
        ctx.add(MANUAL, 0, "floor_level", "exists", value=level)
    ctx.raise_errors()
    assert level is not None
    f = Floor(
        building_id=b.id,
        level=level,
        label=floor_label(level, raw.get("label_sq") or None, raw.get("label_en") or None),
    )
    db.add(f)
    db.flush()
    refresh_floor_count(db, b)
    db.commit()
    return f


def update_floor(db: Session, user: User, floor_id: uuid.UUID, data: dict[str, Any]) -> Floor:
    f = _lock(db, Floor, floor_id, "floor.not_found")
    _building_of(db, user, f.building_id)
    raw = raw_row(data)
    f.label = floor_label(f.level, raw.get("label_sq") or None, raw.get("label_en") or None)
    db.commit()
    return f


def _unit_parents(
    db: Session, ctx: Issues, b: Building, floor_id: uuid.UUID, ecode: str | None
) -> tuple[Floor | None, Entrance | None]:
    floor = db.get(Floor, floor_id)
    if floor is None or floor.building_id != b.id:
        ctx.add(MANUAL, 0, "floor_level", "unknown_parent", value=str(floor_id))
        floor = None
    elif floor.is_archived:
        ctx.add(MANUAL, 0, "floor_level", "archived", value=floor.level)
    entrance = None
    if ecode:
        entrance = db.scalar(
            select(Entrance).where(Entrance.building_id == b.id, func.upper(Entrance.code) == ecode)
        )
        if entrance is None:
            ctx.add(MANUAL, 0, "entrance_code", "unknown_parent", value=ecode)
        elif entrance.is_archived:
            ctx.add(MANUAL, 0, "entrance_code", "archived", value=ecode)
    return floor, entrance


def create_unit(
    db: Session, user: User, building_id: uuid.UUID, floor_id: uuid.UUID, data: dict[str, Any]
) -> tuple[Unit, list[dict[str, Any]]]:
    b = company_building(db, user, building_id)
    ctx = Issues()
    floor = db.get(Floor, floor_id)
    raw = raw_row(data)
    raw["floor_level"] = str(floor.level) if floor and floor.building_id == b.id else "0"
    code, _level, ecode, values = unit_row(ctx, MANUAL, 0, raw)
    if b.is_archived:
        ctx.add(MANUAL, 0, "building_code", "archived", value=b.code)
    floor, entrance = _unit_parents(db, ctx, b, floor_id, ecode)
    if code and db.scalar(
        select(Unit.id).where(Unit.building_id == b.id, func.upper(Unit.code) == code)
    ):
        ctx.add(MANUAL, 0, "unit_code", "exists", value=code)
    ctx.raise_errors()
    assert code and floor
    u = Unit(
        building_id=b.id,
        code=code,
        status=UnitStatus(values["status"]),
        notes=values["notes"],
        **unit_columns(floor.id, entrance.id if entrance else None, values),
    )
    db.add(u)
    db.commit()
    return u, ctx.warnings


def update_unit(
    db: Session,
    user: User,
    unit_id: uuid.UUID,
    version: int,
    data: dict[str, Any],
    reason: str | None = None,
) -> tuple[Unit, list[dict[str, Any]]]:
    u = _lock(db, Unit, unit_id, "unit.not_found")
    b = _building_of(db, user, u.building_id)
    if u.version != version:
        raise Conflict("unit.stale")
    ctx = Issues()
    floor_id = data.pop("floor_id", None) or u.floor_id
    floor = db.get(Floor, floor_id)
    raw = raw_row({**data, "unit_code": u.code})  # the code is the natural key: never renamed
    raw["floor_level"] = str(floor.level) if floor and floor.building_id == b.id else "0"
    _code, _level, ecode, values = unit_row(ctx, MANUAL, 0, raw, new=False)
    floor, entrance = _unit_parents(db, ctx, b, floor_id, ecode)
    changes = unit_changes(db, u, values) if not ctx.errors else []
    check_existing_unit(ctx, MANUAL, 0, u, changes, None)
    ctx.raise_errors()
    assert floor
    if changes:
        if reason:
            db.info["audit_reason"] = reason
        apply_unit_values(
            u, unit_columns(floor.id, entrance.id if entrance else None, values), values["notes"]
        )
    try:
        db.commit()
    finally:
        db.info.pop("audit_reason", None)
    return u, ctx.warnings


def rename_unit(
    db: Session, user: User, unit_id: uuid.UUID, version: int, code: str, reason: str
) -> Unit:
    """Give a unit the code the company registers for it (e.g. a studio "Q2/K1A1" -> "Q2/BK1A1").

    The code is the natural key of the import and of file matching, so it changes only here:
    one unit at a time, with a reason, audited (before/after). Any status is allowed because the
    code is the unit's name, not a commercial term; documents already issued keep the old code
    as printed. The new code must be free in the building.
    """
    u = _lock(db, Unit, unit_id, "unit.not_found")
    b = _building_of(db, user, u.building_id)
    if u.version != version:
        raise Conflict("unit.stale")
    ctx = Issues()
    new = code_cell(ctx, MANUAL, 0, "unit_code", code.strip(), 32)
    if u.is_archived:
        ctx.add(MANUAL, 0, "unit_code", "archived", value=u.code)
    if (
        new
        and new != u.code.upper()
        and db.scalar(
            select(Unit.id).where(
                Unit.building_id == b.id, func.upper(Unit.code) == new, Unit.id != u.id
            )
        )
    ):
        ctx.add(MANUAL, 0, "unit_code", "exists", value=new)
    ctx.raise_errors()
    assert new
    if new != u.code:
        db.info["audit_reason"] = reason
        u.code = new
    try:
        db.commit()
    finally:
        db.info.pop("audit_reason", None)
    return u


# ------------------------------------------------------------------------------ archive
def _has_commercial_history(db: Session, unit_id: uuid.UUID) -> bool:
    return any(
        db.scalar(select(model.id).where(col == unit_id).limit(1)) is not None
        for model, col in (
            (Reservation, Reservation.unit_id),
            (Sale, Sale.unit_id),
            (ClearingUnit, ClearingUnit.unit_id),
        )
    )


ARCHIVABLE: dict[str, type[Any]] = {
    "buildings": Building,
    "entrances": Entrance,
    "floors": Floor,
    "units": Unit,
}


def set_archived(
    db: Session, user: User, kind: str, obj_id: uuid.UUID, archived: bool, reason: str
) -> Any:
    """Archive (or restore) one level of the hierarchy. Only safe archives are allowed:

    * a unit must be AVAILABLE/BLOCKED and never have had a reservation, sale or clearing;
    * a floor, entrance or building must have no active (non-archived) unit;
    * restoring needs active parents (a unit's building and floor, a floor's building ...).
    """
    model = ARCHIVABLE[kind]
    obj = _lock(db, model, obj_id, f"{kind[:-1]}.not_found")
    building = _building_of(db, user, obj.id if model is Building else obj.building_id)
    if obj.is_archived == archived:
        return obj
    units = select(Unit.id).where(Unit.is_archived.is_(False)).limit(1)
    if archived:
        if model is Unit:
            if obj.status not in EDITABLE or _has_commercial_history(db, obj.id):
                raise Conflict("structure.unit_in_use")
        else:
            column = {
                Building: Unit.building_id,
                Entrance: Unit.entrance_id,
                Floor: Unit.floor_id,
            }[model]
            if db.scalar(units.where(column == obj.id)) is not None:
                raise Conflict("structure.has_units")
    else:
        if model is Unit and obj.merged_into_id is not None:
            raise Conflict("structure.unit_merged")  # undo through the merged unit's split
        parents: list[Any] = [] if model is Building else [building]
        if model is Unit:
            parents.append(db.get(Floor, obj.floor_id))
            if obj.entrance_id:
                parents.append(db.get(Entrance, obj.entrance_id))
        if any(p is not None and p.is_archived for p in parents):
            raise Conflict("structure.parent_archived")
    obj.is_archived = archived
    audit.record(db, "archive" if archived else "restore", obj, reason=reason)
    db.commit()
    return obj


# ------------------------------------------------------------------------------ merge / split
def _free(db: Session, u: Unit) -> bool:
    """A unit that may disappear into a merge (or be split again): same rule as archiving."""
    return not u.is_archived and u.status in EDITABLE and not _has_commercial_history(db, u.id)


def _sum(values: list[Decimal]) -> str:
    return format(sum(values, Decimal(0)).quantize(CENT), "f")


def merge_units(
    db: Session, user: User, unit_ids: list[uuid.UUID], data: dict[str, Any], reason: str
) -> tuple[Unit, list[dict[str, Any]], int]:
    """Combine two or more free units of one floor into a new unit.

    The new unit gets the summed areas and no price; the sources are archived (never deleted)
    and point to it through ``merged_into_id``. Published floor plans stay live; their regions
    of the sources are moved to the new unit in drafts for the architect to review. Everything
    (unit, archives, audit, drafts) commits together. Returns (unit, warnings, number of plan
    regions moved to the new unit; 0 when no published plan mapped the sources).
    """
    from app.modules.design import configuration, retarget  # design depends on catalog

    ids = list(dict.fromkeys(unit_ids))
    if len(ids) < 2:
        raise DomainError("unit.merge_count", 422)
    sources: list[Unit] = list(
        db.scalars(select(Unit).where(Unit.id.in_(ids)).order_by(Unit.id).with_for_update())
    )
    if len(sources) != len(ids):
        raise NotFound("unit.not_found")
    b = _building_of(db, user, sources[0].building_id)
    first = sources[0]
    if any(
        (u.building_id, u.floor_id, u.entrance_id, u.currency)
        != (first.building_id, first.floor_id, first.entrance_id, first.currency)
        for u in sources
    ):
        raise DomainError("unit.merge_scope", 422)
    if not all(_free(db, u) for u in sources):
        raise Conflict("structure.unit_in_use")
    floor = db.get(Floor, first.floor_id)
    entrance = db.get(Entrance, first.entrance_id) if first.entrance_id else None
    types = {u.unit_type.value for u in sources}
    codes = [u.code for u in sources]
    ctx = Issues()
    raw = raw_row(
        {
            "unit_code": data.get("code"),
            "floor_level": floor.level if floor else "",
            "entrance_code": entrance.code if entrance else None,
            "property_type": data.get("unit_type") or (types.pop() if len(types) == 1 else ""),
            "typology": data.get("typology"),
            "net_area": _sum([u.net_area for u in sources]),
            "gross_area": _sum([u.gross_area for u in sources]),
            "contract_area": _sum([u.billable_area for u in sources]),
            "orientation": data.get("orientation"),
            "currency": first.currency,
            "status": "BLOCKED"
            if any(u.status == UnitStatus.BLOCKED for u in sources)
            else "AVAILABLE",
            "notes": data.get("notes") or f"Bashkuar nga {', '.join(codes)}",
        }
    )
    code, _level, _ecode, values = unit_row(ctx, MANUAL, 0, raw)
    if code and db.scalar(
        select(Unit.id).where(Unit.building_id == b.id, func.upper(Unit.code) == code)
    ):
        ctx.add(MANUAL, 0, "unit_code", "exists", value=code)
    if not reason.strip():
        ctx.add(MANUAL, 0, "reason", "required")
    ctx.raise_errors()
    assert code and floor
    merged = Unit(
        building_id=b.id,
        code=code,
        status=UnitStatus(values["status"]),
        notes=values["notes"],
        **unit_columns(floor.id, entrance.id if entrance else None, values),
    )
    db.add(merged)
    db.flush()
    for u in sources:
        u.is_archived = True
        u.merged_into_id = merged.id
        audit.record(db, "archive", u, reason=reason)
    stored: list[str] = []
    try:
        target = str(merged.id)
        source_ids = {str(u.id) for u in sources}
        moved = retarget.retarget(
            db,
            user,
            floor.id,
            lambda _key, current: target if current in source_ids else None,
            "unit_merge_regions",
            {"to_unit": target, "from_units": sorted(source_ids)},
            stored,
        )
        audit.record(
            db,
            "unit_merge",
            merged,
            after={"from": [str(u.id) for u in sources], "codes": codes, "regions": moved},
            reason=reason,
        )
        db.commit()
    except Exception:
        db.rollback()
        configuration.discard_new_objects(stored)
        raise
    return merged, ctx.warnings, len(moved)


def unmerge_unit(db: Session, user: User, unit_id: uuid.UUID, reason: str) -> list[Unit]:
    """Undo a merge: archive the merged unit and bring its sources back.

    Allowed while the merged unit is still free (no reservation, sale or clearing). Plan
    regions that came from a source go back to it in drafts; regions drawn later for the
    merged unit are left for the architect.
    """
    from app.modules.design import configuration, retarget  # design depends on catalog

    merged = _lock(db, Unit, unit_id, "unit.not_found")
    _building_of(db, user, merged.building_id)
    sources = list(
        db.scalars(
            select(Unit).where(Unit.merged_into_id == merged.id).order_by(Unit.id).with_for_update()
        )
    )
    if not sources:
        raise DomainError("unit.not_merged", 422)
    if not _free(db, merged):
        raise Conflict("structure.unit_in_use")
    if not reason.strip():
        ctx = Issues()
        ctx.add(MANUAL, 0, "reason", "required")
        ctx.raise_errors()
    floor = db.get(Floor, merged.floor_id)
    if floor is None or floor.is_archived:
        raise Conflict("structure.parent_archived")
    origin: dict[str, str] = {}
    for event in db.scalars(
        select(AuditEvent).where(
            AuditEvent.entity_type == Unit.__tablename__,
            AuditEvent.entity_id == str(merged.id),
            AuditEvent.action == "unit_merge",
        )
    ):
        origin.update((event.after or {}).get("regions") or {})
    merged.is_archived = True
    audit.record(db, "archive", merged, reason=reason)
    for u in sources:
        u.is_archived = False
        u.merged_into_id = None
        audit.record(db, "restore", u, reason=reason)
    stored: list[str] = []
    try:
        target = str(merged.id)
        moved = retarget.retarget(
            db,
            user,
            floor.id,
            lambda key, current: origin.get(key) if current == target else None,
            "unit_unmerge_regions",
            {"from_unit": target},
            stored,
        )
        audit.record(
            db,
            "unit_unmerge",
            merged,
            after={"to": [str(u.id) for u in sources], "regions": moved},
            reason=reason,
        )
        db.commit()
    except Exception:
        db.rollback()
        configuration.discard_new_objects(stored)
        raise
    return sources


# ------------------------------------------------------------------------------ read models
def structure(db: Session, p: Project) -> list[dict[str, Any]]:
    """Full hierarchy for the authoring screens, archived items included and flagged."""
    out: list[dict[str, Any]] = []
    for b in db.scalars(
        select(Building).where(Building.project_id == p.id).order_by(Building.code)
    ):
        entrances = list(
            db.scalars(select(Entrance).where(Entrance.building_id == b.id).order_by(Entrance.code))
        )
        codes = {e.id: e.code for e in entrances}
        floors = list(
            db.scalars(select(Floor).where(Floor.building_id == b.id).order_by(Floor.level.desc()))
        )
        units = list(db.scalars(select(Unit).where(Unit.building_id == b.id).order_by(Unit.code)))
        out.append(
            {
                "id": b.id,
                "code": b.code,
                "name": b.name,
                "floor_count": b.floor_count,
                "is_archived": b.is_archived,
                "entrances": [
                    {"id": e.id, "code": e.code, "is_archived": e.is_archived} for e in entrances
                ],
                "floors": [
                    {
                        "id": f.id,
                        "level": f.level,
                        "label": f.label,
                        "is_archived": f.is_archived,
                        "units": [
                            {
                                "id": u.id,
                                "code": u.code,
                                "unit_type": u.unit_type,
                                "typology": u.typology,
                                "net_area": dec_str(u.net_area),
                                "gross_area": dec_str(u.gross_area),
                                "contract_area": dec_str(u.contract_area),
                                "orientation": u.orientation,
                                "currency": u.currency,
                                "list_price": dec_str(u.list_price),
                                "status": u.status,
                                "notes": u.notes,
                                "version": u.version,
                                "entrance_code": codes.get(u.entrance_id)
                                if u.entrance_id
                                else None,
                                "is_archived": u.is_archived,
                                "locked": u.status not in EDITABLE,
                                "merged_into_id": u.merged_into_id,
                            }
                            for u in units
                            if u.floor_id == f.id
                        ],
                    }
                    for f in floors
                ],
            }
        )
    return out


HISTORY_TYPES = ("projects", "buildings", "entrances", "floors", "units", "documents")


def history(
    db: Session,
    p: Project,
    entity_type: str | None = None,
    entity_id: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    """Audit events of the project and everything below it, newest first, with actor names."""
    buildings = select(Building.id).where(Building.project_id == p.id)
    ids: dict[str, Any] = {
        "projects": [str(p.id)],
        "buildings": buildings,
        "entrances": select(Entrance.id).where(Entrance.building_id.in_(buildings)),
        "floors": select(Floor.id).where(Floor.building_id.in_(buildings)),
        "units": select(Unit.id).where(Unit.building_id.in_(buildings)),
    }
    ids["documents"] = select(Document.id).where(Document.project_id == p.id)
    conds = []
    for kind, scope in ids.items():
        if entity_type and kind != entity_type:
            continue
        if isinstance(scope, list):
            conds.append((AuditEvent.entity_type == kind) & AuditEvent.entity_id.in_(scope))
        else:
            sub = scope.subquery()
            conds.append(
                (AuditEvent.entity_type == kind)
                & AuditEvent.entity_id.in_(select(cast(sub.c.id, String)))
            )
    if not conds:
        return []
    q = select(AuditEvent).where(or_(*conds)).order_by(AuditEvent.id.desc()).limit(limit)
    if entity_id:
        q = q.where(AuditEvent.entity_id == entity_id)
    events = list(db.scalars(q))
    names = dict(
        db.execute(
            select(User.id, User.full_name).where(
                User.id.in_({e.actor_id for e in events if e.actor_id})
            )
        ).all()
    )
    return [
        {
            "id": e.id,
            "occurred_at": e.occurred_at,
            "actor_id": e.actor_id,
            "actor_name": names.get(e.actor_id) if e.actor_id else None,
            "actor_role": e.actor_role,
            "action": e.action,
            "entity_type": e.entity_type,
            "entity_id": e.entity_id,
            "before": e.before,
            "after": e.after,
            "reason": e.reason,
        }
        for e in events
    ]
