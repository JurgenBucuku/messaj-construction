"use server";

/**
 * Server Actions for every mutation. Each one calls the FastAPI backend with the user's
 * httpOnly token; the API enforces RBAC, validation and audit on every call, so these
 * functions never trust the client. Errors come back localised (Accept-Language).
 */
import { refresh } from "next/cache";
import { getLocale, getTranslations } from "next-intl/server";
import { redirect } from "@/i18n/navigation";
import type { ActionState } from "./action-state";
import { api, ApiError } from "./api";

type Act = (prev: ActionState, form: FormData) => Promise<ActionState>;

const s = (f: FormData, k: string): string | null => {
  const v = f.get(k);
  return typeof v === "string" && v.trim() !== "" ? v.trim() : null;
};
const n = (f: FormData, k: string): number | null => {
  const v = s(f, k);
  return v === null ? null : Number(v.replace(",", "."));
};

async function run(call: () => Promise<unknown>, successKey: string): Promise<ActionState> {
  try {
    await call();
  } catch (err) {
    if (err instanceof ApiError) return { error: err.message, at: Date.now() };
    throw err;
  }
  const t = await getTranslations("toast");
  refresh();
  return { ok: true, message: t(successKey as never), at: Date.now() };
}

const post = (path: string, json: unknown = {}) => api(path, { method: "POST", json });
const patch = (path: string, json: unknown) => api(path, { method: "PATCH", json });
const put = (path: string, json: unknown) => api(path, { method: "PUT", json });

/** JSON-encoded hidden fields written by client editors (schedule, split, lines). */
const j = <T>(f: FormData, k: string): T | null => {
  const v = s(f, k);
  if (v === null) return null;
  try {
    return JSON.parse(v) as T;
  } catch {
    return null;
  }
};
const bool = (f: FormData, k: string) => f.get(k) === "on" || f.get(k) === "true";

/** Negotiated terms shared by reservations and sales (FR-014/FR-015). */
function termsBody(f: FormData) {
  return {
    negotiated_price_per_m2: n(f, "negotiated_price_per_m2"),
    expected_total: n(f, "expected_total"),
    settlement_method: s(f, "settlement_method"),
    schedule: j(f, "schedule_json"),
    planned_split: j(f, "planned_split_json"),
  };
}

// ------------------------------------------------------------------ units
export const changePrice: Act = async (_, f) =>
  run(
    () =>
      patch(`/units/${s(f, "unit_id")}/price`, {
        list_price: n(f, "list_price"),
        version: n(f, "version"),
        reason: s(f, "reason"),
      }),
    "priceChanged",
  );

export const toggleBlock: Act = async (_, f) =>
  run(
    () =>
      post(`/units/${s(f, "unit_id")}/${s(f, "op") === "unblock" ? "unblock" : "block"}`, {
        version: n(f, "version"),
        reason: s(f, "reason"),
      }),
    "saved",
  );

// ------------------------------------------------------------------ reservations
export const reserveUnit: Act = async (_, f) =>
  run(
    () =>
      post("/reservations", {
        unit_id: s(f, "unit_id"),
        customer_id: s(f, "customer_id"),
        days: n(f, "days"),
        deposit_amount: n(f, "deposit_amount"),
        note: s(f, "note"),
        ...(n(f, "negotiated_price_per_m2") !== null ? termsBody(f) : {}),
      }),
    "reserved",
  );

export const updateTerms: Act = async (_, f) =>
  run(() => put(`/reservations/${s(f, "id")}/terms`, { ...termsBody(f), reason: s(f, "reason") }), "saved");

export const decideDiscount: Act = async (_, f) =>
  run(
    () =>
      post(`/reservations/${s(f, "id")}/discount-decision`, {
        approve: s(f, "decision") === "approve",
        note: s(f, "note"),
      }),
    "saved",
  );

export const convertReservation: Act = async (_, f) => {
  let id: string | undefined;
  const state = await run(async () => {
    id = ((await post(`/reservations/${s(f, "id")}/convert`)) as { sale_id: string }).sale_id;
  }, "saleCreated");
  if (state.ok && id) redirect({ href: `/sales/${id}`, locale: await getLocale() });
  return state;
};

export const releaseReservation: Act = async (_, f) =>
  run(() => post(`/reservations/${s(f, "id")}/release`, { reason: s(f, "reason") }), "released");

export const extendReservation: Act = async (_, f) =>
  run(
    () => post(`/reservations/${s(f, "id")}/extend`, { days: n(f, "days"), reason: s(f, "reason") }),
    "extended",
  );

// ------------------------------------------------------------------ customers
function customerBody(f: FormData) {
  return {
    kind: s(f, "kind") ?? "PERSON",
    first_name: s(f, "first_name"),
    last_name: s(f, "last_name"),
    company_name: s(f, "company_name"),
    id_number: s(f, "id_number"),
    email: s(f, "email"),
    phone: s(f, "phone"),
    address: s(f, "address"),
    preferred_locale: s(f, "preferred_locale") ?? "sq",
    notes: s(f, "notes"),
  };
}

export const createCustomer: Act = async (_, f) => {
  let id: string | undefined;
  const state = await run(async () => {
    id = ((await post("/customers", customerBody(f))) as { id: string }).id;
  }, "customerCreated");
  if (state.ok && id && s(f, "open") === "1")
    redirect({ href: `/customers/${id}`, locale: await getLocale() });
  return state;
};

export const updateCustomer: Act = async (_, f) =>
  run(() => patch(`/customers/${s(f, "id")}`, customerBody(f)), "saved");

export const addActivity: Act = async (_, f) =>
  run(
    () => post(`/customers/${s(f, "customer_id")}/activities`, { kind: s(f, "kind"), note: s(f, "note") }),
    "activityAdded",
  );

// ------------------------------------------------------------------ sales & contracts
export const createSale: Act = async (_, f) => {
  let id: string | undefined;
  const state = await run(async () => {
    const custom = s(f, "plan_mode") === "custom";
    const byPpm2 = s(f, "price_mode") === "ppm2";
    const sale = await post("/sales", {
      unit_id: s(f, "unit_id"),
      customer_id: s(f, "customer_id"),
      final_price: byPpm2 ? null : n(f, "final_price"),
      negotiated_price_per_m2: byPpm2 ? n(f, "negotiated_price_per_m2") : null,
      ...(custom
        ? {
            settlement_method: s(f, "settlement_method"),
            schedule: j(f, "schedule_json"),
            planned_split: j(f, "planned_split_json"),
          }
        : {
            plan: {
              down_payment: n(f, "down_payment") ?? 0,
              installments: n(f, "installments") ?? 0,
              first_due: s(f, "first_due"),
              interval_months: n(f, "interval_months") ?? 1,
              method: s(f, "method") ?? "BANK",
            },
          }),
    });
    id = (sale as { id: string }).id;
  }, "saleCreated");
  if (state.ok && id) redirect({ href: `/sales/${id}`, locale: await getLocale() });
  return state;
};

export const cancelSale: Act = async (_, f) =>
  run(() => post(`/sales/${s(f, "id")}/cancel`, { reason: s(f, "reason") }), "saleCancelled");

export const generateContract: Act = async (_, f) =>
  run(() => post(`/sales/${s(f, "id")}/contracts`, { locale: s(f, "locale") ?? "sq" }), "contractIssued");

export const signContract: Act = async (_, f) =>
  run(() => post(`/contracts/${s(f, "id")}/sign`, { signed_on: s(f, "signed_on") }), "contractSigned");

export const registerContract: Act = async (_, f) =>
  run(
    () =>
      patch(`/contracts/${s(f, "id")}/register`, {
        rep_number: s(f, "rep_number"),
        kol_number: s(f, "kol_number"),
        notarized_on: s(f, "notarized_on"),
        notary_name: s(f, "notary_name"),
        reference_number: s(f, "reference_number"),
      }),
    "saved",
  );

export const createFinalContract: Act = async (_, f) =>
  run(() => post(`/contracts/${s(f, "id")}/final`, { locale: s(f, "locale") ?? "sq" }), "contractIssued");

export const createAmendment: Act = async (_, f) =>
  run(
    () => post(`/contracts/${s(f, "id")}/amendments`, { reason: s(f, "reason"), locale: s(f, "locale") }),
    "contractIssued",
  );

export const cancelContract: Act = async (_, f) =>
  run(() => post(`/contracts/${s(f, "id")}/cancel`, { reason: s(f, "reason") }), "saved");

export const requestRevocation: Act = async (_, f) =>
  run(
    () =>
      post(`/contracts/${s(f, "id")}/revocation`, {
        reason: s(f, "reason"),
        refund_amount: n(f, "refund_amount"),
      }),
    "saved",
  );

export const decideRevocation: Act = async (_, f) =>
  run(
    () =>
      post(`/contracts/${s(f, "id")}/revocation-decision`, {
        approve: s(f, "decision") === "approve",
        collections_reviewed: bool(f, "collections_reviewed"),
        installments_reviewed: bool(f, "installments_reviewed"),
        refund_reviewed: bool(f, "refund_reviewed"),
        alpha_reviewed: bool(f, "alpha_reviewed"),
        note: s(f, "note"),
      }),
    "saved",
  );

export const releaseSaleUnit: Act = async (_, f) =>
  run(
    () =>
      post(`/sales/${s(f, "id")}/release-unit`, {
        reason: s(f, "reason"),
        refunds_settled: bool(f, "refunds_settled"),
      }),
    "released",
  );

export const settleClearingInstallment: Act = async (_, f) =>
  run(
    () =>
      post(`/installments/${s(f, "id")}/clearing-settle`, {
        reference: s(f, "reference"),
        note: s(f, "note"),
      }),
    "saved",
  );

// ------------------------------------------------------------------ notes & documents
export const addNote: Act = async (_, f) =>
  run(
    () =>
      post("/notes", {
        entity_type: s(f, "entity_type"),
        entity_id: s(f, "entity_id"),
        title: s(f, "title"),
        body: s(f, "body"),
        visibility: s(f, "visibility") ?? "INTERNAL",
      }),
    "saved",
  );

export const editNote: Act = async (_, f) =>
  run(() => patch(`/notes/${s(f, "id")}`, { body: s(f, "body"), title: s(f, "title") }), "saved");

export const uploadDocument: Act = async (_, f) => {
  const file = f.get("file");
  if (!(file instanceof File) || file.size === 0) {
    const t = await getTranslations("documents");
    return { error: t("fileRequired"), at: Date.now() };
  }
  const body = new FormData();
  body.set("file", file, file.name);
  for (const k of [
    "doc_type",
    "contract_id",
    "sale_id",
    "customer_id",
    "unit_id",
    "clearing_agreement_id",
    "project_id",
    "replaces_id",
  ]) {
    const v = s(f, k);
    if (v) body.set(k, v);
  }
  return run(() => api("/documents", { method: "POST", body }), "saved");
};

export const archiveDocument: Act = async (_, f) =>
  run(() => post(`/documents/${s(f, "id")}/archive`, { reason: s(f, "reason") }), "saved");

/** Public website content of a project (CMS). Amenities: one per line. */
export const updateProjectPublic: Act = async (_, f) => {
  const lines = (k: string) =>
    (s(f, k) ?? "")
      .split(/\r?\n/)
      .map((x) => x.trim())
      .filter(Boolean);
  return run(
    () =>
      patch(`/projects/${s(f, "id")}/public`, {
        is_published: bool(f, "is_published"),
        is_featured: bool(f, "is_featured"),
        public_price_total: bool(f, "public_price_total"),
        public_price_per_m2: bool(f, "public_price_per_m2"),
        public_map: bool(f, "public_map"),
        address: s(f, "address"),
        latitude: n(f, "latitude"),
        longitude: n(f, "longitude"),
        featured_order: n(f, "featured_order"),
        public_show_availability: bool(f, "public_show_availability"),
        slug: s(f, "slug"),
        seo_title_sq: s(f, "seo_title_sq"),
        seo_title_en: s(f, "seo_title_en"),
        seo_description_sq: s(f, "seo_description_sq"),
        seo_description_en: s(f, "seo_description_en"),
        public_contact: s(f, "public_contact"),
        construction_status: s(f, "construction_status"),
        description_sq: s(f, "description_sq") ?? "",
        description_en: s(f, "description_en") ?? "",
        video_url: s(f, "video_url") ?? "",
        amenities_sq: lines("amenities_sq"),
        amenities_en: lines("amenities_en"),
      }),
    "saved",
  );
};

/** Show / hide a document in the owning customer's portal (logged in the access history). */
export const shareDocument: Act = async (_, f) =>
  run(
    () => post(`/documents/${s(f, "id")}/share`, { customer_visible: s(f, "customer_visible") === "true" }),
    "saved",
  );

// ------------------------------------------------------------------ clearing agreements
export const createClearing: Act = async (_, f) => {
  let id: string | undefined;
  const state = await run(async () => {
    id = (
      (await post("/clearing-agreements", {
        partner_name: s(f, "partner_name"),
        partner_tax_id: s(f, "partner_tax_id"),
        customer_id: s(f, "customer_id"),
        project_id: s(f, "project_id"),
        agreement_date: s(f, "agreement_date"),
        expected_completion: s(f, "expected_completion"),
        difference_settlement_method: s(f, "difference_settlement_method"),
        units: j(f, "units_json") ?? [],
        items: j(f, "items_json") ?? [],
      })) as { id: string }
    ).id;
  }, "saved");
  if (state.ok && id) redirect({ href: `/clearing/${id}`, locale: await getLocale() });
  return state;
};

export const submitClearing: Act = async (_, f) =>
  run(() => post(`/clearing-agreements/${s(f, "id")}/submit`), "saved");

export const decideClearing: Act = async (_, f) =>
  run(
    () =>
      post(`/clearing-agreements/${s(f, "id")}/decision`, {
        approve: s(f, "decision") === "approve",
        note: s(f, "note"),
      }),
    "saved",
  );

export const cancelClearing: Act = async (_, f) =>
  run(() => post(`/clearing-agreements/${s(f, "id")}/cancel`, { reason: s(f, "reason") }), "saved");

export const recordClearingSettlement: Act = async (_, f) =>
  run(
    () =>
      post(`/clearing-agreements/${s(f, "id")}/settlements`, {
        kind: s(f, "kind"),
        amount: n(f, "amount"),
        settled_on: s(f, "settled_on"),
        item_id: s(f, "item_id"),
        method: s(f, "method"),
        reference: s(f, "reference"),
        note: s(f, "note"),
        idempotency_key: s(f, "idempotency_key"),
      }),
    "paymentRecorded",
  );

export const reverseClearingSettlement: Act = async (_, f) =>
  run(
    () => post(`/clearing-agreements/settlements/${s(f, "id")}/reverse`, { reason: s(f, "reason") }),
    "saved",
  );

export const clearingContract: Act = async (_, f) =>
  run(
    () => post(`/clearing-agreements/${s(f, "id")}/contracts`, { locale: s(f, "locale") ?? "sq" }),
    "contractIssued",
  );

// ------------------------------------------------------------------ Alpha (READ / mock only)
export const setAlphaMapping: Act = async (_, f) =>
  run(
    () =>
      put(`/integrations/alpha/mappings/${s(f, "customer_id")}`, { external_code: s(f, "external_code") }),
    "saved",
  );

export const alphaReconcile: Act = async () => run(() => post("/integrations/alpha/reconcile"), "saved");

export const alphaDispatch: Act = async () => run(() => post("/integrations/alpha/dispatch"), "saved");

export const alphaVerify: Act = async (_, f) =>
  run(() => post(`/integrations/alpha/documents/${s(f, "id")}/verify`), "saved");

export const alphaRequeue: Act = async (_, f) =>
  run(() => post(`/integrations/alpha/documents/${s(f, "id")}/requeue`), "saved");

// ------------------------------------------------------------------ collections
export const recordPayment: Act = async (_, f) =>
  run(
    () =>
      post("/receipts", {
        sale_id: s(f, "sale_id"),
        installment_id: s(f, "installment_id"),
        amount: n(f, "amount"),
        method: s(f, "method"),
        received_on: s(f, "received_on"),
        bank_reference: s(f, "bank_reference"),
        note: s(f, "note"),
        idempotency_key: s(f, "idempotency_key"),
      }),
    "paymentRecorded",
  );

export const reverseReceipt: Act = async (_, f) =>
  run(() => post(`/receipts/${s(f, "id")}/reverse`, { reason: s(f, "reason") }), "receiptReversed");

export const runReminders: Act = async () => run(() => post("/notifications/run"), "remindersRun");

export const markAllRead: Act = async () => run(() => post("/notifications/read-all"), "saved");

// ------------------------------------------------------------------ design requests
export const createDesign: Act = async (_, f) => {
  let id: string | undefined;
  const state = await run(async () => {
    id = (
      (await post("/design-requests", {
        unit_id: s(f, "unit_id"),
        customer_id: s(f, "customer_id"),
        title: s(f, "title"),
        description: s(f, "description"),
      })) as { id: string }
    ).id;
  }, "designCreated");
  if (state.ok && id && s(f, "open") === "1") redirect({ href: `/design/${id}`, locale: await getLocale() });
  return state;
};

export const commentDesign: Act = async (_, f) =>
  run(() => post(`/design-requests/${s(f, "id")}/comments`, { body: s(f, "body") }), "commentAdded");

export const changeDesignStatus: Act = async (_, f) =>
  run(
    () => post(`/design-requests/${s(f, "id")}/status`, { status: s(f, "status"), comment: s(f, "comment") }),
    "statusChanged",
  );

// ------------------------------------------------------------------ admin
export const createUser: Act = async (_, f) =>
  run(
    () =>
      post("/users", {
        email: s(f, "email"),
        full_name: s(f, "full_name"),
        role: s(f, "role"),
        locale: s(f, "locale") ?? "sq",
        password: s(f, "password"),
      }),
    "userCreated",
  );

export const updateUserAccess: Act = async (_, f) => {
  const restricted = s(f, "scope") === "restricted";
  return run(
    () =>
      put(`/users/${s(f, "id")}/projects`, {
        restricted,
        project_ids: restricted ? f.getAll("project_ids") : [],
        unit_ids: restricted ? f.getAll("unit_ids") : [],
      }),
    "saved",
  );
};

export const updateUser: Act = async (_, f) =>
  run(
    () =>
      patch(`/users/${s(f, "id")}`, {
        full_name: s(f, "full_name"),
        role: s(f, "role"),
        is_active: s(f, "is_active") === null ? undefined : s(f, "is_active") === "true",
        password: s(f, "password"),
      }),
    "saved",
  );

export const retryOutbox: Act = async (_, f) =>
  run(() => post(`/integrations/outbox/${s(f, "id")}/retry`), "saved");

// ------------------------------------------------------------------ Customer Requests (staff)
export const assignRequest: Act = async (_, f) =>
  run(() => post(`/requests/${s(f, "id")}/assign`, { user_id: s(f, "user_id") }), "saved");

export const claimRequest: Act = async (_, f) => run(() => post(`/requests/${s(f, "id")}/claim`), "saved");

export const uploadArchitecture: Act = async (_, f) => {
  const data = new FormData();
  for (const key of [
    "file",
    "building_id",
    "entrance",
    "floor_id",
    "unit_id",
    "kind",
    "source_asset_id",
    "common_entrances",
    "document_purpose",
    "document_for_id",
    "view_key",
    "lighting",
  ]) {
    const value = f.get(key);
    if (value) data.set(key, value);
  }
  return run(() => api("/architecture", { method: "POST", body: data }), "saved");
};
export const saveArchitecture: Act = async (_, f) =>
  run(
    () =>
      put("/architecture/" + s(f, "id"), {
        revision: n(f, "revision"),
        ...(s(f, "regions") ? { regions: j(f, "regions") } : { polygons: j(f, "polygons") }),
        ...(s(f, "style") ? { style: j(f, "style") } : {}),
        position: n(f, "position") ?? 0,
      }),
    "saved",
  );

/** Hover colour and effect of a facade; also allowed while it is published. */
export const saveFacadeStyle: Act = async (_, f) =>
  run(
    () =>
      patch("/architecture/" + s(f, "id") + "/style", {
        revision: n(f, "revision"),
        style: j(f, "style"),
      }),
    "saved",
  );

export const reorderArchitecture: Act = async (_, f) =>
  run(
    () =>
      patch("/architecture/" + s(f, "id") + "/position", {
        revision: n(f, "revision"),
        position: n(f, "position"),
      }),
    "saved",
  );

/** Make a published gallery image the project cover (ERP and public site). */
export const setProjectCover: Act = async (_, f) =>
  run(() => post("/architecture/" + s(f, "id") + "/cover"), "saved");

const SITE_TEXTS = ["title", "introduction", "about", "contact", "explore_label", "find_label", "experience"];
const SITE_SHARED = [
  "phone",
  "email",
  "office_address",
  "facebook_url",
  "instagram_url",
  "linkedin_url",
  "youtube_url",
  "hero_image_url",
  "hero_video_url",
];
/** Homepage CMS: texts per language; contact, social, media and statistics shared by both. */
export const saveWebsite: Act = async (_, f) => {
  const shared = {
    ...Object.fromEntries(SITE_SHARED.map((key) => [key, s(f, key) ?? ""])),
    show_stats: bool(f, "show_stats"),
    years_experience: n(f, "years_experience"),
  };
  const copy = Object.fromEntries(
    ["sq", "en"].map((lang) => [
      lang,
      { ...Object.fromEntries(SITE_TEXTS.map((key) => [key, s(f, `${lang}_${key}`) ?? ""])), ...shared },
    ]),
  );
  return run(() => post("/website/draft?publish=" + bool(f, "publish"), copy), "saved");
};

export const saveRequestRoute: Act = async (_, f) =>
  run(
    () =>
      post("/requests/routing", {
        kind: s(f, "kind"),
        project_id: s(f, "project_id"),
        recipient_id: s(f, "recipient_id"),
        auto_assign: bool(f, "auto_assign"),
      }),
    "saved",
  );

export const setRequestStatus: Act = async (_, f) =>
  run(
    () =>
      post(`/requests/${s(f, "id")}/status`, {
        status: s(f, "status"),
        note: s(f, "note"),
        proposed_price_per_m2: s(f, "proposed_price_per_m2"),
        proposed_due_date: s(f, "proposed_due_date"),
      }),
    "saved",
  );

export const approveRequest: Act = async (_, f) =>
  run(
    () =>
      post(`/requests/${s(f, "id")}/approve`, {
        days: n(f, "days"),
        negotiated_price_per_m2: n(f, "negotiated_price_per_m2"),
        note: s(f, "note"),
      }),
    "saved",
  );

// ------------------------------------------------------------------ Customer Portal
export const portalRequest: Act = async (_, f) =>
  run(
    () =>
      post("/portal/requests", {
        kind: s(f, "kind"),
        unit_id: s(f, "unit_id"),
        message: s(f, "message"),
        preferred_date: s(f, "preferred_date"),
        preferred_slot: s(f, "preferred_slot"),
      }),
    "requestSent",
  );

export const cancelPortalRequest: Act = async (_, f) =>
  run(() => post(`/portal/requests/${s(f, "id")}/cancel`), "saved");

export async function mergeFavorites(ids: string[]): Promise<string[] | null> {
  try {
    const existing = await api<string[]>("/portal/favorites");
    for (const id of [...new Set(ids)].slice(0, 50)) {
      if (/^[0-9a-f-]{36}$/i.test(id) && !existing.includes(id)) await syncFavorite(id, true);
    }
    return await api<string[]>("/portal/favorites");
  } catch {
    return null;
  }
}

/** Account favorites for signed-in customers (anonymous visitors keep them locally). */
export async function syncFavorite(unitId: string, on: boolean): Promise<boolean> {
  try {
    await api(`/portal/favorites/${encodeURIComponent(unitId)}`, { method: on ? "PUT" : "DELETE" });
    return true;
  } catch {
    return false;
  }
}

// ------------------------------------------------------------------ Public website
/** Anonymous inquiry (contact, information, visit): no token is sent. */
export const publicInquiry: Act = async (_, f) => {
  const locale = await getLocale();
  const t = await getTranslations("toast");
  const base = process.env.API_URL ?? "http://localhost:8410/api/v1";
  try {
    const res = await fetch(`${base}/public/inquiries`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept-Language": locale },
      cache: "no-store",
      body: JSON.stringify({
        kind: s(f, "kind") ?? "CONTACT",
        name: s(f, "name") ?? "",
        email: s(f, "email") ?? "",
        phone: s(f, "phone"),
        message: s(f, "message"),
        unit_id: s(f, "unit_id"),
        project: s(f, "project"),
        preferred_date: s(f, "preferred_date"),
        preferred_slot: s(f, "preferred_slot"),
        locale,
        consent: bool(f, "consent"),
        website: s(f, "website"),
      }),
    });
    const body = await res.json().catch(() => ({}));
    if (res.status === 429) return { error: t("rateLimited"), at: Date.now() };
    if (!res.ok) {
      const detail = Array.isArray(body.detail) ? t("checkFields") : body.message;
      return { error: detail ?? res.statusText, at: Date.now() };
    }
    return {
      ok: true,
      message: body.reference ? t("inquirySent", { ref: body.reference }) : t("requestSent"),
      at: Date.now(),
    };
  } catch {
    return { error: t("apiDown"), at: Date.now() };
  }
};

// ------------------------------------------------------------------ Project Import Center
/** Confirm a validated inventory import (the API re-validates in one transaction). */
export const applyImport: Act = async (_, f) => run(() => post(`/imports/${s(f, "id")}/apply`), "saved");
export const cancelImport: Act = async (_, f) => run(() => post(`/imports/${s(f, "id")}/cancel`), "saved");
/**
 * Import the stored file of an earlier batch again: a new dry run against today's inventory,
 * opened in the preview. Nothing is written until that new batch is confirmed.
 */
export const reimportInventory: Act = async (_, f) => {
  let created: { id?: string; project_id?: string | null } = {};
  const state = await run(async () => {
    created = (await post(`/imports/${s(f, "id")}/reimport`)) as typeof created;
  }, "reimported");
  if (!state.ok || !created.id) return state;
  const query = new URLSearchParams({ tab: "inventory", batch: created.id });
  const project = s(f, "project_id") ?? created.project_id;
  if (project) query.set("project", project);
  redirect({ href: `/projects/import?${query}`, locale: await getLocale() });
  return state;
};
export const activateTemplate: Act = async (_, f) =>
  run(() => post(`/contract-templates/${s(f, "id")}/activate`), "saved");
/** Architect submits a mapped draft for publication review; publishers may reject it. */
export const submitAsset: Act = async (_, f) =>
  run(
    () =>
      post(`/architecture/${s(f, "id")}/submit`, {
        note: s(f, "note") ?? "",
        confirm_alignment: bool(f, "confirm_alignment"),
        technical_reviewer_id: s(f, "technical_reviewer_id") ?? null,
      }),
    "saved",
  );
/** Publisher approves a pending asset (the previous published version is replaced now). */
export const approveAsset: Act = async (_, f) =>
  run(
    () =>
      post(`/architecture/${s(f, "id")}/approve`, {
        revision: n(f, "revision") ?? null,
        note: s(f, "note") ?? "",
        exclusions: Object.fromEntries(
          [...f.entries()]
            .filter(([key, reason]) => key.startsWith("exclude:") && String(reason).trim())
            .map(([key, reason]) => [key.slice(8), String(reason).trim()]),
        ),
      }),
    "saved",
  );
/** Architect publishes an own photo or plan in one step (the API refuses technical documents). */
export const publishAsset: Act = async (_, f) =>
  run(
    () =>
      post(`/architecture/${s(f, "id")}/publish`, {
        revision: n(f, "revision") ?? null,
        note: s(f, "note") ?? "",
        confirm_alignment: bool(f, "confirm_alignment"),
        exclusions: Object.fromEntries(
          [...f.entries()]
            .filter(([key, reason]) => key.startsWith("exclude:") && String(reason).trim())
            .map(([key, reason]) => [key.slice(8), String(reason).trim()]),
        ),
      }),
    "saved",
  );
export const archiveAsset: Act = async (_, f) =>
  run(() => post(`/architecture/${s(f, "id")}/archive`, { note: s(f, "note") ?? "" }), "saved");
/** Copy the published geometry into a same-size replacement draft (alignment still confirmed). */
/** Start an editable draft of a published drawing from the same file (no new upload). */
export const editPublishedCopy: Act = async (_, f) => {
  let id: string | undefined;
  const state = await run(async () => {
    id = ((await post(`/architecture-configuration/${s(f, "id")}/edit-copy`)) as { id: string }).id;
  }, "saved");
  return state.ok ? { ...state, id } : state;
};
export const inheritGeometry: Act = async (_, f) =>
  run(() => post(`/architecture/${s(f, "id")}/inherit-geometry`), "saved");
export const markNotificationRead: Act = async (_, f) =>
  run(() => post(`/notifications/${s(f, "id")}/read`), "saved");
export const rejectAsset: Act = async (_, f) =>
  run(() => post(`/architecture/${s(f, "id")}/reject`, { note: s(f, "note") ?? "" }), "saved");
export const decideTechnical: Act = async (_, f) =>
  run(
    () =>
      post(`/architecture/${s(f, "id")}/technical-decision`, {
        revision: n(f, "revision"),
        approved: s(f, "decision") === "approve",
        comment: s(f, "comment"),
      }),
    "saved",
  );
export const issueConstruction: Act = async (_, f) =>
  run(
    () =>
      post(`/architecture/${s(f, "id")}/construction-release`, {
        recipient_id: s(f, "recipient_id"),
        note: s(f, "note"),
      }),
    "saved",
  );
export const acknowledgeConstruction: Act = async (_, f) =>
  run(() => post(`/architecture-construction/${s(f, "id")}/acknowledge`), "saved");
export const restoreArchitecture: Act = async (_, f) =>
  run(() => post(`/architecture/${s(f, "id")}/restore`, { reason: s(f, "reason") }), "saved");
export const linkDesignArchitecture: Act = async (_, f) =>
  run(
    () =>
      api(`/design-requests/${s(f, "id")}/architecture`, {
        method: "PUT",
        json: {
          original_asset_id: s(f, "original_asset_id"),
          proposed_asset_id: s(f, "proposed_asset_id"),
          related_sale_id: s(f, "related_sale_id"),
        },
      }),
    "saved",
  );

// ------------------------------------------------------------------ manual project authoring
// The API validates every field with the same rules as the inventory import (ADR 0014) and
// answers with localised issue messages; warnings (e.g. net area above gross) are appended.
type Saved = { id?: string; warnings?: { message: string }[] };

const fields = (f: FormData, keys: string[]) => Object.fromEntries(keys.map((k) => [k, s(f, k)]));

async function saveWithWarnings(call: () => Promise<Saved>, successKey: string): Promise<ActionState> {
  let saved: Saved = {};
  const state = await run(async () => {
    saved = await call();
  }, successKey);
  const warnings = (saved.warnings ?? []).map((w) => w.message).join(" · ");
  return state.ok && warnings ? { ...state, message: `${state.message} ${warnings}` } : state;
}

const PROJECT_FIELDS = ["name_sq", "name_en", "city", "address", "latitude", "longitude", "status"];

export const createProject: Act = async (_, f) => {
  let id: string | undefined;
  const state = await saveWithWarnings(async () => {
    const saved = await post("/projects", fields(f, ["project_code", ...PROJECT_FIELDS]));
    id = (saved as Saved).id;
    return saved as Saved;
  }, "projectCreated");
  if (state.ok && id) redirect({ href: `/projects/${id}/structure`, locale: await getLocale() });
  return state;
};

export const updateProject: Act = async (_, f) =>
  saveWithWarnings(
    () => patch(`/projects/${s(f, "id")}`, fields(f, PROJECT_FIELDS)) as Promise<Saved>,
    "saved",
  );

export const createBuilding: Act = async (_, f) =>
  run(
    () =>
      post(`/projects/${s(f, "project_id")}/buildings`, fields(f, ["building_code", "name_sq", "name_en"])),
    "saved",
  );

export const updateBuilding: Act = async (_, f) =>
  run(() => patch(`/buildings/${s(f, "id")}`, fields(f, ["name_sq", "name_en"])), "saved");

export const createEntrance: Act = async (_, f) =>
  run(() => post(`/buildings/${s(f, "building_id")}/entrances`, fields(f, ["entrance_code"])), "saved");

export const createFloor: Act = async (_, f) =>
  run(
    () =>
      post(`/buildings/${s(f, "building_id")}/floors`, fields(f, ["floor_level", "label_sq", "label_en"])),
    "saved",
  );

export const updateFloor: Act = async (_, f) =>
  run(() => patch(`/floors/${s(f, "id")}`, fields(f, ["label_sq", "label_en"])), "saved");

const UNIT_FIELDS = [
  "entrance_code",
  "property_type",
  "typology",
  "net_area",
  "gross_area",
  "contract_area",
  "orientation",
  "currency",
  "pricing_method",
  "price_per_m2",
  "fixed_price",
  "notes",
];

export const createUnit: Act = async (_, f) =>
  saveWithWarnings(
    () =>
      post(
        `/floors/${s(f, "floor_id")}/units`,
        fields(f, ["unit_code", "status", ...UNIT_FIELDS]),
      ) as Promise<Saved>,
    "saved",
  );

export const updateUnit: Act = async (_, f) =>
  saveWithWarnings(
    () =>
      patch(`/units/${s(f, "id")}`, {
        ...fields(f, [...UNIT_FIELDS, "floor_id", "reason"]),
        version: n(f, "version"),
      }) as Promise<Saved>,
    "saved",
  );

/** Give a unit the code the company registers (e.g. studios "Q2/BK1A1"); audited, with a reason. */
export const renameUnitCode: Act = async (_, f) =>
  run(
    () =>
      post(`/units/${s(f, "id")}/code`, {
        code: s(f, "code"),
        version: n(f, "version"),
        reason: s(f, "reason"),
      }),
    "unitCodeChanged",
  );

/**
 * Combine two or more free units of one floor into a new unit. The sources are archived (never
 * deleted) and their floor-plan regions move to a draft of the plan for the architect to check.
 */
export const mergeUnits: Act = async (_, f) => {
  const ids = f.getAll("unit_ids").filter((v): v is string => typeof v === "string" && v !== "");
  let moved = 0;
  const state = await run(async () => {
    const saved = (await post("/units/merge", {
      unit_ids: ids,
      ...fields(f, ["code", "typology", "notes", "reason"]),
    })) as { plan_regions_moved?: number };
    moved = saved.plan_regions_moved ?? 0;
  }, "unitsMerged");
  if (!state.ok || moved === 0) return state;
  const t = await getTranslations("toast");
  return { ...state, message: `${state.message} ${t("planDraftOpened", { count: moved })}` };
};

/** Undo a merge: the merged unit is archived and the original units come back. */
export const unmergeUnit: Act = async (_, f) =>
  run(() => post(`/units/${s(f, "id")}/unmerge`, { reason: s(f, "reason") }), "unitSplit");

/** Archive or restore a building, entrance, floor or unit (never a delete). */
export const archiveStructure: Act = async (_, f) => {
  const kind = s(f, "kind");
  if (!kind || !["buildings", "entrances", "floors", "units"].includes(kind)) {
    return { error: (await getTranslations("toast"))("checkFields"), at: Date.now() };
  }
  const op = s(f, "op") === "restore" ? "restore" : "archive";
  return run(() => post(`/${kind}/${s(f, "id")}/${op}`, { reason: s(f, "reason") }), "saved");
};
