/** Domain enumerations shared by server and client components (no server-only imports). */
export const UNIT_TYPES = ["APARTMENT", "COMMERCIAL", "PARKING", "GARAGE", "STORAGE", "OTHER"] as const;
export const CONTRACT_TYPES = ["PROMISE", "FINAL", "REVOCATION", "AMENDMENT", "CLEARING"] as const;
export const CONTRACT_STATUSES = [
  "DRAFT",
  "PENDING_APPROVAL",
  "ISSUED",
  "SIGNED",
  "SUPERSEDED",
  "FINALIZED",
  "REVOKED",
  "CANCELLED",
  "VOID",
] as const;
export const DOCUMENT_TYPES = [
  "PROMISE_CONTRACT",
  "FINAL_CONTRACT",
  "REVOCATION",
  "AMENDMENT",
  "CLEARING_AGREEMENT",
  "ID_DOCUMENT",
  "PAYMENT_PROOF",
  "WORKS_CERTIFICATE",
  "OWNERSHIP_CERTIFICATE",
  "OTHER",
] as const;
export const CLEARING_STATUSES = [
  "DRAFT",
  "PENDING_APPROVAL",
  "ACTIVE",
  "PARTIALLY_SETTLED",
  "FULLY_SETTLED",
  "CANCELLED",
] as const;
export const CLEARING_CATEGORIES = [
  "CONSTRUCTION_WORKS",
  "MATERIALS",
  "SUPPLIER_SERVICES",
  "CONTRACTOR_SERVICES",
  "OTHER",
] as const;

export type UnitStatus = "AVAILABLE" | "RESERVED" | "CONTRACTED" | "SOLD" | "BLOCKED" | "CLEARING";
export const UNIT_STATUSES: UnitStatus[] = [
  "AVAILABLE",
  "RESERVED",
  "CONTRACTED",
  "SOLD",
  "CLEARING",
  "BLOCKED",
];
