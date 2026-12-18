# Roles and permissions

## P04 architectural lifecycle

| Role | Lifecycle authorization |
|---|---|
| Architect with upload, map and submit capabilities | Prepare scoped drafts, validate regions and select an eligible Engineer. |
| Engineer assigned to the revision | Record a reasoned decision on that submission. Requires an active assignment for the project or exact unit. |
| Authorized publisher | Review independent of upload and submission, approve mapped releases, issue technically approved construction documents and restore history as a draft. |
| Site Architect with a project grant | Read construction releases issued to that user and acknowledge the active version. |
| Public visitor | Read approved public drawings and eligible original PDFs by exact version, plus generated marketing presentations. |

Design request links follow unit authorization. The related sale reference requires sales read access and a match on the unit and customer. Financial values remain in the existing sales workflow. The customer-restricted document purpose is represented and fails closed for public download. Customer delivery rules require MESSAJ CONSTRUCTION confirmation.

Every permission is enforced by the API, on the endpoint and on the resource; the web interface only hides what a role cannot do. The source of truth is `apps/api/app/core/rbac.py`.

## Architectural Studio (`architectural_assets:*`)

| Permission | Admin | Sales Manager | Sales Agent | Finance | Architect | Viewer | Customer |
|---|---|---|---|---|---|---|---|
| `view`: studio, drafts, versions, history | ✓ | ✓ | — | — | ✓ | — | — |
| `upload`: renders, plans, CAD/technical documents, video | ✓ | ✓ (bulk onboarding) | — | — | ✓ | — | — |
| `edit`: non-mapped asset metadata, gallery order in drafts | ✓ | — | — | — | ✓ | — | — |
| `map`: draw polygons, link them to floors/units, inherit geometry | ✓ | — | — | — | ✓ | — | — |
| `submit_review`: send for publication approval | ✓ | — | — | — | ✓ | — | — |
| `publish`: approve or reject, publish, reorder the published gallery | ✓ | ✓ | — | — | — | — | — |
| `publish_own`: publish own photos and plans in one step, without a second reviewer (renders, sections, gallery, floor and apartment plans only; never technical or construction documents, nor design-request revisions); also change the hover colour and effect of a published facade | ✓ | ✓ | — | — | ✓ | — | — |
| Sales album: **Propose from album** in the editor and **Generate polygons for all floors** (drafts only; `map`) | ✓ | — | — | — | ✓ | — | — |
| Sales album: **Publish complete floors** (every unit has a valid polygon; `publish_own`) | ✓ | ✓ | — | — | ✓ | — | — |
| `archive`: withdraw drafts (published assets also need `publish`) | ✓ | ✓ | — | — | ✓ | — | — |
| Published plans in the ERP and internal PDFs (`units:read`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| Published plans and PDFs on the public site | everyone, including anonymous visitors | | | | | | |

How the workflow behaves:
- Publication through review: `DRAFT → PENDING_REVIEW → PUBLISHED`. The other states are `REJECTED`, `SUPERSEDED` and `ARCHIVED`.
- Photos and plans can also be published by the Architect in one step (`POST /architecture/{id}/publish`, `DRAFT → PUBLISHED`) with the same validation (polygons, geometry, coverage). Technical documents, construction documents and design-request revisions always keep a separate reviewer (ADR 0015).
- The previous published version stays live until its replacement is approved.

## Onboarding

| Capability | Admin | Sales Manager | Sales Agent | Finance | Architect | Viewer | Customer |
|---|---|---|---|---|---|---|---|
| Inventory import (upload, dry run, confirm, cancel, re-import; `inventory:import`) | ✓ | ✓ | — | — | ✓ | — | — |
| Import history, readiness, readiness export | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| Download the inventory template | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| Upload / activate contract templates | ✓ | — | — | — | — | — | — |
| See templates, preview, generate a contract DOCX | ✓ | ✓ | — | — | — | — | — |
| Website CMS (homepage, project publication) | ✓ | ✓ | — | — | — | — | — |
| Manual authoring of projects, buildings, entrances, floors; archive/restore (`projects:structure`). The Architect sees units without listing prices and cannot create or edit them | ✓ | ✓ | — | — | ✓ | — | — |
| Project history (`projects:write`) | ✓ | ✓ | — | — | — | — | — |
| Manual authoring of units; archive/restore units; merge units and split them again (`units:write`) | ✓ | ✓ | — | — | — | — | — |
| Project-level documents (upload/replace; also needs `documents:upload`) | ✓ | ✓ | — | — | — | — | — |

Manual authoring uses the import's validation (ADR 0014). Project-restricted users are refused like for the import.

## Document ownership by role (`DOCUMENT_UPLOAD_ROLES`)

| Document type | Uploaded by |
|---|---|
| Promise / final contract, amendment, revocation, ID document | Admin, Sales Manager, Sales Agent |
| Payment proof (cash/bank receipts) | Admin, Finance |
| Clearing agreement, works certificate | Admin, Finance, Sales Manager |
| Other | Admin, Sales Manager, Sales Agent, Finance |

What this means in practice:
- **Architect:** renders, plans, DWG/DXF and technical documents are architectural assets, not customer documents. Architects have no access to customer documents, prices, contracts or Alpha.
- **Customer:** sees published plans and only the documents explicitly shared with them.

## Sensitive inventory fields (FR-019 detail panel, `GET /units/{id}`)

| Field | Visible to |
|---|---|
| Code, type, typology, areas, orientation, status, listing price | Every role with inventory access |
| Release date, sales agent, negotiated €/m², agreement total, contract type/status | Roles with sales or reservation read (Admin, Sales Manager, Sales Agent, Finance) |
| Customer name | Roles with customer read (Admin, Sales Manager, Sales Agent, Finance) |
| Latest internal note | Roles with notes read |

Architects and Viewers never receive customer identities or agreed prices. This was also corrected on `GET /units/{id}`, which previously returned them to every inventory reader.

## Documents and privacy
- Documents are private by default and are shown to a customer only after an explicit **Share with customer**, and only when they belong to that customer.
- Technical attachments and CAD sources are never served on the public site. An attachment linked to a floor or unit is used only as the approved original PDF of that published plan.
- Public registration always creates a CUSTOMER account; a submitted `role` field is ignored (tested).

The general role matrix for FR-001…FR-025 is unchanged; see `docs/architecture.md`.


## December 7 scope audit

Proposed scope overlay: Administrator manages memberships and audit; Sales Manager approves discounts, commercial changes and release; Sales Agent acts on assigned inventory and CRM; Finance posts and reconciles, with separate adjustment approval; Architect maps and submits drawings; Engineer approves feasibility; Site Architect reads issued revisions and acknowledges execution; Viewer reads authorized aggregates; Customer reads owned and shared records. Prefer configurable Engineer/Site profiles, with separation of author and approver. Existing core/rbac.py defines seven roles. Role permission alone cannot authorize a cross-company object.


## P01.2

Administrators retain global project access. Architects default to global technical access with commercial deal fields withheld on property detail. Project-restricted staff receive explicitly granted catalog resources and their assigned request workflow. Finance and management retain their allowed report types within grants. Customer portal document access requires every populated ownership link to agree. The restricted profile may serve external collaborators. Dedicated engineering, site and unit-only grants are pending.


## P01.3 scope matrix

| Role | Default project scope | Effective property capabilities |
|---|---|---|
| Administrator | All | All existing role actions and configuration, grants and audit |
| Sales Manager | Global or assigned | Scoped reservations and exceptions, commercial approvals, sales, contracts, clearing and reporting |
| Sales Agent / external collaborator | Global or assigned | Assigned property records and assigned customer requests, with agent ownership on deals |
| Finance | Global or assigned | Scoped receipts, reversal, property documents, contracts and financial reporting |
| Architect | Global technical or assigned | Technical uploads, mapping, design reviews and version history |
| Engineer | Assigned | Assigned technical files and engineering comments on design changes |
| Site Architect | Assigned | Approved technical files and construction change information |
| Viewer | Global or assigned | Authorized read-only dashboard, inventory and report types |
| Customer | Own only | Own portal records and explicitly shared private documents |

Property-specific document types still follow the role and parent links. Engineering roles have no financial, legal or integration privileges. Organization-wide configuration and destructive fixture access take separate permissions.
