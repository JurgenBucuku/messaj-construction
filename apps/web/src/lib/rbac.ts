/**
 * UI-side mirror of the backend RBAC matrix (apps/api/app/core/rbac.py).
 * Only used to decide what to SHOW; the API enforces every permission itself.
 * Navigation per role follows the client's HTML prototype.
 */
export const ROLES = [
  "ADMIN",
  "SALES_MANAGER",
  "SALES_AGENT",
  "FINANCE",
  "ARCHITECT",
  "ENGINEER",
  "SITE_ARCHITECT",
  "VIEWER",
] as const;
export type Role = (typeof ROLES)[number];
/** CUSTOMER accounts come only from public registration and use the Customer Portal. */
export type AnyRole = Role | "CUSTOMER";

export function isStaff(role: string): role is Role {
  return (ROLES as readonly string[]).includes(role);
}

/** Landing page after login, decided from the server-provided role. */
export function homePath(role: string): string {
  if (role === "CUSTOMER") return "/portal";
  return isStaff(role) ? `/${ROLE_NAV[role][0]}` : "/";
}

export const NAV_SECTIONS = [
  { key: "overview", icon: "LayoutDashboard" },
  { key: "projects", icon: "Building2" },
  { key: "inventory", icon: "Grid3x3" },
  { key: "requests", icon: "Inbox" },
  { key: "reservations", icon: "CalendarClock" },
  { key: "sales", icon: "FileSignature" },
  { key: "contracts", icon: "ScrollText" },
  { key: "collections", icon: "Euro" },
  { key: "clearing", icon: "Handshake" },
  { key: "customers", icon: "Users" },
  { key: "reports", icon: "FileChartColumn" },
  { key: "studio", icon: "DraftingCompass" },
  { key: "design", icon: "PencilRuler" },
  { key: "website", icon: "Globe" },
  { key: "alpha", icon: "RefreshCcwDot" },
  { key: "admin", icon: "Settings" },
] as const;
export type NavKey = (typeof NAV_SECTIONS)[number]["key"];

export const ROLE_NAV: Record<Role, readonly NavKey[]> = {
  ADMIN: NAV_SECTIONS.map((s) => s.key),
  SALES_MANAGER: [
    "overview",
    "projects",
    "inventory",
    "requests",
    "reservations",
    "sales",
    "contracts",
    "clearing",
    "customers",
    "reports",
    "studio",
    "design",
    "website",
  ],
  SALES_AGENT: [
    "overview",
    "projects",
    "inventory",
    "requests",
    "reservations",
    "sales",
    "contracts",
    "customers",
  ],
  FINANCE: [
    "overview",
    "projects",
    "inventory",
    "requests",
    "sales",
    "contracts",
    "collections",
    "clearing",
    "customers",
    "reports",
    "alpha",
  ],
  // The Architectural Studio is the Architect's primary workspace (landing page).
  ARCHITECT: ["studio", "overview", "projects", "inventory", "requests", "design"],
  ENGINEER: ["studio", "inventory", "design"],
  SITE_ARCHITECT: ["studio", "inventory", "design"],
  VIEWER: ["overview", "projects", "inventory", "clearing", "reports"],
};

export function navFor(role: Role) {
  const allowed = new Set(ROLE_NAV[role]);
  return NAV_SECTIONS.filter((s) => allowed.has(s.key));
}

export function homeFor(role: Role): NavKey {
  return ROLE_NAV[role][0];
}

export function isRole(value: unknown): value is Role {
  return typeof value === "string" && (ROLES as readonly string[]).includes(value);
}

/** Architectural Studio permissions (mirror of apps/api/app/core/rbac.py). */
export const ASSET_PERMISSIONS = {
  view: "architectural_assets:view",
  upload: "architectural_assets:upload",
  edit: "architectural_assets:edit",
  map: "architectural_assets:map",
  submit: "architectural_assets:submit_review",
  publish: "architectural_assets:publish",
  publishOwn: "architectural_assets:publish_own",
  archive: "architectural_assets:archive",
} as const;

/** Manual project authoring (mirror of the API; projects:write / units:write). */
export const AUTHORING_PERMISSIONS = {
  structure: "projects:structure",
  history: "projects:write",
  units: "units:write",
} as const;

/** Document types each role may upload (mirror of DOCUMENT_UPLOAD_ROLES; API enforces). */
const SALES_DOCS: readonly AnyRole[] = ["ADMIN", "SALES_MANAGER", "SALES_AGENT"];
const CLEARING_DOCS: readonly AnyRole[] = ["ADMIN", "FINANCE", "SALES_MANAGER"];
export const DOCUMENT_UPLOAD_ROLES: Record<string, readonly AnyRole[]> = {
  PROMISE_CONTRACT: SALES_DOCS,
  FINAL_CONTRACT: SALES_DOCS,
  AMENDMENT: SALES_DOCS,
  REVOCATION: SALES_DOCS,
  ID_DOCUMENT: SALES_DOCS,
  PAYMENT_PROOF: ["ADMIN", "FINANCE"],
  CLEARING_AGREEMENT: CLEARING_DOCS,
  WORKS_CERTIFICATE: CLEARING_DOCS,
  OWNERSHIP_CERTIFICATE: ["ADMIN", "SALES_MANAGER", "SALES_AGENT", "FINANCE"],
  OTHER: ["ADMIN", "SALES_MANAGER", "SALES_AGENT", "FINANCE"],
};

export function mayUploadDocument(role: string, docType: string): boolean {
  return (DOCUMENT_UPLOAD_ROLES[docType] ?? []).includes(role as AnyRole);
}
