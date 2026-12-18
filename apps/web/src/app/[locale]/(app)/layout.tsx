import { LogOut } from "lucide-react";
import { Suspense } from "react";
import type { Metadata } from "next";
import { cookies } from "next/headers";
import { ACTIVE_PROJECT_COOKIE } from "@/lib/active-project";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ProjectSelector } from "@/components/shell/project-selector";
import { LocaleSwitcher } from "@/components/shell/locale-switcher";
import { NotificationBell } from "@/components/shell/notifications";
import { SessionActivity } from "@/components/shell/session-activity";
import { MobileNav, Sidebar } from "@/components/shell/sidebar";
import { ThemeToggle } from "@/components/theme/theme-toggle";
import { Toaster } from "@/components/ui/toaster";
import { redirect } from "@/i18n/navigation";
import { apiOptional, ApiError, type Me, type Project } from "@/lib/api";
import { isStaff, type Role } from "@/lib/rbac";
import { localized } from "@/lib/utils";
import { can, getMe } from "@/lib/session";
import { ViewSite } from "@/components/shell/view-site";
import { logout } from "../login/actions";

// The ERP is private: never indexed by search engines.
export const metadata: Metadata = { robots: { index: false, follow: false } };

export default async function AppLayout({ children, params }: LayoutProps<"/[locale]">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations();
  let me: Me;
  try {
    me = await getMe();
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) redirect({ href: "/login?expired=1", locale });
    return (
      <main className="grid min-h-screen place-items-center p-8 text-center text-muted-foreground">
        {t("app.apiUnavailable")}
      </main>
    );
  }
  // Customers never see the ERP shell: their place is the Customer Portal.
  if (!isStaff(me.role)) redirect({ href: "/portal", locale });
  const role = me.role as Role;
  const projects = await apiOptional<Project[]>("/projects");
  const savedProject = (await cookies()).get(ACTIVE_PROJECT_COOKIE)?.value ?? null;
  const options = (projects ?? []).map((p) => ({ id: p.id, label: localized(p.name, locale) || p.code }));
  // Roles that change what the public website shows get a "View site" button (like WordPress).
  const editsSite = [
    "public:manage",
    "projects:structure",
    "architectural_assets:upload",
    "prices:write",
  ].some((p) => can(me, p));
  const site = (projects ?? []).map((p) => ({ id: p.id, slug: p.slug ?? null, published: !!p.is_published }));
  const initials = me.full_name
    .split(" ")
    .map((p) => p[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();

  return (
    <div className="messaj-shell grid min-h-screen grid-cols-[minmax(0,1fr)] overflow-x-clip lg:grid-cols-[auto_minmax(0,1fr)] print:block">
      <SessionActivity remainingMs={me.session_remaining_ms} />
      <a
        href="#main"
        className="fixed top-3 left-3 z-[60] -translate-y-20 rounded-md bg-primary px-4 py-2 text-sm font-bold text-primary-foreground transition-transform focus:translate-y-0"
      >
        {t("app.skip")}
      </a>
      <Sidebar role={role} />
      <div className="messaj-content min-w-0 pb-[calc(4rem+env(safe-area-inset-bottom))] lg:pb-0 print:pb-0">
        <header className="no-print sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-border/80 bg-background/75 px-4 backdrop-blur-xl sm:px-7">
          <div className="flex min-w-0 items-center gap-3">
            <div className="hidden min-w-0 sm:block">
              <p className="text-[10.5px] font-bold tracking-[0.14em] text-muted-foreground uppercase">
                {t("app.company")}
              </p>
              <p className="truncate text-sm font-semibold">{t("app.portfolio")}</p>
            </div>
            <Suspense>
              <ProjectSelector projects={options} saved={savedProject} />
            </Suspense>
          </div>
          <div className="flex items-center gap-2 sm:gap-2.5">
            {editsSite && (
              <Suspense>
                <ViewSite projects={site} />
              </Suspense>
            )}
            <ThemeToggle />
            <LocaleSwitcher />
            <NotificationBell />
            <details className="relative">
              <summary className="flex cursor-pointer list-none items-center gap-2 rounded-full border border-border bg-card py-1 pr-3 pl-1 [&::-webkit-details-marker]:hidden">
                <span className="grid size-7 place-items-center rounded-full bg-[linear-gradient(145deg,#38d3b2,#087d74)] text-[11px] font-bold text-white">
                  {initials}
                </span>
                <span className="hidden text-left leading-tight md:block">
                  <b className="block text-xs">{me.full_name}</b>
                  <small className="block text-[10.5px] text-muted-foreground">{t(`roles.${me.role}`)}</small>
                </span>
              </summary>
              <div className="bn-enter absolute right-0 z-30 mt-2 w-60 rounded-lg border border-border bg-elevated p-2 shadow-2xl">
                <div className="px-2 py-2">
                  <b className="block text-sm">{me.full_name}</b>
                  <span className="text-xs text-muted-foreground">{me.email}</span>
                </div>
                <form action={logout}>
                  <button
                    type="submit"
                    className="flex w-full items-center gap-2 rounded-md px-2 py-2 text-sm font-medium text-destructive hover:bg-destructive-soft"
                  >
                    <LogOut className="size-4" aria-hidden />
                    {t("app.signOut")}
                  </button>
                </form>
              </div>
            </details>
          </div>
        </header>
        <main id="main" tabIndex={-1} className="w-full min-w-0 px-4 py-6 outline-none sm:px-7 sm:py-8">
          {children}
        </main>
      </div>
      <MobileNav role={role} />
      <Toaster />
    </div>
  );
}
