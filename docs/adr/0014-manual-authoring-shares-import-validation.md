# ADR 0014 — Manual project authoring shares the import's validation

**Status:** accepted

**Context.** Until now a project and its hierarchy (project → buildings → entrances → floors → units) could only be created by the Excel inventory import (ADR 0003). The owner wants every step of the import to be possible manually from the back-office, with the same validation and a history of every change.

**Decision.**
- One service owns the rules: `apps/api/app/modules/catalog/structure.py`. It holds the field parsers (`parse_decimal`, `parse_text`, `parse_level`), the row validators (`project_row`, `unit_row`), the locked-unit rule (`unit_changes` + `check_existing_unit`) and the column builders (`new_project`, `apply_project_values`, `unit_columns`, `apply_unit_values`, `refresh_floor_count`).
- The import (`onboarding/inventory.py`) calls these functions for every sheet row. Manual endpoints (`catalog/authoring.py`) turn each request body into the same raw text row and call the same functions, so a value rejected by the import is rejected manually with the same issue code (`too_precise`, `invalid_enum`, `status_requires_migration`, `locked_unit`, …).
- Manual calls return the import's issue format. Errors give HTTP 422 with localized messages (`structure.invalid` + `issues[]`). Warnings (net area above gross, price rounding) do not block the save and are returned with the saved record, as in the dry run.
- Same invariants as the import: natural keys are unique and never renamed (project, building, unit codes; floor level); new units are `AVAILABLE` or `BLOCKED` only; statuses are never changed by authoring; reserved/contracted/sold/clearing units are locked; new projects start unpublished.
- Removal is an archive (`is_archived` on buildings, entrances, floors and units), never a delete. A unit can be archived only if it is `AVAILABLE`/`BLOCKED` and never had a reservation, sale or clearing allocation. A building, entrance or floor can be archived only if it has no active unit. Archived records are hidden from listings, the floor-plan explorer and the public site, and reservations, sales and clearing reject them. The import reports archived records as `archived` errors instead of reusing them.
- Concurrency: every create locks its parent row (`SELECT … FOR UPDATE`; the company row for new projects) before the duplicate check. Unit edits use the unit's optimistic `version` plus a row lock. The double-sale protections (unit lock + partial unique indexes) are unchanged.
- History: projects, buildings, entrances, floors, units and documents are `__audited__`, so the automatic audit listener writes before/after values for every create and update. Archive and restore add an explicit event with the reason. `GET /projects/{id}/history` lists them for the whole project (permission `projects:write`).

**Consequences.**
- The import and the manual screens cannot drift: a rule change in `structure.py` applies to both, and the tests compare their issue codes.
- Codes are fixed after creation. Renaming a code would break the import's natural key, so a wrong code is archived and a new record is created.
- An archived unit keeps its code within the building; restore it instead of creating it again.
