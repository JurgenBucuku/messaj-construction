"""Shared authorization and review gates for the architectural workflow."""

import uuid

from sqlalchemy import ColumnElement, or_, select

from app.core.rbac import Role
from app.models.catalog import ArchitecturalAsset as Asset
from app.models.design import ConstructionRelease, DesignRequest, TechnicalDecision
from app.models.identity import ProjectGrant, UnitGrant, User
from app.modules.common import Db


def assignments(
    db: Db,
    company_id: uuid.UUID,
    project_id: uuid.UUID,
    role: Role,
    *,
    unit_id: uuid.UUID | None = None,
) -> list[User]:
    grants = select(ProjectGrant.user_id).where(ProjectGrant.project_id == project_id)
    authorized: ColumnElement[bool] = User.id.in_(grants)
    if role == Role.ENGINEER and unit_id is not None:
        authorized = or_(
            authorized, User.id.in_(select(UnitGrant.user_id).where(UnitGrant.unit_id == unit_id))
        )
    return list(
        db.scalars(
            select(User)
            .where(
                User.company_id == company_id,
                User.is_active.is_(True),
                User.role == role,
                authorized,
            )
            .order_by(User.full_name, User.id)
        )
    )


def required(db: Db, asset: Asset) -> bool:
    return (
        asset.document_purpose == "CONSTRUCTION"
        or db.scalar(
            select(DesignRequest.id).where(DesignRequest.proposed_asset_id == asset.id).limit(1)
        )
        is not None
    )


def approved_for(db: Db, asset: Asset, revision: int) -> bool:
    return (
        db.scalar(
            select(TechnicalDecision.id).where(
                TechnicalDecision.asset_id == asset.id,
                TechnicalDecision.revision == revision,
                TechnicalDecision.approved.is_(True),
            )
        )
        is not None
    )


def released_to(user: User) -> ColumnElement[bool]:
    return (
        select(ConstructionRelease.id)
        .where(
            ConstructionRelease.asset_id == Asset.id,
            ConstructionRelease.recipient_id == user.id,
            ConstructionRelease.superseded_by_id.is_(None),
        )
        .correlate(Asset)
        .exists()
    )
