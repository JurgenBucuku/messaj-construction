import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { LocaleSwitcher } from "@/components/shell/locale-switcher";
import { ThemeToggle } from "@/components/theme/theme-toggle";
import { Link } from "@/i18n/navigation";
import { cn } from "@/lib/utils";
import { verifyEmail } from "./actions";
import { ForgotForm, RegisterForm, ResetForm } from "./auth-forms";
import { LoginForm } from "./login-form";

const MODES = ["login", "register", "forgot", "reset"] as const;

// Authentication pages are never indexed.
export const metadata: Metadata = { robots: { index: false, follow: false } };

/** Unified authentication entry point for staff and customers (one account system). */
export default async function LoginPage({ params, searchParams }: PageProps<"/[locale]/login">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const one = (k: string) => (typeof sp[k] === "string" ? (sp[k] as string) : "");
  const mode = (MODES as readonly string[]).includes(one("mode")) ? one("mode") : "login";
  const next = one("next") || undefined;
  const expired = one("expired") === "1";
  const verified = one("verify") ? await verifyEmail(one("verify")) : null;
  const t = await getTranslations("login");
  const ta = await getTranslations("auth");
  const nextQs = next ? `&next=${encodeURIComponent(next)}` : "";
  return (
    <main className="grid min-h-screen lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
      <section className="bg-blueprint bg-glow relative flex flex-col px-6 py-8 sm:px-14 lg:px-20">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="grid size-11 place-items-center rounded-xl bg-[linear-gradient(145deg,#38d3b2,#087d74)] shadow-[0_10px_30px_rgb(10_143_128/0.4)]">
              <svg viewBox="0 0 24 24" className="size-5 text-white" aria-hidden>
                <path d="M4 20V9l8-5 8 5v11h-5v-6H9v6z" fill="currentColor" />
              </svg>
            </div>
            <div className="leading-tight">
              <b className="font-display block text-2xl font-semibold">Messaj Construction</b>
              <span className="text-[10px] font-bold tracking-[0.18em] text-muted-foreground uppercase">
                Real Estate · Albania
              </span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <LocaleSwitcher />
          </div>
        </div>

        <div className="mx-auto my-auto w-full max-w-md py-12">
          <Link
            href="/"
            className="mb-6 inline-block text-xs font-semibold text-muted-foreground hover:text-foreground"
          >
            ← {t("backToSite")}
          </Link>
          <p className="text-[11px] font-extrabold tracking-[0.2em] text-primary uppercase dark:text-secondary-foreground">
            {t("kicker")}
          </p>
          <h1 className="font-display mt-3 text-[44px] leading-[1.02] font-medium text-balance sm:text-[54px]">
            {t("title")}
          </h1>
          <p className="mt-4 text-[15px] leading-relaxed text-muted-foreground">{t("subtitle")}</p>
          {(expired || next) && (
            <p
              role="status"
              className="mt-5 rounded-lg border border-primary/30 bg-secondary px-3 py-2 text-xs font-medium text-secondary-foreground"
            >
              {ta(expired ? "sessionExpired" : "continueHint")}
            </p>
          )}
          {verified !== null && (
            <p
              role="status"
              className={cn(
                "mt-5 rounded-lg px-3 py-2 text-xs font-medium",
                verified ? "bg-success-soft text-success" : "bg-destructive-soft text-destructive",
              )}
            >
              {verified ? ta("verified") : ta("tokenInvalid")}
            </p>
          )}
          {(mode === "login" || mode === "register") && (
            <nav aria-label={ta("tabs")} className="mt-7 inline-flex gap-1 rounded-full bg-muted p-1">
              {(["login", "register"] as const).map((m) => (
                <Link
                  key={m}
                  href={`/login?mode=${m}${nextQs}`}
                  aria-current={mode === m ? "page" : undefined}
                  className={cn(
                    "rounded-full px-4 py-1.5 text-sm font-semibold",
                    mode === m ? "bg-card shadow-sm" : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {ta(`tab.${m}`)}
                </Link>
              ))}
            </nav>
          )}
          <div className="mt-6">
            {mode === "register" ? (
              <RegisterForm next={next} />
            ) : mode === "forgot" ? (
              <ForgotForm />
            ) : mode === "reset" ? (
              <ResetForm token={one("token")} />
            ) : (
              <LoginForm next={next} />
            )}
          </div>
          {mode === "login" && (
            <Link
              href="/login?mode=forgot"
              className="mt-4 inline-block text-xs font-semibold text-muted-foreground hover:text-foreground"
            >
              {ta("forgot")}
            </Link>
          )}
          {(mode === "forgot" || mode === "reset") && (
            <Link
              href="/login"
              className="mt-4 inline-block text-xs font-semibold text-muted-foreground hover:text-foreground"
            >
              ← {ta("toLogin")}
            </Link>
          )}
        </div>
        <p className="text-[11px] text-muted-foreground">{t("footer")}</p>
      </section>

      <section className="relative hidden overflow-hidden bg-nav lg:block" aria-hidden>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/media/login.webp" alt="" className="animate-drift absolute inset-0 size-full object-cover" />
        <div className="absolute inset-0 bg-[linear-gradient(0deg,#06161d_8%,rgb(6_22_29/0.25)_55%,rgb(6_22_29/0.55))]" />
        <div className="bg-blueprint-dark absolute inset-0 opacity-60" />
        <div className="absolute right-12 bottom-12 left-12 text-white">
          <h2 className="font-display max-w-xl text-[44px] leading-[1.05] font-medium text-balance">
            {t("heroTitle")}
          </h2>
          <p className="mt-3 text-[15px] text-white/75">{t("heroText")}</p>
          <div className="mt-8 grid max-w-xl grid-cols-3 gap-3">
            {[
              ["03", t("statProjects")],
              ["13", t("statWorkflows")],
              ["24/7", t("statAudit")],
            ].map(([v, l]) => (
              <div key={l} className="glass rounded-xl px-4 py-3">
                <b className="font-display block text-2xl font-semibold">{v}</b>
                <small className="text-[11px] text-white/70">{l}</small>
              </div>
            ))}
          </div>
        </div>
      </section>
    </main>
  );
}
