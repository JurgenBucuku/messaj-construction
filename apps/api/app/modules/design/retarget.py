"""Point floor-plan regions at other units after a unit merge or its undo (split).

Called by the catalog's merge/unmerge inside their transaction (the caller commits). A published
drawing stays live and unchanged: the retargeted regions go into an editable draft of the same
file, which the architect checks and submits for review like any other polygon change.
Messaj Construction allows several regions per unit, so merging needs no geometric union: the regions of
the source units simply point at the merged unit.
"""

import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import select

from app.core.audit import record
from app.models.catalog import ArchitecturalAsset as Asset
from app.models.catalog import MediaAsset, MediaKind
from app.models.identity import User
from app.modules.common import Db
from app.modules.design import assets
from app.modules.design.configuration import copy_draft

# (region key, current target id) -> new target id, or None to keep the region as it is.
Change = Callable[[str, str], str | None]


def _changed(regions: dict[str, Any], change: Change) -> tuple[dict[str, Any], dict[str, str]]:
    """The regions after the change and {region key: previous target} of the changed ones."""
    out: dict[str, Any] = {}
    moved: dict[str, str] = {}
    for key, entry in regions.items():
        raw = entry.get("target_id") if isinstance(entry, dict) else None
        target = str(raw) if raw else ""
        new = change(key, target) if target else None
        if new and new != target:
            out[key] = {**entry, "target_id": new}
            moved[key] = target
        else:
            out[key] = entry
    return out, moved


def _open_draft(db: Db, live: Asset, media: MediaAsset) -> Asset | None:
    """An editable draft of the same file, if the architect already started one."""
    for item in assets.versions(db, live, media.kind):
        other = db.get(MediaAsset, item.id)
        if (
            not item.published
            and item.review_status in assets.EDITABLE_STATES
            and other is not None
            and other.sha256 == media.sha256
        ):
            return item
    return None


def retarget(
    db: Db,
    user: User,
    floor_id: uuid.UUID,
    change: Change,
    action: str,
    details: dict[str, Any],
    stored: list[str],
) -> dict[str, str]:
    """Apply ``change`` to every published floor plan of the floor, in drafts.

    Returns {region key: previous target id} of all regions that changed. New storage objects
    are appended to ``stored`` so the caller can remove them if its transaction fails.
    """
    moved_all: dict[str, str] = {}
    rows = db.execute(
        select(Asset, MediaAsset)
        .join(MediaAsset, MediaAsset.id == Asset.id)
        .where(
            Asset.floor_id == floor_id,
            Asset.published.is_(True),
            MediaAsset.kind == MediaKind.FLOOR_PLAN_SVG,
        )
    ).all()
    for live, media in rows:
        draft = _open_draft(db, live, media)
        if draft is None:
            revised, moved = _changed(assets.asset_regions(live), change)
            if not moved:
                continue
            draft = copy_draft(db, live, media, user, stored, regions=revised)
            db.flush()
            record(db, "asset_edit_copy", draft, after={"from": str(live.id)})
        else:
            # The architect's open draft of the same file (or the one a merge opened): change its
            # own, maybe edited, regions. The live regions may not match the change at all.
            mine, moved = _changed(assets.asset_regions(draft), change)
            if not moved:
                continue
            draft.regions = mine
            draft.polygons = assets.project_regions(mine)
            draft.revision += 1
            if draft.review_status == "PENDING_REVIEW":
                draft.review_status = "DRAFT"  # changed after submission: back to the architect
        record(db, action, draft, after={**details, "live": str(live.id), "regions": moved})
        moved_all.update(moved)
    return moved_all
