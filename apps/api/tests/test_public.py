"""Public showcase API (v8 landing page): read-only, unauthenticated, no private data."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Unit
from app.models.catalog import UnitStatus

from .factories import make_world

pytestmark = pytest.mark.db


def _units(db: Session, world: dict) -> dict[str, Unit]:
    u0: Unit = world["unit"]  # type: ignore[assignment]
    out = {"avail": u0}
    for code, status in [
        ("A-1.02", UnitStatus.RESERVED),
        ("A-1.03", UnitStatus.SOLD),
        ("A-1.04", UnitStatus.CLEARING),
        ("A-1.05", UnitStatus.BLOCKED),
    ]:
        u = Unit(
            building_id=u0.building_id,
            floor_id=u0.floor_id,
            code=code,
            net_area=Decimal("60"),
            gross_area=Decimal("70"),
            list_price=Decimal("99000"),
            status=status,
        )
        db.add(u)
        out[code] = u
    db.commit()
    return out


def test_public_projects_need_no_login_and_hide_blocked(client: TestClient, db: Session) -> None:
    world = make_world(db)
    _units(db, world)
    r = client.get("/api/v1/public/projects")
    assert r.status_code == 200
    [p] = [x for x in r.json() if x["code"] == "TST"]
    assert p["counts"] is None
    assert p["floors"] == [1]


def test_floor_units_are_status_neutral(client: TestClient, db: Session) -> None:
    world = make_world(db)
    _units(db, world)
    r = client.get("/api/v1/public/projects/TST/floors/1")
    assert r.status_code == 200
    rows = {u["code"]: u for u in r.json()}
    assert "A-1.05" not in rows
    assert {row["status"] for row in rows.values()} == {"INQUIRY"}
    assert all(row["price"] is None for row in rows.values())
    forbidden = {"customer", "customer_id", "sale_id", "reservation", "notes", "version"}
    assert not forbidden & set(rows["A-1.01"])


def test_unit_search_filters_public_area(client: TestClient, db: Session) -> None:
    world = make_world(db)
    _units(db, world)
    r = client.get("/api/v1/public/units", params={"project": "TST", "min_area": 75})
    body = r.json()
    assert body["total"] == 1 and body["items"][0]["code"] == "A-1.01"
    assert client.get("/api/v1/public/units?project=TST").json()["total"] == 4


def test_public_site_can_be_switched_off(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_world(db)
    monkeypatch.setattr(get_settings(), "public_site_enabled", False)
    assert client.get("/api/v1/public/projects").status_code == 404
    assert client.get("/api/v1/public/projects/TST").status_code == 404


def test_public_prices_can_be_hidden(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_world(db)
    monkeypatch.setattr(get_settings(), "public_show_prices", False)
    rows = client.get("/api/v1/public/projects/TST/floors/1").json()
    assert rows[0]["price"] is None


def test_finder_availability_filter_and_compare_ids(client: TestClient, db: Session) -> None:
    world = make_world(db)
    units = _units(db, world)
    base = "/api/v1/public/units"

    def codes(qs: str) -> set[str]:
        r = client.get(f"{base}?{qs}")
        assert r.status_code == 200, r.text
        return {u["code"] for u in r.json()["items"]}

    for private_status in ("reserved", "sold"):
        assert client.get(base, params={"availability": private_status}).status_code == 422
    assert codes("availability=available") == codes("availability=all")
    assert "A-1.05" not in codes("availability=all")
    # Compare/favorites links send comma-separated ids; repeated ids keep working.
    a, b, blocked = units["avail"], units["A-1.02"], units["A-1.05"]
    assert codes(f"ids={a.id},{b.id},not-a-uuid") == {a.code, "A-1.02"}
    assert codes(f"ids={a.id}&ids={b.id}") == {a.code, "A-1.02"}
    assert codes(f"ids={blocked.id}") == set()


def test_opt_in_list_prices_are_independent_of_status(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = make_world(db)
    units = _units(db, world)
    monkeypatch.setattr(get_settings(), "public_show_prices", True)
    unit = units["avail"]
    path = f"/api/v1/public/units/{unit.id}"
    original = client.get(path).json()
    assert Decimal(original["price"]) == Decimal("120000")
    unit.status = UnitStatus.SOLD
    db.commit()
    assert client.get(path).json() == original
    project = world["project"]
    project.public_price_total = False
    project.public_price_per_m2 = False
    db.commit()
    masked = client.get(path).json()
    assert masked["price"] is None and masked["price_per_m2"] is None
