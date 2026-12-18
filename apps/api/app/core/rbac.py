"""Role-based access control: roles, permissions and the role -> permission matrix.

The matrix is the single source of truth. It is exposed via GET /auth/me so the
frontend can hide what a user cannot do, but every check is enforced here, on the server.
"""

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "ADMIN"
    SALES_MANAGER = "SALES_MANAGER"
    SALES_AGENT = "SALES_AGENT"
    FINANCE = "FINANCE"
    ARCHITECT = "ARCHITECT"
    ENGINEER = "ENGINEER"
    SITE_ARCHITECT = "SITE_ARCHITECT"
    VIEWER = "VIEWER"
    CUSTOMER = "CUSTOMER"  # public self-registration only; no staff permission


class Permission(StrEnum):
    PROJECTS_READ = "projects:read"
    PROJECTS_WRITE = "projects:write"
    # Import Center: upload, validate, confirm and re-import inventory workbooks.
    INVENTORY_IMPORT = "inventory:import"
    MEDIA_UPLOAD = "media:upload"
    UNITS_READ = "units:read"
    UNITS_WRITE = "units:write"
    # Create and edit the project hierarchy (project, buildings, entrances, floors) without
    # touching units, prices or the project history.
    PROJECT_STRUCTURE = "projects:structure"
    UNITS_BLOCK = "units:block"
    PRICES_WRITE = "prices:write"
    CUSTOMERS_READ = "customers:read"
    CUSTOMERS_WRITE = "customers:write"
    RESERVATIONS_READ = "reservations:read"
    RESERVATIONS_CREATE = "reservations:create"
    RESERVATIONS_EXTEND = "reservations:extend"
    RESERVATIONS_RELEASE = "reservations:release"
    SALES_READ = "sales:read"
    SALES_CREATE = "sales:create"
    SALES_APPROVE = "sales:approve"
    SALES_CANCEL = "sales:cancel"
    CONTRACTS_GENERATE = "contracts:generate"
    CONTRACTS_REGISTER = "contracts:register"  # edit Rep./Kol./notary data
    CONTRACTS_REVOKE_REQUEST = "contracts:revoke_request"
    CONTRACTS_REVOKE_APPROVE = "contracts:revoke_approve"
    PRICING_APPROVE = "pricing:approve"  # approve discounts above the threshold
    PAYMENTS_READ = "payments:read"
    PAYMENTS_RECORD = "payments:record"
    PAYMENTS_CORRECT = "payments:correct"
    FINANCE_DASHBOARD = "finance:dashboard"
    REPORTS_READ = "reports:read"
    NOTES_READ = "notes:read"
    NOTES_WRITE = "notes:write"
    DOCUMENTS_READ = "documents:read"
    DOCUMENTS_UPLOAD = "documents:upload"
    DOCUMENTS_MANAGE = "documents:manage"  # archive, access history
    CLEARING_READ = "clearing:read"
    CLEARING_WRITE = "clearing:write"
    CLEARING_APPROVE = "clearing:approve"
    CLEARING_SETTLE = "clearing:settle"
    DESIGN_READ = "design:read"
    DESIGN_CREATE = "design:create"
    DESIGN_REVIEW = "design:review"
    # Architectural Studio: the Architect owns assets and geometry; publishers approve.
    TECHNICAL_REVIEW = "technical:review"
    CONSTRUCTION_READ = "construction:read"
    ASSETS_VIEW = "architectural_assets:view"  # studio, drafts, versions, history
    ASSETS_UPLOAD = "architectural_assets:upload"
    ASSETS_EDIT = "architectural_assets:edit"  # metadata, ordering, geometry inheritance
    ASSETS_MAP = "architectural_assets:map"  # draw polygons and link them to floors/units
    ASSETS_SUBMIT = "architectural_assets:submit_review"
    ASSETS_PUBLISH = "architectural_assets:publish"  # approve / reject publication
    # Publish own photos and plans in one step (no second reviewer); never technical or
    # construction documents.
    ASSETS_PUBLISH_OWN = "architectural_assets:publish_own"
    ASSETS_ARCHIVE = "architectural_assets:archive"
    AUDIT_READ = "audit:read"
    USERS_MANAGE = "users:manage"
    SETTINGS_MANAGE = "settings:manage"
    INTEGRATIONS_MANAGE = "integrations:manage"
    REQUESTS_READ_ALL = "requests:read_all"  # whole sales queue
    REQUESTS_READ_ASSIGNED = "requests:read_assigned"  # own + shared queue
    REQUESTS_ASSIGN = "requests:assign"
    REQUESTS_HANDLE = "requests:handle"  # status changes, notes
    REQUESTS_APPROVE = "requests:approve"  # approve a reservation request -> reservation
    PUBLIC_CONTENT_MANAGE = "public:manage"  # publish projects, featured, pricing visibility
    PORTAL_ACCESS = "portal:access"  # Customer Portal: own data only


P = Permission

TECHNICAL_ROLES = frozenset({Role.ARCHITECT, Role.ENGINEER, Role.SITE_ARCHITECT})
PROJECT_ASSIGNED_PROFILES = frozenset({Role.ENGINEER, Role.SITE_ARCHITECT})

_READ_CATALOG = {P.PROJECTS_READ, P.UNITS_READ}

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    # Full configuration; corrections are audited, never destructive deletes of financial records.
    Role.ADMIN: frozenset(Permission),
    Role.SALES_MANAGER: frozenset(
        _READ_CATALOG
        | {
            P.PROJECTS_WRITE,
            P.INVENTORY_IMPORT,
            P.PROJECT_STRUCTURE,
            P.MEDIA_UPLOAD,
            P.UNITS_WRITE,
            P.UNITS_BLOCK,
            P.PRICES_WRITE,
            P.CUSTOMERS_READ,
            P.CUSTOMERS_WRITE,
            P.RESERVATIONS_READ,
            P.RESERVATIONS_CREATE,
            P.RESERVATIONS_EXTEND,
            P.RESERVATIONS_RELEASE,
            P.SALES_READ,
            P.SALES_CREATE,
            P.SALES_APPROVE,
            P.SALES_CANCEL,
            P.CONTRACTS_GENERATE,
            P.CONTRACTS_REGISTER,
            P.CONTRACTS_REVOKE_REQUEST,
            P.CONTRACTS_REVOKE_APPROVE,
            P.PRICING_APPROVE,
            P.PAYMENTS_READ,
            P.FINANCE_DASHBOARD,
            P.REPORTS_READ,
            P.DESIGN_READ,
            P.DESIGN_CREATE,
            P.NOTES_READ,
            P.NOTES_WRITE,
            P.DOCUMENTS_READ,
            P.DOCUMENTS_UPLOAD,
            P.DOCUMENTS_MANAGE,
            P.CLEARING_READ,
            P.CLEARING_WRITE,
            P.CLEARING_APPROVE,
            P.REQUESTS_READ_ALL,
            P.REQUESTS_ASSIGN,
            P.REQUESTS_HANDLE,
            P.REQUESTS_APPROVE,
            P.PUBLIC_CONTENT_MANAGE,
            # Reviews and approves publication; uploads onboarding material in bulk, but
            # does not draw or edit polygon geometry.
            P.ASSETS_VIEW,
            P.ASSETS_UPLOAD,
            P.ASSETS_PUBLISH,
            P.ASSETS_PUBLISH_OWN,
            P.ASSETS_ARCHIVE,
        }
    ),
    Role.SALES_AGENT: frozenset(
        _READ_CATALOG
        | {
            P.CUSTOMERS_READ,
            P.CUSTOMERS_WRITE,
            P.RESERVATIONS_READ,
            P.RESERVATIONS_CREATE,
            P.SALES_READ,
            P.SALES_CREATE,
            P.DESIGN_CREATE,
            P.NOTES_READ,
            P.NOTES_WRITE,
            P.DOCUMENTS_READ,
            P.DOCUMENTS_UPLOAD,
            P.REQUESTS_READ_ASSIGNED,
            P.REQUESTS_HANDLE,
        }
    ),
    Role.FINANCE: frozenset(
        _READ_CATALOG
        | {
            P.CUSTOMERS_READ,
            P.SALES_READ,
            P.CONTRACTS_GENERATE,
            P.PAYMENTS_READ,
            P.PAYMENTS_RECORD,
            P.PAYMENTS_CORRECT,
            P.FINANCE_DASHBOARD,
            P.REPORTS_READ,
            P.INTEGRATIONS_MANAGE,
            P.CONTRACTS_REGISTER,
            P.CONTRACTS_REVOKE_REQUEST,
            P.NOTES_READ,
            P.NOTES_WRITE,
            P.DOCUMENTS_READ,
            P.DOCUMENTS_UPLOAD,
            P.CLEARING_READ,
            P.CLEARING_SETTLE,
            P.REQUESTS_READ_ASSIGNED,
            P.REQUESTS_HANDLE,
        }
    ),
    Role.ARCHITECT: frozenset(
        _READ_CATALOG
        | {
            P.DESIGN_READ,
            P.DESIGN_REVIEW,
            P.MEDIA_UPLOAD,
            P.REQUESTS_READ_ASSIGNED,
            P.REQUESTS_HANDLE,
            # Primary owner of architectural assets: publishes own photos and plans directly;
            # technical and construction documents still need a separate reviewer.
            P.ASSETS_VIEW,
            P.ASSETS_UPLOAD,
            P.ASSETS_EDIT,
            P.ASSETS_MAP,
            P.ASSETS_SUBMIT,
            P.ASSETS_PUBLISH_OWN,
            P.ASSETS_ARCHIVE,
            P.PROJECT_STRUCTURE,
            P.INVENTORY_IMPORT,  # imports the project's inventory workbook (Import Center)
        }
    ),
    Role.ENGINEER: frozenset(_READ_CATALOG | {P.ASSETS_VIEW, P.DESIGN_READ, P.TECHNICAL_REVIEW}),
    Role.SITE_ARCHITECT: frozenset(
        _READ_CATALOG | {P.ASSETS_VIEW, P.CONSTRUCTION_READ, P.DESIGN_READ}
    ),
    # Read-only: catalog, dashboard and aggregate reports; no personal notes or documents.
    Role.VIEWER: frozenset(_READ_CATALOG | {P.FINANCE_DASHBOARD, P.REPORTS_READ, P.CLEARING_READ}),
    # Own records only, through /portal; never any staff permission.
    Role.CUSTOMER: frozenset({P.PORTAL_ACCESS}),
}


# Document ownership by role (FR-024 + Architectural Studio). Who may upload which document
# type; reading still needs documents:read and customers only ever see explicitly shared
# files. Architectural renders, plans, CAD sources and technical documents are not
# "documents": they are architectural assets owned by the Architect (architectural_assets:*).
_SALES_DOCS = frozenset({Role.ADMIN, Role.SALES_MANAGER, Role.SALES_AGENT})
_FINANCE_DOCS = frozenset({Role.ADMIN, Role.FINANCE})
_CLEARING_DOCS = frozenset({Role.ADMIN, Role.FINANCE, Role.SALES_MANAGER})
DOCUMENT_UPLOAD_ROLES: dict[str, frozenset[Role]] = {
    "PROMISE_CONTRACT": _SALES_DOCS,
    "FINAL_CONTRACT": _SALES_DOCS,
    "AMENDMENT": _SALES_DOCS,
    "REVOCATION": _SALES_DOCS,
    "ID_DOCUMENT": _SALES_DOCS,
    "PAYMENT_PROOF": _FINANCE_DOCS,
    "CLEARING_AGREEMENT": _CLEARING_DOCS,
    "WORKS_CERTIFICATE": _CLEARING_DOCS,
    "OWNERSHIP_CERTIFICATE": _SALES_DOCS | _FINANCE_DOCS,
    "OTHER": frozenset({Role.ADMIN, Role.SALES_MANAGER, Role.SALES_AGENT, Role.FINANCE}),
}


def may_upload_document(role: Role | str, doc_type: str) -> bool:
    return has_permission(role, Permission.DOCUMENTS_UPLOAD) and Role(role) in (
        DOCUMENT_UPLOAD_ROLES.get(doc_type, frozenset())
    )


def permissions_for(role: Role | str) -> frozenset[Permission]:
    return ROLE_PERMISSIONS[Role(role)]


def has_permission(role: Role | str, permission: Permission) -> bool:
    return permission in permissions_for(role)
