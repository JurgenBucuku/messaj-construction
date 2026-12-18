# Isolation and production gates

MESSAJ CONSTRUCTION operates in a single organization. Derive the project and unit scope from authenticated staff grants when the role is restricted. Apply the same boundary to related-ID lookups, writes, report aggregates, exports and protected file access. Verify customer ownership separately in the portal. Private architectural source files require technical permissions.

Publish only approved public media, neutral property listings and the optional standard price allowed by configuration. Exclude negotiated terms, notes, customer identities, private files and commercial inventory status. Search pagination counts catalog entries. Withdrawals can still be observed. Invalidate cached responses when publication or privacy settings change.

Before onboarding, require separate database/bucket/keys per environment, TLS and privileged MFA, key rotation, private quarantine and scanner health, audit retention, monitoring on job lag, failed delivery and restore age. Verify object versioning and offsite encrypted database + object backups with a timed isolated restore; agree RPO/RTO with operations and measure both. No evidence here establishes production HA or uptime.


## P01.2 project authorization

The company switching design is superseded. The data boundary is project grants within a single MESSAJ CONSTRUCTION organization. An administrator can read and replace a user's project scope through GET and PUT /api/v1/users/{user_id}/projects. PUT takes restricted and project_ids. restricted=true with an empty set grants no projects. Project assignments and restriction changes are audited. Restricted agents can read assigned catalog resources and assigned requests in those projects. The sensitive routes without a project-specific policy fail closed. Staff with the relevant financial roles can open scoped dashboard, report previews, forecasts and exports.

Public inquiry-only removes live commercial labels and suppresses inventory aggregates. The legacy availability boolean cannot enable these values. Publishing an approved project makes its presentation catalog visible. Withdrawing rows can still be observed, and reservation eligibility checks can reveal whether a selected unit is currently actionable.


## P01.3 resource access

The administration form saves complete project and unit assignments through PUT /api/v1/users/{user_id}/projects. With restricted enabled, a project grant authorizes its properties. Independent unit grants authorize only the named properties. Empty assignments give no property access. Administrators stay global and Engineer and Site Architect always require assignments. Grant revocation takes effect on the next request with the same session. Existing dispatched work continues under its logged transaction.

Catalog discovery derives minimal parent metadata. Sales-agent access also preserves agent ownership. Document authorization checks every populated property relationship. Customer-only financial and identity documents, notes on the global customer identity and master edits require a global authorized workflow. Scoped statements filter the sales, installments, receipts and reservations before serialization. Clearing and clearing-linked contracts require authorization for the project and its unit set. Clearing details and exports require the notes permission to include internal comments. Unresolved global jobs, Alpha synchronization administration and equivalent aggregate actions retain global-only checks.

The demo keeps inquiry-only status, returns 422 for reserved and sold filters, and publishes approved architectural assets. A calculator with hidden standard price accepts a positive hypothetical amount with the existing indicative disclaimer. See external-website-integration.md.
