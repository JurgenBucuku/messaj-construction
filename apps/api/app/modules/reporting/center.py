"""Reports Center (FR-020), expected collections (FR-018) and inventory stats (section 5).

Each report is a pure function of (db, filters) returning columns + rows + totals. The same
result feeds the JSON preview and the XLSX/PDF/CSV exports, so exported totals always equal
the on-screen totals for identical filters. Column labels are localised server-side.
"""

import csv
import io
import uuid
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.context import get_context
from app.core.errors import DomainError, Forbidden, NotFound
from app.core.rbac import Permission, Role, has_permission
from app.core.security import (
    is_project_restricted,
    navigation_projects,
    require,
    visible_units,
)
from app.models.catalog import Project, UnitStatus
from app.models.clearing import ClearingAgreement, ClearingStatus
from app.models.crm import Customer
from app.models.identity import User
from app.models.notes import NoteEntity
from app.models.sales import (
    Contract,
    ContractStatus,
    ContractType,
    PaymentMethod,
    Reservation,
    Sale,
)
from app.modules.access import (
    clearing_access,
    contracts_access,
    require_customer,
    reservations_access,
    sales_access,
)
from app.modules.common import Db, customer_name, customer_names, user_names
from app.modules.notes.router import latest_notes
from app.modules.reporting import data
from app.modules.reporting.exporters import to_pdf, to_xlsx

router = APIRouter(prefix="/reports", tags=["reports-center"])

# --------------------------------------------------------------------------- labels

L: dict[str, tuple[str, str]] = {
    "project": ("Projekti", "Project"),
    "building": ("Objekti", "Building"),
    "entrance": ("Hyrja", "Entrance"),
    "floor": ("Kati", "Floor"),
    "unit": ("Njësia", "Unit"),
    "unit_type": ("Lloji", "Type"),
    "typology": ("Tipologjia", "Typology"),
    "status": ("Statusi", "Status"),
    "net_area": ("Sip. neto m²", "Net m²"),
    "gross_area": ("Sip. bruto m²", "Gross m²"),
    "billable_area": ("Sip. kontraktuale m²", "Contract m²"),
    "list_price": ("Çmimi listë", "List price"),
    "list_ppm2": ("Listë €/m²", "List €/m²"),
    "negotiated_ppm2": ("Negociuar €/m²", "Negotiated €/m²"),
    "total": ("Vlera e marrëveshjes", "Agreement value"),
    "discount": ("Zbritja", "Discount"),
    "discount_pct": ("Zbritja %", "Discount %"),
    "customer": ("Klienti", "Customer"),
    "agent": ("Agjenti", "Agent"),
    "date": ("Data", "Date"),
    "collected": ("Arkëtuar", "Collected"),
    "collected_cash": ("Arkëtuar cash", "Collected cash"),
    "collected_bank": ("Arkëtuar bankë", "Collected bank"),
    "outstanding": ("Detyrimi", "Outstanding"),
    "overdue": ("Vonesë", "Overdue"),
    "settlement": ("Mënyra e shlyerjes", "Settlement"),
    "units": ("Njësi", "Units"),
    "available": ("Të lira", "Available"),
    "reserved": ("Të rezervuara", "Reserved"),
    "contracted": ("Me kontratë", "Contracted"),
    "sold": ("Të shitura", "Sold"),
    "clearing": ("Kompensim", "Clearing"),
    "unsold": ("Të pashitura", "Unsold"),
    "available_area": ("Sip. e lirë m²", "Available m²"),
    "unsold_area": ("Sip. e pashitur m²", "Unsold m²"),
    "stock_value": ("Vlera e stokut", "Stock value"),
    "due_date": ("Afati", "Due date"),
    "seq": ("Kësti", "Inst."),
    "method": ("Metoda", "Method"),
    "amount": ("Shuma", "Amount"),
    "paid": ("Paguar", "Paid"),
    "balance": ("Mbetja", "Balance"),
    "days_overdue": ("Ditë vonesë", "Days overdue"),
    "kind": ("Lloji", "Kind"),
    "reference": ("Referenca", "Reference"),
    "number": ("Numri", "Number"),
    "contract_type": ("Lloji i kontratës", "Contract type"),
    "rep": ("Rep.", "Rep."),
    "kol": ("Kol.", "Kol."),
    "notarized_on": ("Data noteriale", "Notarised"),
    "notary": ("Noteri", "Notary"),
    "reserved_at": ("Rezervuar më", "Reserved on"),
    "release_date": ("Data e lirimit", "Release date"),
    "approval": ("Miratimi", "Approval"),
    "deposit": ("Kapari", "Deposit"),
    "partner": ("Partneri", "Partner"),
    "property_value": ("Vlera e pronës", "Property value"),
    "compensation_value": ("Vlera e kompensimit", "Compensation value"),
    "difference": ("Diferenca", "Difference"),
    "compensation_settled": ("Kompensuar", "Compensated"),
    "notes": ("Shënime", "Notes"),
    "contracted_value": ("Vlera e kontraktuar", "Contracted value"),
    "property": ("Prona", "Property"),
    "total_label": ("TOTALI", "TOTAL"),
}

TITLES: dict[str, tuple[str, str]] = {
    "project_performance": ("Performanca e projekteve", "Project Performance Report"),
    "inventory": ("Inventari dhe disponueshmëria", "Inventory and Availability Report"),
    "sales": ("Raporti i shitjeve", "Sales Report"),
    "expected_collections": ("Arkëtimet e pritshme", "Expected Collections Report"),
    "actual_collections": ("Arkëtimet faktike", "Actual Collections Report"),
    "customer_statement": ("Pasqyra e klientit", "Customer Statement"),
    "contracts_register": ("Regjistri i kontratave", "Contracts Register"),
    "reservations": ("Rezervimet dhe datat e lirimit", "Reservation and Release Date Report"),
    "overdue": ("Pagesat me vonesë", "Overdue Payments Report"),
    "clearing": ("Marrëveshjet e kompensimit", "Clearing Agreements Report"),
}


def _l(key: str) -> str:
    sq, en = L[key]
    return en if get_context().locale == "en" else sq


@dataclass
class Filters:
    project_id: uuid.UUID | None = None
    building_id: uuid.UUID | None = None
    entrance: str | None = None
    floor: int | None = None
    customer_id: uuid.UUID | None = None
    agent_id: uuid.UUID | None = None
    unit_type: str | None = None
    unit_status: str | None = None
    contract_type: str | None = None
    contract_status: str | None = None
    payment_method: str | None = None
    status: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    authorized_projects: set[uuid.UUID] | None = None
    authorized_units: set[uuid.UUID] | None = None
    authorized_clearings: set[uuid.UUID] | None = None
    authorized_contracts: set[uuid.UUID] | None = None
    include_notes: bool = False


def filters_dep(
    project_id: uuid.UUID | None = None,
    building_id: uuid.UUID | None = None,
    entrance: Annotated[str | None, Query(max_length=8)] = None,
    floor: int | None = None,
    customer_id: uuid.UUID | None = None,
    agent_id: uuid.UUID | None = None,
    unit_type: Annotated[str | None, Query(max_length=32)] = None,
    unit_status: Annotated[str | None, Query(max_length=32)] = None,
    contract_type: Annotated[str | None, Query(max_length=32)] = None,
    contract_status: Annotated[str | None, Query(max_length=32)] = None,
    payment_method: Annotated[str | None, Query(max_length=16)] = None,
    status: Annotated[str | None, Query(max_length=32)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Filters:
    return Filters(
        project_id,
        building_id,
        entrance or None,
        floor,
        customer_id,
        agent_id,
        unit_type or None,
        unit_status or None,
        contract_type or None,
        contract_status or None,
        payment_method or None,
        status or None,
        date_from,
        date_to,
    )


def _project_ids(f: Filters) -> set[uuid.UUID] | None:
    return {f.project_id} if f.project_id is not None else f.authorized_projects


def _authorize_scope(db: Session, user: User, f: Filters) -> None:
    f.include_notes = has_permission(user.role, Permission.NOTES_READ)
    if is_project_restricted(user):
        f.authorized_projects = set(db.scalars(navigation_projects(user)))
        if f.project_id is not None and f.project_id not in f.authorized_projects:
            raise NotFound("project.not_found")
        f.authorized_units = set(db.scalars(visible_units(user)))
        f.authorized_clearings = set(db.scalars(clearing_access(user)))
        f.authorized_contracts = set(db.scalars(contracts_access(user)))
        if f.customer_id is not None:
            require_customer(db, user, f.customer_id)


def _report_units(db: Session, f: Filters) -> dict[uuid.UUID, dict[str, Any]]:
    return data.unit_index(
        db, authorized_projects=_project_ids(f), authorized_units=f.authorized_units
    )


def _in_range(d: date | None, f: Filters) -> bool:
    if d is None:
        return f.date_from is None and f.date_to is None
    return (f.date_from is None or d >= f.date_from) and (f.date_to is None or d <= f.date_to)


def _unit_ok(u: dict[str, Any], f: Filters) -> bool:
    return (
        (f.project_id is None or u["project_id"] == f.project_id)
        and (f.building_id is None or u["building_id"] == f.building_id)
        and (f.entrance is None or u["entrance"] == f.entrance)
        and (f.floor is None or u["floor"] == f.floor)
        and (f.unit_type is None or u["unit_type"] == f.unit_type)
        and (f.unit_status is None or u["status"] == f.unit_status)
    )


def _col(key: str, type_: str = "text", label: str | None = None) -> dict[str, Any]:
    return {"key": key, "label": _l(label or key), "type": type_}


def _sum(rows: list[dict[str, Any]], keys: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k in keys:
        out[k] = sum((Decimal(r[k] or 0) for r in rows), Decimal(0))
    return out


@dataclass
class Report:
    columns: list[dict[str, Any]]
    rows: list[dict[str, Any]]
    totals: dict[str, Any] | None


Builder = Callable[[Session, Filters], Report]

# --------------------------------------------------------------------------- builders


def project_performance(db: Session, f: Filters) -> Report:
    units = _report_units(db, f)
    data.ensure_single_currency(u["currency"] for u in units.values() if _unit_ok(u, f))
    led = data.ledger(db, unit_ids=set(units))
    data.ensure_single_currency(s.currency for s in led.sales.values())
    query = select(Project).order_by(Project.code)
    ids = _project_ids(f)
    if ids is not None:
        query = query.where(Project.id.in_(ids))
    projects = list(db.scalars(query))
    today = datetime.now(UTC).date()
    stats: dict[uuid.UUID, dict[str, Any]] = {
        p.id: defaultdict(Decimal) | {"project": f"{p.code} · {p.name.get('sq', '')}"}
        for p in projects
    }
    for u in units.values():
        if not _unit_ok(u, f):
            continue
        s = stats[u["project_id"]]
        st = UnitStatus(u["status"])
        s["units"] += 1
        s[st.value.lower()] = s.get(st.value.lower(), Decimal(0)) + 1
        if st in data.AVAILABLE:
            s["available_area"] += u["billable_area"]
        if st in data.UNSOLD:
            s["unsold"] += 1
            s["unsold_area"] += u["billable_area"]
            s["stock_value"] += u["list_price"] or 0
    for sale in led.sales.values():
        if sale.status not in data.LIVE_SALE or sale.unit_id not in units:
            continue
        u = units[sale.unit_id]
        if not _unit_ok(u, f):
            continue
        s = stats[u["project_id"]]
        s["contracted_value"] += sale.final_price
        s["collected"] += led.net_by_sale.get(sale.id, Decimal(0))
    for i in led.installments:
        ui = units.get(i.unit_id)
        if ui is None or not _unit_ok(ui, f):
            continue
        s = stats[ui["project_id"]]
        s["outstanding"] += i.balance
        if i.due_date < today:
            s["overdue"] += i.balance
    keys = ["units", "available", "reserved", "contracted", "sold", "clearing", "unsold"]
    money = [
        "available_area",
        "unsold_area",
        "stock_value",
        "contracted_value",
        "collected",
        "outstanding",
        "overdue",
    ]
    rows = [
        {
            "project": s["project"],
            **{k: int(s.get(k, 0)) for k in keys},
            **{k: s.get(k, Decimal(0)) for k in money},
        }
        for pid, s in stats.items()
        if (f.project_id is None or pid == f.project_id)
    ]
    cols = (
        [_col("project")]
        + [_col(k, "number") for k in keys]
        + [
            _col("available_area", "area"),
            _col("unsold_area", "area"),
            _col("stock_value", "money"),
            _col("contracted_value", "money"),
            _col("collected", "money"),
            _col("outstanding", "money"),
            _col("overdue", "money"),
        ]
    )
    totals = {"project": _l("total_label"), **_sum(rows, keys + money)}
    return Report(cols, rows, totals)


def inventory(db: Session, f: Filters) -> Report:
    rows = []
    for u in sorted(
        _report_units(db, f).values(),
        key=lambda x: (x["project_code"], x["building_code"], x["unit_code"]),
    ):
        if not _unit_ok(u, f):
            continue
        area = u["billable_area"]
        rows.append(
            {
                "project": u["project_code"],
                "building": u["building_code"],
                "entrance": u["entrance"],
                "floor": u["floor"],
                "unit": u["unit_code"],
                "unit_type": u["unit_type"],
                "typology": u["typology"],
                "status": u["status"],
                "net_area": u["net_area"],
                "gross_area": u["gross_area"],
                "billable_area": area,
                "list_price": u["list_price"],
                "list_ppm2": (u["list_price"] / area).quantize(Decimal("0.01"))
                if u["list_price"] and area
                else None,
            }
        )
    cols = (
        [_col(k) for k in ("project", "building", "entrance")]
        + [_col("floor", "number")]
        + [_col(k) for k in ("unit", "unit_type", "typology", "status")]
        + [
            _col("net_area", "area"),
            _col("gross_area", "area"),
            _col("billable_area", "area"),
            _col("list_price", "money"),
            _col("list_ppm2", "money"),
        ]
    )
    totals = {
        "project": _l("total_label"),
        "unit": len(rows),
        **_sum(rows, ["net_area", "gross_area", "billable_area", "list_price"]),
    }
    return Report(cols, rows, totals)


def sales(db: Session, f: Filters) -> Report:
    units = _report_units(db, f)
    led = data.ledger(db, unit_ids=set(units))
    data.ensure_single_currency(s.currency for s in led.sales.values())
    bal: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    for i in led.installments:
        bal[i.sale_id] += i.balance
    sales_list = [
        s
        for s in led.sales.values()
        if s.unit_id in units
        and _unit_ok(units[s.unit_id], f)
        and (f.customer_id is None or s.customer_id == f.customer_id)
        and (f.agent_id is None or s.agent_id == f.agent_id)
        and (f.status is None or s.status.value == f.status)
        and (
            f.payment_method is None
            or (s.settlement_method and s.settlement_method.value == f.payment_method)
        )
        and _in_range(s.created_at.date(), f)
    ]
    names = customer_names(db, {s.customer_id for s in sales_list})
    agents = user_names(db, {s.agent_id for s in sales_list})
    notes = latest_notes(db, NoteEntity.SALE, [s.id for s in sales_list])
    rows = []
    for s in sorted(sales_list, key=lambda x: x.created_at):
        u = units[s.unit_id]
        live = s.status in data.LIVE_SALE
        area = s.contract_area or u["billable_area"]
        rows.append(
            {
                "date": s.created_at.date(),
                "project": u["project_code"],
                "unit": u["unit_code"],
                "customer": names.get(s.customer_id, ""),
                "agent": agents.get(s.agent_id, ""),
                "status": s.status.value,
                "billable_area": area,
                "list_ppm2": s.list_price_per_m2,
                "negotiated_ppm2": s.negotiated_price_per_m2
                or ((s.final_price / area).quantize(Decimal("0.01")) if area else None),
                # Revoked/cancelled agreements are listed but excluded from the value total.
                "total": s.final_price if live else Decimal(0),
                "discount": max(s.list_price - s.final_price, Decimal(0)) if live else Decimal(0),
                "collected": led.net_by_sale.get(s.id, Decimal(0)),
                "outstanding": bal[s.id] if live else Decimal(0),
                "settlement": s.settlement_method.value if s.settlement_method else "",
                "notes": notes.get(s.id, ""),
            }
        )
    cols = [
        _col("date"),
        _col("project"),
        _col("unit"),
        _col("customer"),
        _col("agent"),
        _col("status"),
        _col("billable_area", "area"),
        _col("list_ppm2", "money"),
        _col("negotiated_ppm2", "money"),
        _col("total", "money"),
        _col("discount", "money"),
        _col("collected", "money"),
        _col("outstanding", "money"),
        _col("settlement"),
        _col("notes"),
    ]
    totals = {
        "date": _l("total_label"),
        **_sum(rows, ["billable_area", "total", "discount", "collected", "outstanding"]),
    }
    return Report(cols, rows, totals)


def _installment_rows(db: Session, f: Filters, only_overdue: bool) -> Report:
    units = _report_units(db, f)
    led = data.ledger(db, unit_ids=set(units))
    data.ensure_single_currency(s.currency for s in led.sales.values())
    today = datetime.now(UTC).date()
    items = [
        i
        for i in led.installments
        if i.balance > 0
        and i.unit_id in units
        and _unit_ok(units[i.unit_id], f)
        and (f.customer_id is None or i.customer_id == f.customer_id)
        and (f.payment_method is None or i.method.value == f.payment_method)
        and (not only_overdue or i.due_date < today)
        and (only_overdue or _in_range(i.due_date, f))
    ]
    names = customer_names(db, {i.customer_id for i in items})
    rows = [
        {
            "due_date": i.due_date,
            "project": units[i.unit_id]["project_code"],
            "unit": units[i.unit_id]["unit_code"],
            "customer": names.get(i.customer_id, ""),
            "seq": i.seq,
            "method": i.method.value,
            "amount": i.amount,
            "paid": i.paid,
            "balance": i.balance,
            "days_overdue": (today - i.due_date).days if i.due_date < today else 0,
        }
        for i in sorted(items, key=lambda x: (x.due_date, x.seq))
    ]
    cols = [
        _col("due_date"),
        _col("project"),
        _col("unit"),
        _col("customer"),
        _col("seq", "number"),
        _col("method"),
        _col("amount", "money"),
        _col("paid", "money"),
        _col("balance", "money"),
        _col("days_overdue", "number"),
    ]
    return Report(
        cols, rows, {"due_date": _l("total_label"), **_sum(rows, ["amount", "paid", "balance"])}
    )


def expected_collections(db: Session, f: Filters) -> Report:
    return _installment_rows(db, f, only_overdue=False)


def overdue(db: Session, f: Filters) -> Report:
    return _installment_rows(db, f, only_overdue=True)


def actual_collections(db: Session, f: Filters) -> Report:
    units = _report_units(db, f)
    led = data.ledger(db, unit_ids=set(units))
    data.ensure_single_currency(s.currency for s in led.sales.values())
    receipts = [
        r
        for r in led.receipts
        if _in_range(r.received_on, f)
        and (f.payment_method is None or r.method.value == f.payment_method)
        and led.sales[r.sale_id].unit_id in units
        and _unit_ok(units[led.sales[r.sale_id].unit_id], f)
        and (f.customer_id is None or led.sales[r.sale_id].customer_id == f.customer_id)
    ]
    names = customer_names(db, {led.sales[r.sale_id].customer_id for r in receipts})
    rows = []
    for r in sorted(receipts, key=lambda x: (x.received_on, x.created_at)):
        s = led.sales[r.sale_id]
        amt = data.receipt_amount(r)
        rows.append(
            {
                "date": r.received_on,
                "project": units[s.unit_id]["project_code"],
                "unit": units[s.unit_id]["unit_code"],
                "customer": names.get(s.customer_id, ""),
                "method": r.method.value,
                "kind": r.kind.value,
                "collected_cash": amt if r.method == PaymentMethod.CASH else Decimal(0),
                "collected_bank": amt if r.method == PaymentMethod.BANK else Decimal(0),
                "amount": amt,
                "reference": r.bank_reference or "",
            }
        )
    cols = [
        _col("date"),
        _col("project"),
        _col("unit"),
        _col("customer"),
        _col("method"),
        _col("kind"),
        _col("collected_cash", "money"),
        _col("collected_bank", "money"),
        _col("amount", "money"),
        _col("reference"),
    ]
    return Report(
        cols,
        rows,
        {"date": _l("total_label"), **_sum(rows, ["collected_cash", "collected_bank", "amount"])},
    )


def customer_statement(db: Session, f: Filters) -> Report:
    if f.customer_id is None:
        raise DomainError("report.customer_required", 422)
    st = statement(db, f.customer_id, filters=f)
    rows = [
        {
            "property": f"{p['project_code']} · {p['unit_code']}",
            "unit_type": p["unit_type"],
            "status": p["status"],
            "contracted_value": p["contracted_value"],
            "collected_cash": p["collected_cash"],
            "collected_bank": p["collected_bank"],
            "clearing": p["clearing"],
            "outstanding": p["outstanding"],
            "overdue": p["overdue"],
        }
        for p in st["properties"]
    ]
    cols = [
        _col("property"),
        _col("unit_type"),
        _col("status"),
        _col("contracted_value", "money"),
        _col("collected_cash", "money"),
        _col("collected_bank", "money"),
        _col("clearing", "money"),
        _col("outstanding", "money"),
        _col("overdue", "money"),
    ]
    return Report(
        cols,
        rows,
        {
            "property": _l("total_label"),
            **_sum(
                rows,
                [
                    "contracted_value",
                    "collected_cash",
                    "collected_bank",
                    "clearing",
                    "outstanding",
                    "overdue",
                ],
            ),
        },
    )


def contracts_register(db: Session, f: Filters) -> Report:
    from app.modules.sales.router import contract_rows

    q = select(Contract).order_by(Contract.created_at)
    if (ids := _project_ids(f)) is not None:
        units = data.unit_index(db, authorized_projects=ids)
        q = q.where(
            or_(
                Contract.sale_id.in_(select(Sale.id).where(Sale.unit_id.in_(units))),
                Contract.clearing_agreement_id.in_(
                    select(ClearingAgreement.id).where(ClearingAgreement.project_id.in_(ids))
                ),
            )
        )
    if f.authorized_contracts is not None:
        q = q.where(Contract.id.in_(f.authorized_contracts))
    if f.contract_type:
        q = q.where(Contract.contract_type == ContractType(f.contract_type))
    if f.contract_status:
        q = q.where(Contract.status == ContractStatus(f.contract_status))
    rows_all = contract_rows(db, list(db.scalars(q)))
    rows = []
    for c in rows_all:
        if (scope := _project_ids(f)) is not None and c.project_id not in scope:
            continue
        if f.customer_id and c.customer_id != f.customer_id:
            continue
        if not _in_range(c.notarized_on or (c.issued_at.date() if c.issued_at else None), f):
            continue
        rows.append(
            {
                "number": c.number,
                "contract_type": c.contract_type.value,
                "status": c.status.value,
                "rep": c.rep_number or "",
                "kol": c.kol_number or "",
                "notarized_on": c.notarized_on,
                "notary": c.notary_name or "",
                "customer": c.customer_name or "",
                "project": c.project_code or "",
                "unit": c.unit_code or c.clearing_number or "",
                "total": c.total_amount,
                "notes": c.latest_note or "",
            }
        )
    cols = [
        _col("number"),
        _col("contract_type"),
        _col("status"),
        _col("rep"),
        _col("kol"),
        _col("notarized_on"),
        _col("notary"),
        _col("customer"),
        _col("project"),
        _col("unit"),
        _col("total", "money"),
        _col("notes"),
    ]
    # Contract amounts are informative snapshots: no money total (a final contract repeats
    # its promise's value), only the document count.
    return Report(cols, rows, {"number": f"{_l('total_label')}: {len(rows)}"})


def reservations(db: Session, f: Filters) -> Report:
    units = _report_units(db, f)
    q = select(Reservation).where(Reservation.unit_id.in_(units)).order_by(Reservation.reserved_at)
    items = [
        r
        for r in db.scalars(q)
        if r.unit_id in units
        and _unit_ok(units[r.unit_id], f)
        and (f.customer_id is None or r.customer_id == f.customer_id)
        and (f.agent_id is None or r.agent_id == f.agent_id)
        and (f.status is None or r.status.value == f.status)
        and _in_range(r.reserved_at.date(), f)
    ]
    names = customer_names(db, {r.customer_id for r in items})
    agents = user_names(db, {r.agent_id for r in items})
    notes = latest_notes(db, NoteEntity.RESERVATION, [r.id for r in items])
    rows = [
        {
            "reserved_at": r.reserved_at.date(),
            "release_date": r.expires_at.date(),
            "project": units[r.unit_id]["project_code"],
            "unit": units[r.unit_id]["unit_code"],
            "customer": names.get(r.customer_id, ""),
            "agent": agents.get(r.agent_id, ""),
            "status": r.status.value,
            "negotiated_ppm2": r.negotiated_price_per_m2,
            "total": r.agreement_total,
            "discount_pct": r.discount_pct,
            "approval": r.approval_status.value,
            "deposit": r.deposit_amount,
            "notes": notes.get(r.id, ""),
        }
        for r in items
    ]
    cols = [
        _col("reserved_at"),
        _col("release_date"),
        _col("project"),
        _col("unit"),
        _col("customer"),
        _col("agent"),
        _col("status"),
        _col("negotiated_ppm2", "money"),
        _col("total", "money"),
        _col("discount_pct", "pct"),
        _col("approval"),
        _col("deposit", "money"),
        _col("notes"),
    ]
    active = [r for r in rows if r["status"] == "ACTIVE"]
    return Report(
        cols,
        rows,
        {
            "reserved_at": _l("total_label"),
            "status": f"ACTIVE: {len(active)}",
            **_sum(active, ["total", "deposit"]),
        },
    )


def clearing(db: Session, f: Filters) -> Report:
    from app.modules.clearing.router import build_rows

    items = (
        [
            a
            for a in data.active_clearing(db, _project_ids(f))
            if (f.authorized_clearings is None or a.id in f.authorized_clearings)
            and (f.project_id is None or a.project_id == f.project_id)
            and (f.status is None or a.status.value == f.status)
            and _in_range(a.agreement_date, f)
        ]
        if f.status != ClearingStatus.CANCELLED.value
        else []
    )
    data.ensure_single_currency(a.currency for a in items)
    rows = [
        {
            "number": r.number,
            "date": r.agreement_date,
            "partner": r.partner_name,
            "project": r.project_code,
            "status": r.status.value,
            "units": r.units_count,
            "property_value": r.totals.property_value,
            "compensation_value": r.totals.compensation_value,
            "difference": r.totals.difference,
            "compensation_settled": r.totals.compensation_settled,
            "balance": r.totals.compensation_remaining + r.totals.difference_remaining,
            "notes": r.latest_note or "",
        }
        for r in build_rows(db, items, include_notes=f.include_notes)
    ]
    cols = [
        _col("number"),
        _col("date"),
        _col("partner"),
        _col("project"),
        _col("status"),
        _col("units", "number"),
        _col("property_value", "money"),
        _col("compensation_value", "money"),
        _col("difference", "money"),
        _col("compensation_settled", "money"),
        _col("balance", "money"),
        _col("notes"),
    ]
    return Report(
        cols,
        rows,
        {
            "number": _l("total_label"),
            **_sum(
                rows,
                [
                    "units",
                    "property_value",
                    "compensation_value",
                    "difference",
                    "compensation_settled",
                    "balance",
                ],
            ),
        },
    )


REPORTS: dict[str, tuple[Builder, frozenset[Permission]]] = {
    "project_performance": (project_performance, frozenset({Permission.FINANCE_DASHBOARD})),
    "inventory": (inventory, frozenset({Permission.UNITS_READ})),
    "sales": (sales, frozenset({Permission.SALES_READ})),
    "expected_collections": (expected_collections, frozenset({Permission.PAYMENTS_READ})),
    "actual_collections": (actual_collections, frozenset({Permission.PAYMENTS_READ})),
    "customer_statement": (
        customer_statement,
        frozenset({Permission.PAYMENTS_READ, Permission.CUSTOMERS_READ}),
    ),
    "contracts_register": (contracts_register, frozenset({Permission.SALES_READ})),
    "reservations": (reservations, frozenset({Permission.RESERVATIONS_READ})),
    "overdue": (overdue, frozenset({Permission.PAYMENTS_READ})),
    "clearing": (clearing, frozenset({Permission.CLEARING_READ})),
}


def _authorize(user: User, key: str) -> Builder:
    if key not in REPORTS:
        raise NotFound("report.not_found")
    builder, perms = REPORTS[key]
    if not all(has_permission(user.role, p) for p in perms):
        raise Forbidden("auth.forbidden")
    return builder


def _jsonable(v: Any) -> Any:
    if isinstance(v, date | datetime):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, uuid.UUID):
        return str(v)
    return v


class ReportOut(BaseModel):
    key: str
    title: str
    generated_at: datetime
    columns: list[dict[str, Any]]
    rows: list[dict[str, Any]]
    totals: dict[str, Any] | None
    count: int


ReportsUser = Annotated[User, Depends(require(Permission.REPORTS_READ, project_scoped=True))]


@router.get("/center", response_model=list[dict[str, Any]])
def available_reports(user: ReportsUser) -> list[dict[str, Any]]:
    loc = 1 if get_context().locale == "en" else 0
    return [
        {
            "key": k,
            "title": TITLES[k][loc],
            "allowed": all(has_permission(user.role, p) for p in perms),
        }
        for k, (_, perms) in REPORTS.items()
    ]


def _title(key: str) -> str:
    return TITLES[key][1 if get_context().locale == "en" else 0]


@router.get("/center/{key}", response_model=ReportOut)
def run_report(
    key: str, db: Db, user: ReportsUser, f: Annotated[Filters, Depends(filters_dep)]
) -> ReportOut:
    _authorize_scope(db, user, f)
    rep = _authorize(user, key)(db, f)
    return ReportOut(
        key=key,
        title=_title(key),
        generated_at=datetime.now(UTC),
        columns=rep.columns,
        rows=[{k: _jsonable(v) for k, v in r.items()} for r in rep.rows],
        totals={k: _jsonable(v) for k, v in rep.totals.items()} if rep.totals else None,
        count=len(rep.rows),
    )


def _subtitle(db: Session, f: Filters) -> str:
    parts = [f"{datetime.now(UTC):%Y-%m-%d %H:%M} UTC"]
    if f.project_id:
        p = db.get(Project, f.project_id)
        parts.append(f"{_l('project')}: {p.code if p else f.project_id}")
    if f.customer_id and f.authorized_projects is None:
        c = db.get(Customer, f.customer_id)
        parts.append(f"{_l('customer')}: {customer_name(c)}")
    if f.date_from or f.date_to:
        parts.append(f"{_l('date')}: {f.date_from or '…'} – {f.date_to or '…'}")
    for label, value in (
        ("payment_method", f.payment_method),
        ("status", f.status),
        ("unit_type", f.unit_type),
        ("contract_type", f.contract_type),
    ):
        if value:
            parts.append(f"{label}: {value}")
    return " · ".join(parts)


@router.get("/center/{key}/export.{fmt}")
def export_report(
    key: str,
    fmt: Literal["xlsx", "pdf", "csv"],
    db: Db,
    user: ReportsUser,
    f: Annotated[Filters, Depends(filters_dep)],
) -> Response:
    _authorize_scope(db, user, f)
    rep = _authorize(user, key)(db, f)
    title = _title(key)
    sub = _subtitle(db, f)
    stamp = f"{datetime.now(UTC):%Y%m%d}"
    name = f"messaj-{key}-{stamp}.{fmt}"
    if fmt == "xlsx":
        body = to_xlsx(title, sub, rep.columns, rep.rows, rep.totals)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif fmt == "pdf":
        body = to_pdf(title, sub, rep.columns, rep.rows, rep.totals)
        media = "application/pdf"
    else:
        buf = io.StringIO()
        buf.write("﻿")
        w = csv.writer(buf)
        w.writerow([c["label"] for c in rep.columns])
        for r in rep.rows + ([rep.totals] if rep.totals else []):
            w.writerow(
                [
                    _jsonable(r.get(c["key"])) if r.get(c["key"]) is not None else ""
                    for c in rep.columns
                ]
            )
        body = buf.getvalue().encode("utf-8")
        media = "text/csv; charset=utf-8"
    return Response(
        content=body,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )


# --------------------------------------------------------------------------- FR-018 forecast


class ForecastSummary(BaseModel):
    expected_total: Decimal
    expected_bank: Decimal
    expected_cash: Decimal
    expected_clearing: Decimal
    actual_bank: Decimal
    actual_cash: Decimal
    actual_total: Decimal
    clearing_compensated: Decimal
    remaining_expected: Decimal
    remaining_bank: Decimal
    remaining_cash: Decimal
    overdue_amount: Decimal
    overdue_count: int
    contracted_sales: Decimal


class ForecastMonth(BaseModel):
    month: str
    planned_bank: Decimal
    planned_cash: Decimal
    planned_clearing: Decimal
    actual_bank: Decimal
    actual_cash: Decimal
    remaining: Decimal


class ForecastOut(BaseModel):
    date_from: date
    date_to: date
    summary: ForecastSummary
    months: list[ForecastMonth]
    by_project: list[dict[str, Any]]


def _month_end(d: date) -> date:
    nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return nxt - timedelta(days=1)


def _period(period: str | None, f: Filters, today: date) -> tuple[date, date]:
    first = today.replace(day=1)
    if period == "current_month":
        return first, _month_end(first)
    if period == "next_month":
        nm = _month_end(first) + timedelta(days=1)
        return nm, _month_end(nm)
    if period == "next_3_months":
        nm = _month_end(first) + timedelta(days=1)
        end = nm
        for _ in range(2):
            end = _month_end(end) + timedelta(days=1)
        return nm, _month_end(end)
    # Custom range, defaulting to 3 months back .. 6 months ahead.
    m, y = first.month - 3, first.year
    if m < 1:
        m, y = m + 12, y - 1
    start = f.date_from or date(y, m, 1)
    m2, y2 = first.month + 5, first.year
    if m2 > 12:
        m2, y2 = m2 - 12, y2 + 1
    end = f.date_to or _month_end(date(y2, m2, 1))
    return start, end


def forecast(db: Session, f: Filters, period: str | None) -> ForecastOut:
    today = datetime.now(UTC).date()
    start, end = _period(period, f, today)
    units = _report_units(db, f)
    led = data.ledger(db, unit_ids=set(units))
    data.ensure_single_currency(s.currency for s in led.sales.values())

    def sale_ok(sale_id: uuid.UUID) -> bool:
        s = led.sales[sale_id]
        return (
            s.unit_id in units
            and _unit_ok(units[s.unit_id], f)
            and (f.customer_id is None or s.customer_id == f.customer_id)
        )

    def month_keys() -> list[str]:
        keys, d = [], start.replace(day=1)
        while d <= end:
            keys.append(f"{d:%Y-%m}")
            d = _month_end(d) + timedelta(days=1)
        return keys

    months: dict[str, dict[str, Decimal]] = {m: defaultdict(Decimal) for m in month_keys()}
    summary: dict[str, Decimal] = defaultdict(Decimal)
    overdue_count = 0
    by_project: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    method_ok = lambda m: f.payment_method is None or m == f.payment_method  # noqa: E731
    for i in led.installments:
        if not sale_ok(i.sale_id) or not method_ok(i.method.value):
            continue
        pcode = units[i.unit_id]["project_code"]
        if i.balance > 0 and i.due_date < today:
            summary["overdue_amount"] += i.balance
            overdue_count += 1
        if not (start <= i.due_date <= end):
            continue
        key = f"{i.due_date:%Y-%m}"
        m = i.method.value.lower()
        months[key][f"planned_{m}"] += i.amount
        months[key]["remaining"] += i.balance
        summary[f"expected_{m}"] += i.amount
        summary["remaining_expected"] += i.balance
        if i.method in (PaymentMethod.BANK, PaymentMethod.CASH):
            summary[f"remaining_{m}"] += i.balance
        by_project[pcode]["expected"] += i.amount
        by_project[pcode]["remaining"] += i.balance
    for r in led.receipts:
        if (
            not (start <= r.received_on <= end)
            or not sale_ok(r.sale_id)
            or not method_ok(r.method.value)
        ):
            continue
        amt = data.receipt_amount(r)
        key = f"{r.received_on:%Y-%m}"
        m = r.method.value.lower()
        months[key][f"actual_{m}"] += amt
        summary[f"actual_{m}"] += amt
        by_project[units[led.sales[r.sale_id].unit_id]["project_code"]]["actual"] += amt
    # Clearing compensation: separate line, never part of cash/bank actuals.
    if f.payment_method in (None, "CLEARING"):
        from app.models.clearing import ClearingSettlement, SettlementKind

        settlements = (
            select(ClearingSettlement)
            .join(ClearingAgreement, ClearingAgreement.id == ClearingSettlement.agreement_id)
            .where(ClearingSettlement.settled_on >= start, ClearingSettlement.settled_on <= end)
        )
        if (ids := _project_ids(f)) is not None:
            settlements = settlements.where(ClearingAgreement.project_id.in_(ids))
        if f.customer_id is not None:
            settlements = settlements.where(ClearingAgreement.customer_id == f.customer_id)
        if f.authorized_clearings is not None:
            settlements = settlements.where(
                ClearingSettlement.agreement_id.in_(f.authorized_clearings)
            )
        for s in db.scalars(settlements):
            if s.kind == SettlementKind.COMPENSATION:
                summary["clearing_compensated"] += s.amount
            elif s.kind == SettlementKind.REVERSAL:
                summary["clearing_compensated"] -= s.amount if s.method is None else Decimal(0)
    contracted = sum(
        (
            s.final_price
            for s in led.sales.values()
            if s.status in data.LIVE_SALE
            and sale_ok(s.id)
            and s.signed_at
            and start <= s.signed_at <= end
        ),
        Decimal(0),
    )
    return ForecastOut(
        date_from=start,
        date_to=end,
        summary=ForecastSummary(
            expected_total=summary["expected_bank"]
            + summary["expected_cash"]
            + summary["expected_clearing"],
            expected_bank=summary["expected_bank"],
            expected_cash=summary["expected_cash"],
            expected_clearing=summary["expected_clearing"],
            actual_bank=summary["actual_bank"],
            actual_cash=summary["actual_cash"],
            actual_total=summary["actual_bank"] + summary["actual_cash"],
            clearing_compensated=summary["clearing_compensated"],
            remaining_expected=summary["remaining_expected"],
            remaining_bank=summary["remaining_bank"],
            remaining_cash=summary["remaining_cash"],
            overdue_amount=summary["overdue_amount"],
            overdue_count=overdue_count,
            contracted_sales=contracted,
        ),
        months=[
            ForecastMonth(
                month=k,
                planned_bank=v["planned_bank"],
                planned_cash=v["planned_cash"],
                planned_clearing=v["planned_clearing"],
                actual_bank=v["actual_bank"],
                actual_cash=v["actual_cash"],
                remaining=v["remaining"],
            )
            for k, v in months.items()
        ],
        by_project=[
            {
                "project_code": k,
                "expected": str(v["expected"]),
                "actual": str(v["actual"]),
                "remaining": str(v["remaining"]),
            }
            for k, v in sorted(by_project.items())
        ],
    )


@router.get("/collections-forecast", response_model=ForecastOut)
def collections_forecast(
    db: Db,
    user: Annotated[User, Depends(require(Permission.PAYMENTS_READ, project_scoped=True))],
    f: Annotated[Filters, Depends(filters_dep)],
    period: Annotated[
        str | None, Query(pattern="^(current_month|next_month|next_3_months|custom)$")
    ] = None,
) -> ForecastOut:
    _authorize_scope(db, user, f)
    return forecast(db, f, period)


# --------------------------------------------------------------------------- FR-021 statement


def statement(
    db: Session,
    customer_id: uuid.UUID,
    *,
    filters: Filters | None = None,
    actor: User | None = None,
) -> dict[str, Any]:
    """Complete financial picture of one customer across all projects and unit types."""
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise NotFound("customer.not_found")
    units = _report_units(db, filters) if filters else data.unit_index(db)
    if filters:
        units = {uid: unit for uid, unit in units.items() if _unit_ok(unit, filters)}
    permitted_sales = set(db.scalars(sales_access(actor))) if actor else None
    led = data.ledger(db, customer_id=customer_id, unit_ids=set(units), sale_ids=permitted_sales)
    currencies = {s.currency for s in led.sales.values()}
    permitted_clearing = (
        set(db.scalars(clearing_access(actor)))
        if actor
        else (filters.authorized_clearings if filters else None)
    )
    if actor is not None and actor.role == Role.SALES_AGENT:
        permitted_clearing = set()
    today = datetime.now(UTC).date()
    sales_list = [s for s in led.sales.values() if s.customer_id == customer_id]
    inst_by_sale: dict[uuid.UUID, list[data.InstallmentLine]] = defaultdict(list)
    for i in led.installments:
        if i.customer_id == customer_id:
            inst_by_sale[i.sale_id].append(i)
    cash_bank: dict[uuid.UUID, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    payments = []
    for r in led.receipts:
        s = led.sales[r.sale_id]
        if s.customer_id != customer_id:
            continue
        cash_bank[s.id][r.method.value] += data.receipt_amount(r)
        payments.append(
            {
                "id": str(r.id),
                "sale_id": str(s.id),
                "unit_code": units[s.unit_id]["unit_code"],
                "received_on": r.received_on,
                "method": r.method.value,
                "kind": r.kind.value,
                "amount": data.receipt_amount(r),
                "reference": r.bank_reference,
            }
        )
    properties = []
    for s in sorted(sales_list, key=lambda x: x.created_at):
        u = units[s.unit_id]
        live = s.status in data.LIVE_SALE
        items = inst_by_sale.get(s.id, [])
        clearing_paid = sum(
            (i.amount for i in items if i.method == PaymentMethod.CLEARING and i.paid >= i.amount),
            Decimal(0),
        )
        properties.append(
            {
                "sale_id": str(s.id),
                "unit_id": str(s.unit_id),
                "project_code": u["project_code"],
                "building_code": u["building_code"],
                "unit_code": u["unit_code"],
                "unit_type": u["unit_type"],
                "typology": u["typology"],
                "billable_area": s.contract_area or u["billable_area"],
                "negotiated_price_per_m2": s.negotiated_price_per_m2,
                "status": s.status.value,
                "contracted_value": s.final_price if live else Decimal(0),
                "collected_cash": cash_bank[s.id].get("CASH", Decimal(0)),
                "collected_bank": cash_bank[s.id].get("BANK", Decimal(0)),
                "clearing": clearing_paid,
                "outstanding": sum((i.balance for i in items), Decimal(0)) if live else Decimal(0),
                "overdue": sum((i.balance for i in items if i.due_date < today), Decimal(0))
                if live
                else Decimal(0),
                "settlement_method": s.settlement_method.value if s.settlement_method else None,
            }
        )
    # Clearing agreements where this customer is the partner (compensation, not cash).
    from app.modules.clearing.service import totals as clearing_totals

    clearing_rows = []
    for a in data.active_clearing(db, _project_ids(filters) if filters else None):
        if permitted_clearing is not None and a.id not in permitted_clearing:
            continue
        if a.customer_id != customer_id or (
            filters and filters.project_id and a.project_id != filters.project_id
        ):
            continue
        currencies.add(a.currency)
        t = clearing_totals(db, a.id)
        clearing_rows.append(
            {
                "id": str(a.id),
                "number": a.number,
                "status": a.status.value,
                "property_value": t.property_value,
                "compensation_value": t.compensation_value,
                "compensation_settled": t.compensation_settled,
                "difference": t.difference,
            }
        )
    upcoming = [
        {
            "sale_id": str(i.sale_id),
            "unit_code": units[i.unit_id]["unit_code"],
            "seq": i.seq,
            "due_date": i.due_date,
            "amount": i.amount,
            "balance": i.balance,
            "method": i.method.value,
            "days_overdue": (today - i.due_date).days if i.due_date < today else 0,
        }
        for items in inst_by_sale.values()
        for i in items
        if i.balance > 0
    ]
    upcoming.sort(key=lambda x: x["due_date"])
    reservation_query = select(Reservation).where(
        Reservation.customer_id == customer_id, Reservation.unit_id.in_(units)
    )
    if actor is not None:
        reservation_query = reservation_query.where(Reservation.id.in_(reservations_access(actor)))
    reservations_active = [
        {
            "id": str(r.id),
            "unit_code": units[r.unit_id]["unit_code"] if r.unit_id in units else "",
            "project_code": units[r.unit_id]["project_code"] if r.unit_id in units else "",
            "reserved_at": r.reserved_at,
            "expires_at": r.expires_at,
            "agreement_total": r.agreement_total,
            "negotiated_price_per_m2": r.negotiated_price_per_m2,
            "approval_status": r.approval_status.value,
            "status": r.status.value,
        }
        for r in db.scalars(reservation_query)
    ]
    data.ensure_single_currency(currencies)
    total = lambda k: sum((Decimal(p[k]) for p in properties), Decimal(0))  # noqa: E731
    return {
        "customer_id": str(customer_id),
        "currency": next(iter(currencies), "EUR"),
        "properties": properties,
        "reservations": reservations_active,
        "payments": sorted(payments, key=lambda p: p["received_on"], reverse=True),
        "upcoming": [u for u in upcoming if u["days_overdue"] == 0][:24],
        "overdue": [u for u in upcoming if u["days_overdue"] > 0],
        "clearing_agreements": clearing_rows,
        "totals": {
            "contracted_value": total("contracted_value"),
            "collected_total": total("collected_cash") + total("collected_bank"),
            "collected_cash": total("collected_cash"),
            "collected_bank": total("collected_bank"),
            "clearing_compensation": total("clearing")
            + sum((Decimal(c["compensation_settled"]) for c in clearing_rows), Decimal(0)),
            "outstanding": total("outstanding"),
            "overdue": total("overdue"),
            "properties": len(
                [p for p in properties if p["status"] in [s.value for s in data.LIVE_SALE]]
            ),
        },
    }


# --------------------------------------------------------------------------- section 5


@router.get("/inventory-stats", response_model=list[dict[str, Any]])
def inventory_stats(
    db: Db,
    user: Annotated[User, Depends(require(Permission.UNITS_READ))],
    project_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """Per project and building: lifecycle counts, areas and average €/m².

    "Unsold" (available + reserved + blocked) is never presented as "available": reserved
    units are unsold but not immediately available. Negotiated €/m² needs sales:read.
    """
    show_negotiated = has_permission(user.role, Permission.SALES_READ)
    units = data.unit_index(db)
    sales = data.ledger(db).sales.values() if show_negotiated else []
    neg: dict[uuid.UUID, list[tuple[Decimal, Decimal]]] = defaultdict(list)
    for s in sales:
        if s.status in data.LIVE_SALE and s.unit_id in units:
            area = s.contract_area or units[s.unit_id]["billable_area"]
            neg[units[s.unit_id]["building_id"]].append((s.final_price, area))
    groups: dict[uuid.UUID, dict[str, Any]] = {}
    for u in units.values():
        if project_id and u["project_id"] != project_id:
            continue
        g = groups.setdefault(
            u["building_id"],
            defaultdict(Decimal)
            | {
                "project_id": str(u["project_id"]),
                "project_code": u["project_code"],
                "building_id": str(u["building_id"]),
                "building_code": u["building_code"],
                "by_type": defaultdict(int),
            },
        )
        st = UnitStatus(u["status"])
        g["total"] += 1
        g[st.value.lower()] += 1
        g["by_type"][u["unit_type"]] += 1
        if st in data.AVAILABLE:
            g["available_area"] += u["billable_area"]
        if st in data.UNSOLD:
            g["unsold"] += 1
            g["unsold_area"] += u["billable_area"]
        if user.role != Role.ARCHITECT and u["list_price"]:
            g["_list_sum"] += u["list_price"]
            g["_list_area"] += u["billable_area"]
    out = []
    for bid, g in groups.items():
        pairs = neg.get(bid, [])
        price_sum = sum((p for p, _ in pairs), Decimal(0))
        area_sum = sum((a for _, a in pairs), Decimal(0))
        out.append(
            {
                "project_id": g["project_id"],
                "project_code": g["project_code"],
                "building_id": g["building_id"],
                "building_code": g["building_code"],
                **{
                    k: int(g[k])
                    for k in (
                        "total",
                        "available",
                        "reserved",
                        "contracted",
                        "sold",
                        "clearing",
                        "blocked",
                        "unsold",
                    )
                },
                "available_area": str(g["available_area"]),
                "unsold_area": str(g["unsold_area"]),
                "list_price_per_m2": str(
                    (g["_list_sum"] / g["_list_area"]).quantize(Decimal("0.01"))
                )
                if g["_list_area"]
                else None,
                "negotiated_price_per_m2": str((price_sum / area_sum).quantize(Decimal("0.01")))
                if show_negotiated and area_sum
                else None,
                "by_type": dict(g["by_type"]),
            }
        )
    out.sort(key=lambda r: (r["project_code"], r["building_code"]))
    return out
