# ADR 0003 — Inventory import: dry run, re-validation, natural keys

**Status:** accepted

**Decision.**
- An upload creates an `import_batches` row with the stored file, the validation issues and the planned changes. Nothing is written.
- Confirming re-validates the stored file against the current inventory and writes it in one transaction.
- Natural keys make re-imports idempotent:
  - project code;
  - building code within the project;
  - entrance code within the building;
  - floor level within the building;
  - unit code within the building.
- Imports never delete, never create sales, never change existing unit statuses, and never modify reserved/contracted/sold/clearing units. New units can only be AVAILABLE or BLOCKED.

**Consequences.**
- Historical sales and balances need a separate, validated migration workflow (backlog item 17).
- Concurrent changes between dry run and confirmation are caught by the re-validation.
