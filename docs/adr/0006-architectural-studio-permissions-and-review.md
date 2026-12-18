# ADR 0006 — Architectural Studio: granular permissions and review-only publication

Status: accepted (6 December 2026)

## Context
Architectural assets were edited by any of Admin, Architect or Sales Manager, and a publisher
could publish directly from the polygon editor (`publish: true` on save). The client asked for the
Architect to own assets and geometry, for Sales Managers to approve publication without polygon
editing rights, and for every change and approval to be audited.

## Decision
- Seven permissions in `app/core/rbac.py`: `architectural_assets:view | upload | edit | map |
  submit_review | publish | archive`.
  - Architect: view, upload, edit, map, submit_review, archive.
  - Sales Manager: view, upload (bulk onboarding), publish, archive.
  - Admin: all (administrative oversight).
  - Agent, Finance, Viewer, Customer: none (published plans stay visible through inventory and
    the public site).
- One write path (`app/modules/design/assets.py`); the Studio (`app/modules/design/studio.py`)
  only adds read aggregates.
- Workflow: `DRAFT → PENDING_REVIEW → PUBLISHED`, plus `REJECTED`, `SUPERSEDED`, `ARCHIVED`.
  - Saving geometry never publishes (`publish: true` → 403).
  - Approval (`POST /architecture/{id}/approve`) is the only way to publish. The previous
    published version stays live until that moment, then becomes `SUPERSEDED`.
  - Editing a pending asset withdraws it to `DRAFT`.
  - Archiving a live asset also needs `publish`. The source document of a published derivative
    cannot be archived.
- Replacement alignment: a new version of a published mapped drawing gets `alignment`.
  - `SAME_DIMENSIONS` may inherit the published polygons explicitly.
  - `REALIGNMENT_REQUIRED` never reuses coordinates.
  - Either way, submission needs `confirm_alignment: true`, which is stored as `CONFIRMED`.
- Audit and notifications:
  - Submit, publish, reject and archive are written as explicit audit actions, on top of the
    automatic field diffs.
  - Publishers are notified of new requests; the submitter is notified of the outcome.
- Polygons store geometry only. Availability is always read from inventory, so reservations,
  sales, revocations and clearing allocations recolour both the public site and the ERP.

## Consequences
- The `ASSET_PUBLISHER_ROLES` setting is removed; publication follows the permission matrix.
- Migration 0011 adds the reviewer and submitter columns and `alignment`. It renames `SUBMITTED`
  to `PENDING_REVIEW` (reversible).
