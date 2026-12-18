"""Versioned technical decisions, construction issues and audited restoration."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import String, select

from app.core.audit import record
from app.core.errors import Conflict, DomainError, Forbidden, NotFound
from app.core.rbac import Permission, Role, has_permission
from app.core.security import require, require_project
from app.models.audit import AuditEvent
from app.models.catalog import ArchitecturalAsset as Asset
from app.models.catalog import Building, MediaAsset, MediaKind, Project
from app.models.design import ConstructionRelease, TechnicalDecision
from app.models.identity import User
from app.modules.common import Db, user_names
from app.modules.design import assets, configuration, technical

router = APIRouter(tags=["architectural-lifecycle"])
Engineer = Annotated[User, Depends(require(Permission.TECHNICAL_REVIEW, project_scoped=True))]
SiteReader = Annotated[User, Depends(require(Permission.CONSTRUCTION_READ, project_scoped=True))]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class DecisionIn(BaseModel):
    revision: int = Field(ge=1)
    approved: bool
    comment: Reason


class IssueIn(BaseModel):
    recipient_id: uuid.UUID
    note: Reason


class RestoreIn(BaseModel):
    reason: Reason


@router.get("/architecture/{asset_id}/workflow")
def workflow(asset_id: uuid.UUID, db: Db, user: assets.Viewer) -> dict[str, Any]:
    a, m = assets._asset(db, asset_id)
    project = assets._read_scope(db, a.building_id, user, unit_id=a.unit_id)
    if user.role == Role.SITE_ARCHITECT:
        raise NotFound("project.not_found")
    can_submit = has_permission(user.role, Permission.ASSETS_SUBMIT)
    can_publish = has_permission(user.role, Permission.ASSETS_PUBLISH)
    engineers = (
        technical.assignments(
            db,
            user.company_id,
            project.id,
            Role.ENGINEER,
            unit_id=a.unit_id,
        )
        if can_submit
        else []
    )
    recipients = (
        technical.assignments(
            db,
            user.company_id,
            project.id,
            Role.SITE_ARCHITECT,
        )
        if can_publish and a.document_purpose == "CONSTRUCTION"
        else []
    )
    rows = list(
        db.scalars(
            select(TechnicalDecision)
            .where(TechnicalDecision.asset_id == a.id)
            .order_by(TechnicalDecision.revision.desc())
        )
    )
    names = user_names(db, {d.reviewer_id for d in rows} | {a.technical_reviewer_id})
    lineage = sorted(assets.versions(db, a, m.kind), key=lambda entry: entry.version, reverse=True)
    live = next((entry for entry in lineage if entry.published and entry.id != a.id), None)
    other = live or next((entry for entry in lineage if entry.version < a.version), None)
    comparison = None
    if other is not None:
        before, after = assets.asset_regions(other), assets.asset_regions(a)
        prior_media = db.get(MediaAsset, other.id)
        mappings_before = {k: v for k, v in before.items() if v["target_id"]}
        mappings_after = {k: v for k, v in after.items() if v["target_id"]}
        comparison = {
            "asset_id": other.id,
            "version": other.version,
            "file_changed": prior_media is not None and prior_media.sha256 != m.sha256,
            "size_changed": (a.width, a.height) != (other.width, other.height),
            "added": len(mappings_after.keys() - mappings_before.keys()),
            "removed": len(mappings_before.keys() - mappings_after.keys()),
            "changed": sum(
                mappings_after[key] != mappings_before[key]
                for key in mappings_before.keys() & mappings_after.keys()
            ),
        }
    return {
        "required": technical.required(db, a),
        "approved": technical.approved_for(db, a, a.approved_technical_revision or a.revision),
        "reviewer": names.get(a.technical_reviewer_id),
        "engineers": [
            {"id": u.id, "name": u.full_name} for u in engineers if u.id != m.uploaded_by
        ],
        "recipients": [{"id": u.id, "name": u.full_name} for u in recipients],
        "decisions": [
            {
                "revision": d.revision,
                "approved": d.approved,
                "comment": d.comment,
                "reviewer": names.get(d.reviewer_id),
                "at": d.created_at,
            }
            for d in rows
        ],
        "comparison": comparison,
        "versions": [
            {
                "id": v.id,
                "version": v.version,
                "status": v.review_status,
                "reviewed_at": v.reviewed_at,
            }
            for v in lineage
        ],
    }


@router.post("/architecture/{asset_id}/technical-decision")
def decide(asset_id: uuid.UUID, body: DecisionIn, db: Db, user: Engineer) -> dict[str, Any]:
    a, m = assets._asset(db, asset_id)
    project = assets._read_scope(db, a.building_id, user, unit_id=a.unit_id)
    db.execute(select(Building.id).where(Building.id == a.building_id).with_for_update())
    db.refresh(a)
    if (
        user.role != Role.ENGINEER
        or a.technical_reviewer_id != user.id
        or user.id
        in (
            a.submitted_by,
            m.uploaded_by,
        )
    ):
        raise Forbidden("asset.technical_review")
    if user.id not in {
        u.id
        for u in technical.assignments(
            db,
            user.company_id,
            project.id,
            Role.ENGINEER,
            unit_id=a.unit_id,
        )
    }:
        raise NotFound("project.not_found")
    previous = db.scalar(
        select(TechnicalDecision).where(
            TechnicalDecision.asset_id == a.id,
            TechnicalDecision.revision == body.revision,
        )
    )
    if previous is not None:
        if previous.approved == body.approved and previous.comment == body.comment:
            return assets.describe(a, m)
        raise Conflict("asset.version")
    if a.review_status != "PENDING_REVIEW" or a.revision != body.revision:
        raise Conflict("asset.version")
    db.add(
        TechnicalDecision(
            asset_id=a.id,
            revision=a.revision,
            approved=body.approved,
            reviewer_id=user.id,
            comment=body.comment,
        )
    )
    record(
        db,
        "asset_technical_decision",
        a,
        after={"revision": a.revision, "approved": body.approved},
        reason=body.comment,
    )
    if not body.approved:
        a.review_status = "REJECTED"
        a.review_note = body.comment
        a.reviewed_by, a.reviewed_at = user.id, datetime.now(UTC)
        a.revision += 1
    db.commit()
    return assets.describe(a, m)


def _release_info(r: ConstructionRelease, a: Asset) -> dict[str, Any]:
    return {
        "id": r.id,
        "asset_id": r.asset_id,
        "version": a.version,
        "filename": a.filename,
        "issuer_id": r.issuer_id,
        "recipient_id": r.recipient_id,
        "issued_at": r.created_at,
        "technical_revision": r.technical_revision,
        "superseded_by_id": r.superseded_by_id,
        "acknowledged_at": r.acknowledged_at,
        "note": r.note,
        "active": r.superseded_by_id is None and a.review_status != "ARCHIVED",
    }


@router.post("/architecture/{asset_id}/construction-release", status_code=201)
def issue(asset_id: uuid.UUID, body: IssueIn, db: Db, user: assets.Publisher) -> dict[str, Any]:
    a, m = assets._asset(db, asset_id)
    building = assets.scope(db, a.building_id, user)
    db.refresh(a)
    revision = a.approved_technical_revision
    if (
        not a.published
        or m.kind != MediaKind.ATTACHMENT
        or a.document_purpose != "CONSTRUCTION"
        or a.review_status != "PUBLISHED"
        or revision is None
        or not technical.approved_for(db, a, revision)
    ):
        raise Conflict("asset.release")
    people = technical.assignments(db, user.company_id, building.project_id, Role.SITE_ARCHITECT)
    if body.recipient_id not in {recipient.id for recipient in people}:
        raise DomainError("asset.release", 422)
    previous = db.scalar(
        select(ConstructionRelease).where(
            ConstructionRelease.asset_id == a.id,
            ConstructionRelease.recipient_id == body.recipient_id,
        )
    )
    if previous is not None:
        if previous.superseded_by_id is not None:
            raise Conflict("asset.release")
        return _release_info(previous, a)
    pending = list(
        db.scalars(
            select(ConstructionRelease)
            .join(Asset, Asset.id == ConstructionRelease.asset_id)
            .where(
                ConstructionRelease.recipient_id == body.recipient_id,
                ConstructionRelease.superseded_by_id.is_(None),
                Asset.building_id == a.building_id,
                Asset.entrance_id == a.entrance_id,
                Asset.floor_id == a.floor_id,
                Asset.unit_id == a.unit_id,
                Asset.view_key == a.view_key,
                Asset.document_purpose == "CONSTRUCTION",
            )
        )
    )
    # An already-issued newer technical approval cannot be replaced with older bytes.
    active_assets = [db.get(Asset, r.asset_id) for r in pending]
    if any(
        entry and entry.reviewed_at and a.reviewed_at and entry.reviewed_at >= a.reviewed_at
        for entry in active_assets
    ):
        raise Conflict("asset.release")
    release = ConstructionRelease(
        asset_id=a.id,
        technical_revision=revision,
        issuer_id=user.id,
        recipient_id=body.recipient_id,
        note=body.note,
    )
    db.add(release)
    db.flush()
    for old in pending:
        old.superseded_by_id = release.id
        record(db, "construction_superseded", old, after={"superseded_by_id": str(release.id)})
    record(
        db,
        "construction_issue",
        release,
        after={"asset_id": str(a.id), "revision": revision},
        reason=body.note,
    )
    db.commit()
    return _release_info(release, a)


@router.get("/architecture-construction/{project_id}")
def releases(project_id: uuid.UUID, db: Db, user: assets.Viewer) -> list[dict[str, Any]]:
    query = (
        select(ConstructionRelease, Asset)
        .join(Asset, Asset.id == ConstructionRelease.asset_id)
        .join(Building, Building.id == Asset.building_id)
        .join(Project, Project.id == Building.project_id)
        .where(Project.id == project_id, Project.company_id == user.company_id)
        .order_by(ConstructionRelease.created_at.desc())
        .limit(200)
    )
    require_project(db, user, project_id)
    if user.role == Role.SITE_ARCHITECT:
        query = query.where(ConstructionRelease.recipient_id == user.id)
    elif not has_permission(user.role, Permission.ASSETS_PUBLISH):
        raise Forbidden("auth.forbidden")
    rows = db.execute(query).all()
    names = user_names(db, {r.issuer_id for r, _ in rows} | {r.recipient_id for r, _ in rows})
    return [
        _release_info(r, a)
        | {"issuer": names.get(r.issuer_id), "recipient": names.get(r.recipient_id)}
        for r, a in rows
    ]


@router.post("/architecture-construction/{release_id}/acknowledge")
def acknowledge(release_id: uuid.UUID, db: Db, user: SiteReader) -> dict[str, Any]:
    if user.role != Role.SITE_ARCHITECT:
        raise Forbidden("auth.forbidden")
    release = db.scalar(
        select(ConstructionRelease).where(
            ConstructionRelease.id == release_id,
            ConstructionRelease.recipient_id == user.id,
        )
    )
    if release is None:
        raise NotFound("project.not_found")
    a, _ = assets._asset(db, release.asset_id)
    building = assets.scope(db, a.building_id, user)
    require_project(db, user, building.project_id)
    db.refresh(release)
    db.refresh(a)
    if release.superseded_by_id is not None or a.review_status == "ARCHIVED":
        raise Conflict("asset.release")
    if release.acknowledged_at is None:
        release.acknowledged_at = datetime.now(UTC)
        record(db, "construction_acknowledge", release, after={"asset_id": str(a.id)})
        db.commit()
    return _release_info(release, a)


@router.post("/architecture/{asset_id}/restore", status_code=201)
def restore(asset_id: uuid.UUID, body: RestoreIn, db: Db, user: assets.Publisher) -> dict[str, Any]:
    a, m = assets._asset(db, asset_id)
    assets.scope(db, a.building_id, user)
    db.refresh(a)
    if a.review_status not in ("SUPERSEDED", "ARCHIVED") or m.kind == MediaKind.CAD:
        raise Conflict("asset.version")
    if a.source_asset_id:
        source, _ = assets._asset(db, a.source_asset_id)
        if source.review_status == "ARCHIVED":
            raise Conflict("asset.in_use")
    existing = db.execute(
        select(Asset, MediaAsset)
        .join(MediaAsset, MediaAsset.id == Asset.id)
        .where(
            Asset.building_id == a.building_id,
            Asset.review_status == "DRAFT",
            Asset.revision == 1,
            MediaAsset.project_id == m.project_id,
            MediaAsset.uploaded_by == user.id,
            select(AuditEvent.id)
            .where(
                AuditEvent.entity_type == "architectural_assets",
                AuditEvent.entity_id == Asset.id.cast(String),
                AuditEvent.action == "asset_restore_draft",
                AuditEvent.after["from_asset_id"].astext == str(a.id),
            )
            .correlate(Asset)
            .exists(),
        )
        .limit(1)
    ).first()
    if existing:
        return assets.describe(existing[0], existing[1])
    stored: list[str] = []
    try:
        draft = configuration.copy_draft(db, a, m, user, stored)
        db.flush()
        record(
            db,
            "asset_restore_draft",
            draft,
            after={"from_asset_id": str(a.id), "version": a.version},
            reason=body.reason,
        )
        db.commit()
    except Exception:
        db.rollback()
        configuration.discard_new_objects(stored)
        raise
    selected, copy = assets._asset(db, draft.id)
    return assets.describe(selected, copy)
