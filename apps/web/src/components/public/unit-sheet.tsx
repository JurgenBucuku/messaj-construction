"use client";

import { CalendarDays, Download, FileText, MessageSquare, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useId, useRef, type ReactNode } from "react";
import { buttonVariants } from "@/components/ui/button";
import { Link } from "@/i18n/navigation";
import { cn } from "@/lib/utils";

/** Everything the sales sheet shows, prepared (and translated/formatted) by the server page. */
export type UnitSheetData = {
  code: string;
  /** e.g. "Apartamenti 11 (1+1)" */
  name: string;
  /** Wording of the sheet: an apartment, a parking/garage/storage space or another unit. */
  variant: "apartment" | "space" | "unit";
  /** e.g. "2+1 · Kati 4" */
  subtitle: string;
  status: string;
  statusLabel: string;
  facts: [string, string][];
  plan: { id: string; width: number; height: number } | null;
  href: string;
  presentationHref: string;
};

/**
 * Sales sheet of one unit, opened by clicking it on the floor plan (like a page of the sales
 * album): the unit plan on paper, the key facts, its position on the floor and the next steps.
 * Native <dialog>: focus is trapped and restored, Esc and a click outside close it.
 */
export function UnitSheet({
  sheet,
  onClose,
  position,
}: {
  sheet: UnitSheetData;
  onClose: () => void;
  /** The floor plan with this unit highlighted. */
  position?: ReactNode;
}) {
  const t = useTranslations("public.sheet");
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
    // No close() on cleanup: in development React runs effects twice (mount, cleanup, mount), and
    // close() fires the "close" event, whose onClose unmounted the sheet right after it opened.
    // Removing the element from the page on unmount takes it out of the top layer anyway.
  }, []);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      className="bn-dialog bn-sheet"
      onClose={onClose}
      onClick={(e) => e.target === ref.current && ref.current?.close()}
    >
      <header className="flex items-start justify-between gap-4 border-b border-border px-6 py-4">
        <div className="min-w-0">
          <p className="text-[11px] font-extrabold tracking-[0.18em] text-primary uppercase dark:text-secondary-foreground">
            {t(`eyebrow.${sheet.variant}`)}
          </p>
          <h2 id={titleId} className="font-display mt-1 text-3xl leading-tight font-medium">
            {sheet.name}
          </h2>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <span>{sheet.subtitle}</span>
            <span
              className={cn(
                "rounded-full px-2 py-0.5 text-[11px] font-bold",
                sheet.status === "AVAILABLE"
                  ? "bg-success-soft text-success"
                  : "bg-muted text-muted-foreground",
              )}
            >
              {sheet.statusLabel}
            </span>
          </p>
        </div>
        <button
          type="button"
          onClick={() => ref.current?.close()}
          aria-label={t("close")}
          className="grid size-9 shrink-0 place-items-center cursor-pointer rounded-md bg-muted text-muted-foreground hover:text-foreground"
        >
          <X className="size-4" aria-hidden />
        </button>
      </header>

      <div className="grid max-h-[calc(92vh-150px)] gap-6 overflow-y-auto px-6 py-5 lg:grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)]">
        <figure className="grid content-start gap-2">
          {sheet.plan ? (
            // Drawings are black on transparent: always shown on paper, also in dark mode.
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={`/api/architecture/${sheet.plan.id}`}
              alt={t("planAlt", { code: sheet.code })}
              className="w-full rounded-xl border border-border bg-white object-contain p-3"
              style={{ aspectRatio: `${sheet.plan.width}/${sheet.plan.height}`, maxHeight: "68vh" }}
            />
          ) : (
            <p className="grid min-h-48 place-items-center rounded-xl border border-dashed border-border bg-muted p-6 text-center text-sm text-muted-foreground">
              {t("planSoon")}
            </p>
          )}
          {sheet.plan && (
            <figcaption className="text-xs text-muted-foreground">{t("planCaption")}</figcaption>
          )}
        </figure>

        <div className="grid content-start gap-5">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-3 rounded-xl border border-border bg-muted/40 p-4 text-sm">
            {sheet.facts.map(([label, value]) => (
              <div key={label} className="grid gap-0.5">
                <dt className="text-xs text-muted-foreground">{label}</dt>
                <dd className="font-semibold tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
          {position && (
            <section className="grid gap-2" aria-label={t("position")}>
              <h3 className="text-sm font-semibold">{t("position")}</h3>
              {position}
            </section>
          )}
        </div>
      </div>

      <footer className="flex flex-wrap items-center gap-2 border-t border-border px-6 py-4">
        <Link href={sheet.href} className={buttonVariants()}>
          <FileText aria-hidden /> {t(`open.${sheet.variant}`)}
        </Link>
        <Link href={`${sheet.href}?intent=visit`} className={buttonVariants({ variant: "outline" })}>
          <CalendarDays aria-hidden /> {t("visit")}
        </Link>
        <Link href={`${sheet.href}?intent=info`} className={buttonVariants({ variant: "outline" })}>
          <MessageSquare aria-hidden /> {t("info")}
        </Link>
        <a href={sheet.presentationHref} className={cn(buttonVariants({ variant: "ghost" }), "sm:ml-auto")}>
          <Download aria-hidden /> {t("download")}
        </a>
      </footer>
    </dialog>
  );
}
