import { LogOut } from "lucide-react";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { LocaleSwitcher } from "@/components/shell/locale-switcher";
import { SessionActivity } from "@/components/shell/session-activity";
import { ThemeToggle } from "@/components/theme/theme-toggle";
import { Toaster } from "@/components/ui/toaster";
import { Link, redirect } from "@/i18n/navigation";
import { ApiError, type Me } from "@/lib/api";
import { getMe } from "@/lib/session";
import { logout } from "../login/actions";

// The portal holds private data: never indexed.
export const metadata: Metadata = { robots: { index: false, follow: false } };

/** Customer Portal chrome. Only CUSTOMER accounts; staff are sent to the ERP. */
export default async function PortalLayout({ children, params }: LayoutProps<"/[locale]/portal">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations();
  let me: Me;
  try {
    me = await getMe();
  } catch (err) {
    if (err instanceof ApiError && err.status === 401)
      redirect({ href: "/login?expired=1&next=/portal", locale });
    return (
      <main className="grid min-h-screen place-items-center p-8 text-center text-muted-foreground">
        {t("app.apiUnavailable")}
      </main>
    );
  }
  if (me.role !== "CUSTOMER") redirect({ href: "/overview", locale });

  return (
    <div className="min-h-screen bg-background">
      <SessionActivity remainingMs={me.session_remaining_ms} />
      <a
        href="#main"
        className="fixed top-3 left-3 z-[60] -translate-y-20 rounded-md bg-primary px-4 py-2 text-sm font-bold text-primary-foreground transition-transform focus:translate-y-0"
      >
        {t("app.skip")}
      </a>
      <header className="sticky top-0 z-30 border-b border-border/70 bg-background/85 backdrop-blur print:hidden">
        <div className="mx-auto flex max-w-6xl items-center gap-4 px-5 py-3 sm:px-8">
          <Link href="/" className="flex items-center gap-2.5" aria-label={t("portal.backToSite")}>
            <span className="grid size-9 place-items-center rounded-lg bg-[linear-gradient(145deg,#38d3b2,#087d74)]">
              <svg viewBox="0 0 24 24" className="size-4 text-white" aria-hidden>
                <path d="M4 20V9l8-5 8 5v11h-5v-6H9v6z" fill="currentColor" />
              </svg>
            </span>
            <span className="leading-tight">
              <b className="font-display block text-lg font-semibold tracking-wide">MESSAJ CONSTRUCTION</b>
              <small className="block text-[10.5px] font-bold tracking-[0.14em] text-muted-foreground uppercase">
                {t("portal.title")}
              </small>
            </span>
          </Link>
          <div className="ml-auto flex items-center gap-2">
            <Link
              href="/apartments"
              className="hidden text-sm font-medium text-muted-foreground hover:text-foreground sm:block"
            >
              {t("public.nav.finder")}
            </Link>
            <ThemeToggle />
            <LocaleSwitcher />
            <form action={logout}>
              <button
                type="submit"
                aria-label={t("app.signOut")}
                className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border px-3 text-sm font-medium hover:bg-muted"
              >
                <LogOut className="size-4" aria-hidden />
                <span className="hidden sm:inline">{t("app.signOut")}</span>
              </button>
            </form>
          </div>
        </div>
      </header>
      <main id="main" tabIndex={-1} className="mx-auto max-w-6xl px-5 py-8 outline-none sm:px-8">
        {children}
      </main>
      <Toaster />
    </div>
  );
}
