"""Financial dashboard (R07) and reports/exports by project, unit and customer (R12)."""

import csv
import io
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import case, func, select

from app.core.config import get_settings
from app.core.errors import Forbidden, NotFound
from app.core.rbac import Permission, Role, has_permission
from app.core.security import (
    CurrentUser,
    is_project_restricted,
    navigation_projects,
    require,
    visible_units,
)
from app.models.audit import AuditEvent
from app.models.catalog import ArchitecturalAsset, Building, MediaAsset, Project, Unit, UnitStatus
from app.models.clearing import ClearingAgreement
from app.models.crm import Customer
from app.models.design import DesignRequest, DesignRequestStatus
from app.models.identity import User
from app.models.integration import IntegrationOutbox, OutboxStatus, ReconciliationLine
from app.models.requests import ACTIVE_STATUSES, CustomerRequest, RequestKind, RequestStatus
from app.models.sales import (
    ApprovalStatus,
    Contract,
    ContractStatus,
    PaymentMethod,
    Receipt,
    ReceiptKind,
    Reservation,
    ReservationStatus,
    Sale,
    SaleStatus,
)
from app.modules.access import clearing_access, reservations_access
from app.modules.collections.service import open_installments
from app.modules.common import Db, customer_name
from app.modules.reporting.data import UNSOLD, ensure_single_currency
from app.modules.requests.service import request_scope
from app.modules.sales.router import build_rows

router = APIRouter(prefix="/reports", tags=["reporting"])


class WorkspaceCard(BaseModel):
    key: str
    value: Decimal
    href: str
    money: bool = False


@router.get("/workspace", response_model=list[WorkspaceCard])
def workspace(db: Db, user: CurrentUser) -> list[WorkspaceCard]:
    role = user.role
    if role == Role.CUSTOMER:
        raise Forbidden("auth.forbidden")
    cards: list[WorkspaceCard] = []

    def count(key: str, href: str, query: Any) -> None:
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        cards.append(WorkspaceCard(key=key, href=href, value=Decimal(total or 0)))

    if is_project_restricted(user):
        count("inventory", "/inventory", visible_units(user))
        if has_permission(role, Permission.REQUESTS_READ_ASSIGNED):
            count(
                "mine",
                "/requests?scope=mine",
                select(CustomerRequest.id).where(
                    CustomerRequest.assigned_to_id == user.id, request_scope(user)
                ),
            )
        return cards

    requests = select(CustomerRequest.id)
    if role == Role.SALES_MANAGER:
        requests = requests.where(
            CustomerRequest.kind.notin_([RequestKind.ACCOUNT_SUPPORT, RequestKind.FINANCIAL])
        )
    mine = requests.where(CustomerRequest.assigned_to_id == user.id)
    active = select(Reservation.id).where(Reservation.status == ReservationStatus.ACTIVE)
    if role == Role.ADMIN:
        count(
            "audit",
            "/admin?tab=audit",
            select(AuditEvent.id).where(
                AuditEvent.occurred_at >= datetime.now(UTC) - timedelta(days=1)
            ),
        )
        count(
            "syncPending",
            "/alpha",
            select(IntegrationOutbox.id).where(IntegrationOutbox.status == OutboxStatus.PENDING),
        )
        count("projects", "/projects", select(Project.id))
        count("inventory", "/inventory", select(Unit.id))
        count("users", "/admin", select(User.id).where(User.is_active.is_(True)))
    if role in (Role.ADMIN, Role.SALES_MANAGER):
        for status in (RequestStatus.NEW, RequestStatus.ASSIGNED, RequestStatus.PENDING_APPROVAL):
            count(
                status.value,
                f"/requests?status={status}",
                requests.where(CustomerRequest.status == status),
            )
        count(
            "unassigned",
            "/requests?scope=unassigned",
            requests.where(
                CustomerRequest.assigned_to_id.is_(None),
                CustomerRequest.status.in_(ACTIVE_STATUSES),
            ),
        )
        count(
            "pricing",
            "/reservations",
            active.where(Reservation.approval_status == ApprovalStatus.PENDING),
        )
    if role in (Role.SALES_AGENT, Role.FINANCE, Role.ARCHITECT):
        count("mine", "/requests?scope=mine", mine)
    if role in (Role.SALES_MANAGER, Role.SALES_AGENT):
        if role == Role.SALES_AGENT:
            active = active.where(Reservation.agent_id == user.id)
            requests = mine
            count(
                "customers", "/customers", select(Customer.id).where(Customer.owner_id == user.id)
            )
            count(
                "contracts",
                "/contracts",
                select(Contract.id)
                .join(Sale)
                .where(
                    Sale.agent_id == user.id,
                    Contract.status.in_([ContractStatus.DRAFT, ContractStatus.ISSUED]),
                ),
            )
        count(
            "negotiations",
            "/requests?status=IN_PROGRESS&kind=RESERVATION",
            requests.where(
                CustomerRequest.kind == RequestKind.RESERVATION,
                CustomerRequest.status == RequestStatus.IN_PROGRESS,
            ),
        )
        for kind in (RequestKind.VISIT, RequestKind.FOLLOW_UP):
            queue = requests.where(
                CustomerRequest.kind == kind, CustomerRequest.status.in_(ACTIVE_STATUSES)
            )
            scope = "mine" if role == Role.SALES_AGENT else "open"
            count(kind.value, f"/requests?scope={scope}&kind={kind}", queue)
        count("reservations", "/reservations", active)
        horizon = datetime.now(UTC) + timedelta(days=get_settings().reservation_warning_days)
        count("releases", "/reservations", active.where(Reservation.expires_at <= horizon))
    if role == Role.ARCHITECT:
        for published in (False, True):
            count(
                "publishedAssets" if published else "draftAssets",
                "/projects",
                select(ArchitecturalAsset.id)
                .join(MediaAsset)
                .where(
                    MediaAsset.uploaded_by == user.id, ArchitecturalAsset.published.is_(published)
                ),
            )
        for dstatus in (DesignRequestStatus.OPEN, DesignRequestStatus.IN_REVIEW):
            count(
                dstatus.value,
                f"/design?status={dstatus}",
                select(DesignRequest.id).where(
                    DesignRequest.architect_id == user.id, DesignRequest.status == dstatus
                ),
            )
    if role in (Role.ADMIN, Role.FINANCE):
        count(
            "errors",
            "/alpha",
            select(IntegrationOutbox.id).where(
                IntegrationOutbox.status.in_(
                    [
                        OutboxStatus.FAILED,
                        OutboxStatus.DEAD,
                        OutboxStatus.NEEDS_REVIEW,
                        OutboxStatus.REMOTE_STATUS_UNKNOWN,
                    ]
                )
            ),
        )
    if role == Role.FINANCE:
        today = datetime.now(UTC).date()
        signed = case((Receipt.kind == ReceiptKind.PAYMENT, Receipt.amount), else_=-Receipt.amount)
        installments = open_installments(db, today)
        count(
            "differences",
            "/alpha",
            select(ReconciliationLine.id).where(ReconciliationLine.status == "DIFFERENCE"),
        )
        count("clearing", "/clearing", select(ClearingAgreement.id))
        for method in (PaymentMethod.BANK, PaymentMethod.CASH):
            expected = sum(
                (i["balance"] for i in installments if i["planned_method"] == method), Decimal(0)
            )
            cards.append(
                WorkspaceCard(
                    key="expected" + method,
                    href="/reports?report=expected_collections&payment_method=" + method,
                    value=expected,
                    money=True,
                )
            )
            total = db.scalar(
                select(func.sum(signed)).where(
                    Receipt.method == method, Receipt.received_on == today
                )
            )
            cards.append(
                WorkspaceCard(
                    key=method.value, href="/collections", value=total or Decimal(0), money=True
                )
            )
    if role == Role.VIEWER:
        count(
            "available",
            "/inventory?status=AVAILABLE",
            select(Unit.id).where(Unit.status == UnitStatus.AVAILABLE),
        )
    return cards


class ProjectStats(BaseModel):
    project_id: uuid.UUID
    code: str
    name: dict[str, Any]
    city: str | None
    completion_label: str | None
    units: int
    available: int
    reserved: int
    contracted: int
    sold: int
    blocked: int
    clearing: int = 0
    gross_area: Decimal
    unsold_area: Decimal
    stock_value: Decimal  # list price of AVAILABLE + RESERVED units
    sales_value: Decimal
    collected: Decimal
    outstanding: Decimal


class MonthPoint(BaseModel):
    month: str
    sales_value: Decimal
    collected: Decimal
    due: Decimal


class Dashboard(BaseModel):
    generated_at: datetime
    currency: str
    available_area: Decimal
    sold_area: Decimal
    clearing_count: int
    bank_due_this_month: Decimal
    cash_due_this_month: Decimal
    bank_collected_this_month: Decimal
    cash_collected_this_month: Decimal
    units_total: int
    by_status: dict[str, int]
    gross_area: Decimal
    unsold_area: Decimal
    stock_value: Decimal
    sales_count: int
    sales_value: Decimal
    collected_total: Decimal
    outstanding_total: Decimal
    overdue_amount: Decimal
    overdue_count: int
    due_this_month: Decimal
    collected_this_month: Decimal
    active_reservations: int
    expiring_reservations: int
    projects: list[ProjectStats]
    months: list[MonthPoint]
    upcoming: list[dict[str, Any]]
    recent_sales: list[dict[str, Any]]


def _months(today: date, n: int = 12) -> list[str]:
    out = []
    y, m = today.year, today.month
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))


@router.get("/dashboard", response_model=Dashboard)
def dashboard(
    db: Db,
    user: Annotated[User, Depends(require(Permission.FINANCE_DASHBOARD, project_scoped=True))],
    project_id: uuid.UUID | None = None,
) -> Dashboard:
    now = datetime.now(UTC)
    today = now.date()
    this_month = today.strftime("%Y-%m")
    query = select(Project).order_by(Project.code)
    if is_project_restricted(user):
        query = query.where(Project.id.in_(navigation_projects(user)))
    if project_id is not None:
        if (
            is_project_restricted(user)
            and db.scalar(
                select(Project.id).where(
                    Project.id == project_id, Project.id.in_(navigation_projects(user))
                )
            )
            is None
        ):
            raise NotFound("project.not_found")
        query = query.where(Project.id == project_id)
    projects = list(db.scalars(query))
    unit_rows = db.execute(
        select(Unit, Building.project_id)
        .join(Building, Building.id == Unit.building_id)
        .where(Building.project_id.in_([p.id for p in projects]), Unit.id.in_(visible_units(user)))
    ).all()
    units = [u.id for u, _ in unit_rows]
    ensure_single_currency(u.currency for u, _ in unit_rows)

    stats: dict[uuid.UUID, dict[str, Any]] = {
        p.id: defaultdict(Decimal) | {"units": 0} for p in projects
    }
    by_status: dict[str, int] = {s.value: 0 for s in UnitStatus}
    gross = unsold = stock = sold_area = available_area = Decimal(0)
    for u, pid in unit_rows:
        s = stats[pid]
        s["units"] += 1
        s[u.status.value] += 1
        s["gross_area"] += u.gross_area
        by_status[u.status.value] += 1
        gross += u.gross_area
        if u.status == UnitStatus.AVAILABLE:
            available_area += u.billable_area
        if u.status in (UnitStatus.SOLD, UnitStatus.CONTRACTED):
            sold_area += u.billable_area
        if u.status in UNSOLD:  # single lifecycle definition (reporting/data.py)
            s["unsold_area"] += u.gross_area
            s["stock_value"] += u.list_price or 0
            unsold += u.gross_area
            stock += u.list_price or 0

    sales = list(
        db.scalars(
            select(Sale).where(
                Sale.unit_id.in_(units),
                Sale.status.notin_([SaleStatus.CANCELLED, SaleStatus.REVOKED]),
            )
        )
    )
    currencies = {u.currency for u, _ in unit_rows} | {s.currency for s in sales}
    ensure_single_currency(currencies)
    currency = next(iter(currencies), "EUR")
    rows = build_rows(db, sales)
    months = {
        m: {"sales_value": Decimal(0), "collected": Decimal(0), "due": Decimal(0)}
        for m in _months(today)
    }
    for r in rows:
        s = stats[r.project_id]
        s["sales_value"] += r.final_price
        s["collected"] += r.collected
        s["outstanding"] += r.outstanding
        key = r.created_at.strftime("%Y-%m")
        if key in months:
            months[key]["sales_value"] += r.final_price
    actual_month: dict[PaymentMethod, Decimal] = defaultdict(Decimal)
    for rec in db.scalars(
        select(Receipt).join(Sale, Sale.id == Receipt.sale_id).where(Sale.unit_id.in_(units))
    ):
        key = rec.received_on.strftime("%Y-%m")
        if key in months:
            signed = rec.amount if rec.kind == ReceiptKind.PAYMENT else -rec.amount
            months[key]["collected"] += signed
            if key == this_month:
                actual_month[rec.method] += signed

    inst = open_installments(db, today, units)
    expected_month: dict[PaymentMethod, Decimal] = defaultdict(Decimal)
    for i in inst:
        key = i["due_date"].strftime("%Y-%m")
        if key in months:
            months[key]["due"] += i["balance"]
            if key == this_month:
                expected_month[i["planned_method"]] += i["balance"]
    overdue = [i for i in inst if i["days_overdue"] > 0]
    horizon = now + timedelta(days=get_settings().reservation_warning_days)
    active = list(
        db.scalars(
            select(Reservation).where(
                Reservation.id.in_(reservations_access(user)),
                Reservation.unit_id.in_(units),
                Reservation.status == ReservationStatus.ACTIVE,
            )
        )
    )
    upcoming = [i for i in inst if i["balance"] > 0 and i["due_date"] >= today][:6]

    cleared = db.scalar(
        select(func.count())
        .select_from(ClearingAgreement)
        .where(
            ClearingAgreement.id.in_(clearing_access(user)),
            ClearingAgreement.project_id.in_([p.id for p in projects]),
        )
    )
    return Dashboard(
        generated_at=now,
        currency=currency,
        sold_area=sold_area,
        available_area=available_area,
        clearing_count=cleared or 0,
        bank_due_this_month=expected_month[PaymentMethod.BANK],
        cash_due_this_month=expected_month[PaymentMethod.CASH],
        bank_collected_this_month=actual_month[PaymentMethod.BANK],
        cash_collected_this_month=actual_month[PaymentMethod.CASH],
        units_total=len(unit_rows),
        by_status=by_status,
        gross_area=gross,
        unsold_area=unsold,
        stock_value=stock,
        sales_count=len(rows),
        sales_value=sum((r.final_price for r in rows), Decimal(0)),
        collected_total=sum((r.collected for r in rows), Decimal(0)),
        outstanding_total=sum((r.outstanding for r in rows), Decimal(0)),
        overdue_amount=sum((i["balance"] for i in overdue), Decimal(0)),
        overdue_count=len(overdue),
        due_this_month=sum(
            (i["balance"] for i in inst if i["due_date"].strftime("%Y-%m") == this_month),
            Decimal(0),
        ),
        collected_this_month=months[this_month]["collected"],
        active_reservations=len(active),
        expiring_reservations=sum(1 for r in active if r.expires_at <= horizon),
        projects=[
            ProjectStats(
                project_id=p.id,
                code=p.code,
                name=p.name,
                city=p.city,
                completion_label=p.completion_label,
                units=stats[p.id]["units"],
                available=stats[p.id][UnitStatus.AVAILABLE.value],
                reserved=stats[p.id][UnitStatus.RESERVED.value],
                contracted=stats[p.id][UnitStatus.CONTRACTED.value],
                sold=stats[p.id][UnitStatus.SOLD.value],
                blocked=stats[p.id][UnitStatus.BLOCKED.value],
                clearing=stats[p.id][UnitStatus.CLEARING.value],
                gross_area=stats[p.id]["gross_area"],
                unsold_area=stats[p.id]["unsold_area"],
                stock_value=stats[p.id]["stock_value"],
                sales_value=stats[p.id]["sales_value"],
                collected=stats[p.id]["collected"],
                outstanding=stats[p.id]["outstanding"],
            )
            for p in projects
        ],
        months=[MonthPoint(month=m, **v) for m, v in months.items()],
        upcoming=[
            {
                k: i[k]
                for k in (
                    "sale_id",
                    "due_date",
                    "balance",
                    "customer_name",
                    "unit_code",
                    "project_code",
                )
            }
            for i in upcoming
            if user.role != Role.VIEWER
        ],
        recent_sales=[
            {
                "id": r.id,
                "unit_code": r.unit_code,
                "project_code": r.project_code,
                "customer_name": r.customer_name,
                "final_price": r.final_price,
                "status": r.status,
                "created_at": r.created_at,
            }
            for r in sorted(rows, key=lambda r: r.created_at, reverse=True)[:6]
            if user.role != Role.VIEWER
        ],
    )


ExportKind = Literal["units", "sales", "installments", "customers"]


@router.get("/export/{kind}.csv", summary="CSV export for Excel (UTF-8 with BOM)")
def export_csv(
    kind: ExportKind,
    db: Db,
    user: Annotated[User, Depends(require(Permission.REPORTS_READ))],
) -> StreamingResponse:
    buf = io.StringIO()
    buf.write("﻿")  # Excel opens UTF-8 (ë, ç) correctly only with a BOM
    w = csv.writer(buf)
    if kind == "units":
        w.writerow(["project", "unit", "typology", "net_m2", "gross_m2", "list_price", "status"])
        for u, pcode in db.execute(
            select(Unit, Project.code)
            .join(Building, Building.id == Unit.building_id)
            .join(Project, Project.id == Building.project_id)
            .order_by(Project.code, Unit.code)
        ).all():
            w.writerow(
                [pcode, u.code, u.typology, u.net_area, u.gross_area, u.list_price, u.status]
            )
    elif kind == "sales":
        if not has_permission(user.role, Permission.SALES_READ):
            raise Forbidden("auth.forbidden")
        w.writerow(
            [
                "created",
                "project",
                "unit",
                "customer",
                "status",
                "list_price",
                "final_price",
                "collected",
                "outstanding",
                "overdue",
                "contract",
            ]
        )
        for r in build_rows(db, list(db.scalars(select(Sale).order_by(Sale.created_at)))):
            w.writerow(
                [
                    r.created_at.date(),
                    r.project_code,
                    r.unit_code,
                    r.customer_name,
                    r.status,
                    r.list_price,
                    r.final_price,
                    r.collected,
                    r.outstanding,
                    r.overdue,
                    r.contract_number or "",
                ]
            )
    elif kind == "installments":
        if not has_permission(user.role, Permission.PAYMENTS_READ):
            raise Forbidden("auth.forbidden")
        w.writerow(
            [
                "due_date",
                "project",
                "unit",
                "customer",
                "seq",
                "amount",
                "paid",
                "balance",
                "days_overdue",
            ]
        )
        for i in open_installments(db, datetime.now(UTC).date()):
            w.writerow(
                [
                    i["due_date"],
                    i["project_code"],
                    i["unit_code"],
                    i["customer_name"],
                    i["seq"],
                    i["amount"],
                    i["paid"],
                    i["balance"],
                    i["days_overdue"],
                ]
            )
    else:
        if not has_permission(user.role, Permission.CUSTOMERS_READ):
            raise Forbidden("auth.forbidden")
        w.writerow(["name", "email", "phone", "id_number", "created"])
        for c in db.scalars(select(Customer).order_by(Customer.last_name)):
            w.writerow([customer_name(c), c.email, c.phone, c.id_number, c.created_at.date()])
    buf.seek(0)
    filename = f"messaj-{kind}-{datetime.now(UTC):%Y%m%d}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
