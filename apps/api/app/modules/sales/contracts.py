"""Contract lifecycle (FR-016, FR-023).

One commercial agreement (Sale) can own several legal documents:

    Reservation -> PROMISE (signed) -> FINAL (signed; the promise becomes FINALIZED)
                                    -> REVOCATION (approved; the promise becomes REVOKED)
    any signed contract             -> AMENDMENT (records only; never changes the value)

Rules:
  * The agreed value lives on the Sale only. Contracts carry a printed snapshot; reports
    sum Sale.final_price once, so a final contract or an amendment never duplicates revenue.
  * Replacing an unsigned contract keeps the old row as SUPERSEDED (full version history).
  * A revocation needs a reason, a financial review, and approval by a second person.
    Approval revokes the sale and cancels open installments but keeps every receipt and
    does NOT release the unit: release is a separate, explicit, audited step.
"""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.errors import Conflict, DomainError, NotFound
from app.models.catalog import Unit, UnitStatus
from app.models.integration import IntegrationOutbox
from app.models.sales import (
    Contract,
    ContractStatus,
    ContractType,
    InstallmentStatus,
    Sale,
    SaleStatus,
)
from app.modules.integrations.alpha.adapter import Capability
from app.modules.integrations.alpha.outbox import enqueue

OPEN_SALE = (SaleStatus.DRAFT, SaleStatus.CONTRACTED, SaleStatus.COMPLETED)
UNSIGNED = (ContractStatus.DRAFT, ContractStatus.ISSUED, ContractStatus.PENDING_APPROVAL)

TEMPLATES = {
    ContractType.PROMISE: "BON-PROMISE-STD",
    ContractType.FINAL: "BON-FINAL-STD",
    ContractType.REVOCATION: "BON-REVOCATION-STD",
    ContractType.AMENDMENT: "BON-AMENDMENT-STD",
    ContractType.CLEARING: "BON-CLEARING-STD",
}
PREFIX = {
    ContractType.PROMISE: "PRM",
    ContractType.FINAL: "FIN",
    ContractType.REVOCATION: "REV",
    ContractType.AMENDMENT: "AMD",
    ContractType.CLEARING: "CLR",
}


def _lock_sale(db: Session, sale_id: uuid.UUID) -> Sale:
    sale = db.scalar(select(Sale).where(Sale.id == sale_id).with_for_update())
    if sale is None:
        raise NotFound("sale.not_found")
    return sale


def _lock_contract(db: Session, contract_id: uuid.UUID) -> Contract:
    c = db.scalar(select(Contract).where(Contract.id == contract_id).with_for_update())
    if c is None:
        raise NotFound("contract.not_found")
    return c


def _next_version(db: Session, sale_id: uuid.UUID) -> int:
    return (
        db.scalar(select(func.max(Contract.version)).where(Contract.sale_id == sale_id)) or 0
    ) + 1


def _new(
    db: Session,
    sale: Sale,
    contract_type: ContractType,
    *,
    locale: str,
    template_code: str | None = None,
    parent: Contract | None = None,
    status: ContractStatus = ContractStatus.ISSUED,
) -> Contract:
    version = _next_version(db, sale.id)
    c = Contract(
        sale_id=sale.id,
        contract_type=contract_type,
        parent_contract_id=parent.id if parent else None,
        number=(
            f"BON-{PREFIX[contract_type]}-{datetime.now(UTC).year}-"
            f"{sale.id.hex[:6].upper()}-V{version}"
        ),
        version=version,
        template_code=template_code or TEMPLATES[contract_type],
        locale=locale if locale in ("sq", "en") else "sq",
        status=status,
        issued_at=datetime.now(UTC),
        contract_area=sale.contract_area,
        price_per_m2=sale.negotiated_price_per_m2,
        total_amount=sale.final_price,
        currency=sale.currency,
    )
    db.add(c)
    return c


def generate(
    db: Session,
    *,
    sale_id: uuid.UUID,
    locale: str,
    template_code: str | None = None,
    contract_type: ContractType = ContractType.PROMISE,
) -> Contract:
    """Issue a PROMISE (or a FINAL without promise). Unsigned versions become SUPERSEDED."""
    if contract_type not in (ContractType.PROMISE, ContractType.FINAL):
        raise DomainError("contract.invalid_type", 422)
    sale = _lock_sale(db, sale_id)
    if sale.status not in (SaleStatus.DRAFT, SaleStatus.CONTRACTED):
        raise Conflict("sale.invalid_state")
    existing = list(db.scalars(select(Contract).where(Contract.sale_id == sale.id)))
    signed = [
        c
        for c in existing
        if c.status in (ContractStatus.SIGNED, ContractStatus.FINALIZED)
        and c.contract_type in (ContractType.PROMISE, ContractType.FINAL)
    ]
    if signed:
        # Promise already signed: use create_final / amendment instead of a new version.
        raise Conflict("contract.invalid_state")
    for c in existing:
        if c.status in UNSIGNED and c.contract_type in (ContractType.PROMISE, ContractType.FINAL):
            c.status = ContractStatus.SUPERSEDED
    contract = _new(db, sale, contract_type, locale=locale, template_code=template_code)
    db.commit()
    return contract


def create_final(db: Session, *, promise_id: uuid.UUID, locale: str | None = None) -> Contract:
    """Final Sales Agreement from a signed promise: same sale, terms carried over."""
    promise = _lock_contract(db, promise_id)
    if promise.contract_type != ContractType.PROMISE or promise.status != ContractStatus.SIGNED:
        raise Conflict("contract.invalid_state")
    assert promise.sale_id is not None
    sale = _lock_sale(db, promise.sale_id)
    if sale.status not in (SaleStatus.CONTRACTED, SaleStatus.COMPLETED):
        raise Conflict("sale.invalid_state")
    for c in db.scalars(
        select(Contract).where(
            Contract.parent_contract_id == promise.id,
            Contract.contract_type == ContractType.FINAL,
        )
    ):
        if c.status in UNSIGNED:
            c.status = ContractStatus.SUPERSEDED
    final = _new(db, sale, ContractType.FINAL, locale=locale or promise.locale, parent=promise)
    db.commit()
    return final


def create_amendment(
    db: Session, *, parent_id: uuid.UUID, reason: str, locale: str | None = None
) -> Contract:
    if not reason.strip():
        raise DomainError("validation.reason_required", 422)
    parent = _lock_contract(db, parent_id)
    if parent.status != ContractStatus.SIGNED or parent.sale_id is None:
        raise Conflict("contract.invalid_state")
    sale = _lock_sale(db, parent.sale_id)
    amd = _new(db, sale, ContractType.AMENDMENT, locale=locale or parent.locale, parent=parent)
    amd.reason = reason.strip()
    db.commit()
    return amd


def sign(db: Session, *, contract_id: uuid.UUID, signed_on: date | None = None) -> Contract:
    from app.modules.sales.service import recompute

    contract = _lock_contract(db, contract_id)
    if contract.status != ContractStatus.ISSUED:
        raise Conflict("contract.invalid_state")
    if contract.contract_type == ContractType.CLEARING:
        # Legal document of a clearing agreement: no sale, no accounting side-effect here.
        contract.status = ContractStatus.SIGNED
        contract.signed_at = datetime.now(UTC)
        db.commit()
        return contract
    if contract.sale_id is None:
        raise Conflict("contract.invalid_state")
    if contract.contract_type == ContractType.REVOCATION:
        raise Conflict("contract.use_approval")
    sale = _lock_sale(db, contract.sale_id)
    now = datetime.now(UTC)
    first_signature = sale.status == SaleStatus.DRAFT
    if contract.contract_type == ContractType.PROMISE:
        if not first_signature:
            raise Conflict("sale.invalid_state")
    elif contract.contract_type == ContractType.FINAL:
        if contract.parent_contract_id is not None:
            parent = _lock_contract(db, contract.parent_contract_id)
            if parent.status != ContractStatus.SIGNED:
                raise Conflict("contract.invalid_state")
            parent.status = ContractStatus.FINALIZED
        elif not first_signature:
            raise Conflict("sale.invalid_state")
    elif contract.contract_type == ContractType.AMENDMENT:
        if sale.status not in OPEN_SALE:
            raise Conflict("sale.invalid_state")
    contract.status = ContractStatus.SIGNED
    contract.signed_at = now
    if first_signature and contract.contract_type in (ContractType.PROMISE, ContractType.FINAL):
        sale.status = SaleStatus.CONTRACTED
        sale.signed_at = signed_on or now.date()
        db.flush()
        recompute(db, sale)
        # One accounting document per commercial agreement, whatever the number of
        # contracts: the idempotency key is fixed at version 1.
        enqueue(
            db,
            operation=Capability.CREATE_SALES_INVOICE,
            aggregate_type="sale",
            aggregate_id=sale.id,
            version=1,
            payload={
                "sale_id": str(sale.id),
                "contract": contract.number,
                "amount": str(sale.final_price),
                "currency": sale.currency,
            },
        )
    db.commit()
    return contract


def cancel(db: Session, *, contract_id: uuid.UUID, reason: str) -> Contract:
    if not reason.strip():
        raise DomainError("validation.reason_required", 422)
    c = _lock_contract(db, contract_id)
    if c.status not in UNSIGNED:
        raise Conflict("contract.invalid_state")
    db.info["audit_reason"] = reason.strip()
    c.status = ContractStatus.CANCELLED
    c.reason = reason.strip()
    db.commit()
    db.info.pop("audit_reason", None)
    return c


def update_register(db: Session, *, contract_id: uuid.UUID, fields: dict[str, Any]) -> Contract:
    """Rep./Kol./notary data. Values are kept as typed strings; every change is audited."""
    c = _lock_contract(db, contract_id)
    if c.status in (ContractStatus.CANCELLED, ContractStatus.VOID):
        raise Conflict("contract.invalid_state")
    allowed = {"rep_number", "kol_number", "notarized_on", "notary_name", "reference_number"}
    for key, value in fields.items():
        if key in allowed:
            setattr(c, key, value.strip() or None if isinstance(value, str) else value)
    db.commit()
    return c


# --------------------------------------------------------------------------- revocation


def financial_review(db: Session, sale: Sale) -> dict[str, Any]:
    """Facts the approver must see before revoking: money in, money still due, Alpha docs."""
    from app.modules.sales.service import active_installments, allocate, net_collected

    installments = active_installments(db, sale.id)
    net = net_collected(db, sale.id)
    paid = allocate(installments, net)
    open_items = [
        i
        for i in installments
        if i.status != InstallmentStatus.CANCELLED and paid.get(i.id, Decimal(0)) < i.amount
    ]
    alpha = list(
        db.scalars(
            select(IntegrationOutbox).where(
                IntegrationOutbox.aggregate_type == "sale",
                IntegrationOutbox.aggregate_id == sale.id,
            )
        )
    )
    return {
        "agreement_total": str(sale.final_price),
        "collected": str(net),
        "outstanding_installments": len(open_items),
        "outstanding_amount": str(
            sum((i.amount - paid.get(i.id, Decimal(0)) for i in open_items), Decimal(0))
        ),
        "alpha_documents": [
            {"operation": a.operation, "status": a.status, "external_id": a.external_id}
            for a in alpha
        ],
    }


REVIEW_FLAGS = (
    "collections_reviewed",
    "installments_reviewed",
    "refund_reviewed",
    "alpha_reviewed",
)


def request_revocation(
    db: Session,
    *,
    contract_id: uuid.UUID,
    reason: str,
    refund_amount: Decimal | None,
    requested_by: uuid.UUID,
    locale: str = "sq",
) -> Contract:
    if not reason or len(reason.strip()) < 5:
        raise DomainError("validation.reason_required", 422)
    target = _lock_contract(db, contract_id)
    if target.status != ContractStatus.SIGNED or target.contract_type not in (
        ContractType.PROMISE,
        ContractType.FINAL,
    ):
        raise Conflict("contract.invalid_state")
    assert target.sale_id is not None
    sale = _lock_sale(db, target.sale_id)
    if sale.status not in OPEN_SALE:
        raise Conflict("sale.invalid_state")
    pending = db.scalar(
        select(Contract.id).where(
            Contract.parent_contract_id == target.id,
            Contract.contract_type == ContractType.REVOCATION,
            Contract.status == ContractStatus.PENDING_APPROVAL,
        )
    )
    if pending:
        raise Conflict("contract.revocation_pending")
    rev = _new(
        db,
        sale,
        ContractType.REVOCATION,
        locale=locale,
        parent=target,
        status=ContractStatus.PENDING_APPROVAL,
    )
    rev.reason = reason.strip()
    rev.requested_by = requested_by
    rev.review = {
        **financial_review(db, sale),
        "proposed_refund": str(refund_amount) if refund_amount is not None else None,
    }
    audit.record(db, "revocation_requested", target, reason=reason.strip())
    db.commit()
    return rev


def decide_revocation(
    db: Session,
    *,
    revocation_id: uuid.UUID,
    approver_id: uuid.UUID,
    approve: bool,
    review: dict[str, bool],
    note: str | None,
) -> Contract:
    rev = _lock_contract(db, revocation_id)
    if (
        rev.contract_type != ContractType.REVOCATION
        or rev.status != ContractStatus.PENDING_APPROVAL
    ):
        raise Conflict("contract.invalid_state")
    if rev.requested_by == approver_id:
        raise Conflict("contract.self_approval")
    assert rev.sale_id is not None and rev.parent_contract_id is not None
    sale = _lock_sale(db, rev.sale_id)
    parent = _lock_contract(db, rev.parent_contract_id)
    now = datetime.now(UTC)
    db.info["audit_reason"] = (note or rev.reason or "").strip() or None
    if not approve:
        rev.status = ContractStatus.CANCELLED
        rev.approved_by, rev.approved_at = approver_id, now
        db.commit()
        db.info.pop("audit_reason", None)
        return rev
    if not all(review.get(flag) for flag in REVIEW_FLAGS):
        raise DomainError("contract.review_incomplete", 422)
    rev.review = {
        **(rev.review or {}),
        **{f: True for f in REVIEW_FLAGS},
        "final_review": financial_review(db, sale),
        "approval_note": (note or "").strip() or None,
    }
    rev.status = ContractStatus.SIGNED
    rev.signed_at = now
    rev.approved_by, rev.approved_at = approver_id, now
    parent.status = ContractStatus.REVOKED
    sale.status = SaleStatus.REVOKED
    sale.cancelled_at = now
    sale.cancel_reason = rev.reason
    from app.modules.sales.service import active_installments

    for inst in active_installments(db, sale.id):
        if inst.status in (InstallmentStatus.PENDING, InstallmentStatus.PARTIAL):
            inst.status = InstallmentStatus.CANCELLED
    for c in db.scalars(select(Contract).where(Contract.sale_id == sale.id)):
        if c.status in UNSIGNED and c.id != rev.id:
            c.status = ContractStatus.CANCELLED
    # Receipts stay untouched; the unit stays CONTRACTED until an explicit release.
    db.commit()
    db.info.pop("audit_reason", None)
    return rev


def release_unit(db: Session, *, sale_id: uuid.UUID, reason: str, refunds_settled: bool) -> Sale:
    """Controlled release of the unit of a revoked agreement back to inventory."""
    from app.modules.sales.service import net_collected

    if not reason.strip():
        raise DomainError("validation.reason_required", 422)
    sale = _lock_sale(db, sale_id)
    if sale.status != SaleStatus.REVOKED or sale.unit_released_at is not None:
        raise Conflict("sale.invalid_state")
    if net_collected(db, sale.id) > 0 and not refunds_settled:
        raise Conflict("sale.refund_review_required")
    unit = db.scalar(select(Unit).where(Unit.id == sale.unit_id).with_for_update())
    db.info["audit_reason"] = reason.strip()
    sale.unit_released_at = datetime.now(UTC)
    if unit is not None and unit.status in (UnitStatus.CONTRACTED, UnitStatus.SOLD):
        unit.status = UnitStatus.AVAILABLE
        audit.record(db, "release_after_revocation", unit, after={"sale_id": str(sale.id)})
    db.commit()
    db.info.pop("audit_reason", None)
    return sale
