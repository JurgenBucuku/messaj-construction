"use client";

import { ArrowRight, Eye, EyeOff, Loader2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useActionState, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { cn } from "@/lib/utils";
import { enrollMfa, type EnrollmentState, login, type LoginState } from "./actions";

const DEMO = [
  ["ADMIN", "admin@messaj.demo"],
  ["SALES_MANAGER", "manager@messaj.demo"],
  ["SALES_AGENT", "agent@messaj.demo"],
  ["FINANCE", "finance@messaj.demo"],
  ["ARCHITECT", "architect@messaj.demo"],
  ["VIEWER", "viewer@messaj.demo"],
  ["CUSTOMER", "customer@messaj.demo"],
] as const;

export function LoginForm({ next, defaultEmail }: { next?: string; defaultEmail?: string }) {
  const t = useTranslations();
  const [state, action, pending] = useActionState<LoginState, FormData>(login, {});
  const [email, setEmail] = useState(defaultEmail ?? (next ? "customer@messaj.demo" : "admin@messaj.demo"));
  const [show, setShow] = useState(false);
  const [enroll, setup, busy] = useActionState<EnrollmentState, FormData>(enrollMfa, {});
  return (
    <>
      <form action={action} className="grid gap-5">
        {next && <input type="hidden" name="next" value={next} />}
        <fieldset className="grid gap-2">
          <legend className="mb-2 text-xs font-semibold text-foreground/80">{t("login.demoRole")}</legend>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {DEMO.map(([role, mail]) => (
              <button
                key={role}
                type="button"
                aria-pressed={email === mail}
                onClick={() => setEmail(mail)}
                className={cn(
                  "rounded-lg border px-3 py-2 text-left text-xs font-semibold transition-all",
                  email === mail
                    ? "border-primary bg-secondary text-secondary-foreground shadow-[0_0_0_3px_rgb(10_143_128/0.15)]"
                    : "border-border bg-card hover:border-primary/40",
                )}
              >
                {t(`roles.${role}`)}
              </button>
            ))}
          </div>
        </fieldset>
        <label className="grid gap-1.5 text-xs font-semibold text-foreground/80">
          {t("login.email")}
          <Input
            name="email"
            type="email"
            required
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="h-11"
          />
        </label>
        <label className="grid gap-1.5 text-xs font-semibold text-foreground/80">
          {t("login.password")}
          <span className="relative">
            <Input
              name="password"
              type={show ? "text" : "password"}
              required
              autoComplete="current-password"
              aria-invalid={state.error ? true : undefined}
              className="h-11 pr-11"
            />
            <button
              type="button"
              onClick={() => setShow((v) => !v)}
              aria-label={show ? t("login.hide") : t("login.show")}
              aria-pressed={show}
              className="absolute top-1/2 right-2 grid size-8 -translate-y-1/2 place-items-center rounded-md text-muted-foreground hover:text-foreground"
            >
              {show ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
            </button>
          </span>
        </label>
        <label className="grid gap-1 text-xs">
          {t("mfa.code")}
          <Input name="otp" autoComplete="one-time-code" maxLength={64} />
        </label>
        {state.error && (
          <p
            role="alert"
            className="rounded-md border border-destructive/30 bg-destructive-soft px-3 py-2 text-sm font-medium text-destructive"
          >
            {state.error}
          </p>
        )}
        <Button type="submit" size="lg" disabled={pending} className="h-12 justify-between text-[15px]">
          {t("login.submit")}
          {pending ? <Loader2 className="animate-spin" aria-hidden /> : <ArrowRight aria-hidden />}
        </Button>
        <p className="text-xs text-muted-foreground">{t("login.demoHint")}</p>
      </form>
      <details className="mt-4">
        <summary>{t("mfa.setup")}</summary>
        {enroll.codes ? (
          <div>
            <p>{t("mfa.keep")}</p>
            <ul>
              {enroll.codes.map((c) => (
                <li key={c}>
                  <code>{c}</code>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <form action={setup} className="mt-3 grid gap-3">
            <label>
              {t("login.email")}
              <Input name="email" type="email" required defaultValue={email} />
            </label>
            <label>
              {t("login.password")}
              <Input name="password" type="password" autoComplete="current-password" required />
            </label>
            {enroll.secret && (
              <>
                <p>
                  {t("mfa.secret")} <code>{enroll.secret}</code>
                </p>
                <label>
                  {t("mfa.code")}
                  <Input name="code" inputMode="numeric" required minLength={6} maxLength={6} />
                </label>
              </>
            )}
            {enroll.error && <p role="alert">{enroll.error}</p>}
            <Button disabled={busy}>{t("mfa.setup")}</Button>
          </form>
        )}
      </details>
    </>
  );
}
