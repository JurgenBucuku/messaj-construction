"use client";

import { Loader2, MailCheck } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useActionState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { Link } from "@/i18n/navigation";
import { forgot, type LoginState, register, resetPassword } from "./actions";

function Alert({ state }: { state: LoginState }) {
  if (state.error)
    return (
      <p
        role="alert"
        className="rounded-md border border-destructive/30 bg-destructive-soft px-3 py-2 text-sm font-medium text-destructive"
      >
        {state.error}
      </p>
    );
  return null;
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="grid gap-1.5 text-xs font-semibold text-foreground/80">
      {label}
      {children}
    </label>
  );
}

/** Dev/staging only: the API returns the token because no mail service runs there. */
function DevToken({ href, label }: { href: string; label: string }) {
  const locale = useLocale();
  // Plain <a>, not <Link>: a prefetch must never consume a single-use token.
  return (
    <a
      href={`/${locale}${href}`}
      className="text-sm font-bold text-primary underline dark:text-secondary-foreground"
    >
      {label}
    </a>
  );
}

export function RegisterForm({ next }: { next?: string }) {
  const t = useTranslations("auth");
  const [state, action, pending] = useActionState<LoginState, FormData>(register, {});
  const nextQs = next ? `&next=${encodeURIComponent(next)}` : "";
  if (state.ok)
    return (
      <div role="status" className="grid gap-3 rounded-xl border border-border bg-card p-5">
        <MailCheck className="size-6 text-primary" aria-hidden />
        <p className="text-sm">{state.message}</p>
        {state.devToken && (
          <DevToken
            href={`/login?verify=${encodeURIComponent(state.devToken)}${nextQs}`}
            label={t("devVerify")}
          />
        )}
      </div>
    );
  return (
    <form action={action} className="grid gap-4">
      <Field label={t("fullName")}>
        <Input name="full_name" required minLength={2} maxLength={200} autoComplete="name" className="h-11" />
      </Field>
      <Field label={t("email")}>
        <Input name="email" type="email" required autoComplete="email" className="h-11" />
      </Field>
      <Field label={t("phone")}>
        <Input name="phone" type="tel" maxLength={32} autoComplete="tel" className="h-11" />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("password")}>
          <Input
            name="password"
            type="password"
            required
            minLength={10}
            autoComplete="new-password"
            className="h-11"
          />
        </Field>
        <Field label={t("password2")}>
          <Input
            name="password2"
            type="password"
            required
            minLength={10}
            autoComplete="new-password"
            className="h-11"
          />
        </Field>
      </div>
      <p className="text-[11px] text-muted-foreground">{t("passwordHint")}</p>
      {/* Honeypot: hidden from people and assistive tech, bots fill it in. */}
      <input type="text" name="website" tabIndex={-1} autoComplete="off" aria-hidden className="hidden" />
      <label className="flex items-start gap-2 text-xs text-muted-foreground">
        <input type="checkbox" name="consent" required className="mt-0.5 size-4 accent-[var(--primary)]" />
        {t("consent")}
      </label>
      <Alert state={state} />
      <Button type="submit" size="lg" disabled={pending} className="h-12">
        {pending && <Loader2 className="animate-spin" aria-hidden />} {t("createAccount")}
      </Button>
      <p className="text-[11px] text-muted-foreground">{t("customerOnly")}</p>
    </form>
  );
}

export function ForgotForm() {
  const t = useTranslations("auth");
  const [state, action, pending] = useActionState<LoginState, FormData>(forgot, {});
  if (state.ok)
    return (
      <div role="status" className="grid gap-3 rounded-xl border border-border bg-card p-5">
        <p className="text-sm">{state.message}</p>
        {state.devToken && (
          <DevToken
            href={`/login?mode=reset&token=${encodeURIComponent(state.devToken)}`}
            label={t("devReset")}
          />
        )}
      </div>
    );
  return (
    <form action={action} className="grid gap-4">
      <Field label={t("email")}>
        <Input name="email" type="email" required autoComplete="email" className="h-11" />
      </Field>
      <Alert state={state} />
      <Button type="submit" size="lg" disabled={pending} className="h-12">
        {pending && <Loader2 className="animate-spin" aria-hidden />} {t("sendReset")}
      </Button>
    </form>
  );
}

export function ResetForm({ token }: { token: string }) {
  const t = useTranslations("auth");
  const [state, action, pending] = useActionState<LoginState, FormData>(resetPassword, {});
  if (state.ok)
    return (
      <div role="status" className="grid gap-3 rounded-xl border border-border bg-card p-5">
        <p className="text-sm">{state.message}</p>
        <Link
          href="/login"
          className="text-sm font-bold text-primary underline dark:text-secondary-foreground"
        >
          {t("toLogin")}
        </Link>
      </div>
    );
  return (
    <form action={action} className="grid gap-4">
      <input type="hidden" name="token" value={token} />
      <Field label={t("newPassword")}>
        <Input
          name="password"
          type="password"
          required
          minLength={10}
          autoComplete="new-password"
          className="h-11"
        />
      </Field>
      <Field label={t("password2")}>
        <Input
          name="password2"
          type="password"
          required
          minLength={10}
          autoComplete="new-password"
          className="h-11"
        />
      </Field>
      <Alert state={state} />
      <Button type="submit" size="lg" disabled={pending} className="h-12">
        {pending && <Loader2 className="animate-spin" aria-hidden />} {t("setPassword")}
      </Button>
    </form>
  );
}
