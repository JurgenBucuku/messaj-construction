import { FavoritesSync } from "@/components/public/unit-tools";
import { logout } from "../login/actions";
import { KeyRound, Menu, UserRound } from "lucide-react";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { LocaleSwitcher } from "@/components/shell/locale-switcher";
import { SessionActivity } from "@/components/shell/session-activity";
import { ThemeToggle } from "@/components/theme/theme-toggle";
import { buttonVariants } from "@/components/ui/button";
import { Toaster } from "@/components/ui/toaster";
import { Link } from "@/i18n/navigation";
import { homePath } from "@/lib/rbac";
import { getMeOptional } from "@/lib/session";
import { siteCopy } from "@/lib/site";

export async function generateMetadata({ params }: LayoutProps<"/[locale]">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "public.seo" });
  return {
    title: { default: t("title"), template: `%s · Messaj Construction` },
    description: t("description"),
    openGraph: { type: "website", siteName: "Messaj Construction", title: t("title"), description: t("description") },
    alternates: { languages: { sq: "/sq", en: "/en" } },
  };
}

/** Public website chrome: premium, architectural; shared by landing, projects, apartments. */
export default async function PublicLayout({ children, params }: LayoutProps<"/[locale]">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, tr, me, { copy }] = await Promise.all([
    getTranslations("public"),
    getTranslations(),
    getMeOptional(),
    siteCopy(locale),
  ]);
  const social = (["facebook_url", "instagram_url", "linkedin_url", "youtube_url"] as const).filter(
    (k) => copy[k],
  );
  const account = me ? homePath(me.role) : "/login";
  const accountLabel = !me ? t("login") : me.role === "CUSTOMER" ? t("portalLink") : t("erpLink");
  const links = [
    ["/residences", t("nav.projects")],
    ["/apartments", t("nav.finder")],
    ["/about", t("nav.about")],
    ["/contact", t("nav.contact")],
  ] as const;

  return (
    <div className="min-h-screen bg-background text-foreground">
      {me && <SessionActivity remainingMs={me.session_remaining_ms} publicPage />}
      <FavoritesSync userId={me?.role === "CUSTOMER" ? me.id : undefined} />
      <a
        href="#main"
        className="fixed top-3 left-3 z-[60] -translate-y-20 rounded-md bg-primary px-4 py-2 text-sm font-bold text-primary-foreground transition-transform focus:translate-y-0"
      >
        {t("skip")}
      </a>
      <header className="sticky top-0 z-40 border-b border-border/70 bg-background/85 backdrop-blur print:hidden">
        <div className="mx-auto flex max-w-7xl items-center gap-6 px-5 py-3 sm:px-8">
          <Link href="/" className="flex items-center gap-3" aria-label="Messaj Construction">
            {/* Thin-line mark, as on the full-screen explorer. */}
            <svg
              viewBox="0 0 32 32"
              className="size-8 text-primary dark:text-secondary-foreground"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.4"
              aria-hidden
            >
              <path d="M6 27V11l10-6 10 6v16" />
              <path d="M11 27v-9h10v9" />
              <path d="M6 27h20" />
            </svg>
            <b className="font-display text-[26px] leading-none font-normal">Messaj Construction</b>
          </Link>
          <span className="hairline-v hidden md:block" aria-hidden />
          <nav aria-label={t("nav.label")} className="hidden gap-6 text-sm font-medium md:flex">
            {links.map(([href, label]) => (
              <Link key={href} href={href} className="text-muted-foreground hover:text-foreground">
                {label}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <div className="hidden items-center gap-2 sm:flex">
              <ThemeToggle />
              <LocaleSwitcher />
            </div>
            {me ? (
              <details className="relative">
                <summary
                  aria-label={t("profileMenu")}
                  className={buttonVariants({
                    size: "sm",
                    variant: "outline",
                    className: "cursor-pointer list-none",
                  })}
                >
                  <UserRound aria-hidden />
                  <span className="hidden max-w-36 truncate sm:inline">{me.full_name}</span>
                </summary>
                <div className="absolute right-0 z-50 mt-2 grid min-w-60 gap-1 rounded-xl border border-border bg-card p-2 text-sm shadow-card">
                  <p className="px-3 pt-2 pb-1 text-xs text-muted-foreground">
                    {me.email} · {tr(`roles.${me.role}`)}
                  </p>
                  <Link href={account} className="rounded-md px-3 py-2 font-semibold hover:bg-muted">
                    {accountLabel}
                  </Link>
                  <form action={logout}>
                    <button type="submit" className="w-full rounded-md px-3 py-2 text-left hover:bg-muted">
                      {t("logout")}
                    </button>
                  </form>
                </div>
              </details>
            ) : (
              <Link href={account} className={buttonVariants({ size: "sm" })}>
                <KeyRound aria-hidden /> {accountLabel}
              </Link>
            )}
            {/* Mobile menu: native <details>, works without JavaScript and with keyboard. */}
            <details className="group relative md:hidden">
              <summary
                aria-label={t("menu")}
                className={buttonVariants({ variant: "outline", size: "icon", className: "list-none" })}
              >
                <Menu aria-hidden />
              </summary>
              <div className="absolute right-0 mt-2 grid w-64 gap-1 rounded-xl border border-border bg-card p-3 shadow-card">
                {links.map(([href, label]) => (
                  <Link
                    key={href}
                    href={href}
                    className="rounded-md px-3 py-2 text-sm font-medium hover:bg-muted"
                  >
                    {label}
                  </Link>
                ))}
                <Link href={account} className="rounded-md px-3 py-2 text-sm font-semibold hover:bg-muted">
                  {accountLabel}
                </Link>
                <div className="mt-2 flex items-center gap-2 border-t border-border pt-3">
                  <ThemeToggle />
                  <LocaleSwitcher />
                </div>
              </div>
            </details>
          </div>
        </div>
      </header>
      <main id="main">{children}</main>
      <footer className="border-t border-border print:hidden">
        <div className="mx-auto grid max-w-7xl gap-6 px-5 py-10 text-sm sm:grid-cols-3 sm:px-8">
          <div>
            <b className="font-display text-lg">MESSAJ CONSTRUCTION</b>
            <p className="mt-2 text-muted-foreground">{t("footer")}</p>
          </div>
          <nav aria-label={t("nav.label")} className="grid content-start gap-1.5">
            {links.map(([href, label]) => (
              <Link key={href} href={href} className="text-muted-foreground hover:text-foreground">
                {label}
              </Link>
            ))}
          </nav>
          <div className="grid content-start gap-2 text-muted-foreground">
            {copy.phone && <a href={`tel:${copy.phone.replace(/[^0-9+]/g, "")}`}>{copy.phone}</a>}
            {copy.email && <a href={`mailto:${copy.email}`}>{copy.email}</a>}
            {copy.office_address && <span>{copy.office_address}</span>}
            {social.length > 0 && (
              <nav aria-label={t("social")} className="mt-1 flex flex-wrap gap-3">
                {social.map((k) => (
                  <a
                    key={k}
                    href={copy[k]}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="hover:text-foreground"
                  >
                    {t(`socialNames.${k}`)}
                  </a>
                ))}
              </nav>
            )}
            <p className="mt-2 text-xs">{t("notice")}</p>
          </div>
        </div>
        <p className="border-t border-border px-5 py-4 text-center text-xs text-muted-foreground">
          © Messaj Construction · {t("footerNote")}
        </p>
      </footer>
      <Toaster />
    </div>
  );
}
