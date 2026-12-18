"""Negotiated pricing (FR-014) and payment agreements (FR-015).

Pure functions, no database access, so the same rules are reused by reservations, direct
sales and their tests. All money is Decimal rounded to cents (ROUND_HALF_UP).

    agreement_total   = contractual area x negotiated price per m2
    list_price_per_m2 = unit list price / contractual area
    discount_amount   = unit list price - agreement_total   (negative = premium)
    discount_pct      = discount_amount / unit list price x 100
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.core.config import get_settings
from app.core.errors import DomainError
from app.models.sales import PaymentMethod, SettlementMethod
from app.modules.common import money

PCT = Decimal("0.001")


@dataclass(frozen=True)
class Terms:
    contract_area: Decimal
    list_price: Decimal | None
    list_price_per_m2: Decimal | None
    negotiated_price_per_m2: Decimal
    agreement_total: Decimal
    discount_amount: Decimal | None
    discount_pct: Decimal | None
    needs_approval: bool


def compute_terms(
    *, contract_area: Decimal, list_price: Decimal | None, negotiated_price_per_m2: Decimal
) -> Terms:
    area = Decimal(contract_area)
    ppm2 = money(negotiated_price_per_m2)
    if area <= 0 or ppm2 <= 0:
        raise DomainError("pricing.invalid", 422)
    total = money(area * ppm2)
    list_ppm2 = discount = pct = None
    if list_price is not None and list_price > 0:
        lp = money(list_price)
        list_ppm2 = money(lp / area)
        discount = lp - total
        pct = (discount / lp * 100).quantize(PCT, rounding=ROUND_HALF_UP)
    threshold = get_settings().discount_approval_threshold_pct
    return Terms(
        contract_area=area,
        list_price=money(list_price) if list_price is not None else None,
        list_price_per_m2=list_ppm2,
        negotiated_price_per_m2=ppm2,
        agreement_total=total,
        discount_amount=discount,
        discount_pct=pct,
        needs_approval=pct is not None and pct > threshold,
    )


@dataclass(frozen=True)
class ScheduleItem:
    due_date: date
    amount: Decimal
    method: PaymentMethod
    description: str | None = None


@dataclass(frozen=True)
class MethodSplit:
    bank: Decimal
    cash: Decimal
    clearing: Decimal


_ONLY = {
    SettlementMethod.BANK: PaymentMethod.BANK,
    SettlementMethod.CASH: PaymentMethod.CASH,
    SettlementMethod.CLEARING: PaymentMethod.CLEARING,
}


def validate_schedule(
    total: Decimal,
    items: Sequence[ScheduleItem],
    settlement: SettlementMethod,
    planned: MethodSplit | None = None,
) -> MethodSplit:
    """Check a planned schedule against the agreement total; return the per-method split.

    * every amount is positive, the sum equals the total to the cent
    * a single-method settlement uses only that method
    * MIXED: the declared bank/cash/clearing amounts (if given) add up to the total and
      match the installments planned for each method
    """
    total = money(total)
    if not items:
        raise DomainError("schedule.empty", 422)
    split = {m: Decimal(0) for m in PaymentMethod}
    for it in items:
        amount = money(it.amount)
        if amount <= 0:
            raise DomainError("schedule.negative", 422)
        split[it.method] += amount
    if sum(split.values(), Decimal(0)) != total:
        raise DomainError("schedule.total_mismatch", 422)
    if settlement in _ONLY:
        only = _ONLY[settlement]
        if any(v > 0 for m, v in split.items() if m != only):
            raise DomainError("schedule.method_mismatch", 422)
    result = MethodSplit(
        bank=split[PaymentMethod.BANK],
        cash=split[PaymentMethod.CASH],
        clearing=split[PaymentMethod.CLEARING],
    )
    if settlement == SettlementMethod.MIXED and planned is not None:
        declared = MethodSplit(money(planned.bank), money(planned.cash), money(planned.clearing))
        if declared.bank + declared.cash + declared.clearing != total or declared != result:
            raise DomainError("schedule.split_mismatch", 422)
    return result
