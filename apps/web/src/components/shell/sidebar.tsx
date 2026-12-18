"use client";

import {
  Building2,
  CalendarClock,
  ChevronLeft,
  ChevronRight,
  DraftingCompass,
  Euro,
  FileChartColumn,
  FileSignature,
  Grid3x3,
  Handshake,
  Inbox,
  LayoutDashboard,
  Menu,
  PencilRuler,
  Globe,
  RefreshCcwDot,
  ScrollText,
  Settings,
  Users,
  X,
} from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Link, usePathname } from "@/i18n/navigation";
import { navFor, type Role } from "@/lib/rbac";
import { cn } from "@/lib/utils";

const ICONS = {
  LayoutDashboard,
  Building2,
  Grid3x3,
  FileSignature,
  Euro,
  Users,
  PencilRuler,
  Globe,
  CalendarClock,
  Settings,
  ScrollText,
  Handshake,
  FileChartColumn,
  RefreshCcwDot,
  Inbox,
  DraftingCompass,
};

function Brand({ compact = false }: { compact?: boolean }) {
  const t = useTranslations("app");
  return (
    <div className={cn("flex items-center gap-3", compact ? "justify-center" : "px-2")}>
      <div className="relative grid size-10 place-items-center rounded-xl bg-[linear-gradient(145deg,#38d3b2,#087d74)] shadow-[0_8px_24px_rgb(10_143_128/0.45)]">
        <svg viewBox="0 0 24 24" className="size-5 text-white" aria-hidden>
          <path d="M4 20V9l8-5 8 5v11h-5v-6H9v6z" fill="currentColor" />
        </svg>
      </div>
      <div className={cn("leading-tight", compact && "sr-only")}>
        <strong className="font-display block text-[21px] font-semibold text-white">Messaj Construction</strong>
        <small className="block text-[9.5px] font-semibold tracking-[0.18em] text-[#8fb3c2] uppercase">
          {t("tagline")}
        </small>
      </div>
    </div>
  );
}

function NavList({
  role,
  onNavigate,
  compact = false,
}: {
  role: Role;
  onNavigate?: () => void;
  /** Collapsed rail: icons only, the label stays available to screen readers and as a tooltip. */
  compact?: boolean;
}) {
  const t = useTranslations();
  const pathname = usePathname();
  return (
    <nav aria-label={t("app.primaryNav")} className="grid gap-0.5">
      {navFor(role).map(({ key, icon }) => {
        const Icon = ICONS[icon];
        const active = pathname === `/${key}` || pathname.startsWith(`/${key}/`);
        return (
          <Link
            key={key}
            href={`/${key}`}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            title={compact ? t(`nav.${key}`) : undefined}
            className={cn(
              compact && "justify-center px-0",
              "group relative flex items-center gap-3 rounded-[10px] px-3 py-2.5 text-[13.5px] font-medium text-[#b9cad5] transition-colors hover:bg-white/[0.06] hover:text-white",
              active &&
                "bg-[linear-gradient(90deg,rgb(10_143_128/0.95),rgb(9_113_107/0.85))] font-semibold text-white shadow-[0_10px_24px_-8px_rgb(10_143_128/0.7)]",
            )}
          >
            {active && (
              <span
                aria-hidden
                className={cn(
                  "absolute top-2 bottom-2 w-1 rounded-r-full bg-[#5fe0cb]",
                  compact ? "-left-2.5" : "-left-3.5",
                )}
              />
            )}
            <Icon className="size-[18px] opacity-90" aria-hidden />
            <span className={cn(compact && "sr-only")}>{t(`nav.${key}`)}</span>
          </Link>
        );
      })}
    </nav>
  );
}

function Footer({ role }: { role: Role }) {
  const t = useTranslations();
  return (
    <div className="rounded-xl border border-white/10 bg-white/[0.04] p-3 text-[11px] leading-relaxed text-[#9fb4c1]">
      <div className="flex items-center gap-2 font-semibold text-[#b5eddb]">
        <span className="size-1.5 rounded-full bg-[#5fe0cb] shadow-[0_0_8px_#5fe0cb]" />
        {t(`roles.${role}`)}
      </div>
      <p className="mt-1">{t("app.sideNote")}</p>
    </div>
  );
}

const SIDEBAR_KEY = "messaj.sidebar";
const SIDEBAR_EVENT = "messaj-sidebar";
// The collapsed/expanded choice is remembered per browser. The server renders it expanded.
function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange);
  window.addEventListener(SIDEBAR_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(SIDEBAR_EVENT, onChange);
  };
}

export function Sidebar({ role }: { role: Role }) {
  const open = useSyncExternalStore(
    subscribe,
    () => localStorage.getItem(SIDEBAR_KEY) !== "collapsed",
    () => true,
  );
  const toggle = () => {
    localStorage.setItem(SIDEBAR_KEY, open ? "collapsed" : "open");
    window.dispatchEvent(new Event(SIDEBAR_EVENT));
  };
  const t = useTranslations("app");
  const label = t(open ? "closeMenu" : "openMenu");
  const Chevron = open ? ChevronLeft : ChevronRight;
  return (
    <div className="no-print sticky top-0 z-30 hidden h-screen lg:block">
      <aside
        id="desktop-menu"
        data-collapsed={!open || undefined}
        className={cn(
          "bg-blueprint-dark relative flex h-full flex-col gap-7 overflow-x-hidden overflow-y-auto bg-nav py-6 transition-[width] duration-200 motion-reduce:transition-none",
          open ? "w-[260px] px-3.5" : "w-[76px] px-2.5",
        )}
      >
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-0 top-0 h-64 bg-[radial-gradient(80%_60%_at_20%_0%,rgb(10_143_128/0.35),transparent)]"
        />
        <div className="relative">
          <Brand compact={!open} />
        </div>
        <div className="relative">
          <NavList role={role} compact={!open} />
        </div>
        {open && (
          <div className="relative mt-auto">
            <Footer role={role} />
          </div>
        )}
      </aside>
      <button
        type="button"
        aria-controls="desktop-menu"
        aria-expanded={open}
        aria-label={label}
        title={label}
        onClick={toggle}
        className={cn(
          "fixed bottom-12 grid size-11 cursor-pointer place-items-center rounded-full border border-border bg-card text-foreground shadow-md hover:text-primary focus-visible:ring-2 focus-visible:ring-primary",
          "-translate-x-1/2 transition-[left] duration-200 motion-reduce:transition-none",
          open ? "left-[260px]" : "left-[76px]",
        )}
      >
        <Chevron className="size-4" aria-hidden />
      </button>
    </div>
  );
}

export function MobileNav({ role }: { role: Role }) {
  const t = useTranslations();
  const pathname = usePathname();
  const drawer = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    drawer.current?.close();
  }, [pathname]);

  useEffect(() => {
    if (!open) return;
    const desktop = window.matchMedia("(min-width: 64rem)");
    const closeOnDesktop = () => {
      if (desktop.matches) drawer.current?.close();
    };
    desktop.addEventListener("change", closeOnDesktop);
    return () => desktop.removeEventListener("change", closeOnDesktop);
  }, [open]);

  const tab = "flex min-w-0 flex-1 flex-col items-center justify-center gap-1 text-[11px] font-semibold";
  return (
    <>
      <nav
        aria-label={t("app.primaryNav")}
        className="no-print fixed inset-x-0 bottom-0 z-30 flex border-t border-border bg-card px-1 pt-1 pb-[max(.25rem,env(safe-area-inset-bottom))] lg:hidden"
      >
        {navFor(role)
          .slice(0, 4)
          .map(({ key, icon }) => {
            const Icon = ICONS[icon];
            const active = pathname === `/${key}` || pathname.startsWith(`/${key}/`);
            return (
              <Link
                key={key}
                href={`/${key}`}
                aria-current={active ? "page" : undefined}
                className={cn(tab, "min-h-14", active ? "text-primary" : "text-muted-foreground")}
              >
                <span
                  className={cn("grid h-6 w-10 place-items-center rounded-full", active && "bg-primary/15")}
                >
                  <Icon className="size-[18px]" aria-hidden />
                </span>
                {t(`tabs.${key}`)}
              </Link>
            );
          })}
        <button
          type="button"
          aria-expanded={open}
          aria-controls="mobile-menu"
          aria-haspopup="dialog"
          onClick={() => {
            drawer.current?.showModal();
            setOpen(true);
          }}
          className={cn(tab, "text-muted-foreground")}
        >
          <Menu className="size-[18px]" aria-hidden />
          {t("app.menu")}
        </button>
      </nav>
      <dialog
        id="mobile-menu"
        ref={drawer}
        onClose={() => setOpen(false)}
        onClick={(event) => {
          if (
            event.target === drawer.current &&
            event.clientX >= event.currentTarget.getBoundingClientRect().right
          )
            drawer.current.close();
        }}
        aria-label={t("app.menu")}
        className="bg-blueprint-dark fixed inset-y-0 left-0 m-0 h-dvh max-h-none w-(--drawer-width) overflow-visible border-0 bg-nav p-0 text-white backdrop:bg-black/45"
      >
        <div className="flex h-full flex-col gap-6 overflow-y-auto overscroll-contain px-3.5 py-5">
          <Brand />
          <NavList role={role} onNavigate={() => drawer.current?.close()} />
          <div className="mt-auto">
            <Footer role={role} />
          </div>
        </div>
        <button
          type="button"
          aria-label={t("app.closeMenu")}
          onClick={() => drawer.current?.close()}
          className="absolute right-0 bottom-[max(1.5rem,env(safe-area-inset-bottom))] grid size-11 translate-x-1/2 place-items-center rounded-full border border-border bg-card text-foreground shadow-lg"
        >
          <X className="size-5" aria-hidden />
        </button>
      </dialog>
    </>
  );
}
