"""Project cover and gallery: published GALLERY assets in gallery order (day pictures only: a
dusk/night picture of a street-view camera never shows up in the gallery or as the cover).

The cover of a project is its first published gallery image (lowest position, then oldest);
without a gallery it is the first published facade render.
The public site and the ERP both read it from here so they always show the same picture.
"""

import uuid
from collections.abc import Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import record
from app.core.errors import Conflict
from app.models.catalog import ArchitecturalAsset, MediaAsset, MediaKind


def _published_gallery(
    project_ids: Iterable[uuid.UUID] | None = None, kind: MediaKind = MediaKind.GALLERY
) -> Any:
    q = (
        select(MediaAsset.project_id, MediaAsset.id, ArchitecturalAsset.illustrative)
        .join(ArchitecturalAsset, ArchitecturalAsset.id == MediaAsset.id)
        .where(
            MediaAsset.kind == kind,
            ArchitecturalAsset.published.is_(True),
            ArchitecturalAsset.lighting == "DAY",
        )
        .order_by(ArchitecturalAsset.position, ArchitecturalAsset.created_at, MediaAsset.id)
    )
    if project_ids is not None:
        q = q.where(MediaAsset.project_id.in_(list(project_ids)))
    return q


def project_covers(
    db: Session, project_ids: Iterable[uuid.UUID] | None = None
) -> dict[uuid.UUID, dict[str, Any]]:
    """Cover of each project that has one: {project_id: {cover_id, cover_illustrative}}."""
    covers: dict[uuid.UUID, dict[str, Any]] = {}
    for pid, uid, illustrative in db.execute(_published_gallery(project_ids)):
        if pid is not None and pid not in covers:
            covers[pid] = {"cover_id": uid, "cover_illustrative": illustrative}
    # No gallery yet: the first published facade render is the cover (the plain picture; the
    # interactive floors are drawn on top of it only in the explorer).
    for pid, uid, illustrative in db.execute(_published_gallery(project_ids, MediaKind.RENDER)):
        if pid is not None and pid not in covers:
            covers[pid] = {"cover_id": uid, "cover_illustrative": illustrative}
    return covers


def project_gallery(db: Session, project_id: uuid.UUID) -> list[dict[str, Any]]:
    """Published gallery of one project in display order; the first item is the cover."""
    return [
        {"id": uid, "illustrative": illustrative, "cover": i == 0}
        for i, (_, uid, illustrative) in enumerate(db.execute(_published_gallery([project_id])))
    ]


def set_cover(db: Session, asset: ArchitecturalAsset, media: MediaAsset) -> None:
    """Make a published gallery image the project's cover by moving it first.

    The other published gallery images keep their relative order and are renumbered after it,
    so the result does not depend on gaps or ties in the old positions. Commits.
    """
    if (
        media.kind != MediaKind.GALLERY
        or not asset.published
        or asset.lighting != "DAY"
        or media.project_id is None
    ):
        raise Conflict("asset.version")
    rows = db.execute(
        select(ArchitecturalAsset)
        .join(MediaAsset, MediaAsset.id == ArchitecturalAsset.id)
        .where(
            MediaAsset.project_id == media.project_id,
            MediaAsset.kind == MediaKind.GALLERY,
            ArchitecturalAsset.published.is_(True),
            ArchitecturalAsset.lighting == "DAY",
        )
        .order_by(ArchitecturalAsset.position, ArchitecturalAsset.created_at, MediaAsset.id)
        .with_for_update(of=ArchitecturalAsset)
    ).scalars()
    ordered = [asset] + [a for a in rows if a.id != asset.id]
    before = {"position": asset.position}
    for position, item in enumerate(ordered):
        if item.position != position:
            item.position = position
            item.revision += 1
    record(db, "asset_cover", asset, before=before, after={"position": 0})
    db.commit()
