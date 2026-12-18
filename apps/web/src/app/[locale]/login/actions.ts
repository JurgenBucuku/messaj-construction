"use server";

import { cookies } from "next/headers";
import { getLocale, getTranslations } from "next-intl/server";
import { redirect } from "@/i18n/navigation";
import { AUTH_COOKIE, PASSIVE_SESSION_HEADERS } from "@/lib/auth-cookie";
import { api } from "@/lib/api";
import { homePath } from "@/lib/rbac";

const API_URL = process.env.API_URL ?? "http://localhost:8410/api/v1";

export type LoginState = { error?: string; ok?: boolean; devToken?: string; message?: string };

/** Only same-site relative paths are accepted as a post-login destination (no open redirect). */
function safeNext(raw: FormDataEntryValue | null): string | null {
  const v = typeof raw === "string" ? raw : "";
  if (!v.startsWith("/") || v.startsWith("//") || v.includes("\\") || v.length > 300) return null;
  // Strip a locale prefix; the navigation helper adds the current one.
  return v.replace(/^\/(sq|en)(?=\/|$)/, "") || "/";
}

async function call(path: string, body: unknown, locale: string) {
  try {
    const res = await fetch(`${API_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept-Language": locale },
      body: JSON.stringify(body),
      cache: "no-store",
    });
    return { res, body: await res.json().catch(() => ({})) };
  } catch {
    return null;
  }
}

export type EnrollmentState = { error?: string; secret?: string; challenge?: string; codes?: string[] };
export async function enrollMfa(prev: EnrollmentState, form: FormData): Promise<EnrollmentState> {
  const body = {
    email: form.get("email"),
    password: form.get("password"),
    challenge: prev.challenge,
    code: form.get("code"),
  };
  const res = await call("/auth/mfa/" + (prev.challenge ? "confirm" : "enroll"), body, await getLocale());
  if (!res?.res.ok)
    return { ...prev, error: res?.body.message ?? (await getTranslations("auth"))("apiDown") };
  return res.body;
}

export async function login(_: LoginState, form: FormData): Promise<LoginState> {
  const locale = await getLocale();
  const t = await getTranslations("auth");
  let res: Response;
  try {
    res = await fetch(`${API_URL}/auth/login`, {
      method: "POST",
      headers: { "Accept-Language": locale },
      body: new URLSearchParams({
        otp: String(form.get("otp") ?? ""),
        username: String(form.get("email") ?? ""),
        password: String(form.get("password") ?? ""),
      }),
      cache: "no-store",
    });
  } catch {
    return { error: t("apiDown") };
  }
  const body = await res.json().catch(() => ({}));
  if (res.status === 403 && body.code === "auth.email_not_verified") return { error: t("notVerified") };
  if (res.status === 429) return { error: t("rateLimited") };
  if (!res.ok) return { error: body.message ?? res.statusText };

  const store = await cookies();
  store.set(AUTH_COOKIE, body.access_token, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: body.expires_in,
  });
  const me = await fetch(`${API_URL}/auth/me`, {
    headers: { Authorization: `Bearer ${body.access_token}` },
    cache: "no-store",
  }).then((r) => r.json());
  // Return to the apartment / action the visitor started from; staff go to their home.
  // (Customers who follow a link into the ERP are sent on to /portal by its layout.)
  const target = safeNext(form.get("next")) ?? homePath(String(me.role));
  redirect({ href: target, locale });
  return {};
}

export async function register(_: LoginState, form: FormData): Promise<LoginState> {
  const locale = await getLocale();
  const t = await getTranslations("auth");
  if (form.get("password") !== form.get("password2")) return { error: t("passwordMismatch") };
  const r = await call(
    "/auth/register",
    {
      full_name: String(form.get("full_name") ?? ""),
      email: String(form.get("email") ?? ""),
      phone: String(form.get("phone") ?? "") || null,
      password: String(form.get("password") ?? ""),
      locale,
      consent: form.get("consent") === "on",
      website: String(form.get("website") ?? ""), // honeypot
    },
    locale,
  );
  if (!r) return { error: t("apiDown") };
  if (r.res.status === 429) return { error: t("rateLimited") };
  if (!r.res.ok) return { error: r.body.message ?? t("invalid") };
  return { ok: true, devToken: r.body.dev_token ?? undefined, message: t("registered") };
}

export async function verifyEmail(token: string): Promise<boolean> {
  const r = await call("/auth/verify-email", { token }, await getLocale());
  return !!r?.res.ok;
}

export async function forgot(_: LoginState, form: FormData): Promise<LoginState> {
  const locale = await getLocale();
  const t = await getTranslations("auth");
  const r = await call("/auth/password/forgot", { email: String(form.get("email") ?? "") }, locale);
  if (!r) return { error: t("apiDown") };
  if (r.res.status === 429) return { error: t("rateLimited") };
  if (!r.res.ok) return { error: r.body.message ?? t("invalid") };
  return { ok: true, devToken: r.body.dev_token ?? undefined, message: t("resetSent") };
}

export async function resetPassword(_: LoginState, form: FormData): Promise<LoginState> {
  const locale = await getLocale();
  const t = await getTranslations("auth");
  if (form.get("password") !== form.get("password2")) return { error: t("passwordMismatch") };
  const r = await call(
    "/auth/password/reset",
    { token: String(form.get("token") ?? ""), password: String(form.get("password") ?? "") },
    locale,
  );
  if (!r) return { error: t("apiDown") };
  if (!r.res.ok) return { error: t("tokenInvalid") };
  return { ok: true, message: t("resetDone") };
}

export async function logout() {
  await api("/auth/logout", { method: "POST", headers: PASSIVE_SESSION_HEADERS }).catch(() => {});
  (await cookies()).delete(AUTH_COOKIE);
  redirect({ href: "/", locale: await getLocale() });
}
