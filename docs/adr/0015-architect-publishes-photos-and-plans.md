# ADR 0015. The Architect publishes own photos and plans in one step

**Status:** accepted (owner decision, 12 December 2026).

**Context.** ADR 0013 required a separate publisher (Administrator or Sales Manager) to approve every architectural asset. The Architect is the person responsible for the drawings and photos, and the second approval slowed down the work without adding checks that the API does not already make.

**Decision.** A new permission `architectural_assets:publish_own` (Architect, Administrator, Sales Manager) allows `POST /architecture/{id}/publish`: a draft goes straight to `PUBLISHED`. The endpoint runs the same validation as submit + approve (polygons present, valid geometry, complete mandatory mappings, alignment confirmed) and writes `asset_publish` to the audit with `direct: true`.

**Scope.** Only renders, sections, gallery images, floor plans and apartment plans. The API refuses (`asset.direct_publish`, 403) technical documents and other attachments, CAD sources, construction documents, and any revision linked to a design request. An asset that needs a technical decision (`asset.technical_review`) cannot be published in one step either.

**Unchanged.** `architectural_assets:publish` (approve or reject, reorder the published gallery, issue construction releases, release list) stays with Administrator and Sales Manager. Review (`submit` + `approve`, with the self-approval rule) remains available and is still the only route for the excluded material.

**Consequences.** The one-person publication of a photo or plan is recorded in the audit and is no longer a four-eyes decision. AC-24 is updated accordingly.

**Addendum, project structure.** A project can have several buildings under one name (for example Objekti 1 and Objekti 2). The permission `projects:structure` (Architect, Administrator, Sales Manager) allows creating and editing the project, its buildings, entrances and floors from "Project structure". Units, prices (`units:write`) and the project history (`projects:write`) stay with Administrator and Sales Manager; the structure view hides listing prices from users without `units:write`.
