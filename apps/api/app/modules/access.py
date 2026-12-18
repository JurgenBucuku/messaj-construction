"""Commercial authorization through the authoritative property relationships."""

from uuid import UUID

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.core.rbac import Role
from app.core.security import is_project_restricted, project_grants, visible_units
from app.models.clearing import ClearingAgreement, ClearingUnit
from app.models.crm import Customer
from app.models.identity import User
from app.models.requests import CustomerRequest
from app.models.sales import Contract, Reservation, Sale


def sales_access(user: User) -> Select[UUID]:
    query = select(Sale.id).where(Sale.unit_id.in_(visible_units(user)))
    if user.role == Role.SALES_AGENT:
        query = query.where(Sale.agent_id == user.id)
    return query


def reservations_access(user: User) -> Select[UUID]:
    query = select(Reservation.id).where(Reservation.unit_id.in_(visible_units(user)))
    if user.role == Role.SALES_AGENT:
        query = query.where(Reservation.agent_id == user.id)
    return query


def clearing_access(user: User) -> Select[UUID]:
    query = select(ClearingAgreement.id)
    if is_project_restricted(user):
        query = query.where(
            ClearingAgreement.project_id.in_(project_grants(user)),
            ~select(ClearingUnit.id)
            .where(
                ClearingUnit.agreement_id == ClearingAgreement.id,
                ClearingUnit.unit_id.not_in(visible_units(user)),
            )
            .exists(),
        )
    return query


def contracts_access(user: User) -> Select[UUID]:
    sale_scope = Contract.sale_id.in_(sales_access(user))
    if user.role == Role.SALES_AGENT:
        return select(Contract.id).where(sale_scope, Contract.clearing_agreement_id.is_(None))
    clearing_scope = Contract.clearing_agreement_id.in_(clearing_access(user))
    return select(Contract.id).where(
        or_(sale_scope, clearing_scope),
        or_(Contract.sale_id.is_(None), sale_scope),
        or_(Contract.clearing_agreement_id.is_(None), clearing_scope),
    )


def customers_access(user: User) -> Select[UUID]:
    query = select(Customer.id).where(Customer.company_id == user.company_id)
    if is_project_restricted(user) or user.role == Role.SALES_AGENT:
        request_query = select(CustomerRequest.customer_id).where(
            CustomerRequest.assigned_to_id == user.id
        )
        if is_project_restricted(user):
            request_query = request_query.where(
                or_(
                    CustomerRequest.unit_id.in_(visible_units(user)),
                    CustomerRequest.unit_id.is_(None),
                )
            )
            request_query = request_query.where(
                or_(
                    CustomerRequest.unit_id.is_not(None),
                    CustomerRequest.project_id.in_(project_grants(user)),
                )
            )
        query = query.where(
            or_(
                Customer.owner_id == user.id,
                Customer.id.in_(request_query),
                Customer.id.in_(
                    select(Reservation.customer_id).where(
                        Reservation.id.in_(reservations_access(user)),
                    )
                ),
                Customer.id.in_(select(Sale.customer_id).where(Sale.id.in_(sales_access(user)))),
            )
        )
    return query


def require_record(db: Session, scope: Select[UUID], record_id: UUID, error: str) -> None:
    candidates = scope.subquery()
    if db.scalar(select(candidates.c.id).where(candidates.c.id == record_id)) is None:
        raise NotFound(error)


def require_customer(db: Session, user: User, customer_id: UUID) -> None:
    if is_project_restricted(user):
        require_record(db, customers_access(user), customer_id, "customer.not_found")
