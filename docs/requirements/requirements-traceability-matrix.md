# Requirements traceability through P04

The original audit used `7f92327`. The classifications incorporate P01.3 and the P04 architecture update. The evidence column lists the relevant suites. See [the requirements register](client-requirements-v2.1.md) for source wording and limitations, and the [P04 implementation report](../p04-implementation-report.md) for executed local checks.

All 53 IDs are preserved. FR-045 reflects the owner's project-based interpretation. The authoritative v2.1 source remains unavailable.

| Status | Requirements |
|---|---:|
| IMPLEMENTED AND VERIFIED | 1 |
| IMPLEMENTED BUT NOT FULLY VERIFIED | 17 |
| PARTIALLY IMPLEMENTED | 29 |
| NOT IMPLEMENTED | 4 |
| EXTERNAL DEPENDENCY BLOCKED | 2 |

| ID and client title | Status | Module and lead / support | UI / API router module / data | Related API test | Package / size | Acceptance and remaining verification |
|---|---|---|---|---|---|---|
| FR-001 – Prezantimi i projekteve | IMPLEMENTED BUT NOT FULLY VERIFIED | Public / Sales Manager / Architect | residences, website / modules/public/router.py / Project, MediaAsset | test_public_site.py | P02 / M | Anonymous navigation exposes only approved media, configured prices and permitted unit details. Test aggregation by pagination and status filters. |
| FR-002 – Vendndodhja dhe materialet prezantuese | IMPLEMENTED BUT NOT FULLY VERIFIED | Public / Sales Manager / Architect | residences, website / modules/public/router.py / Project, MediaAsset | test_public_site.py | P02 / M | Anonymous navigation exposes only approved media, configured prices and permitted unit details. Test aggregation by pagination and status filters. |
| FR-003 – Gjendja e inventarit | PARTIALLY IMPLEMENTED | Inventory / Sales Manager / Sales Agent | inventory / modules/inventory/router.py / Unit, Reservation | test_reservations.py | P03 / M | Race two allocations. Extend during a reminder run. Verify one owner, snapshot price, single reminder and reviewed release. |
| FR-004 – Shitblerjet dhe pagesat | PARTIALLY IMPLEMENTED | Collections / Finance / Sales Manager | collections / modules/collections/router.py / Sale, Installment, Receipt | test_v8.py | P08 / XL | Reconcile a partial bank payment, mixed plan and reversal through month end. Exclude compensation from cash. |
| FR-005 – Lidhja e shitjes me kontratën | IMPLEMENTED BUT NOT FULLY VERIFIED | Contracts / Sales Manager / Finance | contracts / modules/sales/router.py / Sale, Contract | test_v8.py | P07 / M | Finalize a promise once, preserve Rep./Kol. and validate the payment and ownership status independently. |
| FR-006 – Njoftimet për arkëtimet | PARTIALLY IMPLEMENTED | Notifications / Sales Manager / Finance | overview / modules/inventory/router.py / Reservation, Notification | test_reservations.py | P09 / M | Deliver one reminder per recipient, deadline version and channel. Record retries and suppress superseded deadlines. |
| FR-007 – Statistikat financiare | PARTIALLY IMPLEMENTED | Reporting / Finance / Viewer | overview, reports / modules/reporting/router.py / Sale, Receipt, Unit | test_v8.py | P08 / XL | Compare filtered company, project, period, count, area and monetary totals across preview, export and statement. |
| FR-008 – Informacioni i klientëve | IMPLEMENTED BUT NOT FULLY VERIFIED | CRM / Sales Agent / Finance | customers, portal / modules/crm/router.py / Customer, CustomerActivity | test_v8.py | P08 / XL | Reconcile two units in different projects for one customer. Deny another customer and another company. |
| FR-009 – Shënime për ndryshimet arkitekturore | IMPLEMENTED BUT NOT FULLY VERIFIED | Architecture / Architect / Sales Manager | design, studio / modules/design/router.py / ArchitecturalAsset, DesignRequest, Unit | test_p04_architecture.py | P04 / L | The request can link its original, proposed and approved plans. Client acceptance needs a real change request and version history. |
| FR-010 – Parandalimi i shitjes së dyfishtë | IMPLEMENTED BUT NOT FULLY VERIFIED | Inventory / Sales Manager / Sales Agent | inventory / modules/inventory/router.py / Unit, Reservation | test_reservations.py | P03 / M | Race two allocations. Extend during a reminder run. Verify one owner, snapshot price, single reminder and reviewed release. |
| FR-011 – Rezervimet dhe Release Date | PARTIALLY IMPLEMENTED | Inventory / Sales Manager / Sales Agent | inventory / modules/inventory/router.py / Unit, Reservation | test_reservations.py | P03 / M | Race two allocations. Extend during a reminder run. Verify one owner, snapshot price, single reminder and reviewed release. |
| FR-012 – Raportet sipas objekteve dhe klientëve | PARTIALLY IMPLEMENTED | Reporting / Finance / Viewer | overview, reports / modules/reporting/router.py / Sale, Receipt, Unit | test_v8.py | P08 / XL | Compare filtered company, project, period, count, area and monetary totals across preview, export and statement. |
| FR-013 – Fleksibiliteti i administratorit | PARTIALLY IMPLEMENTED | Access / Administrator / Sales Manager | admin / modules/admin/router.py / Company, User, Project | test_rbac.py | P01 / L | Exercise two legal companies and a restricted agent against direct IDs, exports, aggregate and download endpoints. |
| FR-014 – Çmimi i negociuar për m² | IMPLEMENTED BUT NOT FULLY VERIFIED | Inventory / Sales Manager / Sales Agent | inventory / modules/inventory/router.py / Unit, Reservation | test_reservations.py | P03 / M | Race two allocations. Extend during a reminder run. Verify one owner, snapshot price, single reminder and reviewed release. |
| FR-015 – Mënyra e pagesës dhe këstet | IMPLEMENTED BUT NOT FULLY VERIFIED | Collections / Finance / Sales Manager | collections / modules/collections/router.py / Sale, Installment, Receipt | test_v8.py | P08 / XL | Reconcile a partial bank payment, mixed plan and reversal through month end. Exclude compensation from cash. |
| FR-016 – Numrat Rep./Kol. | IMPLEMENTED BUT NOT FULLY VERIFIED | Contracts / Sales Manager / Finance | contracts / modules/sales/router.py / Sale, Contract | test_v8.py | P07 / M | Finalize a promise once, preserve Rep./Kol. and validate the payment and ownership status independently. |
| FR-017 – Shënimet | IMPLEMENTED BUT NOT FULLY VERIFIED | Notes / Sales Agent / Finance | customers, contracts / modules/notes/router.py / EntityNote | test_v8.py | P07 / M | Verify attributed edits and deny portal access to internal notes. |
| FR-018 – Arkëtimet e pritshme | PARTIALLY IMPLEMENTED | Collections / Finance / Sales Manager | collections / modules/collections/router.py / Sale, Installment, Receipt | test_v8.py | P08 / XL | Reconcile a partial bank payment, mixed plan and reversal through month end. Exclude compensation from cash. |
| FR-019 – Planimetritë interaktive | IMPLEMENTED BUT NOT FULLY VERIFIED | Architecture / Architect / Sales Manager | Studio Workspace, ERP Inventory, public demo / modules/design/assets.py / ArchitecturalAsset, Unit | test_p04_architecture.py, p04-editor.spec.ts, p04-explorer.spec.ts, p04-pilot.spec.ts | P04 / L | Locally verified geometry, assigned entrances, independent perspectives, drawing navigation and authorized reservation refresh. Real pilot pending. |
| FR-020 – Qendra e raporteve | IMPLEMENTED BUT NOT FULLY VERIFIED | Reporting / Finance / Viewer | overview, reports / modules/reporting/router.py / Sale, Receipt, Unit | test_v8.py | P08 / XL | Compare filtered company, project, period, count, area and monetary totals across preview, export and statement. |
| FR-021 – Kartela e klientit | PARTIALLY IMPLEMENTED | CRM / Sales Agent / Finance | customers, portal / modules/crm/router.py / Customer, CustomerActivity | test_v8.py | P08 / XL | Reconcile two units in different projects for one customer. Deny another customer and another company. |
| FR-022 – Integrimi me Alpha | PARTIALLY IMPLEMENTED | Alpha / Finance / Administrator | alpha, portal / modules/integrations/alpha/router.py / IntegrationOutbox | test_alpha_outbox.py | P08 / XL | Reconcile per company in mock mode. Timeout must require review. Verify source invoice identity before serving a PDF. |
| FR-023 – Cikli i kontratave | IMPLEMENTED BUT NOT FULLY VERIFIED | Contracts / Sales Manager / Finance | contracts / modules/sales/router.py / Sale, Contract | test_v8.py | P07 / M | Finalize a promise once, preserve Rep./Kol. and validate the payment and ownership status independently. |
| FR-024 – Dokumentacioni i skanuar | IMPLEMENTED BUT NOT FULLY VERIFIED | Documents / Sales Manager / Customer | contracts, portal / modules/documents/router.py / Document | test_v8.py | P07 / M | Authorize before download. Verify quarantine, prior version, ownership and audit log. |
| FR-025 – Kleringjet | IMPLEMENTED BUT NOT FULLY VERIFIED | Clearing / Finance / Sales Manager | clearing / modules/clearing/router.py / ClearingAgreement, ClearingUnit, ClearingSettlement | test_v8.py | P06 / XL | Allocate two units, prevent conflicting sale, trace beneficiary transfer and reconcile third-party receipts independently. |
| FR-026 – Videot e projekteve | PARTIALLY IMPLEMENTED | Public / Sales Manager / Architect | residences, website / modules/public/router.py / Project, MediaAsset | test_public_site.py | P02 / M | Anonymous navigation exposes only approved media, configured prices and permitted unit details. Test aggregation by pagination and status filters. |
| FR-027 – Orientimi gjeografik | PARTIALLY IMPLEMENTED | Public / Sales Manager / Architect | residences, website / modules/public/router.py / Project, MediaAsset | test_public_site.py | P02 / M | Anonymous navigation exposes only approved media, configured prices and permitted unit details. Test aggregation by pagination and status filters. |
| FR-028 – Video në ekran të plotë | PARTIALLY IMPLEMENTED | Public / Sales Manager / Architect | residences, website / modules/public/router.py / Project, MediaAsset | test_public_site.py | P02 / M | Anonymous navigation exposes only approved media, configured prices and permitted unit details. Test aggregation by pagination and status filters. |
| FR-029 – Miratimi i ndryshimeve | PARTIALLY IMPLEMENTED | Architecture / Architect / Engineer / Publisher | Studio Review / modules/design/lifecycle.py / TechnicalDecision, ArchitecturalAsset | test_p04_architecture.py | P04 / L | Version-specific technical decision and independent release checked locally. MESSAJ CONSTRUCTION approval and escalation rules remain open. |
| FR-030 – Katalogu elektronik i apartamentit | PARTIALLY IMPLEMENTED | Architecture / Architect / Sales Manager | Dynamic apartment details / modules/design/assets.py and pdf.py / Unit, ArchitecturalAsset | test_p04_architecture.py, p04-explorer.spec.ts | P04 / L | Public catalog and marketing sheet use approved unit data and eligible drawings. Real pilot and official integration remain open. |
| FR-031 – Historiku i planimetrive | PARTIALLY IMPLEMENTED | Architecture / Architect / Publisher | Studio Versions / modules/design/lifecycle.py / ArchitecturalAsset, AuditEvent | test_p04_architecture.py | P04 / L | Version comparison and audited restoration verified locally. Confirm policy for retention, legal documents and client versions. |
| FR-032 – Tipologjia e apartamentit | PARTIALLY IMPLEMENTED | Architecture / Architect / Sales Manager | Import Center, Studio, apartment page / modules/onboarding/inventory.py / Unit | test_onboarding.py, p04-pilot.spec.ts | P04 / L | Imported typology is displayed from inventory. MESSAJ CONSTRUCTION must supply the authoritative typology list and sample. |
| FR-033 – Regjistri i ndryshimeve për zbatim | IMPLEMENTED BUT NOT FULLY VERIFIED | Architecture / Publisher / Site Architect | Studio Technical / modules/design/lifecycle.py / ConstructionRelease | test_p04_architecture.py, p04-pilot.spec.ts | P04 / L | Exact issued version, named recipient, receipt and supersession checked locally. Confirm the construction approval matrix with MESSAJ CONSTRUCTION. |
| FR-034 – Lidhja e ndryshimeve me informacionin tregtar dhe financiar | PARTIALLY IMPLEMENTED | Architecture / Publisher / Sales Manager | Design links / modules/design/router.py / DesignRequest, Sale, Unit | test_p04_architecture.py | P04 / L | The optional sale reference must match the unit and customer and follow sales authorization. Client-approved impact and contract rules remain open. |
| FR-035 – Grupimi i kleringjeve | PARTIALLY IMPLEMENTED | Clearing / Finance / Sales Manager | clearing / modules/clearing/router.py / ClearingAgreement, ClearingUnit, ClearingSettlement | test_v8.py | P06 / XL | Allocate two units, prevent conflicting sale, trace beneficiary transfer and reconcile third-party receipts independently. |
| FR-036 – Rishitja dhe transferimi i të drejtave | NOT IMPLEMENTED | Clearing / Finance / Sales Manager | clearing / modules/clearing/router.py / ClearingAgreement, ClearingUnit, ClearingSettlement | test_v8.py | P06 / XL | Allocate two units, prevent conflicting sale, trace beneficiary transfer and reconcile third-party receipts independently. |
| FR-037 – Kontrata dhe palë të shumëfishta | NOT IMPLEMENTED | Clearing / Finance / Sales Manager | clearing / modules/clearing/router.py / ClearingAgreement, ClearingUnit, ClearingSettlement | test_v8.py | P06 / XL | Allocate two units, prevent conflicting sale, trace beneficiary transfer and reconcile third-party receipts independently. |
| FR-038 – Arkëtimet për llogari të palëve të treta | NOT IMPLEMENTED | Clearing / Finance / Sales Manager | clearing / modules/clearing/router.py / ClearingAgreement, ClearingUnit, ClearingSettlement | test_v8.py | P06 / XL | Allocate two units, prevent conflicting sale, trace beneficiary transfer and reconcile third-party receipts independently. |
| FR-039 – Backup dhe rikuperimi | PARTIALLY IMPLEMENTED | Operations / Administrator / Finance | onboarding / modules/onboarding/router.py / Project, Customer, Sale | test_onboarding.py | P10 / XL | Rehearse restore and replay imports twice. Compare opening balances, document checksums and allocation counts. |
| FR-040 – Migrimi i të dhënave ekzistuese | PARTIALLY IMPLEMENTED | Operations / Administrator / Finance | onboarding / modules/onboarding/router.py / Project, Customer, Sale | test_onboarding.py | P10 / XL | Rehearse restore and replay imports twice. Compare opening balances, document checksums and allocation counts. |
| FR-041 Commercial privacy | IMPLEMENTED BUT NOT FULLY VERIFIED | Public / Sales Manager | Neutral public catalog, with masked price and explicit hypothetical calculator | test_public.py, public-site.spec.ts, studio.spec.ts | P01.3 / M | Verified in the demo. Confirm official website payload, cache settings and production asset publication. |
| FR-042 Project and unit authorization | PARTIALLY IMPLEMENTED | Access / Administrator, Sales Manager | Audited project and unit grants, scoped commercial APIs and property tabs | test_project_context.py, p013-scopes.spec.ts | P01.3 / L | Scoped transactional operations and grant revocation are verified. Restricted Alpha and organization-wide jobs still fail closed. |
| FR-043 – Çmimet publike dhe kontakti me agjentin | PARTIALLY IMPLEMENTED | Public / Sales Manager / Architect | residences, website / modules/public/router.py / Project, MediaAsset | test_public_site.py | P02 / M | Anonymous navigation exposes only approved media, configured prices and permitted unit details. Test aggregation by pagination and status filters. |
| FR-044 – Pre-Release Date | PARTIALLY IMPLEMENTED | Inventory / Sales Manager / Sales Agent | inventory / modules/inventory/router.py / Unit, Reservation | test_reservations.py | P03 / M | Race two allocations. Extend during a reminder run. Verify one owner, snapshot price, single reminder and reviewed release. |
| FR-045 Project-based operations | IMPLEMENTED AND VERIFIED | Portfolio / Administrator, Architect, Finance | One MESSAJ CONSTRUCTION workspace, derived project hierarchy, project selector, customer master | test_project_context.py, workspaces.spec.ts, p013-scopes.spec.ts | P01.3 / L | One fictional organization, project hierarchy constraints and project-specific reporting verified. Financial allocation expansion is tracked separately. |
| FR-046 – Situacioni financiar nga Alpha | EXTERNAL DEPENDENCY BLOCKED | Alpha / Finance / Administrator | alpha, portal / modules/integrations/alpha/router.py / IntegrationOutbox | test_alpha_outbox.py | P08 / XL | Reconcile per company in mock mode. Timeout must require review. Verify source invoice identity before serving a PDF. |
| FR-047 – Parashikimi mujor i arkëtimeve | PARTIALLY IMPLEMENTED | Collections / Finance / Sales Manager | collections / modules/collections/router.py / Sale, Installment, Receipt | test_v8.py | P08 / XL | Reconcile a partial bank payment, mixed plan and reversal through month end. Exclude compensation from cash. |
| FR-048 – Kontratat përfundimtare dhe kalimi i pronësisë | PARTIALLY IMPLEMENTED | Contracts / Sales Manager / Finance | contracts / modules/sales/router.py / Sale, Contract | test_v8.py | P07 / M | Finalize a promise once, preserve Rep./Kol. and validate the payment and ownership status independently. |
| FR-049 – Certifikatat e pronësisë | PARTIALLY IMPLEMENTED | Documents / Sales Manager / Customer | contracts, portal / modules/documents/router.py / Document | test_v8.py | P07 / M | Authorize before download. Verify quarantine, prior version, ownership and audit log. |
| FR-050 – Dashboard ekzekutiv | PARTIALLY IMPLEMENTED | Reporting / Finance / Viewer | overview, reports / modules/reporting/router.py / Sale, Receipt, Unit | test_v8.py | P08 / XL | Compare filtered company, project, period, count, area and monetary totals across preview, export and statement. |
| FR-051 – Faturat nga website-i | EXTERNAL DEPENDENCY BLOCKED | Alpha / Finance / Administrator | alpha, portal / modules/integrations/alpha/router.py / IntegrationOutbox | test_alpha_outbox.py | P08 / XL | Reconcile per company in mock mode. Timeout must require review. Verify source invoice identity before serving a PDF. |
| FR-052 – Bashkimi ose ndarja e apartamenteve | NOT IMPLEMENTED | Architecture / Architect / Sales Manager | design, studio / modules/design/router.py / ArchitecturalAsset, DesignRequest, Unit | test_studio.py | P05 / XL | Compare approved and revised plans, require technical review, preserve unit UUID, contractual area and approval history. |
| FR-053 – Njoftimet e automatizuara | PARTIALLY IMPLEMENTED | Notifications / Sales Manager / Finance | overview / modules/inventory/router.py / Reservation, Notification | test_reservations.py | P09 / M | Deliver one reminder per recipient, deadline version and channel. Record retries and suppress superseded deadlines. |

Dependencies, external decisions and security gates apply by package in dependency-matrix.md and client-clarifications.md.

## Source inventory for reproducing the audit

Paths below are router-local. Apply the application prefix at registration. Test names describe intended coverage; execution evidence is recorded separately.

**apps/api/app/modules/admin/router.py**

`GET /website/draft`, `POST /website/draft`, `GET /users`, `POST /users`, `PATCH /users/{user_id}`, `GET /integrations/outbox`, `GET /integrations/outbox/summary`, `POST /integrations/outbox/{item_id}/retry`

**apps/api/app/modules/audit/router.py**

`GET `

**apps/api/app/modules/auth/router.py**

`POST /login`, `GET /me`, `POST /register`, `POST /verify-email`, `POST /password/forgot`, `POST /password/reset`

**apps/api/app/modules/catalog/router.py**

`GET /projects`, `GET /projects/{project_id}`, `PATCH /projects/{project_id}/public`, `GET /projects/{project_id}/buildings`, `GET /projects/{project_id}/inventory`, `GET /units`, `GET /units/{unit_id}`, `GET /floors/{floor_id}/plan-details`, `PATCH /units/{unit_id}/price`, `POST /units/{unit_id}/block`, `POST /units/{unit_id}/unblock`

**apps/api/app/modules/clearing/router.py**

`GET `, `POST `, `GET /{agreement_id}`, `POST /{agreement_id}/submit`, `POST /{agreement_id}/decision`, `POST /{agreement_id}/cancel`, `POST /{agreement_id}/settlements`, `POST /settlements/{settlement_id}/reverse`, `POST /{agreement_id}/contracts`

**apps/api/app/modules/collections/router.py**

`GET /installments`, `GET /receipts`, `POST /receipts`, `POST /receipts/{receipt_id}/reverse`, `GET /notifications`, `POST /notifications/run`, `POST /notifications/{notification_id}/read`, `POST /notifications/read-all`

**apps/api/app/modules/crm/router.py**

`GET `, `POST `, `GET /{customer_id}`, `PATCH /{customer_id}`, `POST /{customer_id}/activities`, `GET /{customer_id}/statement`

**apps/api/app/modules/design/router.py**

`GET `, `POST `, `GET /{request_id}`, `POST /{request_id}/comments`, `POST /{request_id}/status`

**apps/api/app/modules/documents/router.py**

`POST `, `GET `, `GET /{document_id}/content`, `POST /{document_id}/archive`, `POST /{document_id}/share`, `GET /{document_id}/access`

**apps/api/app/modules/integrations/alpha/router.py**

`GET /status`, `GET /mappings`, `PUT /mappings/{customer_id}`, `POST /reconcile`, `GET /reconciliation`, `GET /documents`, `POST /dispatch`, `POST /documents/{item_id}/verify`, `POST /documents/{item_id}/requeue`, `GET /runs`

**apps/api/app/modules/inventory/router.py**

`GET `, `POST `, `POST /{reservation_id}/release`, `POST /{reservation_id}/extend`, `GET /{reservation_id}`, `PUT /{reservation_id}/terms`, `POST /{reservation_id}/discount-decision`, `POST /{reservation_id}/convert`

**apps/api/app/modules/notes/router.py**

`GET `, `POST `, `PATCH /{note_id}`

**apps/api/app/modules/onboarding/router.py**

`GET /imports/template.xlsx`, `POST /imports/inventory`, `GET /imports`, `GET /imports/{batch_id}`, `GET /imports/{batch_id}/report.csv`, `POST /imports/{batch_id}/apply`, `POST /imports/{batch_id}/cancel`, `POST /projects/{project_id}/assets/suggest`, `POST /projects/{project_id}/assets/manifest`, `GET /projects/{project_id}/readiness`, `GET /projects/{project_id}/readiness.{fmt}`, `GET /contract-templates/placeholders`, `GET /contract-templates`, `POST /contract-templates`, `POST /contract-templates/{template_id}/activate`, `GET /contract-templates/{template_id}/file`, `GET /contract-templates/{template_id}/preview`, `POST /contracts/{contract_id}/docx`

**apps/api/app/modules/portal/router.py**

`GET /overview`, `GET /documents/{document_id}/download`, `GET /requests`, `POST /requests`, `POST /requests/{request_id}/cancel`, `GET /favorites`, `PUT /favorites/{unit_id}`, `DELETE /favorites/{unit_id}`, `GET /notifications`

**apps/api/app/modules/public/router.py**

`GET /website`, `GET /projects`, `GET /stats`, `GET /projects/{key}`, `GET /projects/{key}/floors/{level}`, `GET /units/{unit_id}`, `GET /units`, `GET /finder-options`, `POST /inquiries`

**apps/api/app/modules/reporting/router.py**

`GET /workspace`, `GET /dashboard`, `GET /export/{kind}.csv`

**apps/api/app/modules/requests/router.py**

`GET `, `GET /routing`, `POST /routing`, `GET /assignees`, `GET /{request_id}`, `POST /{request_id}/assign`, `POST /{request_id}/claim`, `POST /{request_id}/status`, `POST /{request_id}/approve`

**apps/api/app/modules/sales/router.py**

`GET /sales`, `GET /sales/{sale_id}`, `POST /sales`, `POST /sales/preview-plan`, `POST /sales/{sale_id}/cancel`, `POST /sales/{sale_id}/contracts`, `POST /contracts/{contract_id}/sign`, `GET /contracts`, `GET /contracts/{contract_id}`, `PATCH /contracts/{contract_id}/register`, `POST /contracts/{contract_id}/final`, `POST /contracts/{contract_id}/amendments`, `POST /contracts/{contract_id}/cancel`, `POST /contracts/{contract_id}/revocation`, `POST /contracts/{contract_id}/revocation-decision`, `GET /sales/{sale_id}/revocation-review`, `POST /sales/{sale_id}/release-unit`, `POST /installments/{installment_id}/clearing-settle`

**test_alpha_outbox.py**

test_outbox_is_idempotent_and_dispatches

**test_cms_share.py**

test_project_public_content_is_managed_by_authorized_roles, test_slug_must_be_unique, test_documents_reach_the_portal_only_when_explicitly_shared

**test_health.py**

test_health, test_openapi_is_published, test_locale_negotiation, test_unauthenticated_error_is_localized

**test_onboarding.py**

test_inventory_template_dry_run_apply_and_idempotent_reimport, test_inventory_validation_protects_sold_units_and_rejects_bad_rows, test_asset_mapping_suggestions_and_manifest, test_cad_video_and_unsafe_uploads, test_floor_plan_pdf_explorer_and_draft_visibility, test_plan_details_and_unit_detail_filter_sensitive_fields, test_contract_templates_validation_versions_and_rendering, test_project_readiness_reports_missing_material, test_fictional_onboarding_package_imports_cleanly

**test_portal_requests.py**

test_registration_creates_customer_only_and_requires_verification, test_customer_cannot_reach_staff_endpoints, test_reservation_request_flow_end_to_end, test_customers_are_isolated, test_design_change_only_for_own_unit, test_portal_documents_require_explicit_customer_visibility, test_public_inquiry_consent_honeypot_and_routing, test_public_endpoints_are_rate_limited, test_unpublished_projects_are_hidden, test_portal_seed_is_additive_and_leaves_inventory_alone

**test_public.py**

test_public_projects_need_no_login_and_hide_blocked, test_floor_units_expose_price_only_for_available, test_unit_search_returns_available_stock_only, test_public_site_can_be_switched_off, test_public_prices_can_be_hidden, test_finder_availability_filter_and_compare_ids

**test_public_site.py**

test_project_seo_and_contact_live_in_public_meta, test_homepage_cms_draft_preview_publish, test_public_stats_come_from_published_inventory, test_unsafe_svg_is_rejected, test_labelled_svg_is_accepted, test_facade_polygons_follow_the_drawn_floors, test_floor_plan_has_one_closed_polygon_per_unit, test_staging_architecture_seed_is_published_illustrative_and_idempotent

**test_rbac.py**

test_every_role_has_a_permission_set, test_admin_has_everything, test_matrix, test_only_admin_reads_audit_and_manages_users

**test_reservations.py**

test_concurrent_reservations_only_one_wins, test_database_rejects_second_active_reservation, test_release_and_expiry_free_the_unit, test_actions_are_audited_and_audit_is_immutable, test_reservation_api_enforces_rbac

**test_sales.py**

test_schedule_absorbs_rounding_and_clamps_month_end, test_invalid_plan_is_rejected, test_sale_locks_unit_and_second_sale_conflicts, test_reserved_unit_only_sold_to_reservation_holder, test_payment_is_idempotent_and_allocated_fifo, test_overpayment_rejected, test_bank_payment_requires_reference, test_full_payment_completes_signed_sale_and_reversal_reopens_it, test_cancel_sale_frees_unit, test_reminders_are_deduplicated

**test_studio.py**

test_permission_matrix_is_granular, test_review_workflow_keeps_previous_version_live_until_approval, test_archive_floor_plan_mapping_and_availability_from_inventory, test_document_ownership_by_role

**test_v8.py**

test_negotiated_price_per_m2_total, test_backend_rejects_tampered_total, test_list_price_change_does_not_touch_agreement_and_terms_transfer, test_discount_above_threshold_needs_other_manager, test_mixed_schedule_must_reconcile, test_partial_payment_reduces_balance_and_clearing_is_not_collection, test_promise_to_final_without_duplicate_sale_and_rep_kol, test_revocation_needs_review_and_second_person, test_concurrent_sales_only_one_wins, test_clearing_allocation_protection_and_settlement, test_clearing_reverse_direction_messaj_owes, test_documents_upload_scan_and_authorization, test_internal_notes_require_permission, test_statement_aggregates_multiple_properties_and_report_exports, test_ambiguous_write_is_not_resent_blindly, test_live_writes_disabled_by_default, test_mock_reconciliation, test_inventory_stats_distinguish_unsold_from_available
