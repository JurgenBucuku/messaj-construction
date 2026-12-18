"""Acceptance tests for the v8 scope (FR-014 .. FR-025)."""

import threading
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import Conflict, DomainError
from app.core.rbac import Role
from app.models import Unit
from app.models.catalog import UnitStatus
from app.models.clearing import ClearingItemCategory, ClearingStatus, SettlementKind
from app.models.integration import IntegrationOutbox, OutboxStatus
from app.models.sales import (
    ApprovalStatus,
    ContractStatus,
    ContractType,
    PaymentMethod,
    SaleStatus,
    SettlementMethod,
)
from app.modules.clearing import service as clearing
from app.modules.integrations.alpha import outbox
from app.modules.integrations.alpha.adapter import Capability
from app.modules.integrations.alpha.mock import MockAlphaAdapter
from app.modules.inventory.service import decide_discount, reserve_unit
from app.modules.reporting.center import Filters, forecast, statement
from app.modules.reporting.center import sales as sales_report
from app.modules.sales import contracts, service
from app.modules.sales.terms import MethodSplit, ScheduleItem, compute_terms, validate_schedule

from .factories import make_world, staff_headers

pytestmark = pytest.mark.db
TODAY = datetime.now(UTC).date()


def _extra_unit(
    db: Session, world: dict, code: str, area: str = "105.5", price: str = "160000"
) -> Unit:
    unit0: Unit = world["unit"]  # type: ignore[assignment]
    u = Unit(
        building_id=unit0.building_id,
        floor_id=unit0.floor_id,
        code=code,
        net_area=Decimal("90"),
        gross_area=Decimal("110"),
        contract_area=Decimal(area),
        list_price=Decimal(price),
    )
    db.add(u)
    db.commit()
    return u


def _schedule(total: Decimal, bank: Decimal, cash: Decimal) -> list[ScheduleItem]:
    items = [ScheduleItem(TODAY, bank, PaymentMethod.BANK, "Kapar")]
    if cash:
        items.append(ScheduleItem(TODAY + timedelta(days=30), cash, PaymentMethod.CASH, "Kësti 2"))
    assert sum((i.amount for i in items), Decimal(0)) == total
    return items


def _reserve_with_terms(db: Session, world: dict, unit: Unit, ppm2: str = "1450") -> object:
    users = world["users"]
    customer = world["customers"][0]  # type: ignore[index]
    total = compute_terms(
        contract_area=unit.billable_area,
        list_price=unit.list_price,
        negotiated_price_per_m2=Decimal(ppm2),
    ).agreement_total
    return reserve_unit(
        db,
        unit_id=unit.id,
        customer_id=customer.id,
        agent_id=users[Role.SALES_AGENT].id,  # type: ignore[index]
        negotiated_price_per_m2=Decimal(ppm2),
        settlement_method=SettlementMethod.MIXED,
        schedule=_schedule(total, Decimal("100000"), total - Decimal("100000")),
        planned=MethodSplit(Decimal("100000"), total - Decimal("100000"), Decimal(0)),
        expected_total=total,
    )


# ------------------------------------------------------------------ FR-014


def test_negotiated_price_per_m2_total() -> None:
    t = compute_terms(
        contract_area=Decimal("105.5"),
        list_price=Decimal("160000"),
        negotiated_price_per_m2=Decimal("1450"),
    )
    assert t.agreement_total == Decimal("152975.00")
    assert t.list_price_per_m2 == Decimal("1516.59")
    assert t.discount_amount == Decimal("7025.00")
    assert t.discount_pct == Decimal("4.391")


def test_backend_rejects_tampered_total(db: Session) -> None:
    w = make_world(db)
    unit = _extra_unit(db, w, "X-1")
    with pytest.raises(DomainError) as exc:
        reserve_unit(
            db,
            unit_id=unit.id,
            customer_id=w["customers"][0].id,
            agent_id=None,  # type: ignore[index]
            negotiated_price_per_m2=Decimal("1450"),
            settlement_method=SettlementMethod.BANK,
            schedule=[ScheduleItem(TODAY, Decimal("100"), PaymentMethod.BANK)],
            expected_total=Decimal("100"),
        )
    assert exc.value.code == "pricing.total_mismatch"
    assert db.get(Unit, unit.id).status == UnitStatus.AVAILABLE  # type: ignore[union-attr]


def test_list_price_change_does_not_touch_agreement_and_terms_transfer(db: Session) -> None:
    w = make_world(db)
    unit = _extra_unit(db, w, "X-2")
    r = _reserve_with_terms(db, w, unit)
    unit = db.get(Unit, unit.id)  # type: ignore[assignment]
    unit.list_price = Decimal("999999")
    db.commit()
    db.refresh(r)
    assert r.agreement_total == Decimal("152975.00")  # type: ignore[attr-defined]
    sale = service.convert_reservation(db, reservation_id=r.id, agent_id=None)  # type: ignore[attr-defined]
    assert sale.final_price == Decimal("152975.00")
    assert sale.negotiated_price_per_m2 == Decimal("1450.00")
    assert sale.contract_area == Decimal("105.50")
    assert sale.settlement_method == SettlementMethod.MIXED
    insts = service.active_installments(db, sale.id)
    assert [i.planned_method for i in insts] == [PaymentMethod.BANK, PaymentMethod.CASH]
    assert insts[0].description == "Kapar"
    promise = service.generate_contract(db, sale_id=sale.id, locale="sq")
    assert promise.total_amount == Decimal("152975.00") and promise.price_per_m2 == Decimal(
        "1450.00"
    )


def test_discount_above_threshold_needs_other_manager(db: Session) -> None:
    w = make_world(db)
    unit = _extra_unit(db, w, "X-3")
    r = _reserve_with_terms(db, w, unit, ppm2="1300")  # ~14% discount
    assert r.approval_status == ApprovalStatus.PENDING  # type: ignore[attr-defined]
    with pytest.raises(Conflict):
        service.convert_reservation(db, reservation_id=r.id, agent_id=None)  # type: ignore[attr-defined]
    with pytest.raises(Conflict):  # the agent cannot approve their own discount
        decide_discount(db, reservation_id=r.id, approver_id=r.agent_id, approve=True, note=None)  # type: ignore[attr-defined]
    manager = w["users"][Role.SALES_MANAGER]  # type: ignore[index]
    decide_discount(db, reservation_id=r.id, approver_id=manager.id, approve=True, note="ok")  # type: ignore[attr-defined]
    sale = service.convert_reservation(db, reservation_id=r.id, agent_id=None)  # type: ignore[attr-defined]
    assert sale.status == SaleStatus.DRAFT


# ------------------------------------------------------------------ FR-015


def test_mixed_schedule_must_reconcile() -> None:
    total = Decimal("1000")
    ok = [
        ScheduleItem(TODAY, Decimal("600"), PaymentMethod.BANK),
        ScheduleItem(TODAY, Decimal("400"), PaymentMethod.CASH),
    ]
    split = validate_schedule(
        total, ok, SettlementMethod.MIXED, MethodSplit(Decimal(600), Decimal(400), Decimal(0))
    )
    assert split == MethodSplit(Decimal(600), Decimal(400), Decimal(0))
    for bad, method, planned, code in (
        (ok[:1], SettlementMethod.MIXED, None, "schedule.total_mismatch"),
        (ok, SettlementMethod.BANK, None, "schedule.method_mismatch"),
        (
            ok,
            SettlementMethod.MIXED,
            MethodSplit(Decimal(500), Decimal(500), Decimal(0)),
            "schedule.split_mismatch",
        ),
        (
            [ScheduleItem(TODAY, Decimal("-1"), PaymentMethod.BANK)],
            SettlementMethod.BANK,
            None,
            "schedule.negative",
        ),
    ):
        with pytest.raises(DomainError) as exc:
            validate_schedule(total, bad, method, planned)
        assert exc.value.code == code


def test_partial_payment_reduces_balance_and_clearing_is_not_collection(db: Session) -> None:
    w = make_world(db)
    unit = _extra_unit(db, w, "X-4", area="100", price="100000")
    sale = service.create_sale(
        db,
        unit_id=unit.id,
        customer_id=w["customers"][0].id,
        agent_id=None,  # type: ignore[index]
        negotiated_price_per_m2=Decimal("1000"),
        settlement_method=SettlementMethod.MIXED,
        schedule=[
            ScheduleItem(TODAY, Decimal("60000"), PaymentMethod.BANK),
            ScheduleItem(TODAY, Decimal("30000"), PaymentMethod.CASH),
            ScheduleItem(TODAY, Decimal("10000"), PaymentMethod.CLEARING),
        ],
    )
    with pytest.raises(DomainError):
        service.record_payment(
            db,
            sale_id=sale.id,
            amount=Decimal("10"),
            method=PaymentMethod.CLEARING,
            received_on=TODAY,
            idempotency_key="k-clr-1",
            recorded_by=None,
        )
    service.record_payment(
        db,
        sale_id=sale.id,
        amount=Decimal("25000"),
        method=PaymentMethod.BANK,
        received_on=TODAY,
        bank_reference="B1",
        idempotency_key="k-part-1",
        recorded_by=None,
    )
    with pytest.raises(Conflict):  # receipts can never cover the clearing part
        service.record_payment(
            db,
            sale_id=sale.id,
            amount=Decimal("70000"),
            method=PaymentMethod.CASH,
            received_on=TODAY,
            idempotency_key="k-over-1",
            recorded_by=None,
        )
    st = statement(db, w["customers"][0].id)  # type: ignore[index]
    p = st["properties"][0]
    assert p["collected_bank"] == Decimal("25000") and p["collected_cash"] == 0
    assert p["outstanding"] == Decimal("75000")
    fc = forecast(
        db,
        Filters(date_from=TODAY - timedelta(days=1), date_to=TODAY + timedelta(days=1)),
        "custom",
    )
    assert fc.summary.expected_bank == Decimal("60000")
    assert fc.summary.expected_cash == Decimal("30000")
    assert fc.summary.expected_clearing == Decimal("10000")
    assert fc.summary.actual_bank == Decimal("25000") and fc.summary.actual_cash == 0
    assert fc.summary.remaining_bank == Decimal("35000")
    assert fc.summary.remaining_cash == Decimal("30000")
    clr = service.active_installments(db, sale.id)[2]
    service.settle_clearing_installment(
        db, installment_id=clr.id, reference="CLR-2026-0001", note=None
    )
    st = statement(db, w["customers"][0].id)  # type: ignore[index]
    assert st["totals"]["clearing_compensation"] == Decimal("10000")
    assert st["totals"]["collected_total"] == Decimal("25000")  # compensation not in cash/bank


# ------------------------------------------------------------------ FR-016 / FR-023


def test_promise_to_final_without_duplicate_sale_and_rep_kol(
    db: Session, client: TestClient
) -> None:
    w = make_world(db)
    unit = _extra_unit(db, w, "X-5")
    sale = service.create_sale(
        db,
        unit_id=unit.id,
        customer_id=w["customers"][0].id,
        agent_id=None,  # type: ignore[index]
        negotiated_price_per_m2=Decimal("1500"),
        settlement_method=SettlementMethod.BANK,
        schedule=[ScheduleItem(TODAY, Decimal("158250"), PaymentMethod.BANK)],
    )
    promise = service.generate_contract(db, sale_id=sale.id, locale="sq")
    service.sign_contract(db, contract_id=promise.id)
    final = contracts.create_final(db, promise_id=promise.id)
    assert final.contract_type == ContractType.FINAL and final.parent_contract_id == promise.id
    service.sign_contract(db, contract_id=final.id)
    db.refresh(promise)
    assert promise.status == ContractStatus.FINALIZED
    invoices = db.scalars(
        select(IntegrationOutbox).where(
            IntegrationOutbox.operation == Capability.CREATE_SALES_INVOICE.value
        )
    ).all()
    assert len(invoices) == 1  # one accounting document per agreement
    rows = sales_report(db, Filters()).rows
    assert len(rows) == 1 and rows[0]["total"] == Decimal("158250.00")

    finance = w["users"][Role.FINANCE]  # type: ignore[index]
    h = staff_headers(finance)
    r = client.patch(
        f"/api/v1/contracts/{final.id}/register",
        headers=h,
        json={"rep_number": "1234/56", "kol_number": "0078", "notary_name": "Noter Demo"},
    )
    assert r.status_code == 200 and r.json()["rep_number"] == "1234/56"
    found = client.get("/api/v1/contracts", headers=h, params={"rep": "1234/56"}).json()
    assert [c["id"] for c in found] == [str(final.id)]
    assert (
        client.get("/api/v1/contracts", headers=h, params={"q": "0078"}).json()[0]["kol_number"]
        == "0078"
    )
    viewer = w["users"][Role.VIEWER]  # type: ignore[index]
    hv = staff_headers(viewer)
    assert (
        client.patch(
            f"/api/v1/contracts/{final.id}/register", headers=hv, json={"rep_number": "x"}
        ).status_code
        == 403
    )
    from app.models.audit import AuditEvent

    ev = db.scalars(
        select(AuditEvent).where(
            AuditEvent.entity_type == "contracts", AuditEvent.entity_id == str(final.id)
        )
    ).all()
    assert any((e.after or {}).get("rep_number") == "1234/56" for e in ev)


def test_revocation_needs_review_and_second_person(db: Session) -> None:
    w = make_world(db)
    unit = _extra_unit(db, w, "X-6", area="100", price="100000")
    sale = service.create_sale(
        db,
        unit_id=unit.id,
        customer_id=w["customers"][0].id,
        agent_id=None,  # type: ignore[index]
        negotiated_price_per_m2=Decimal("1000"),
        settlement_method=SettlementMethod.BANK,
        schedule=[
            ScheduleItem(TODAY, Decimal("50000"), PaymentMethod.BANK),
            ScheduleItem(TODAY + timedelta(days=60), Decimal("50000"), PaymentMethod.BANK),
        ],
    )
    promise = service.generate_contract(db, sale_id=sale.id, locale="sq")
    service.sign_contract(db, contract_id=promise.id)
    service.record_payment(
        db,
        sale_id=sale.id,
        amount=Decimal("50000"),
        method=PaymentMethod.BANK,
        received_on=TODAY,
        bank_reference="B",
        idempotency_key="rev-pay-1",
        recorded_by=None,
    )
    with pytest.raises(Conflict):  # a signed promise is never simply cancelled
        service.cancel_sale(db, sale_id=sale.id, reason="customer withdrew")
    finance = w["users"][Role.FINANCE].id  # type: ignore[index]
    manager = w["users"][Role.SALES_MANAGER].id  # type: ignore[index]
    rev = contracts.request_revocation(
        db,
        contract_id=promise.id,
        reason="Klienti tërhiqet",
        refund_amount=Decimal("50000"),
        requested_by=finance,
    )
    assert rev.review["collected"] == "50000.00"  # type: ignore[index]
    with pytest.raises(Conflict):
        contracts.decide_revocation(
            db,
            revocation_id=rev.id,
            approver_id=finance,
            approve=True,
            review={f: True for f in contracts.REVIEW_FLAGS},
            note=None,
        )
    with pytest.raises(DomainError):
        contracts.decide_revocation(
            db,
            revocation_id=rev.id,
            approver_id=manager,
            approve=True,
            review={"collections_reviewed": True},
            note=None,
        )
    contracts.decide_revocation(
        db,
        revocation_id=rev.id,
        approver_id=manager,
        approve=True,
        review={f: True for f in contracts.REVIEW_FLAGS},
        note="ok",
    )
    db.refresh(sale)
    db.refresh(promise)
    assert sale.status == SaleStatus.REVOKED and promise.status == ContractStatus.REVOKED
    assert db.get(Unit, unit.id).status == UnitStatus.CONTRACTED  # type: ignore[union-attr]
    assert service.net_collected(db, sale.id) == Decimal("50000")  # history kept
    with pytest.raises(Conflict):
        contracts.release_unit(db, sale_id=sale.id, reason="ri-shitje", refunds_settled=False)
    contracts.release_unit(db, sale_id=sale.id, reason="rimbursuar", refunds_settled=True)
    assert db.get(Unit, unit.id).status == UnitStatus.AVAILABLE  # type: ignore[union-attr]
    assert sales_report(db, Filters()).totals["total"] == 0  # revoked value not counted  # type: ignore[index]


# ------------------------------------------------------------------ concurrency (criterion 13)


def test_concurrent_sales_only_one_wins(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as s:
        w = make_world(s)
        unit_id = w["unit"].id  # type: ignore[attr-defined]
        customers = [c.id for c in w["customers"]]  # type: ignore[attr-defined]
    results: list[str] = []
    barrier = threading.Barrier(2)

    def attempt(cid: uuid.UUID) -> None:
        with session_factory() as s:
            barrier.wait()
            try:
                service.create_sale(
                    s,
                    unit_id=unit_id,
                    customer_id=cid,
                    agent_id=None,
                    final_price=Decimal("120000"),
                    plan=service.PlanSpec(Decimal(0), 1, TODAY, 1, PaymentMethod.BANK),
                )
                results.append("ok")
            except Conflict:
                results.append("conflict")

    threads = [threading.Thread(target=attempt, args=(c,)) for c in customers]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == ["conflict", "ok"]


# ------------------------------------------------------------------ FR-025


def test_clearing_allocation_protection_and_settlement(db: Session) -> None:
    w = make_world(db)
    unit = _extra_unit(db, w, "X-7", area="100", price="120000")
    project = w["project"]
    creator = w["users"][Role.SALES_MANAGER].id  # type: ignore[index]
    a = clearing.create_agreement(
        db,
        company_id=w["company"].id,
        created_by=creator,
        partner_name="Ndërtimi Demo shpk",  # type: ignore[attr-defined]
        partner_tax_id="K00000000X",
        customer_id=None,
        project_id=project.id,
        building_id=None,  # type: ignore[attr-defined]
        agreement_date=TODAY,
        expected_completion=None,
        difference_settlement_method=SettlementMethod.BANK,
        units=[clearing.UnitSpec(unit.id, Decimal("120000"))],
        items=[
            clearing.ItemSpec(ClearingItemCategory.CONSTRUCTION_WORKS, "Fasada", Decimal("100000"))
        ],
    )
    assert db.get(Unit, unit.id).status == UnitStatus.CLEARING  # type: ignore[union-attr]
    # same unit cannot be reserved, sold or allocated again
    with pytest.raises(Conflict):
        reserve_unit(db, unit_id=unit.id, customer_id=w["customers"][0].id, agent_id=None)  # type: ignore[index]
    with pytest.raises(Conflict):
        clearing.create_agreement(
            db,
            company_id=w["company"].id,
            created_by=creator,
            partner_name="Tjetër",  # type: ignore[attr-defined]
            partner_tax_id=None,
            customer_id=None,
            project_id=project.id,
            building_id=None,  # type: ignore[attr-defined]
            agreement_date=TODAY,
            expected_completion=None,
            difference_settlement_method=None,
            units=[clearing.UnitSpec(unit.id, Decimal("1"))],
            items=[clearing.ItemSpec(ClearingItemCategory.MATERIALS, "x", Decimal("1"))],
        )
    # a reserved unit cannot be allocated
    reserved = w["unit"]
    reserve_unit(db, unit_id=reserved.id, customer_id=w["customers"][1].id, agent_id=None)  # type: ignore[attr-defined,index]
    with pytest.raises(Conflict):
        clearing.create_agreement(
            db,
            company_id=w["company"].id,
            created_by=creator,
            partner_name="Tjetër",  # type: ignore[attr-defined]
            partner_tax_id=None,
            customer_id=None,
            project_id=project.id,
            building_id=None,  # type: ignore[attr-defined]
            agreement_date=TODAY,
            expected_completion=None,
            difference_settlement_method=None,
            units=[clearing.UnitSpec(reserved.id, Decimal("1"))],  # type: ignore[attr-defined]
            items=[clearing.ItemSpec(ClearingItemCategory.MATERIALS, "x", Decimal("1"))],
        )
    clearing.submit(db, agreement_id=a.id)
    with pytest.raises(Conflict):
        clearing.decide(db, agreement_id=a.id, approver_id=creator, approve=True, note=None)
    clearing.decide(
        db, agreement_id=a.id, approver_id=w["users"][Role.ADMIN].id, approve=True, note=None
    )  # type: ignore[index]
    clearing.record_settlement(
        db,
        agreement_id=a.id,
        kind=SettlementKind.COMPENSATION,
        amount=Decimal("100000"),
        settled_on=TODAY,
        idempotency_key="clr-comp-1",
        recorded_by=None,
    )
    db.refresh(a)
    assert a.status == ClearingStatus.PARTIALLY_SETTLED  # difference of 20,000 still open
    t = clearing.totals(db, a.id)
    assert t.difference == Decimal("20000") and t.difference_remaining == Decimal("20000")
    with pytest.raises(Conflict):
        clearing.cancel(db, agreement_id=a.id, reason="nuk lejohet")
    clearing.record_settlement(
        db,
        agreement_id=a.id,
        kind=SettlementKind.DIFFERENCE_PAYMENT,
        amount=Decimal("20000"),
        method="BANK",
        settled_on=TODAY,
        idempotency_key="clr-diff-1",
        recorded_by=None,
    )
    db.refresh(a)
    assert a.status == ClearingStatus.FULLY_SETTLED
    fc = forecast(db, Filters(date_from=TODAY, date_to=TODAY), "custom")
    assert fc.summary.clearing_compensated == Decimal("100000")
    assert fc.summary.actual_bank == 0 and fc.summary.actual_cash == 0  # never a collection


def test_clearing_reverse_direction_messaj_owes(db: Session) -> None:
    w = make_world(db)
    unit = _extra_unit(db, w, "X-8", area="100", price="80000")
    a = clearing.create_agreement(
        db,
        company_id=w["company"].id,
        created_by=None,
        partner_name="Furnitor Demo",  # type: ignore[attr-defined]
        partner_tax_id=None,
        customer_id=None,
        project_id=w["project"].id,
        building_id=None,  # type: ignore[attr-defined]
        agreement_date=TODAY,
        expected_completion=None,
        difference_settlement_method=SettlementMethod.BANK,
        units=[clearing.UnitSpec(unit.id, Decimal("80000"))],
        items=[clearing.ItemSpec(ClearingItemCategory.MATERIALS, "Hekur", Decimal("95000"))],
    )
    assert clearing.totals(db, a.id).difference == Decimal("-15000")
    clearing.cancel(db, agreement_id=a.id, reason="anulim i kontrolluar")
    assert db.get(Unit, unit.id).status == UnitStatus.AVAILABLE  # type: ignore[union-attr]


# ------------------------------------------------------------------ FR-024


PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def test_documents_upload_scan_and_authorization(db: Session, client: TestClient) -> None:
    w = make_world(db)
    customer = w["customers"][0]  # type: ignore[index]
    agent = staff_headers(w["users"][Role.SALES_AGENT])  # type: ignore[index]
    viewer = staff_headers(w["users"][Role.VIEWER])  # type: ignore[index]
    up = client.post(
        "/api/v1/documents",
        headers=agent,
        data={"customer_id": str(customer.id), "doc_type": "ID_DOCUMENT"},
        files={"file": ("id.pdf", PDF, "application/pdf")},
    )
    assert up.status_code == 201, up.text
    doc = up.json()
    assert doc["status"] == "AVAILABLE" and len(doc["sha256"]) == 64
    assert client.get(f"/api/v1/documents/{doc['id']}/content", headers=viewer).status_code == 403
    got = client.get(f"/api/v1/documents/{doc['id']}/content", headers=agent)
    assert got.status_code == 200 and got.content == PDF
    # wrong type / disguised file
    bad = client.post(
        "/api/v1/documents",
        headers=agent,
        data={"customer_id": str(customer.id)},
        files={"file": ("x.pdf", b"MZ\x90\x00 not a pdf", "application/pdf")},
    )
    assert bad.status_code == 415
    eicar = PDF.replace(
        b"trailer",
        b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*\ntrailer",
    )
    inf = client.post(
        "/api/v1/documents",
        headers=agent,
        data={"customer_id": str(customer.id)},
        files={"file": ("bad.pdf", eicar, "application/pdf")},
    ).json()
    assert inf["status"] == "REJECTED"
    assert client.get(f"/api/v1/documents/{inf['id']}/content", headers=agent).status_code == 409
    # version replacement keeps history
    v2 = client.post(
        "/api/v1/documents",
        headers=agent,
        data={"replaces_id": doc["id"], "doc_type": "ID_DOCUMENT"},
        files={"file": ("id-v2.pdf", PDF, "application/pdf")},
    ).json()
    assert v2["version"] == 2 and v2["customer_id"] == str(customer.id)
    docs = client.get(
        "/api/v1/documents", headers=agent, params={"customer_id": str(customer.id)}
    ).json()
    assert {d["status"] for d in docs} >= {"SUPERSEDED", "AVAILABLE", "REJECTED"}


# ------------------------------------------------------------------ FR-017


def test_internal_notes_require_permission(db: Session, client: TestClient) -> None:
    w = make_world(db)
    customer = w["customers"][0]  # type: ignore[index]
    agent_user = w["users"][Role.SALES_AGENT]  # type: ignore[index]
    agent = staff_headers(agent_user)
    viewer = staff_headers(w["users"][Role.VIEWER])  # type: ignore[index]
    body = {"entity_type": "customer", "entity_id": str(customer.id), "body": "Kërkon kat të lartë"}
    assert client.post("/api/v1/notes", headers=agent, json=body).status_code == 404
    customer.owner_id = agent_user.id
    db.commit()
    assert client.post("/api/v1/notes", headers=agent, json=body).status_code == 201
    params = {"entity_type": "customer", "entity_id": str(customer.id)}
    assert client.get("/api/v1/notes", headers=viewer, params=params).status_code == 403
    notes = client.get("/api/v1/notes", headers=agent, params=params).json()
    assert notes[0]["visibility"] == "INTERNAL" and notes[0]["author_name"]


def test_clearing_notes_require_permission_in_details_and_reports(
    db: Session, client: TestClient
) -> None:
    w = make_world(db)
    admin_user = w["users"][Role.ADMIN]  # type: ignore[index]
    viewer_user = w["users"][Role.VIEWER]  # type: ignore[index]
    project = w["project"]
    unit = w["unit"]
    agreement = clearing.create_agreement(
        db,
        company_id=admin_user.company_id,
        created_by=admin_user.id,
        partner_name="Fictional Contractor",
        partner_tax_id=None,
        customer_id=None,
        project_id=project.id,  # type: ignore[attr-defined]
        building_id=None,
        agreement_date=TODAY,
        expected_completion=None,
        difference_settlement_method=None,
        units=[clearing.UnitSpec(unit.id, Decimal("10000"))],  # type: ignore[attr-defined]
        items=[clearing.ItemSpec(ClearingItemCategory.MATERIALS, "Tiles", Decimal("10000"))],
    )
    admin = staff_headers(admin_user)
    viewer = staff_headers(viewer_user)
    note = "Internal supplier discussion"
    assert (
        client.post(
            "/api/v1/notes",
            headers=admin,
            json={"entity_type": "clearing", "entity_id": str(agreement.id), "body": note},
        ).status_code
        == 201
    )
    detail = f"/api/v1/clearing-agreements/{agreement.id}"
    report = "/api/v1/reports/center/clearing"
    assert client.get(detail, headers=admin).json()["latest_note"] == note
    assert client.get(detail, headers=viewer).json()["latest_note"] is None
    assert client.get(report, headers=admin).json()["rows"][0]["notes"] == note
    assert client.get(report, headers=viewer).json()["rows"][0]["notes"] == ""
    assert note not in client.get(f"{report}/export.csv", headers=viewer).text


# ------------------------------------------------------------------ FR-020 / FR-021


def test_statement_aggregates_multiple_properties_and_report_exports(
    db: Session, client: TestClient
) -> None:
    w = make_world(db)
    customer = w["customers"][0]  # type: ignore[index]
    for code, ppm2 in (("P-1", "1000"), ("P-2", "1200")):
        unit = _extra_unit(db, w, code, area="100", price="130000")
        total = Decimal(ppm2) * 100
        service.create_sale(
            db,
            unit_id=unit.id,
            customer_id=customer.id,
            agent_id=None,
            negotiated_price_per_m2=Decimal(ppm2),
            settlement_method=SettlementMethod.BANK,
            schedule=[ScheduleItem(TODAY - timedelta(days=10), total, PaymentMethod.BANK)],
        )
    st = statement(db, customer.id)
    assert st["totals"]["contracted_value"] == Decimal("220000")
    assert st["totals"]["overdue"] == Decimal("220000") and st["totals"]["properties"] == 2
    fin = staff_headers(w["users"][Role.FINANCE])  # type: ignore[index]
    params = {"customer_id": str(customer.id)}
    preview = client.get(
        "/api/v1/reports/center/customer_statement", headers=fin, params=params
    ).json()
    assert Decimal(preview["totals"]["contracted_value"]) == Decimal("220000")
    xlsx = client.get(
        "/api/v1/reports/center/customer_statement/export.xlsx", headers=fin, params=params
    )
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"
    import io
    import zipfile

    sheet = zipfile.ZipFile(io.BytesIO(xlsx.content)).read("xl/worksheets/sheet1.xml").decode()
    assert "220000" in sheet  # same total as on screen
    pdf = client.get("/api/v1/reports/center/overdue/export.pdf", headers=fin, params=params)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    csv_ = client.get("/api/v1/reports/center/sales/export.csv", headers=fin, params=params).text
    assert "220000" in csv_.replace(".00", "")
    viewer = staff_headers(w["users"][Role.VIEWER])  # type: ignore[index]
    assert client.get("/api/v1/reports/center/sales", headers=viewer).status_code == 403
    assert client.get("/api/v1/reports/center/inventory", headers=viewer).status_code == 200
    # Report filters apply to exports: another customer sees nothing
    other = {"customer_id": str(w["customers"][1].id)}  # type: ignore[index]
    assert (
        client.get("/api/v1/reports/center/sales", headers=fin, params=other).json()["count"] == 0
    )


# ------------------------------------------------------------------ FR-022


def _outbox_row(db: Session, key_id: uuid.UUID) -> None:
    outbox.enqueue(
        db,
        operation=Capability.UPSERT_CUSTOMER,
        aggregate_type="customer",
        aggregate_id=key_id,
        version=1,
        payload={"customer_id": str(key_id), "name": "X"},
    )
    db.commit()


def test_ambiguous_write_is_not_resent_blindly(db: Session) -> None:
    from app.modules.integrations.alpha.service import SENDERS

    cid = uuid.uuid4()
    _outbox_row(db, cid)
    key = f"upsert_customer:{cid}:1"
    adapter = MockAlphaAdapter(ambiguous_keys={key})
    outbox.dispatch_pending(db, adapter, SENDERS)
    row = db.scalar(select(IntegrationOutbox))
    assert row is not None and row.status == OutboxStatus.REMOTE_STATUS_UNKNOWN
    # a second dispatch does not pick it up, and a requeue is refused until verified
    outbox.dispatch_pending(db, adapter, SENDERS)
    assert adapter.write_calls == 1
    with pytest.raises(Conflict):
        outbox.requeue(db, row.id)
    outbox.verify(db, adapter, row.id)  # the remote did store it: confirmed, no duplicate
    db.refresh(row)
    assert row.status == OutboxStatus.CONFIRMED and row.external_id
    assert len(adapter.sent) == 1


def test_live_writes_disabled_by_default(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings
    from app.modules.integrations.alpha.live import LiveAlphaAdapter
    from app.modules.integrations.alpha.service import SENDERS

    assert get_settings().alpha_write_enabled is False
    _outbox_row(db, uuid.uuid4())
    outbox.dispatch_pending(db, LiveAlphaAdapter(), SENDERS)
    row = db.scalar(select(IntegrationOutbox))
    assert row is not None and row.status == OutboxStatus.PENDING and row.attempts == 0
    assert "ALPHA_WRITE_ENABLED" in (row.last_error or "")


def test_mock_reconciliation(db: Session) -> None:
    from app.modules.integrations.alpha import service as alpha

    w = make_world(db)
    c0, c1 = w["customers"]  # type: ignore[misc]
    unit = _extra_unit(db, w, "R-1", area="100", price="100000")
    service.create_sale(
        db,
        unit_id=unit.id,
        customer_id=c0.id,
        agent_id=None,
        negotiated_price_per_m2=Decimal("1000"),
        settlement_method=SettlementMethod.BANK,
        schedule=[ScheduleItem(TODAY, Decimal("100000"), PaymentMethod.BANK)],
    )
    alpha.set_mapping(db, c0.id, "K-0001")
    adapter = MockAlphaAdapter(ledger={"K-0001": Decimal("100000")})
    run = alpha.run_reconciliation(db, None, adapter)
    _, lines = alpha.latest_lines(db)
    by = {ln.customer_id: ln for ln in lines}
    assert by[c0.id].status in ("MATCH", "DIFFERENCE") and by[c0.id].alpha_balance is not None
    assert run.status == "OK"
    alpha.set_mapping(db, c1.id, "K-MISSING")  # Alpha returns nothing for this code
    alpha.run_reconciliation(db, None, adapter)
    _, lines = alpha.latest_lines(db)
    status = {ln.customer_id: ln.status for ln in lines}
    assert status[c1.id] == "REMOTE_STATUS_UNKNOWN"  # empty READ is not "zero"


# ------------------------------------------------------------------ inventory types / stats


def test_inventory_stats_distinguish_unsold_from_available(db: Session, client: TestClient) -> None:
    w = make_world(db)
    reserve_unit(db, unit_id=w["unit"].id, customer_id=w["customers"][0].id, agent_id=None)  # type: ignore[attr-defined,index]
    unit0: Unit = w["unit"]  # type: ignore[assignment]
    db.add(
        Unit(
            building_id=unit0.building_id,
            floor_id=unit0.floor_id,
            code="PK-01",
            unit_type="PARKING",
            net_area=Decimal("12.5"),
            gross_area=Decimal("12.5"),
            list_price=Decimal("9000"),
        )
    )
    db.commit()
    h = staff_headers(w["users"][Role.VIEWER])  # type: ignore[index]
    rows = client.get("/api/v1/reports/inventory-stats", headers=h).json()
    assert rows[0]["available"] == 1 and rows[0]["reserved"] == 1 and rows[0]["unsold"] == 2
    assert rows[0]["by_type"] == {"APARTMENT": 1, "PARKING": 1}
    assert rows[0]["negotiated_price_per_m2"] is None  # viewer: no negotiated prices
