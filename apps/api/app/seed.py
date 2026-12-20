"""Fictional demo data for development and STAGING. Never run against production.

uv run python -m app.seed            # idempotent and additive: each step skips if present
uv run python -m app.seed --reset    # development/staging only: wipes ALL app data first,
                                     # requires MESSAJ_RESET_CONFIRM=delete-demo-data
"""

import random
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.core.rbac import Role
from app.core.security import hash_password
from app.models import Building, Company, Customer, Entrance, Floor, Project, Unit, User
from app.models.catalog import ProjectStatus, UnitStatus

DEMO_PASSWORD = "demo123"
DEMO_USERS = [
    (Role.ADMIN, "admin@messaj.demo", "Admin Demo"),
    (Role.SALES_MANAGER, "manager@messaj.demo", "Menaxher Shitjesh"),
    (Role.SALES_AGENT, "agent@messaj.demo", "Agjent Shitjesh"),
    (Role.FINANCE, "finance@messaj.demo", "Financa Demo"),
    (Role.ARCHITECT, "architect@messaj.demo", "Arkitekt Demo"),
    (Role.VIEWER, "viewer@messaj.demo", "Shikues Demo"),
]
DEMO_PROJECTS = [
    (
        "OBR",
        "Oborri Residence",
        "Tirana · Komuna e Parisit",
        41.322,
        19.797,
        "Q4 2027",
        ["A", "B"],
        5,
    ),
    ("GPK", "Green Park", "Tirana · Liqeni i Thatë", 41.312, 19.818, "Q2 2028", ["A"], 2),
    ("CTG", "City Gardens", "Durrës · Plazh", 41.300, 19.470, "Q1 2027", ["A", "B"], 4),
]
TYPOLOGIES = [("1+1", 58), ("2+1", 86), ("2+1", 92), ("3+1", 124)]


def seed(db: Session) -> None:
    if db.scalar(select(Company).where(Company.name == "Messaj Construction Demo sh.p.k.")):
        print("Demo data already present, skipping.")
        return
    rnd = random.Random(42)
    company = Company(name="Messaj Construction Demo sh.p.k.", tax_id="L00000000A")
    db.add(company)
    db.flush()
    for role, email, name in DEMO_USERS:
        db.add(
            User(
                company_id=company.id,
                email=email,
                full_name=name,
                role=role,
                password_hash=hash_password(DEMO_PASSWORD),
            )
        )
    for code, name, location, lat, lng, completion, entrances, floors in DEMO_PROJECTS:
        project = Project(
            company_id=company.id,
            code=code,
            status=ProjectStatus.IN_SALES,
            name={"sq": name, "en": name},
            description={
                "sq": "Projekt demonstrues me të dhëna fiktive.",
                "en": "Demonstration project with fictional data.",
            },
            city=location.split(" · ")[0],
            address=location,
            latitude=Decimal(str(lat)),
            longitude=Decimal(str(lng)),
            completion_label=completion,
        )
        db.add(project)
        db.flush()
        building = Building(
            project_id=project.id,
            code="B1",
            floor_count=floors,
            name={"sq": "Objekti 1", "en": "Building 1"},
        )
        db.add(building)
        db.flush()
        ents = {c: Entrance(building_id=building.id, code=c) for c in entrances}
        db.add_all(ents.values())
        for level in range(1, floors + 1):
            floor = Floor(
                building_id=building.id,
                level=level,
                label={"sq": f"Kati {level}", "en": f"Floor {level}"},
                facade_shape_id=f"floor-{level}",
            )
            db.add(floor)
            db.flush()
            for ent_code, ent in ents.items():
                for n, (typ, area) in enumerate(TYPOLOGIES, start=1):
                    gross = Decimal(area) + Decimal(rnd.randint(0, 9))
                    db.add(
                        Unit(
                            building_id=building.id,
                            floor_id=floor.id,
                            entrance_id=ent.id,
                            code=f"{ent_code}-{level}.{n:02d}",
                            typology=typ,
                            net_area=(gross * Decimal("0.86")).quantize(Decimal("0.01")),
                            gross_area=gross,
                            orientation=rnd.choice(["N", "S", "E", "W", "SE"]),
                            list_price=(gross * Decimal(rnd.randint(1450, 1900))).quantize(
                                Decimal("1")
                            ),
                            status=rnd.choices(
                                [UnitStatus.AVAILABLE, UnitStatus.SOLD, UnitStatus.CONTRACTED],
                                weights=[70, 20, 10],
                            )[0],
                            plan_shape_id=f"unit-{n}",
                        )
                    )
    for i in range(1, 31):
        db.add(
            Customer(
                company_id=company.id,
                first_name=f"Klient{i}",
                last_name="Demo",
                email=f"klient{i}@example.test",
                phone=f"+355 69 000 {i:04d}",
            )
        )
    db.commit()
    print("Seeded demo company, 6 users (password: demo123), 3 projects, 30 customers.")


def seed_deals(db: Session) -> None:
    """Consistent demo deals built through the real services (idempotent: skips if any sale).

    Units seeded as SOLD/CONTRACTED get a matching sale, signed contract, installment plan
    and receipts; some installments are left overdue so reminders and the dashboard show data.
    """
    from datetime import UTC, date, datetime, timedelta

    from app.models import Customer as CustomerModel
    from app.models import CustomerActivity, DesignRequest, DesignRequestComment, Sale
    from app.models.crm import ActivityKind
    from app.models.design import DesignRequestStatus
    from app.models.sales import PaymentMethod
    from app.modules.inventory.service import reserve_unit
    from app.modules.sales import service as sales

    if db.scalar(select(Sale.id).limit(1)):
        print("Demo deals already present, skipping.")
        return
    rnd = random.Random(7)
    today = datetime.now(UTC).date()
    customers = list(db.scalars(select(CustomerModel).order_by(CustomerModel.email)))
    users = {u.role: u for u in db.scalars(select(User))}
    agent = users[Role.SALES_AGENT]
    target = list(
        db.scalars(
            select(Unit)
            .where(Unit.status.in_([UnitStatus.SOLD, UnitStatus.CONTRACTED]))
            .order_by(Unit.code)
        )
    )
    for n, unit in enumerate(target):
        fully_paid = unit.status == UnitStatus.SOLD
        unit.status = UnitStatus.AVAILABLE  # the service re-derives the status
        db.commit()
        customer = customers[n % len(customers)]
        months_ago = rnd.randint(1, 11)
        start = date(today.year, today.month, 5) - timedelta(days=30 * months_ago)
        price = (unit.list_price or Decimal(100000)) * Decimal(rnd.choice(["1", "0.98", "0.96"]))
        price = price.quantize(Decimal("1"))
        plan = sales.PlanSpec(
            down_payment=(price * Decimal("0.3")).quantize(Decimal("1")),
            installments=rnd.choice([6, 10, 12]),
            first_due=start,
            interval_months=1,
            method=PaymentMethod.BANK,
        )
        db.info.update(actor_id=agent.id, actor_role=agent.role)
        sale = sales.create_sale(
            db,
            unit_id=unit.id,
            customer_id=customer.id,
            final_price=price,
            plan=plan,
            agent_id=agent.id,
        )
        sale.created_at = datetime.combine(start, datetime.min.time(), UTC) - timedelta(days=3)
        db.commit()
        contract = sales.generate_contract(db, sale_id=sale.id, locale=customer.preferred_locale)
        sales.sign_contract(db, contract_id=contract.id, signed_on=start - timedelta(days=2))
        for inst in sales.active_installments(db, sale.id):
            # SOLD: everything paid. CONTRACTED: pay most past-due installments, skip a few.
            if inst.due_date > today or (not fully_paid and rnd.random() < 0.25):
                continue
            sales.record_payment(
                db,
                sale_id=sale.id,
                installment_id=inst.id,
                amount=inst.amount,
                method=PaymentMethod.BANK if rnd.random() < 0.8 else PaymentMethod.CASH,
                received_on=min(inst.due_date + timedelta(days=rnd.randint(0, 6)), today),
                bank_reference=f"BKT-{rnd.randint(100000, 999999)}",
                idempotency_key=f"seed:{inst.id}",
                recorded_by=users[Role.FINANCE].id,
            )
        if fully_paid:
            remaining = [i for i in sales.active_installments(db, sale.id) if i.status != "PAID"]
            for inst in remaining:
                sales.record_payment(
                    db,
                    sale_id=sale.id,
                    installment_id=inst.id,
                    amount=inst.amount,
                    method=PaymentMethod.BANK,
                    received_on=today,
                    bank_reference=f"BKT-{rnd.randint(100000, 999999)}",
                    idempotency_key=f"seed:{inst.id}",
                    recorded_by=users[Role.FINANCE].id,
                )

    available = list(
        db.scalars(select(Unit).where(Unit.status == UnitStatus.AVAILABLE).order_by(Unit.code))
    )
    for k, unit in enumerate(rnd.sample(available, min(12, len(available)))):
        reserve_unit(
            db,
            unit_id=unit.id,
            customer_id=customers[(k + 11) % len(customers)].id,
            agent_id=agent.id,
            days=rnd.choice([1, 2, 5, 7, 14]),
            deposit_amount=Decimal(rnd.choice([2000, 3000, 5000])),
        )

    requests = [
        (
            "Lëvizje e murit të kuzhinës",
            "Klienti kërkon kuzhinë të hapur drejt sallonit.",
            DesignRequestStatus.IN_REVIEW,
        ),
        (
            "Shtim i një banjoje",
            "Ndarje e dhomës së gjumit për banjo të dytë.",
            DesignRequestStatus.OPEN,
        ),
        (
            "Bashkim i dy dhomave",
            "Dhoma e fëmijëve bashkohet me studion.",
            DesignRequestStatus.APPROVED,
        ),
        (
            "Zgjerim i ballkonit",
            "Kërkesë për xham rrëshqitës në ballkon.",
            DesignRequestStatus.REJECTED,
        ),
    ]
    sold = list(db.scalars(select(Sale).limit(len(requests))))
    architect = users[Role.ARCHITECT]
    for sale, (title, desc, st) in zip(sold, requests, strict=False):
        r = DesignRequest(
            unit_id=sale.unit_id,
            customer_id=sale.customer_id,
            requested_by=users[Role.SALES_MANAGER].id,
            architect_id=architect.id if st != DesignRequestStatus.OPEN else None,
            title=title,
            description=desc,
            status=st,
        )
        db.add(r)
        db.flush()
        db.add(
            DesignRequestComment(
                request_id=r.id,
                author_id=architect.id,
                body="Po verifikojmë ndikimin në instalimet dhe strukturën.",
            )
        )
    kinds = list(ActivityKind)
    for i, c in enumerate(customers[:20]):
        for k in range(2):
            db.add(
                CustomerActivity(
                    customer_id=c.id,
                    user_id=agent.id,
                    kind=kinds[(i + k) % len(kinds)],
                    note=rnd.choice(
                        [
                            "Vizitë në kantier me familjen.",
                            "Kërkoi planimetrinë e katit 3 në PDF.",
                            "Telefonatë: interes për 2+1 me orientim jugor.",
                            "Dërguar oferta me plan pagese 12 këste.",
                        ]
                    ),
                )
            )
    db.commit()
    print(
        f"Seeded {len(target)} sales with contracts/installments/receipts, reservations, "
        "design requests and CRM activities."
    )


DEMO_PDF_NOTE = "Dokument demonstrues - te dhena fiktive / Demonstration document - fictional data"


def _demo_pdf(title: str, ref: str) -> bytes:
    from app.modules.reporting.exporters import to_pdf

    cols = [{"key": "k", "label": "Fusha"}, {"key": "v", "label": "Vlera"}]
    rows = [{"k": "Referenca", "v": ref}, {"k": "Shenim", "v": DEMO_PDF_NOTE}]
    return to_pdf(title, DEMO_PDF_NOTE, cols, rows, None)


def seed_v8(db: Session) -> None:
    """V8 demo data (FR-014..FR-025), additive: every step checks its own marker and skips
    when already present, so it is safe on an existing development database."""
    from datetime import UTC, date, datetime, timedelta

    from app.models import Reservation, Sale
    from app.models.catalog import UnitType
    from app.models.clearing import ClearingAgreement, ClearingItemCategory, SettlementKind
    from app.models.documents import Document, DocumentType
    from app.models.integration import SyncRun
    from app.models.notes import EntityNote, NoteEntity, NoteVisibility
    from app.models.sales import (
        ApprovalStatus,
        Contract,
        ContractStatus,
        ContractType,
        PaymentMethod,
        ReservationStatus,
        SaleStatus,
        SettlementMethod,
    )
    from app.modules.clearing import service as clearing
    from app.modules.inventory.service import decide_discount, update_terms
    from app.modules.sales import contracts
    from app.modules.sales import service as sales
    from app.modules.sales.terms import MethodSplit, ScheduleItem

    company = db.scalar(select(Company).where(Company.name == "Messaj Construction Demo sh.p.k."))
    if company is None:
        return
    rnd = random.Random(8)
    today = datetime.now(UTC).date()
    users = {u.role: u for u in db.scalars(select(User).where(User.company_id == company.id))}
    manager, finance, agent = (
        users[Role.SALES_MANAGER],
        users[Role.FINANCE],
        users[Role.SALES_AGENT],
    )
    admin = users[Role.ADMIN]
    projects = {
        p.code: p for p in db.scalars(select(Project).where(Project.company_id == company.id))
    }
    customers = list(db.scalars(select(Customer).order_by(Customer.email)))
    q2 = Decimal("0.01")

    # 1) Inventory: basements (parking/storage), ground-floor commercial, second buildings.
    has_v8_units = db.scalar(
        select(Unit.id)
        .join(Building, Building.id == Unit.building_id)
        .join(Project, Project.id == Building.project_id)
        .where(Project.company_id == company.id, Unit.unit_type == UnitType.PARKING)
        .limit(1)
    )
    if has_v8_units is None:
        added = 0

        def add_floor(building: Building, level: int) -> Floor:
            existing = db.scalar(
                select(Floor).where(Floor.building_id == building.id, Floor.level == level)
            )
            if existing:
                return existing
            label = (
                {"sq": f"Kati {level}", "en": f"Floor {level}"}
                if level > 0
                else {"sq": "Përdhe", "en": "Ground floor"}
                if level == 0
                else {"sq": f"Nëntoka {-level}", "en": f"Basement {-level}"}
            )
            f = Floor(
                building_id=building.id,
                level=level,
                label=label,
                facade_shape_id=f"floor-{level}"
                if level > 0
                else ("floor-g" if level == 0 else f"floor-b{-level}"),
            )
            db.add(f)
            db.flush()
            return f

        def add_unit(
            b: Building,
            f: Floor,
            code: str,
            kind: UnitType,
            typ: str | None,
            gross: Decimal,
            ppm2: int,
            shape: str,
        ) -> None:
            nonlocal added
            db.add(
                Unit(
                    building_id=b.id,
                    floor_id=f.id,
                    code=code,
                    unit_type=kind,
                    typology=typ,
                    net_area=(gross * Decimal("0.9")).quantize(q2),
                    gross_area=gross,
                    contract_area=gross,
                    list_price=(gross * ppm2).quantize(Decimal("1")),
                    status=UnitStatus.AVAILABLE,
                    plan_shape_id=shape,
                )
            )
            added += 1

        for code, project in projects.items():
            b1 = db.scalar(select(Building).where(Building.project_id == project.id))
            if b1 is None:
                continue
            base = add_floor(b1, -1)
            for n in range(1, 15):
                add_unit(
                    b1,
                    base,
                    f"P-{n:02d}",
                    UnitType.PARKING,
                    None,
                    Decimal("12.50"),
                    rnd.randint(700, 950),
                    f"unit-p{n}",
                )
            for n in range(1, 7):
                add_unit(
                    b1,
                    base,
                    f"S-{n:02d}",
                    UnitType.STORAGE,
                    None,
                    Decimal(rnd.randint(4, 9)),
                    rnd.randint(600, 800),
                    f"unit-s{n}",
                )
            if code in ("OBR", "CTG"):
                ground = add_floor(b1, 0)
                for n in range(1, 5):
                    add_unit(
                        b1,
                        ground,
                        f"K-0.{n:02d}",
                        UnitType.COMMERCIAL,
                        None,
                        Decimal(rnd.randint(60, 140)),
                        rnd.randint(2200, 2800),
                        f"unit-{n}",
                    )
            if code in ("OBR", "GPK"):
                floors = 6 if code == "OBR" else 1
                b2 = Building(
                    project_id=project.id,
                    code="B2",
                    floor_count=floors,
                    name={"sq": "Objekti 2", "en": "Building 2"},
                )
                db.add(b2)
                db.flush()
                ent = Entrance(building_id=b2.id, code="C")
                db.add(ent)
                db.flush()
                for level in range(1, floors + 1):
                    fl = add_floor(b2, level)
                    for n, (typ, area) in enumerate(TYPOLOGIES, start=1):
                        gross = Decimal(area) + Decimal(rnd.randint(0, 9))
                        db.add(
                            Unit(
                                building_id=b2.id,
                                floor_id=fl.id,
                                entrance_id=ent.id,
                                code=f"C-{level}.{n:02d}",
                                unit_type=UnitType.APARTMENT,
                                typology=typ,
                                net_area=(gross * Decimal("0.86")).quantize(q2),
                                gross_area=gross,
                                contract_area=gross,
                                orientation=rnd.choice(["N", "S", "E", "W", "SE"]),
                                list_price=(gross * rnd.randint(1500, 1950)).quantize(Decimal("1")),
                                status=UnitStatus.AVAILABLE,
                                plan_shape_id=f"unit-{n}",
                            )
                        )
                        added += 1
                if code == "OBR":
                    ground = add_floor(b2, 0)
                    for n in range(1, 5):
                        add_unit(
                            b2,
                            ground,
                            f"KC-0.{n:02d}",
                            UnitType.COMMERCIAL,
                            None,
                            Decimal(rnd.randint(55, 120)),
                            rnd.randint(2200, 2700),
                            f"unit-{n}",
                        )
        db.commit()
        print(f"v8: added {added} units (parking, storage, commercial, buildings B2).")

    def schedule_for(
        total: Decimal, mixed: bool, start: date
    ) -> tuple[list[ScheduleItem], MethodSplit]:
        first = (total * Decimal("0.3")).quantize(q2)
        rest = total - first
        n = 4
        part = (rest / n).quantize(q2)
        items = [ScheduleItem(start, first, PaymentMethod.BANK, "Kapar")]
        for k in range(n):
            amt = part if k < n - 1 else rest - part * (n - 1)
            method = PaymentMethod.CASH if mixed and k % 2 == 1 else PaymentMethod.BANK
            items.append(
                ScheduleItem(sales.add_months(start, k + 1), amt, method, f"Kësti {k + 1}")
            )
        bank = sum((i.amount for i in items if i.method == PaymentMethod.BANK), Decimal(0))
        cash = sum((i.amount for i in items if i.method == PaymentMethod.CASH), Decimal(0))
        return items, MethodSplit(bank, cash, Decimal(0))

    # 2) Negotiated price per m2 and agreed schedules on open reservations (FR-014/015).
    if (
        db.scalar(
            select(Reservation.id).where(Reservation.negotiated_price_per_m2.is_not(None)).limit(1)
        )
        is None
    ):
        db.info.update(actor_id=manager.id, actor_role=manager.role)
        open_res = list(
            db.scalars(
                select(Reservation)
                .where(Reservation.status == ReservationStatus.ACTIVE)
                .order_by(Reservation.created_at)
            )
        )
        discounts = [
            Decimal("0.02"),
            Decimal("0.03"),
            Decimal("0.08"),
            Decimal("0.01"),
            Decimal("0.09"),
            Decimal("0.04"),
        ]
        for k, r in enumerate(open_res[: len(discounts)]):
            unit = db.get(Unit, r.unit_id)
            if unit is None or not unit.list_price:
                continue
            barea = unit.billable_area
            ppm2 = (unit.list_price / barea * (1 - discounts[k])).quantize(q2)
            total = (barea * ppm2).quantize(q2)
            mixed = k % 2 == 0
            items, split = schedule_for(total, mixed, today + timedelta(days=7))
            update_terms(
                db,
                reservation_id=r.id,
                negotiated_price_per_m2=ppm2,
                settlement_method=SettlementMethod.MIXED if mixed else SettlementMethod.BANK,
                schedule=items,
                planned=split if mixed else None,
                expected_total=total,
                reason="Çmim i negociuar (demo)",
            )
        # One large discount approved by the manager, the other left pending (four-eyes).
        pending = [r for r in open_res if r.approval_status == ApprovalStatus.PENDING]
        if pending:
            decide_discount(
                db,
                reservation_id=pending[0].id,
                approver_id=admin.id,
                approve=True,
                note="Miratuar për klient të përsëritur (demo)",
            )
        db.commit()
        print("v8: negotiated terms on reservations.")

    # 3) Sales on the new units with negotiated price and a mixed bank/cash schedule.
    if db.scalar(select(Sale.id).where(Sale.negotiated_price_per_m2.is_not(None)).limit(1)) is None:
        db.info.update(actor_id=agent.id, actor_role=agent.role)
        new_units = list(
            db.scalars(
                select(Unit)
                .where(Unit.code.like("C-%"), Unit.status == UnitStatus.AVAILABLE)
                .order_by(Unit.code)
                .limit(6)
            )
        )
        for k, unit in enumerate(new_units):
            barea = unit.billable_area
            ppm2 = (Decimal(unit.list_price or 0) / barea * Decimal("0.98")).quantize(q2)
            total = (barea * ppm2).quantize(q2)
            start = today - timedelta(days=45 - 10 * k)
            items, split = schedule_for(total, True, start)
            sale = sales.create_sale(
                db,
                unit_id=unit.id,
                customer_id=customers[(k + 3) % len(customers)].id,
                agent_id=agent.id,
                negotiated_price_per_m2=ppm2,
                settlement_method=SettlementMethod.MIXED,
                schedule=items,
                planned=split,
            )
            c = sales.generate_contract(db, sale_id=sale.id, locale="sq")
            sales.sign_contract(db, contract_id=c.id, signed_on=start - timedelta(days=1))
            for inst in sales.active_installments(db, sale.id):
                if inst.due_date <= today:
                    sales.record_payment(
                        db,
                        sale_id=sale.id,
                        installment_id=inst.id,
                        amount=inst.amount,
                        method=PaymentMethod(inst.planned_method or "BANK"),
                        received_on=inst.due_date,
                        bank_reference=f"BKT-{rnd.randint(100000, 999999)}"
                        if inst.planned_method != PaymentMethod.CASH
                        else None,
                        idempotency_key=f"seed8:{inst.id}",
                        recorded_by=finance.id,
                    )
        print(f"v8: {len(new_units)} sales with negotiated price and mixed schedules.")

    # 4) Contract lifecycle: final contracts, Rep./Kol. register, one revocation (FR-016/023).
    if (
        db.scalar(select(Contract.id).where(Contract.contract_type == ContractType.FINAL).limit(1))
        is None
    ):
        db.info.update(actor_id=finance.id, actor_role=finance.role)
        signed = list(
            db.scalars(
                select(Contract)
                .join(Sale, Sale.id == Contract.sale_id)
                .where(
                    Contract.contract_type == ContractType.PROMISE,
                    Contract.status == ContractStatus.SIGNED,
                )
                .order_by(Contract.number)
            )
        )
        notaries = ["Noter Demo A", "Noter Demo B", "Noter Demo C"]
        for k, c in enumerate(signed[:14]):
            signed_on = c.signed_at.date() if c.signed_at else today
            contracts.update_register(
                db,
                contract_id=c.id,
                fields={
                    "rep_number": f"{1200 + k}/{signed_on.year % 100}",
                    "kol_number": f"{300 + k:04d}",
                    "notary_name": notaries[k % 3],
                    "notarized_on": signed_on,
                },
            )
        sold = [
            c for c in signed if (s := db.get(Sale, c.sale_id)) and s.status == SaleStatus.COMPLETED
        ]
        for k, c in enumerate(sold[:5]):
            final = contracts.create_final(db, promise_id=c.id)
            contracts.sign(db, contract_id=final.id, signed_on=today - timedelta(days=k))
            contracts.update_register(
                db,
                contract_id=final.id,
                fields={
                    "rep_number": f"{2400 + k}/{today.year % 100}",
                    "kol_number": f"{900 + k:04d}",
                    "notary_name": notaries[k % 3],
                    "notarized_on": today - timedelta(days=k),
                },
            )
        partial = [
            c
            for c in signed[14:]
            if (s := db.get(Sale, c.sale_id)) and s.status == SaleStatus.CONTRACTED
        ]
        if partial:
            target = partial[0]
            rev = contracts.request_revocation(
                db,
                contract_id=target.id,
                reason="Klienti tërhiqet nga blerja (demo)",
                refund_amount=None,
                requested_by=finance.id,
            )
            contracts.decide_revocation(
                db,
                revocation_id=rev.id,
                approver_id=manager.id,
                approve=True,
                review={f: True for f in contracts.REVIEW_FLAGS},
                note="Rishikim financiar i plotë (demo); njësia mbetet e bllokuar.",
            )
            if len(partial) > 1:  # a second request left waiting for approval
                contracts.request_revocation(
                    db,
                    contract_id=partial[1].id,
                    reason="Kërkesë e klientit për anulim (demo)",
                    refund_amount=None,
                    requested_by=finance.id,
                )
        db.commit()
        print("v8: final contracts, Rep./Kol. register and revocations.")

    # 5) Clearing agreements (FR-025): one approved and partially settled, one pending.
    if db.scalar(select(ClearingAgreement.id).limit(1)) is None:
        from app.modules.clearing.router import ContractIn
        from app.modules.clearing.router import generate_contract as clearing_contract

        db.info.update(actor_id=manager.id, actor_role=manager.role)

        def free_units(project_code: str, pattern: str, n: int) -> list[Unit]:
            if project_code not in projects:  # demo project removed from this database
                return []
            return list(
                db.scalars(
                    select(Unit)
                    .join(Building, Building.id == Unit.building_id)
                    .where(
                        Building.project_id == projects[project_code].id,
                        Unit.code.like(pattern),
                        Unit.status == UnitStatus.AVAILABLE,
                    )
                    .order_by(Unit.code.desc())
                    .limit(n)
                )
            )

        units1 = free_units("OBR", "C-%", 2)
        if units1:
            value = sum((Decimal(u.list_price or 0) for u in units1), Decimal(0))
            a = clearing.create_agreement(
                db,
                company_id=company.id,
                created_by=manager.id,
                partner_name="Ndërtimi Demo shpk",
                partner_tax_id="K00000001A",
                customer_id=None,
                project_id=projects["OBR"].id,
                building_id=None,
                agreement_date=today - timedelta(days=60),
                expected_completion=today + timedelta(days=120),
                difference_settlement_method=SettlementMethod.BANK,
                units=[clearing.UnitSpec(u.id, Decimal(u.list_price or 0)) for u in units1],
                items=[
                    clearing.ItemSpec(
                        ClearingItemCategory.CONSTRUCTION_WORKS,
                        "Punime fasade (demo)",
                        (value * Decimal("0.6")).quantize(q2),
                    ),
                    clearing.ItemSpec(
                        ClearingItemCategory.MATERIALS,
                        "Furnizim me hekur (demo)",
                        (value * Decimal("0.3")).quantize(q2),
                    ),
                ],
            )
            clearing.submit(db, agreement_id=a.id)
            clearing.decide(
                db, agreement_id=a.id, approver_id=admin.id, approve=True, note="Miratuar (demo)"
            )
            clearing.record_settlement(
                db,
                agreement_id=a.id,
                kind=SettlementKind.COMPENSATION,
                amount=(value * Decimal("0.35")).quantize(q2),
                settled_on=today - timedelta(days=20),
                idempotency_key="seed8:clr1:comp1",
                recorded_by=finance.id,
                reference="Situacion punimesh nr. 1 (demo)",
            )
            clearing_contract(a.id, ContractIn(locale="sq"), db, manager)
        units2 = free_units("CTG", "P-%", 1) + free_units("CTG", "S-%", 1)
        if units2:
            value = sum((Decimal(u.list_price or 0) for u in units2), Decimal(0))
            b = clearing.create_agreement(
                db,
                company_id=company.id,
                created_by=manager.id,
                partner_name="Furnitor Demo shpk",
                partner_tax_id="K00000002B",
                customer_id=None,
                project_id=projects["CTG"].id,
                building_id=None,
                agreement_date=today - timedelta(days=5),
                expected_completion=today + timedelta(days=60),
                difference_settlement_method=SettlementMethod.CASH,
                units=[clearing.UnitSpec(u.id, Decimal(u.list_price or 0)) for u in units2],
                items=[
                    clearing.ItemSpec(
                        ClearingItemCategory.SUPPLIER_SERVICES,
                        "Dyer dhe dritare (demo)",
                        value + Decimal(1500),
                    )
                ],
            )
            clearing.submit(db, agreement_id=b.id)
        db.commit()
        print("v8: clearing agreements.")

    # 6) Internal and customer-visible notes (FR-017).
    if db.scalar(select(EntityNote.id).limit(1)) is None:
        texts = [
            "Klienti preferon komunikim me email.",
            "Pagesa e këstit të dytë do të bëhet me transfertë nga jashtë.",
            "Kërkon parkim pranë ashensorit.",
            "Të verifikohet dokumenti i identitetit para nënshkrimit.",
        ]
        for k, s in enumerate(db.scalars(select(Sale).order_by(Sale.created_at).limit(10))):
            db.add(
                EntityNote(
                    entity_type=NoteEntity.SALE,
                    entity_id=s.id,
                    author_id=agent.id,
                    visibility=NoteVisibility.INTERNAL,
                    body=texts[k % len(texts)],
                )
            )
        for r in db.scalars(
            select(Reservation).where(Reservation.status == ReservationStatus.ACTIVE).limit(5)
        ):
            db.add(
                EntityNote(
                    entity_type=NoteEntity.RESERVATION,
                    entity_id=r.id,
                    author_id=agent.id,
                    visibility=NoteVisibility.INTERNAL,
                    body="Klienti do të konfirmojë brenda javës.",
                )
            )
        if customers:
            db.add(
                EntityNote(
                    entity_type=NoteEntity.CUSTOMER,
                    entity_id=customers[0].id,
                    author_id=manager.id,
                    visibility=NoteVisibility.CUSTOMER_VISIBLE,
                    title="Njoftim",
                    body="Takimi për dorëzimin e çelësave: java e ardhshme.",
                )
            )
        for a in db.scalars(select(ClearingAgreement)):
            db.add(
                EntityNote(
                    entity_type=NoteEntity.CLEARING,
                    entity_id=a.id,
                    author_id=finance.id,
                    visibility=NoteVisibility.INTERNAL,
                    body="Situacioni i punimeve verifikohet nga mbikëqyrësi (demo).",
                )
            )
        db.commit()
        print("v8: notes.")

    # 7) Fictional sample documents in private storage (FR-024).
    if db.scalar(select(Document.id).limit(1)) is None:
        from app.modules.documents.router import store_document

        try:
            db.info.update(actor_id=finance.id, actor_role=finance.role)
            for c in db.scalars(select(Contract).where(Contract.rep_number.is_not(None)).limit(6)):
                kind = {
                    ContractType.FINAL: DocumentType.FINAL_CONTRACT,
                    ContractType.CLEARING: DocumentType.CLEARING_AGREEMENT,
                }.get(c.contract_type, DocumentType.PROMISE_CONTRACT)
                store_document(
                    db,
                    data=_demo_pdf(f"Kontrate {c.number}", c.number),
                    filename=f"{c.number}.pdf",
                    doc_type=kind,
                    uploaded_by=finance.id,
                    contract_id=c.id,
                )
            for a in db.scalars(select(ClearingAgreement).limit(1)):
                store_document(
                    db,
                    data=_demo_pdf("Situacion punimesh", a.number),
                    filename=f"situacion-{a.number}.pdf",
                    doc_type=DocumentType.WORKS_CERTIFICATE,
                    uploaded_by=finance.id,
                    clearing_agreement_id=a.id,
                )
            db.commit()
            print("v8: sample documents.")
        except Exception as exc:  # storage may be unavailable in a bare local setup
            db.rollback()
            print(f"v8: sample documents skipped ({type(exc).__name__}).")

    # 8) Alpha mappings and one READ-only reconciliation against the mock (FR-022).
    if get_settings().alpha_mode == "mock" and db.scalar(select(SyncRun.id).limit(1)) is None:
        from app.modules.integrations.alpha import service as alpha

        for k, cust in enumerate(customers[:15], start=1):
            alpha.set_mapping(db, cust.id, f"K-{k:04d}")
        alpha.run_reconciliation(db, admin.id)
        db.commit()
        print("v8: Alpha mock mappings and reconciliation (no data was sent to Alpha).")


def seed_portal(db: Session) -> None:
    """Public website, Customer Portal and Customer Requests demo data (additive)."""
    from datetime import UTC, date, datetime, timedelta

    from sqlalchemy import func

    from app.models import Sale
    from app.models.documents import Document, DocumentType
    from app.models.notes import EntityNote, NoteEntity, NoteVisibility
    from app.models.requests import CustomerRequest, RequestKind
    from app.models.sales import SaleStatus
    from app.modules.requests import service as requests

    # 1) Public presentation of the demo projects (managed from the ERP afterwards).
    amenities = {
        "sq": ["Parkim nëntokësor", "Ashensor", "Kopsht i brendshëm", "Siguri 24/7"],
        "en": ["Underground parking", "Lift", "Inner garden", "24/7 security"],
    }
    projects = list(db.scalars(select(Project).order_by(Project.code)))
    for p in projects:
        if p.amenities is None:
            p.amenities = amenities
    if projects and not any(p.is_featured for p in projects):
        next((p for p in projects if p.code == "OBR"), projects[0]).is_featured = True
    db.commit()

    # 2) Demo customer account linked to a customer that holds a live sale.
    email = "customer@messaj.demo"
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        sale = db.scalar(
            select(Sale)
            .where(Sale.status.in_([SaleStatus.CONTRACTED, SaleStatus.COMPLETED]))
            .where(
                ~Sale.customer_id.in_(select(User.customer_id).where(User.customer_id.is_not(None)))
            )
            .order_by(Sale.created_at)
            .limit(1)
        )
        company = db.scalar(select(Company).limit(1))
        if sale is None or company is None:
            print("portal: no sale to link the demo customer to; skipped.")
            return
        customer = db.get(Customer, sale.customer_id)
        assert customer is not None
        user = User(
            company_id=company.id,
            email=email,
            full_name=customer.company_name
            or f"{customer.first_name or ''} {customer.last_name or ''}".strip()
            or "Klient Demo",
            password_hash=hash_password(DEMO_PASSWORD),
            role=Role.CUSTOMER,
            customer_id=customer.id,
            email_verified_at=datetime.now(UTC),
        )
        db.add(user)
        # Share what the customer may see: their contract documents and one update.
        for doc in db.scalars(select(Document).where(Document.sale_id == sale.id)):
            doc.customer_visible = True
        db.add(
            EntityNote(
                entity_type=NoteEntity.CUSTOMER,
                entity_id=customer.id,
                visibility=NoteVisibility.CUSTOMER_VISIBLE,
                title="Mirë se vini në portal",
                body="Këtu do të gjeni pagesat, dokumentet dhe statusin e kërkesave tuaja.",
                author_id=db.scalar(select(User.id).where(User.role == Role.SALES_MANAGER)),
            )
        )
        db.commit()
        print(f"portal: demo customer {email} (password: {DEMO_PASSWORD}).")

    # 3) One shared document so the portal's Documents tab is not empty.
    from app.models.sales import Contract
    from app.modules.documents.router import store_document

    if user.customer_id is not None and not db.scalar(
        select(Document.id).where(
            Document.customer_visible.is_(True), Document.customer_id == user.customer_id
        )
    ):
        sale_id = db.scalar(
            select(Sale.id).where(Sale.customer_id == user.customer_id).order_by(Sale.created_at)
        )
        contract_id = (
            db.scalar(select(Contract.id).where(Contract.sale_id == sale_id).limit(1))
            if sale_id
            else None
        )
        try:
            doc = store_document(
                db,
                data=_demo_pdf("Plani i pagesave", "PORTAL-DEMO"),
                filename="plani-i-pagesave-demo.pdf",
                doc_type=DocumentType.OTHER,
                uploaded_by=None,
                customer_id=user.customer_id,
                sale_id=sale_id,
                contract_id=contract_id,
            )
            doc.customer_visible = True
            db.commit()
            print("portal: one demo document shared with the demo customer.")
        except Exception as exc:  # storage may be unavailable in a bare local setup
            db.rollback()
            print(f"portal: demo document skipped ({type(exc).__name__}).")

    # 4) A few requests so the staff queue is not empty (none of them touches inventory).
    if db.scalar(select(func.count()).select_from(CustomerRequest)) == 0:
        free = list(
            db.scalars(
                select(Unit).where(Unit.status == UnitStatus.AVAILABLE).order_by(Unit.code).limit(3)
            )
        )
        if len(free) >= 3:
            soon = date.today() + timedelta(days=3)
            requests.create(
                db,
                kind=RequestKind.RESERVATION,
                customer_id=user.customer_id,
                actor_id=user.id,
                unit_id=free[0].id,
                message="Dëshiroj ta rezervoj këtë apartament.",
                consent=True,
                source="PORTAL",
            )
            requests.create(
                db,
                kind=RequestKind.VISIT,
                customer_id=None,
                actor_id=None,
                unit_id=free[1].id,
                preferred_date=soon,
                preferred_slot="afternoon",
                contact_name="Vizitor Demo",
                contact_email="visitor@example.com",
                consent=True,
            )
            requests.create(
                db,
                kind=RequestKind.INFORMATION,
                customer_id=None,
                actor_id=None,
                unit_id=free[2].id,
                message="A ka mundësi pagese me këste?",
                contact_name="Pyetës Demo",
                contact_email="question@example.com",
                consent=True,
                locale="en",
            )
            print("portal: 3 sample customer requests (pending; inventory unchanged).")


# Real photographs used as the facade of the first building of each demo project. The quad is the
# building face in photo pixels: (top-left, top-right, bottom-right, bottom-left). Floor bands are
# interpolated between the left and right edges, so they are approximate (illustrative).
Polyline = list[tuple[float, float]]
# (file, roofline, groundline, cut fractions top->bottom, image size). The floor boundaries are the
# roofline and groundline blended at the given fractions (0 = roof, 1 = ground), so each floor
# polygon spans the whole visible facade, corner included. Fractions are read off the pictures.
PHOTO_FACADES: dict[str, list[tuple[str, Polyline, Polyline, list[float] | None, tuple[int, int]]]] = {
    "OBR": [
        (
            "obr.webp",
            [(172, 128), (410, 105), (478, 75), (578, 57), (765, 205)],
            [(175, 515), (410, 515), (478, 515), (578, 505), (765, 492)],
            [0, 0.144, 0.288, 0.432, 0.576, 0.72, 1],
            (900, 600),
        ),
        (
            "obr-2.webp",
            [(190, 285), (405, 127), (605, 295)],
            [(190, 540), (405, 565), (605, 545)],
            [0, 0.103, 0.207, 0.31, 0.413, 0.517, 0.62, 1],
            (1000, 671),
        ),
    ],
    "GPK": [
        (
            "gpk.webp",
            [(175, 100), (825, 150)],
            [(175, 412), (825, 420)],
            [0, 0.58, 1],
            (1000, 596),
        ),
        ("gpk-2.webp", [(75, 262), (835, 282)], [(85, 410), (835, 395)], None, (1000, 585)),
    ],
    "CTG": [
        (
            "ctg.webp",
            [(125, 232), (565, 57), (950, 255)],
            [(125, 492), (565, 498), (950, 492)],
            [0, 0.256, 0.426, 0.601, 0.771, 1],
            (1080, 608),
        )
    ],
}


# Extra drawings (3D model, elevations, plan) shown in the project gallery after the cover render.
EXTRA_GALLERY: dict[str, list[str]] = {
    "GPK": ["gpk-2.webp", "gpk-3d.webp", "gpk-elevations.webp", "gpk-2-3d.webp", "gpk-2-plan.webp"],
}


def _at(line: Polyline, x: float) -> float:
    for (x0, y0), (x1, y1) in zip(line, line[1:], strict=False):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * ((x - x0) / (x1 - x0) if x1 != x0 else 0)
    return line[0][1] if x < line[0][0] else line[-1][1]


def _photo_bands(
    roof: Polyline,
    ground: Polyline,
    cuts: list[float] | None,
    levels: list[int],
    size: tuple[int, int],
) -> dict[int, list[list[float]]]:
    """One polygon per floor level (highest level at the roof), spanning the whole facade."""
    n = max(len(levels), 1)
    if cuts is None or len(cuts) != n + 1:
        cuts = [i / n for i in range(n + 1)]
    xs = sorted({x for x, _ in roof} | {x for x, _ in ground})

    def boundary(f: float) -> Polyline:
        return [(x, _at(roof, x) + (_at(ground, x) - _at(roof, x)) * f) for x in xs]

    def norm(x: float, y: float) -> list[float]:
        return [round(min(max(x / size[0], 0.0), 1.0), 4), round(min(max(y / size[1], 0.0), 1.0), 4)]

    out: dict[int, list[list[float]]] = {}
    for i, lv in enumerate(sorted(levels, reverse=True)):  # i = 0 is the top floor
        top, bottom = boundary(cuts[i]), boundary(cuts[i + 1])
        out[lv] = [norm(x, y) for x, y in top] + [norm(x, y) for x, y in reversed(bottom)]
    return out


def _floor_title(level: int) -> str:
    if level == 0:
        return "Përdhe · Ground floor"
    if level < 0:
        return f"Nëntokë {-level} · Basement {-level}"
    return f"Kati {level} · Floor {level}"


def seed_architecture(db: Session) -> None:
    """Fictional, clearly labelled staging drawings for every demo project (idempotent).

    Per project: a gallery (one photo-like render + three illustrations in the project's
    own palette), a facade per building with one polygon per visible floor, an illustrative
    floor plan per floor with one polygon per unit, and a plan per unit. Everything is
    flagged ``illustrative`` so the public site never presents it as a verified asset, and
    it goes through the same sanitizer as staff uploads.
    """
    import hashlib
    import uuid
    from pathlib import Path

    from app import staging_art as art
    from app.core import storage
    from app.models.catalog import ArchitecturalAsset, MediaAsset, MediaKind
    from app.modules.design.assets import inspect_file

    company = db.scalar(select(Company).where(Company.name == "Messaj Construction Demo sh.p.k."))
    if company is None:
        return
    architect = db.scalar(select(User).where(User.email == "architect@messaj.demo"))
    photos = Path(__file__).parent / "staging_media"
    projects = list(
        db.scalars(select(Project).where(Project.company_id == company.id).order_by(Project.code))
    )
    for variant, project in enumerate(projects):
        exists = db.scalar(
            select(MediaAsset.id)
            .join(ArchitecturalAsset, ArchitecturalAsset.id == MediaAsset.id)
            .where(MediaAsset.project_id == project.id)
            .limit(1)
        )
        if exists:
            continue
        pal = art.palette(project.code)
        name = project.name.get("en") or project.code
        count = 0

        def add(
            building: Building,
            kind: MediaKind,
            raw: bytes,
            filename: str,
            *,
            floor: Floor | None = None,
            unit: Unit | None = None,
            polygons: dict[str, list[list[float]]] | None = None,
            position: int = 0,
        ) -> None:
            # Called only within the current loop iteration, so `project` is the right one.
            nonlocal count
            data, mime, w, h = inspect_file(raw)
            uid = uuid.uuid4()
            key = f"architecture/{project.id}/{uid}"  # noqa: B023
            storage.put_object(key, data, mime)
            db.add(
                MediaAsset(
                    id=uid,
                    project_id=project.id,  # noqa: B023
                    kind=kind,
                    storage_key=key,
                    content_type=mime,
                    size_bytes=len(data),
                    sha256=hashlib.sha256(data).hexdigest(),
                    uploaded_by=architect.id if architect else None,
                )
            )
            db.flush()
            db.add(
                ArchitecturalAsset(
                    id=uid,
                    building_id=building.id,
                    floor_id=floor.id if floor else None,
                    unit_id=unit.id if unit else None,
                    filename=filename,
                    width=w,
                    height=h,
                    version=1,
                    revision=1,
                    published=True,
                    review_status="PUBLISHED",
                    position=position,
                    polygons=polygons or {},
                    regions={k: {"target_id": k, "points": v} for k, v in polygons.items()}
                    if polygons
                    else None,
                    common_entrances=kind in (MediaKind.RENDER, MediaKind.FLOOR_PLAN_SVG),
                    illustrative=True,
                )
            )
            count += 1

        buildings = list(
            db.scalars(
                select(Building).where(Building.project_id == project.id).order_by(Building.code)
            )
        )
        if not buildings:
            continue
        try:
            first_levels = list(
                db.scalars(select(Floor.level).where(Floor.building_id == buildings[0].id))
            )
            photo = photos / f"{project.code.lower()}.webp"
            pos = 0
            if photo.exists():
                add(
                    buildings[0],
                    MediaKind.GALLERY,
                    photo.read_bytes(),
                    f"{project.code}-render.webp",
                )
                pos = 1
            for extra_name in EXTRA_GALLERY.get(project.code, []):
                extra = photos / extra_name
                if extra.exists():
                    add(
                        buildings[0],
                        MediaKind.GALLERY,
                        extra.read_bytes(),
                        f"{project.code}-{extra.stem}.webp",
                        position=pos,
                    )
                    pos += 1
            for i, kind in enumerate(("exterior", "courtyard", "interior")):
                svg, _w, _h = art.gallery(kind, pal, first_levels, variant)
                add(
                    buildings[0],
                    MediaKind.GALLERY,
                    svg,
                    f"{project.code}-{kind}.svg",
                    position=pos + i,
                )
            for b in buildings:
                floors = list(
                    db.scalars(select(Floor).where(Floor.building_id == b.id).order_by(Floor.level))
                )
                by_level = {f.level: f for f in floors}
                spec = PHOTO_FACADES.get(project.code, [])
                idx = buildings.index(b)
                facade_photo = photos / spec[idx][0] if idx < len(spec) else None
                if facade_photo is not None and facade_photo.exists():
                    # Real photograph (see staging_media/CREDITS.md) with one band per floor.
                    levels = sorted(lv for lv in by_level if lv >= 0)
                    add(
                        b,
                        MediaKind.RENDER,
                        facade_photo.read_bytes(),
                        f"{project.code}-{b.code}-facade.webp",
                        polygons={
                            str(by_level[lv].id): pts
                            for lv, pts in _photo_bands(spec[idx][1], spec[idx][2], spec[idx][3], levels, spec[idx][4]).items()
                        },
                    )
                else:
                    svg, polys, _w, _h = art.facade(
                        list(by_level), pal, width=520 if b.code == buildings[0].code else 420
                    )
                    add(
                        b,
                        MediaKind.RENDER,
                        svg,
                        f"{project.code}-{b.code}-facade.svg",
                        polygons={str(by_level[lv].id): pts for lv, pts in polys.items()},
                    )
                for f in floors:
                    rows = db.execute(
                        select(Unit, Entrance.code)
                        .outerjoin(Entrance, Unit.entrance_id == Entrance.id)
                        .where(Unit.floor_id == f.id)
                        .order_by(Unit.code)
                    ).all()
                    if not rows:
                        continue
                    specs = [
                        art.UnitSpec(str(u.id), u.code, u.typology, str(u.unit_type), e)
                        for u, e in rows
                    ]
                    title = f"{name} · {b.code} · {_floor_title(f.level)}"
                    svg, unit_polys, _w, _h = art.floor_plan(specs, pal, title)
                    add(
                        b,
                        MediaKind.FLOOR_PLAN_SVG,
                        svg,
                        f"{project.code}-{b.code}-floor-{f.level}.svg",
                        floor=f,
                        polygons=unit_polys,
                    )
                    for (u, _e), spec in zip(rows, specs, strict=True):
                        add(
                            b,
                            MediaKind.UNIT_PLAN,
                            art.unit_plan(spec, pal, f"{name} · {u.code}"),
                            f"{project.code}-{u.code}-plan.svg",
                            floor=f,
                            unit=u,
                        )
            db.commit()
            print(f"architecture: {project.code} {count} staging illustrations (published).")
        except Exception as exc:  # object storage unavailable: skip, retried on next seed
            db.rollback()
            print(f"architecture: {project.code} skipped ({exc}).")


def seed_website(db: Session) -> None:
    """Fictional homepage CMS content (development/staging only; skipped if any exists)."""
    from app.models.catalog import WebsiteContent

    if db.get(WebsiteContent, "published") or db.get(WebsiteContent, "draft"):
        return
    shared = {
        "phone": "+355 4 000 0000",
        "email": "info@messaj.demo",
        "office_address": "Rruga Demo 1, Tiranë (adresë fiktive)",
        "instagram_url": "https://example.com/messaj-demo",
        "show_stats": True,
        "years_experience": 12,
    }
    content = {
        "sq": shared
        | {
            "title": "Hapësira për të jetuar. Projekte për të zbuluar.",
            "introduction": "Zbuloni rezidencat tona, nga fasada deri te kati dhe apartamenti — "
            "me disponueshmëri të drejtpërdrejtë nga inventari. (Të dhëna demonstruese.)",
            "about": "MESSAJ CONSTRUCTION zhvillon rezidenca me arkitekturë të kujdesshme dhe hapësira të "
            "gjelbra. Ky përshkrim është fiktiv dhe shërben për mjedisin demonstrues.",
            "experience": "Përvojë fiktive për mjedisin demonstrues.",
        },
        "en": shared
        | {
            "title": "Spaces to live. Projects to discover.",
            "introduction": "Explore our residences from the facade to the floor and the "
            "apartment — with live availability from the inventory. (Demo data.)",
            "about": "MESSAJ CONSTRUCTION develops residences with careful architecture and green spaces. "
            "This description is fictional and used only in the demo environment.",
            "experience": "Fictional experience for the demo environment.",
        },
    }
    db.add(WebsiteContent(id="draft", content=content))
    db.add(WebsiteContent(id="published", content=content))
    db.commit()
    print("website: fictional homepage content published (demo).")


def seed_templates(db: Session) -> None:
    """Fictional DOCX contract templates (one ACTIVE v1 per type), development/staging only."""
    import hashlib
    import uuid

    from app.core import storage
    from app.models.onboarding import ContractTemplate
    from app.modules.onboarding import templates
    from app.onboarding_kit import TEMPLATE_LINES, TEMPLATE_TITLES

    company = db.scalar(select(Company).where(Company.name == "Messaj Construction Demo sh.p.k."))
    if company is None or db.scalar(
        select(ContractTemplate.id).where(ContractTemplate.company_id == company.id).limit(1)
    ):
        return
    try:
        for code, title in TEMPLATE_TITLES:
            data = templates.sample_docx(title, TEMPLATE_LINES)
            used, _unknown = templates.inspect(data)
            uid = uuid.uuid4()
            key = f"contract-templates/{company.id}/{uid}.docx"
            storage.put_object(
                key, data, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            )
            db.add(
                ContractTemplate(
                    id=uid,
                    company_id=company.id,
                    code=code,
                    contract_type=code.split("_")[0].upper(),
                    locale="sq",
                    version=1,
                    status="ACTIVE",
                    filename=f"{code}-fictional.docx",
                    storage_key=key,
                    sha256=hashlib.sha256(data).hexdigest(),
                    size_bytes=len(data),
                    placeholders=used,
                )
            )
        db.commit()
        print(f"templates: {len(TEMPLATE_TITLES)} fictional contract templates (active).")
    except Exception as exc:  # object storage unavailable
        db.rollback()
        print(f"templates: skipped ({exc}).")


def reset(db: Session) -> None:
    """Wipe all application data (development/staging only, explicit confirmation)."""
    import os

    from sqlalchemy import text

    env = get_settings().app_env
    if env not in ("development", "staging"):
        raise SystemExit(f"--reset is only allowed in development/staging (APP_ENV={env}).")
    if os.environ.get("MESSAJ_RESET_CONFIRM") != "delete-demo-data":
        raise SystemExit("Set MESSAJ_RESET_CONFIRM=delete-demo-data to confirm the reset.")
    tables = db.scalars(
        text(
            "SELECT tablename FROM pg_tables WHERE schemaname = current_schema() "
            "AND tablename <> 'alembic_version'"
        )
    ).all()
    db.execute(text(f"TRUNCATE {', '.join(tables)} CASCADE"))
    db.commit()
    print(f"Reset: truncated {len(tables)} tables.")


if __name__ == "__main__":
    import sys

    if get_settings().app_env == "production":
        raise SystemExit("Refusing to seed fictional data into production.")
    with get_sessionmaker()() as session:
        if "--reset" in sys.argv:
            reset(session)
        seed(session)
        demo_codes = [p[0] for p in DEMO_PROJECTS]
        if session.scalar(select(Project.id).where(Project.code.in_(demo_codes)).limit(1)):
            seed_deals(session)
            seed_v8(session)
            seed_portal(session)
            seed_architecture(session)
            seed_website(session)
        else:  # the demo projects were removed: leave the client's real projects untouched
            print("Demo projects removed, skipping demo deals, portal and website.")
        seed_templates(session)
