import "server-only";
import type { CLEARING_CATEGORIES, CLEARING_STATUSES, DOCUMENT_TYPES, UnitStatus } from "./enums";
import { cookies } from "next/headers";
import { getLocale } from "next-intl/server";
import { AUTH_COOKIE, PASSIVE_SESSION_HEADERS } from "./auth-cookie";
import type { AnyRole } from "./rbac";

export const API_URL = process.env.API_URL ?? "http://localhost:8410/api/v1";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

type ValidationItem = { loc?: (string | number)[]; msg?: string };

function errorMessage(body: { message?: string; detail?: unknown }, fallback: string) {
  if (body.message) return body.message;
  if (Array.isArray(body.detail)) {
    return (body.detail as ValidationItem[])
      .map((d) => `${(d.loc ?? []).filter((p) => p !== "body").join(".")}: ${d.msg ?? ""}`)
      .join(" · ");
  }
  if (typeof body.detail === "string") return body.detail;
  return fallback;
}

/** Server-side fetch to the FastAPI backend with the user's token and locale. */
export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const token = (await cookies()).get(AUTH_COOKIE)?.value;
  const { json, ...rest } = init;
  const passive = ["GET", "HEAD"].includes((rest.method ?? "GET").toUpperCase());
  const res = await fetch(`${API_URL}${path}`, {
    ...rest,
    body: json !== undefined ? JSON.stringify(json) : rest.body,
    cache: "no-store",
    headers: {
      "Accept-Language": await getLocale(),
      ...(passive ? PASSIVE_SESSION_HEADERS : {}),
      ...(json !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...rest.headers,
    },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(res.status, body.code ?? "error", errorMessage(body, res.statusText));
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

/** Like api() but returns null on 403/404 so pages can degrade gracefully per role. */
export async function apiOptional<T>(path: string): Promise<T | null> {
  try {
    return await api<T>(path);
  } catch (err) {
    if (err instanceof ApiError && (err.status === 403 || err.status === 404)) return null;
    throw err;
  }
}

export type I18n = Record<string, string>;
export type Money = string;

export type Me = {
  id: string;
  email: string;
  full_name: string;
  role: AnyRole;
  locale: string;
  permissions: string[];
  session_remaining_ms: number;
  project_restricted?: boolean;
};

export type Project = {
  id: string;
  code: string;
  name: I18n;
  description: I18n | null;
  status: string;
  city: string | null;
  address: string | null;
  latitude: string | null;
  longitude: string | null;
  completion_label: string | null;
  video_url: string | null;
  slug?: string | null;
  is_published?: boolean;
  is_featured?: boolean;
  public_price_total: boolean;
  public_price_per_m2: boolean;
  public_map: boolean;
  featured_order: number;
  public_show_availability?: boolean;
  amenities?: Record<string, string[]> | null;
  public_meta?: Record<string, string> | null;
};

/** Cover of a project for ERP pages: its first published gallery image, if any. */
export type ProjectCover = {
  project_id: string;
  code: string;
  cover_id: string | null;
  cover_illustrative: boolean;
};

/** A published gallery image of a project, in display order; the first one is the cover. */
/** Cover URL of every readable project, keyed by project id and by project code. */
export async function projectCovers(): Promise<Map<string, string | null>> {
  const rows = (await apiOptional<ProjectCover[]>("/projects/covers")) ?? [];
  const map = new Map<string, string | null>();
  for (const r of rows) {
    const src = r.cover_id ? `/api/architecture/${r.cover_id}?draft` : null;
    map.set(r.project_id, src);
    map.set(r.code, src);
  }
  return map;
}

export type GalleryImage = { id: string; illustrative: boolean; cover: boolean };

export type Unit = {
  id: string;
  building_id: string;
  building_code?: string | null;
  floor_id: string;
  code: string;
  unit_type: string;
  typology: string | null;
  net_area: string;
  gross_area: string;
  contract_area?: string | null;
  orientation: string | null;
  list_price: Money | null;
  currency: string;
  status: UnitStatus;
  plan_shape_id: string | null;
  version: number;
  floor_level: number | null;
  /** The floor's own name, e.g. {"sq": "Kati 6''"}; null when the floor has none. */
  floor_label?: I18n | null;
  is_archived?: boolean;
  entrance_code: string | null;
  project_id: string | null;
  project_code: string | null;
};

export type UnitLink = { id: string; code: string };

export type UnitDeal = {
  kind: "reservation" | "sale";
  id: string;
  status: string;
  customer_id: string | null;
  customer_name: string | null;
  expires_at: string | null;
  final_price: Money | null;
};

export type UnitDetail = Unit & {
  project_name: I18n | null;
  building_code: string | null;
  /** Merge lineage: the unit this one was merged into, or the units merged into this one. */
  merged_into?: UnitLink | null;
  merged_from?: UnitLink[];
  reservation_history: UnitDeal[];
  sales_history: UnitDeal[];
  reservation: UnitDeal | null;
  sale: UnitDeal | null;
};

export type Building = {
  id: string;
  code: string;
  name: I18n;
  floor_count: number;
  entrances: string[];
  floors: { id: string; level: number; label: I18n | null; units: number; available: number }[];
};

export type InventorySummary = {
  project_id: string;
  total_units: number;
  by_status: { status: UnitStatus; units: number; gross_area: string }[];
  unsold_area: string;
};

export type Customer = {
  id: string;
  kind: "PERSON" | "COMPANY";
  first_name: string | null;
  last_name: string | null;
  company_name: string | null;
  id_number: string | null;
  email: string | null;
  phone: string | null;
  address: string | null;
  preferred_locale: string;
  reference_code?: string | null;
  notes: string | null;
  owner_id: string | null;
  is_archived: boolean;
  created_at: string;
  display_name: string;
};

export type CustomerRow = Customer & { reservations: number; sales: number; sales_value: Money };

export type CustomerDetail = Customer & {
  activities: {
    id: string;
    kind: string;
    note: string;
    occurred_at: string;
    user_name: string | null;
  }[];
  deals: {
    kind: "reservation" | "sale";
    id: string;
    status: string;
    unit_id: string;
    unit_code: string;
    project_code: string;
    amount: Money | null;
    date: string;
  }[];
};

export type Reservation = {
  id: string;
  unit_id: string;
  customer_id: string;
  status: string;
  reserved_at: string;
  expires_at: string;
  deposit_amount: Money | null;
  closed_at: string | null;
  close_reason: string | null;
  unit_code: string | null;
  floor: number | null;
  project_code: string | null;
  project_name: I18n | null;
  customer_name: string | null;
  agent_name: string | null;
  building_code?: string | null;
  entrance_code?: string | null;
  unit_type?: string | null;
  typology?: string | null;
  gross_area?: string | null;
  contract_area?: string | null;
  list_price?: Money | null;
  list_price_per_m2?: Money | null;
  negotiated_price_per_m2?: Money | null;
  agreement_total?: Money | null;
  discount_amount?: Money | null;
  discount_pct?: string | null;
  settlement_method?: SettlementMethod | null;
  planned_bank_amount?: Money | null;
  planned_cash_amount?: Money | null;
  planned_clearing_amount?: Money | null;
  approval_status?: "NOT_REQUIRED" | "PENDING" | "APPROVED" | "REJECTED";
  approved_by_name?: string | null;
  approved_at?: string | null;
  approval_note?: string | null;
  latest_note?: string | null;
  schedule?: {
    seq: number;
    due_date: string;
    amount: Money;
    planned_method: PayMethod;
    description: string | null;
  }[];
};

export type SettlementMethod = "BANK" | "CASH" | "MIXED" | "CLEARING";
export type PayMethod = "CASH" | "BANK" | "CLEARING";

export type SaleTerms = {
  contract_type?: string | null;
  rep_number?: string | null;
  kol_number?: string | null;
  contract_area?: string | null;
  list_price_per_m2?: Money | null;
  negotiated_price_per_m2?: Money | null;
  settlement_method?: SettlementMethod | null;
  planned_bank_amount?: Money | null;
  planned_cash_amount?: Money | null;
  planned_clearing_amount?: Money | null;
  unit_released_at?: string | null;
  latest_note?: string | null;
  reservation_id?: string | null;
};

export type SaleRow = SaleTerms & {
  id: string;
  status: "DRAFT" | "CONTRACTED" | "COMPLETED" | "CANCELLED" | "REVOKED";
  unit_id: string;
  unit_code: string;
  floor: number | null;
  project_id: string;
  project_code: string;
  project_name: I18n;
  customer_id: string;
  customer_name: string;
  agent_name: string | null;
  list_price: Money;
  final_price: Money;
  discount: Money;
  currency: string;
  collected: Money;
  outstanding: Money;
  overdue: Money;
  next_due_date: string | null;
  contract_status: string | null;
  contract_number: string | null;
  created_at: string;
  signed_at: string | null;
};

export type Party = {
  name: string;
  id_number: string | null;
  address: string | null;
  email: string | null;
  phone: string | null;
};

export type InstallmentLine = {
  id: string;
  seq: number;
  due_date: string;
  amount: Money;
  paid: Money;
  status: string;
  planned_method: PayMethod;
  description?: string | null;
  days_overdue: number;
};

export type ReceiptLine = {
  id: string;
  sale_id: string;
  installment_id: string | null;
  kind: "PAYMENT" | "REVERSAL";
  reverses_receipt_id: string | null;
  amount: Money;
  method: "CASH" | "BANK";
  received_on: string;
  bank_reference: string | null;
  note: string | null;
  created_at: string;
  recorded_by_name: string | null;
  reversed?: boolean;
  unit_code?: string | null;
  project_code?: string | null;
  customer_name?: string | null;
};

export type Contract = {
  id: string;
  sale_id: string | null;
  clearing_agreement_id?: string | null;
  contract_type?: "PROMISE" | "FINAL" | "REVOCATION" | "AMENDMENT" | "CLEARING";
  parent_contract_id?: string | null;
  number: string;
  version: number;
  template_code: string;
  locale: string;
  status: string;
  issued_at: string | null;
  signed_at: string | null;
  rep_number?: string | null;
  kol_number?: string | null;
  notarized_on?: string | null;
  notary_name?: string | null;
  reference_number?: string | null;
  contract_area?: string | null;
  price_per_m2?: Money | null;
  total_amount?: Money | null;
  currency?: string;
  reason?: string | null;
  review?: Record<string, unknown> | null;
  requested_by?: string | null;
  approved_by?: string | null;
  approved_at?: string | null;
};

export type ContractRow = Contract & {
  customer_id?: string | null;
  customer_name?: string | null;
  unit_id?: string | null;
  unit_code?: string | null;
  project_id?: string | null;
  project_code?: string | null;
  sale_status?: string | null;
  clearing_number?: string | null;
  latest_note?: string | null;
  documents?: number;
};

export type SaleDetail = SaleRow & {
  cancel_reason: string | null;
  customer: Party;
  seller: Party;
  unit: {
    code: string;
    typology: string | null;
    net_area: string | null;
    gross_area: string | null;
    orientation: string | null;
  };
  installments: InstallmentLine[];
  receipts: ReceiptLine[];
  contracts: Contract[];
};

export type InstallmentRow = {
  id: string;
  sale_id: string;
  seq: number;
  due_date: string;
  amount: Money;
  paid: Money;
  balance: Money;
  status: string;
  planned_method: PayMethod;
  days_overdue: number;
  customer_id: string;
  customer_name: string;
  unit_code: string;
  project_id: string;
  project_code: string;
  sale_status: string;
};

export type AppNotification = {
  id: string;
  kind:
    | "installment_due"
    | "installment_overdue"
    | "monthly_collections"
    | "reservation_expiring"
    | "customer_request"
    | "asset_review_requested"
    | "asset_published"
    | "asset_rejected";
  payload: Record<string, string | number>;
  created_at: string;
  read_at: string | null;
};

export type ProjectStats = {
  project_id: string;
  code: string;
  name: I18n;
  city: string | null;
  completion_label: string | null;
  units: number;
  available: number;
  reserved: number;
  contracted: number;
  sold: number;
  blocked: number;
  clearing?: number;
  gross_area: string;
  unsold_area: string;
  stock_value: Money;
  sales_value: Money;
  collected: Money;
  outstanding: Money;
};

export type Dashboard = {
  currency: string;
  available_area: string;
  sold_area: string;
  clearing_count: number;
  bank_due_this_month: string;
  cash_due_this_month: string;
  bank_collected_this_month: string;
  cash_collected_this_month: string;
  generated_at: string;
  units_total: number;
  by_status: Record<UnitStatus, number>;
  gross_area: string;
  unsold_area: string;
  stock_value: Money;
  sales_count: number;
  sales_value: Money;
  collected_total: Money;
  outstanding_total: Money;
  overdue_amount: Money;
  overdue_count: number;
  due_this_month: Money;
  collected_this_month: Money;
  active_reservations: number;
  expiring_reservations: number;
  projects: ProjectStats[];
  months: { month: string; sales_value: Money; collected: Money; due: Money }[];
  upcoming: {
    sale_id: string;
    due_date: string;
    balance: Money;
    customer_name: string;
    unit_code: string;
    project_code: string;
  }[];
  recent_sales: {
    id: string;
    unit_code: string;
    project_code: string;
    customer_name: string;
    final_price: Money;
    status: string;
    created_at: string;
  }[];
};

export type DesignRequest = {
  id: string;
  unit_id: string;
  customer_id: string | null;
  title: string;
  description: string;
  status: "OPEN" | "IN_REVIEW" | "APPROVED" | "REJECTED" | "DONE";
  plan_version: number;
  created_at: string;
  updated_at: string;
  unit_code: string | null;
  project_code: string | null;
  customer_name: string | null;
  requested_by_name: string | null;
  architect_name: string | null;
  comments_count: number;
  allowed_transitions: DesignRequest["status"][];
};

export type DesignDetail = DesignRequest & {
  comments: { id: string; body: string; created_at: string; author_name: string | null }[];
};

export type UserAccount = {
  id: string;
  email: string;
  full_name: string;
  role: AnyRole;
  locale: string;
  is_active: boolean;
  created_at: string;
};

export type OutboxItem = {
  id: string;
  operation: string;
  aggregate_type: string;
  aggregate_id: string;
  status: string;
  attempts: number;
  next_attempt_at: string;
  last_error: string | null;
  sent_at: string | null;
  created_at: string;
};

export type AuditEvent = {
  id: number;
  occurred_at: string;
  actor_id: string | null;
  actor_role: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  reason: string | null;
  request_id: string | null;
};

// ------------------------------------------------------------------ v8 modules
export type Note = {
  id: string;
  entity_type: "reservation" | "sale" | "contract" | "customer" | "clearing" | "request";
  entity_id: string;
  title: string | null;
  body: string;
  visibility: "INTERNAL" | "CUSTOMER_VISIBLE";
  author_id: string | null;
  author_name?: string | null;
  created_at: string;
  updated_at: string;
};

export type DocumentItem = {
  id: string;
  doc_type: (typeof DOCUMENT_TYPES)[number];
  status: "QUARANTINE" | "AVAILABLE" | "REJECTED" | "SUPERSEDED" | "ARCHIVED";
  contract_id: string | null;
  sale_id: string | null;
  customer_id: string | null;
  unit_id: string | null;
  clearing_agreement_id: string | null;
  project_id?: string | null;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  version: number;
  replaces_id: string | null;
  scan_result: string | null;
  uploaded_by: string | null;
  uploaded_by_name?: string | null;
  archived_reason: string | null;
  customer_visible?: boolean;
  created_at: string;
};

export type RevocationReview = Record<string, unknown> & {
  collected?: Money;
  installments_open?: number;
};

export type ClearingTotals = {
  property_value: Money;
  compensation_value: Money;
  difference: Money;
  compensation_settled: Money;
  difference_settled: Money;
  compensation_remaining: Money;
  difference_remaining: Money;
};

export type ClearingRow = {
  id: string;
  number: string;
  partner_name: string;
  partner_tax_id: string | null;
  customer_id: string | null;
  customer_name: string | null;
  project_id: string;
  project_code: string;
  building_id: string | null;
  status: (typeof CLEARING_STATUSES)[number];
  agreement_date: string;
  expected_completion: string | null;
  currency: string;
  difference_settlement_method: SettlementMethod | null;
  alpha_reference: string | null;
  units_count: number;
  totals: ClearingTotals;
  latest_note: string | null;
  created_at: string;
};

export type ClearingDetail = ClearingRow & {
  created_by_name: string | null;
  approved_by_name: string | null;
  approved_at: string | null;
  cancel_reason: string | null;
  units: {
    id: string;
    unit_id: string;
    unit_code: string;
    floor: number | null;
    agreed_value: Money;
    released_at: string | null;
  }[];
  items: {
    id: string;
    category: (typeof CLEARING_CATEGORIES)[number];
    description: string;
    agreed_value: Money;
  }[];
  settlements: {
    id: string;
    kind: "COMPENSATION" | "DIFFERENCE_PAYMENT" | "REVERSAL";
    item_id: string | null;
    reverses_id: string | null;
    amount: Money;
    method: string | null;
    settled_on: string;
    reference: string | null;
    note: string | null;
    created_at: string;
    recorded_by_name: string | null;
    reversed: boolean;
  }[];
  contracts: {
    id: string;
    number: string;
    contract_type: string;
    status: string;
    rep_number: string | null;
    kol_number: string | null;
    notarized_on: string | null;
  }[];
};

export type ReportColumn = { key: string; label: string; type?: string };
export type ReportResult = {
  key: string;
  title: string;
  generated_at: string;
  columns: ReportColumn[];
  rows: Record<string, unknown>[];
  totals: Record<string, unknown> | null;
  count: number;
};
export type ReportInfo = { key: string; title: string; allowed: boolean };

export type Forecast = {
  date_from: string;
  date_to: string;
  summary: {
    expected_total: Money;
    expected_bank: Money;
    expected_cash: Money;
    expected_clearing: Money;
    actual_bank: Money;
    actual_cash: Money;
    actual_total: Money;
    clearing_compensated: Money;
    remaining_expected: Money;
    remaining_bank: Money;
    remaining_cash: Money;
    overdue_amount: Money;
    overdue_count: number;
    contracted_sales: Money;
  };
  months: {
    month: string;
    planned_bank: Money;
    planned_cash: Money;
    planned_clearing: Money;
    actual_bank: Money;
    actual_cash: Money;
    remaining: Money;
  }[];
  by_project: Record<string, unknown>[];
};

export type BuildingStats = {
  project_id: string;
  project_code: string;
  building_id: string;
  building_code: string;
  total: number;
  available: number;
  reserved: number;
  contracted: number;
  sold: number;
  clearing: number;
  blocked: number;
  unsold: number;
  available_area: string;
  unsold_area: string;
  list_price_per_m2: Money | null;
  negotiated_price_per_m2: Money | null;
  by_type?: Record<string, number>;
};

export type StatementProperty = {
  sale_id: string;
  unit_id: string;
  project_code: string;
  building_code: string;
  unit_code: string;
  unit_type: string;
  typology: string | null;
  billable_area: string;
  status: string;
  contracted_value: Money;
  collected_cash: Money;
  collected_bank: Money;
  clearing: Money;
  outstanding: Money;
  overdue: Money;
  settlement_method: SettlementMethod | null;
  [k: string]: unknown;
};

export type CustomerStatement = {
  currency?: string;
  customer: Customer;
  properties?: StatementProperty[];
  reservations?: {
    id: string;
    unit_code: string;
    project_code: string;
    reserved_at: string;
    expires_at: string;
    agreement_total: Money | null;
    approval_status: string;
    status: string;
  }[];
  payments?: {
    id: string;
    sale_id: string;
    unit_code: string;
    received_on: string;
    method: string;
    kind: string;
    amount: Money;
    reference: string | null;
  }[];
  upcoming?: StatementInstallment[];
  overdue?: StatementInstallment[];
  clearing_agreements?: {
    id: string;
    number: string;
    status: string;
    property_value: Money;
    compensation_value: Money;
    compensation_settled: Money;
    difference: Money;
  }[];
  totals?: {
    contracted_value: Money;
    collected_total: Money;
    collected_cash: Money;
    collected_bank: Money;
    clearing_compensation: Money;
    outstanding: Money;
    overdue: Money;
    properties: number;
  };
  contracts?: ContractRow[];
  documents?: DocumentItem[];
  notes?: Note[];
  alpha?: Record<string, unknown> | null;
};

export type StatementInstallment = {
  sale_id: string;
  unit_code: string;
  seq: number;
  due_date: string;
  amount: Money;
  balance: Money;
  method: string;
  days_overdue: number;
};

export type AlphaRun = {
  id: string;
  kind: string;
  mode: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  counts: Record<string, number>;
  error: string | null;
  triggered_by_name?: string | null;
};

export type AlphaStatus = {
  mode: string;
  write_enabled: boolean;
  base_host: string | null;
  credentials_configured: boolean;
  capabilities: string[];
  connection: string;
  last_run: AlphaRun | null;
  last_reconciliation: AlphaRun | null;
  outbox: Record<string, number>;
  mapped_customers: number;
  customers_with_balance: number;
};

export type AlphaMapping = {
  customer_id: string;
  customer_name: string;
  reference_code: string | null;
  external_code: string | null;
  last_synced_at: string | null;
  messaj_balance: Money;
};

export type AlphaRecon = {
  run: AlphaRun | null;
  lines: {
    customer_id: string;
    customer_name: string;
    external_code: string | null;
    messaj_balance: Money;
    alpha_balance: Money | null;
    difference: Money | null;
    status: string;
    detail: string | null;
  }[];
};

export type AlphaOutboxRow = {
  id: string;
  operation: string;
  aggregate_type: string;
  aggregate_id: string;
  status: string;
  attempts: number;
  idempotency_key: string;
  external_id: string | null;
  last_error: string | null;
  sent_at: string | null;
  confirmed_at: string | null;
  created_at: string;
};

export * from "./enums";

/** Architectural Studio asset row (GET /studio/assets, /studio/assets/{id}). */
export type StudioAsset = {
  id: string;
  kind: string;
  building_id: string;
  entrance_id: string | null;
  floor_id: string | null;
  unit_id: string | null;
  filename: string;
  width: number | null;
  height: number | null;
  version: number;
  revision: number;
  published: boolean;
  uploaded_by: string | null;
  technical_reviewer_id?: string | null;
  approved_technical_revision?: number | null;
  document_purpose?: string | null;
  common_entrances?: boolean;
  view_key?: string;
  lighting?: "DAY" | "DUSK" | "NIGHT";
  regions?: import("./public-types").Regions | null;
  style?: import("./facade-style").FacadeStyle | null;
  position: number;
  polygons: Record<string, [number, number][]>;
  illustrative: boolean;
  review_status: "DRAFT" | "PENDING_REVIEW" | "REJECTED" | "PUBLISHED" | "SUPERSEDED" | "ARCHIVED";
  review_note: string | null;
  submitted_by: string | null;
  submitted_at: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  alignment: string | null;
  processing_status: string;
  page_count: number | null;
  source_asset_id: string | null;
  size_bytes: number;
  created_at: string;
  content_type: string;
  project_id: string;
  project_code: string;
  project_name: I18n;
  building: string;
  entrance: string | null;
  floor: number | null;
  unit: string | null;
  submitted_by_name: string | null;
  reviewed_by_name: string | null;
};

export type StudioCoverage = {
  floors: number;
  floors_on_facade: number;
  floors_with_plan: number;
  units: number;
  units_mapped: number;
  units_with_plan: number;
};

export type StudioSummary = {
  states: Record<StudioAsset["review_status"], number>;
  cad_sources: number;
  realignment: number;
  mine: number;
  projects: {
    id: string;
    code: string;
    name: I18n;
    assets: number;
    pending: number;
    drafts: number;
    coverage: StudioCoverage;
  }[];
  pending: StudioAsset[];
};

export type AssetHistory = {
  at: string;
  action: string;
  actor: string | null;
  role: string | null;
  fields: string[];
  reason: string | null;
}[];

export type AssetWorkflow = {
  required: boolean;
  approved: boolean;
  reviewer: string | null;
  engineers: { id: string; name: string }[];
  recipients: { id: string; name: string }[];
  decisions: { revision: number; approved: boolean; comment: string; reviewer: string | null; at: string }[];
  comparison: null | {
    asset_id: string;
    version: number;
    file_changed: boolean;
    size_changed: boolean;
    added: number;
    removed: number;
    changed: number;
  };
  versions: {
    id: string;
    version: number;
    status: StudioAsset["review_status"];
    reviewed_at: string | null;
  }[];
};

export type ConstructionRelease = {
  id: string;
  asset_id: string;
  version: number;
  filename: string;
  issuer: string | null;
  recipient: string | null;
  issued_at: string;
  technical_revision: number;
  superseded_by_id: string | null;
  acknowledged_at: string | null;
  active: boolean;
  note: string;
};
