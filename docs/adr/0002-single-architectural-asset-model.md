# ADR 0002 — One architectural asset model for the public site and the ERP

**Status:** accepted

**Context.** The public explorer used published architectural assets with normalised polygons, while the ERP inventory still drew a separate schematic plan (FR-019 gap).

**Decision.** The ERP uses the same `architectural_assets` records and polygons, the same `Drawing` component and the same unit ids.
- The ERP endpoint `GET /architecture/{project}/explorer` returns published assets to every inventory reader; drafts are added only for editors.
- Internal unit details come from `GET /floors/{id}/plan-details`; fields are filtered per role in the API.
- The old schematic component was removed.
- Polygons are stored normalised (0–1) over the image.
- A new version never inherits polygons from the previous one.

**Consequences.**
- Public site and ERP cannot diverge.
- Replacing a drawing requires redrawing and re-approving its polygons. This is intended: geometry is never silently reused on a different image.
