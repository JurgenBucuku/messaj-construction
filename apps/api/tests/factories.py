from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.db import get_sessionmaker
from app.core.rbac import Role
from app.core.security import create_access_token, hash_password
from app.models import Building, Company, Customer, Floor, Project, Unit, User


def staff_headers(user: User) -> dict[str, str]:
    with get_sessionmaker()() as db:
        token = create_access_token(db, user)
        db.commit()
    return {"Authorization": f"Bearer {token}"}


def make_world(db: Session) -> dict[str, object]:
    company = Company(name="Test Co")
    db.add(company)
    db.flush()
    users = {
        role: User(
            company_id=company.id,
            email=f"{role.value.lower()}@t.test",
            full_name=role.value,
            role=role,
            password_hash=hash_password("pw"),
        )
        for role in Role
    }
    db.add_all(users.values())
    project = Project(company_id=company.id, code="TST", name={"sq": "Test", "en": "Test"})
    db.add(project)
    db.flush()
    building = Building(project_id=project.id, code="B1", name={"sq": "B1", "en": "B1"})
    db.add(building)
    db.flush()
    floor = Floor(building_id=building.id, level=1)
    db.add(floor)
    db.flush()
    unit = Unit(
        building_id=building.id,
        floor_id=floor.id,
        code="A-1.01",
        net_area=Decimal("70"),
        gross_area=Decimal("82"),
        list_price=Decimal("120000"),
    )
    customers = [Customer(company_id=company.id, first_name=f"C{i}") for i in range(2)]
    db.add_all([unit, *customers])
    db.commit()
    return {
        "company": company,
        "users": users,
        "project": project,
        "unit": unit,
        "customers": customers,
    }
