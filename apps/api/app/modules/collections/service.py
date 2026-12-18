"""Collection reminders (R06) and reservation expiry alerts (R11).

`run_reminders` is idempotent: every notification has a deterministic `dedupe_key`, and
rows are inserted with ON CONFLICT DO NOTHING, so the scheduler may run it any number
of times per day without duplicating reminders.
"""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core import mail
from app.core.config import get_settings
from app.core.rbac import Role
from app.models.identity import User
from app.models.sales import (
    Installment,
    InstallmentStatus,
    Notification,
    NotificationChannel,
    Receipt,
    ReceiptKind,
    Reservation,
    ReservationStatus,
    Sale,
    SaleStatus,
)
from app.modules.common import customer_names, unit_context
from app.modules.inventory.service import expire_due_reservations
from app.modules.sales.service import allocate


def open_installments(
    db: Session, today: date, unit_ids: list[uuid.UUID] | None = None
) -> list[dict[str, Any]]:
    """Every installment of a non-cancelled sale with its FIFO-paid amount."""
    query = select(Sale).where(Sale.status.notin_((SaleStatus.CANCELLED, SaleStatus.REVOKED)))
    if unit_ids is not None:
        query = query.where(Sale.unit_id.in_(unit_ids))
    sales = {s.id: s for s in db.scalars(query)}
    if not sales:
        return []
    insts: dict[uuid.UUID, list[Installment]] = defaultdict(list)
    for i in db.scalars(select(Installment).where(Installment.sale_id.in_(list(sales)))):
        if i.status != InstallmentStatus.CANCELLED:
            insts[i.sale_id].append(i)
    net: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    for r in db.scalars(select(Receipt).where(Receipt.sale_id.in_(list(sales)))):
        net[r.sale_id] += r.amount if r.kind == ReceiptKind.PAYMENT else -r.amount
    ctx = unit_context(db, {s.unit_id for s in sales.values()})
    names = customer_names(db, {s.customer_id for s in sales.values()})
    rows: list[dict[str, Any]] = []
    for sale_id, items in insts.items():
        sale = sales[sale_id]
        paid = allocate(items, net[sale_id])
        u = ctx[sale.unit_id]
        for i in items:
            rows.append(
                {
                    "id": i.id,
                    "sale_id": sale_id,
                    "seq": i.seq,
                    "due_date": i.due_date,
                    "amount": i.amount,
                    "paid": paid[i.id],
                    "balance": i.amount - paid[i.id],
                    "status": i.status,
                    "planned_method": i.planned_method,
                    "days_overdue": (today - i.due_date).days
                    if i.due_date < today and paid[i.id] < i.amount
                    else 0,
                    "customer_id": sale.customer_id,
                    "customer_name": names.get(sale.customer_id, ""),
                    "unit_code": u["unit_code"],
                    "project_id": u["project_id"],
                    "project_code": u["project_code"],
                    "sale_status": sale.status,
                }
            )
    rows.sort(key=lambda r: (r["due_date"], r["unit_code"]))
    return rows


def _notify(db: Session, kind: str, key: str, payload: dict[str, Any]) -> int:
    result = db.execute(
        insert(Notification)
        .values(
            id=uuid.uuid4(),
            user_id=None,
            channel=NotificationChannel.IN_APP.value,
            kind=kind,
            dedupe_key=key,
            payload=payload,
        )
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
        .returning(Notification.id)
    )
    inserted = len(result.all())
    if inserted and get_settings().mail_mode != "disabled":
        roles = (
            [Role.FINANCE, Role.ADMIN]
            if kind != "reservation_expiring"
            else [Role.SALES_MANAGER, Role.ADMIN]
        )
        for user in db.scalars(select(User).where(User.role.in_(roles), User.is_active.is_(True))):
            mail.update_notice(db, user, f"{key}:{user.id}")
    return inserted  # 0 when the dedupe key already existed


def run_reminders(db: Session, today: date | None = None) -> dict[str, int]:
    today = today or datetime.now(UTC).date()
    counts = {
        "expired_reservations": expire_due_reservations(db),
        "due_today": 0,
        "overdue": 0,
        "reservations_expiring": 0,
        "monthly": 0,
    }
    rows = open_installments(db, today)
    for r in rows:
        if r["balance"] <= 0:
            continue
        payload = {
            "installment_id": str(r["id"]),
            "sale_id": str(r["sale_id"]),
            "customer": r["customer_name"],
            "unit": r["unit_code"],
            "project": r["project_code"],
            "amount": str(r["balance"]),
            "due_date": r["due_date"].isoformat(),
        }
        if r["due_date"] == today:
            counts["due_today"] += _notify(
                db, "installment_due", f"installment-due:{r['id']}:{today}", payload
            )
        elif r["due_date"] < today:
            counts["overdue"] += _notify(
                db,
                "installment_overdue",
                f"installment-overdue:{r['id']}:{today}",
                {**payload, "days_overdue": r["days_overdue"]},
            )
    month = today.strftime("%Y-%m")
    month_rows = [r for r in rows if r["due_date"].strftime("%Y-%m") == month]
    counts["monthly"] = _notify(
        db,
        "monthly_collections",
        f"monthly:{month}",
        {
            "month": month,
            "installments": len(month_rows),
            "amount_due": str(sum((r["amount"] for r in month_rows), Decimal(0))),
            "balance": str(sum((r["balance"] for r in month_rows), Decimal(0))),
        },
    )
    horizon = datetime.now(UTC) + timedelta(days=get_settings().reservation_warning_days)
    expiring = list(
        db.scalars(
            select(Reservation).where(
                Reservation.status == ReservationStatus.ACTIVE, Reservation.expires_at <= horizon
            )
        )
    )
    ctx = unit_context(db, {r.unit_id for r in expiring})
    names = customer_names(db, {r.customer_id for r in expiring})
    for res in expiring:
        counts["reservations_expiring"] += _notify(
            db,
            "reservation_expiring",
            f"reservation-expiring:{res.id}:{today}",
            {
                "reservation_id": str(res.id),
                "unit": ctx[res.unit_id]["unit_code"],
                "project": ctx[res.unit_id]["project_code"],
                "customer": names.get(res.customer_id, ""),
                "expires_at": res.expires_at.isoformat(),
            },
        )
    db.commit()
    return counts
