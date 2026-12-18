# Acceptance criteria (onboarding release) and their tests

## P04 technical acceptance

| Scope | Reproducible evidence |
|---|---|
| Geometry, mapped coverage, publication, private PDF and exact-version authorization | `test_p04_architecture.py`, `test_studio.py` |
| Entrance selection, normalized region editing, SVG preview and protection of unsaved work | `architecture-resolution.test.ts`, `architecture-geometry.test.ts`, `p04-editor.spec.ts` |
| Keyboard list/canvas synchronization, public apartment PDF and draft-only JSON round trip | `p04-explorer.spec.ts`, `public-site.spec.ts` |
| Version-specific engineering decisions, issued construction records and draft restoration | `test_p04_architecture.py` |
| Fictional XLSX onboarding, reviewer handoffs, status refresh, public PDF and replacement via UI | `p04-pilot.spec.ts` |

The [implementation report](p04-implementation-report.md) records executed results. Client acceptance requires the authoritative v2.1 requirements and a real pilot project.

| AC | Criterion | Automated test |
|---|---|---|
| AC-1 | The inventory template downloads as XLSX with the sheets Instructions, Projects, Buildings, Entrances, Floors, Units, Asset Mapping | `test_inventory_template_dry_run_apply_and_idempotent_reimport`; e2e onboarding |
| AC-2 | Upload runs a dry run: nothing is written until confirmed | same tests (no project before apply) |
| AC-3 | Row-level errors: required, invalid/too-precise decimals, duplicates, unknown parents, invalid enums, locked units | `test_inventory_validation_protects_sold_units_and_rejects_bad_rows` |
| AC-4 | Re-importing the same workbook creates no duplicates and flags the file as already applied | API test + e2e onboarding (UI shows "+0" and the note) |
| AC-5 | Reserved/contracted/sold units are never changed; statuses other than AVAILABLE/BLOCKED are rejected; no sales are created | `test_inventory_validation_protects_sold_units…` |
| AC-6 | New projects are created unpublished; the public page returns 404 until publication | e2e onboarding |
| AC-7 | File-name suggestions: matched / ambiguous / unmatched / invalid; manifest supported | `test_asset_mapping_suggestions_and_manifest`; `test_fictional_onboarding_package_imports_cleanly` |
| AC-8 | Only reviewed rows are uploaded, always as drafts | e2e onboarding (unconventional file needs review; no asset published) |
| AC-9 | DWG/DXF stored unchanged, never converted or published; a wrong signature is rejected | `test_cad_video_and_unsafe_uploads`; e2e negatives |
| AC-10 | Polygon validation: ≥3 distinct points, non-zero area, correct floor/unit, polygons required to publish | e2e negatives; existing editor e2e |
| AC-11 | Drafts are invisible to non-editors; submit → publish/reject workflow | `test_floor_plan_pdf_explorer_and_draft_visibility` |
| AC-12 | The ERP plan view uses the same asset, polygons, unit ids and availability as the public site | e2e onboarding (public and ERP show the same polygon id); `…explorer…` API test |
| AC-13 | Architects/viewers never receive customer names or agreed prices | `test_plan_details_and_unit_detail_filter_sensitive_fields` |
| AC-14 | Floor and unit plans download as PDF (`application/pdf`, branded header, no invented scale) | API PDF tests; e2e onboarding + public apartment test |
| AC-15 | An approved original PDF is served in preference to a generated one; technical attachments are never public | `test_floor_plan_pdf_explorer_and_draft_visibility` |
| AC-16 | Templates: DOCX only, no macros, only known placeholders | `test_contract_templates_validation_versions_and_rendering` |
| AC-17 | Versioning and activation; preview renders placeholder names | same test |
| AC-18 | A generated contract contains the agreed terms; the template version is recorded; signed contracts are not regenerated | same test |
| AC-19 | Readiness lists missing material and is not "ready" while required items are missing; PDF/XLSX/CSV export | `test_project_readiness_reports_missing_material`; e2e onboarding |
| AC-20 | The sample package imports cleanly and every file maps | `test_fictional_onboarding_package_imports_cleanly` |
| AC-21 | V8 flow in the browser: reservation with negotiated €/m² and mixed schedule → sale → promise → scanned contract upload and share → partial collection → customer statement and portal → Rep./Kol. and signature → final contract without a duplicate sale → reports → Alpha mock reconciliation with WRITE disabled | e2e `V8: …` |
| AC-22 | Clearing: allocation blocks reservations, compensation is not counted as a collection, the agreement becomes FULLY_SETTLED | e2e `Clearing: …` |
| AC-23 | Negative cases: invalid formats, malicious SVG, external references, wrong mappings, unauthorized uploads/imports/downloads, invalid polygons, replacements, private documents | e2e `Negative: …`; API tests |

## Architectural Studio

| AC | Criterion | Automated test |
|---|---|---|
| AC-24 | Granular `architectural_assets:*` permissions. The Architect cannot approve other people's submissions or publish technical/construction documents, but publishes own photos and plans in one step (ADR 0015); the Sales Manager cannot draw geometry; agents, finance and viewers have no studio access | `test_permission_matrix_is_granular`, `test_architect_publishes_photos_and_plans_in_one_step`; e2e `Architectural Studio` |
| AC-25 | Full browser flow, in this order: architect login, project selection, facade upload, floor polygons, floor plan upload, apartment polygons mapped to units, submission, manager approval from the visitor preview, public website, ERP inventory | e2e `Architectural Studio` |
| AC-26 | Drafts and pending assets are not public; unauthorized users cannot modify geometry; saving never publishes | `test_review_workflow_keeps_previous_version_live_until_approval`; e2e |
| AC-27 | The previous published version stays live until its replacement is approved, then becomes SUPERSEDED. Audit history and notifications are recorded | same API test |
| AC-28 | Replacement alignment: same-size replacements may inherit polygons explicitly; changed sizes cannot. Submission requires an alignment confirmation | same API test; e2e (`SAME_DIMENSIONS` → 422 without confirmation); workspaces e2e (changed size) |
| AC-29 | Published floor polygons open the right floor plan; apartment polygons reference the right units; polygons stay aligned at other screen widths | e2e `Architectural Studio` |
| AC-30 | A reservation updates authorized ERP inventory. The public plan stays status-neutral, and the stored polygons stay unchanged | `test_archive_floor_plan_mapping_and_availability_from_inventory`; `studio.spec.ts` |
| AC-31 | PDF downloads of published plans; CAD and technical documents stay private and cannot be submitted for publication | e2e; API test |
| AC-32 | Document ownership by role is enforced on upload | `test_document_ownership_by_role`; Vitest `rbac` |


## December 7 scope audit

Require project and unit scope for reports and exports within the approved MESSAJ CONSTRUCTION organization, no reconstruction of forbidden public aggregates, no double allocation under concurrent release or merge, and one financial sale across final contracts. Test a timeout after a remote submission, restore a matched database/object snapshot and reconcile the signed opening balances.


## P01.2

Exercise three projects under one legal entity. Verify the dashboard and exports against distinct project values. A restricted user must be denied on an unassigned UUID. Public JSON and public URLs must remain status-neutral after reservation approval.


## P01.3 acceptance

Verify grant replacement and revocation using an existing login, sibling exclusion within the same building and inaccessible IDs at transactional entry points. Verify technical profiles and confidential fields independently. Apply the receipt constraint to populated fictional data, ensure application retry safety and verify report-preview/export scope. Use a freshly seeded browser stack and a quiesced database/storage recovery rehearsal. Fiscal invoices and multi-property allocations require separate acceptance in their delivery packages.
