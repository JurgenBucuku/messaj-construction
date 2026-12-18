"""Small helpers shared by the API modules (type aliases, display names, money rounding)."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.rbac import Permission
from app.core.security import require
from app.models.catalog import Building, Floor, Project, Unit
from app.models.crm import Customer
from app.models.identity import User

Db = Annotated[Session, Depends(get_db)]

CENT = Decimal("0.01")


def money(value: Decimal | int | str) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def allowed(permission: Permission) -> Any:
    """`user: allowed(P.X)` - annotated dependency that enforces one permission."""
    return Annotated[User, Depends(require(permission))]


def customer_name(c: Customer | None) -> str:
    if c is None:
        return ""
    if c.company_name:
        return c.company_name
    return " ".join(p for p in (c.first_name, c.last_name) if p) or (c.email or "")


def unit_context(db: Session, unit_ids: set[Any]) -> dict[Any, dict[str, Any]]:
    """unit_id -> {code, floor, project_id, project_code, project_name} in one query."""
    if not unit_ids:
        return {}
    rows = db.execute(
        select(Unit.id, Unit.code, Floor.level, Project.id, Project.code, Project.name)
        .join(Building, Building.id == Unit.building_id)
        .join(Project, Project.id == Building.project_id)
        .join(Floor, Floor.id == Unit.floor_id)
        .where(Unit.id.in_(unit_ids))
    ).all()
    return {
        uid: {
            "unit_code": code,
            "floor": level,
            "project_id": pid,
            "project_code": pcode,
            "project_name": pname,
        }
        for uid, code, level, pid, pcode, pname in rows
    }


def customer_names(db: Session, ids: set[Any]) -> dict[Any, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {
        c.id: customer_name(c) for c in db.scalars(select(Customer).where(Customer.id.in_(ids)))
    }


def user_names(db: Session, ids: set[Any]) -> dict[Any, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(ids)))}
