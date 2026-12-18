import { ImageOff, type LucideIcon } from "lucide-react";
import * as React from "react";
import { Link } from "@/i18n/navigation";
import { cn } from "@/lib/utils";

/** Default homepage hero when the CMS has no hero image and no project has a cover. */
export const SITE_HERO_IMAGE = "/media/facade.webp";

/**
 * URL of a project's cover or gallery image (an architectural asset), or null without one.
 * `internal` serves it with the staff session, so ERP pages also show unpublished projects.
 */
export function assetImage(id: string | null | undefined, internal = false): string | null {
  return id ? `/api/architecture/${id}${internal ? "?draft" : ""}` : null;
}

/** A project's cover: the uploaded image, or a neutral placeholder - never another project's photo. */
export function CoverImage({ src, alt, className }: { src: string | null; alt: string; className?: string }) {
  if (!src) {
    return (
      <div
        role="img"
        aria-label={alt}
        data-placeholder
        className={cn(
          "flex items-center justify-center bg-[linear-gradient(135deg,#0d2a35,#24515e)] text-white/35",
          className,
        )}
      >
        <ImageOff className="size-10" aria-hidden />
      </div>
    );
  }
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={src} alt={alt} className={className} />;
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
  back,
}: {
  eyebrow?: React.ReactNode;
  title: React.ReactNode;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  back?: { href: string; label: string };
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {back && (
          <Link
            href={back.href}
            className="mb-2 inline-flex items-center gap-1 text-xs font-semibold text-muted-foreground hover:text-foreground"
          >
            ← {back.label}
          </Link>
        )}
        {eyebrow && (
          <p className="text-[10.5px] font-extrabold tracking-[0.15em] text-primary uppercase dark:text-secondary-foreground">
            {eyebrow}
          </p>
        )}
        <h1 className="font-display mt-1 text-[28px] leading-tight font-medium text-balance sm:text-[34px]">
          {title}
        </h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="no-print flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function StatCard({
  label,
  value,
  note,
  icon: Icon,
  tone = "brand",
}: {
  label: React.ReactNode;
  value: React.ReactNode;
  note?: React.ReactNode;
  icon?: LucideIcon;
  tone?: "brand" | "warning" | "danger" | "info";
}) {
  const tones = {
    brand: "bg-secondary text-secondary-foreground",
    warning: "bg-warning-soft text-warning",
    danger: "bg-destructive-soft text-destructive",
    info: "bg-info-soft text-info",
  };
  return (
    <div className="flex min-w-0 items-center gap-3.5 rounded-lg border border-border bg-card p-4 shadow-card">
      {Icon && (
        <div className={cn("grid size-11 shrink-0 place-items-center rounded-xl", tones[tone])}>
          <Icon className="size-5" aria-hidden />
        </div>
      )}
      <div className="min-w-0">
        <p className="truncate text-xs font-medium text-muted-foreground">{label}</p>
        <p className="tabular mt-0.5 truncate text-[22px] leading-tight font-extrabold tracking-tight">
          {value}
        </p>
        {note && <p className="mt-0.5 truncate text-[11px] text-muted-foreground">{note}</p>}
      </div>
    </div>
  );
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon?: LucideIcon;
  title: React.ReactNode;
  description?: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <div className="grid place-items-center gap-2 rounded-lg border border-dashed border-border px-6 py-12 text-center">
      {Icon && (
        <div className="grid size-12 place-items-center rounded-full bg-muted text-muted-foreground">
          <Icon className="size-5" aria-hidden />
        </div>
      )}
      <p className="font-bold">{title}</p>
      {description && <p className="max-w-sm text-sm text-muted-foreground">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

/** URL-driven tabs: each tab is a link, so state survives reloads and is shareable. */
export function LinkTabs({
  tabs,
  active,
  label,
}: {
  tabs: { key: string; label: React.ReactNode; href: string; count?: number }[];
  active: string;
  label: string;
}) {
  return (
    <nav aria-label={label} className="inline-flex flex-wrap gap-1 rounded-lg bg-muted p-1">
      {tabs.map((tab) => {
        const on = tab.key === active;
        return (
          <Link
            key={tab.key}
            href={tab.href}
            aria-current={on ? "page" : undefined}
            className={cn(
              "inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-xs font-bold transition-colors",
              on ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
            )}
          >
            {tab.label}
            {tab.count !== undefined && (
              <span
                className={cn(
                  "tabular rounded-full px-1.5 text-[10px]",
                  on ? "bg-secondary text-secondary-foreground" : "bg-card/70",
                )}
              >
                {tab.count}
              </span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}

export function DefinitionList({ items }: { items: [React.ReactNode, React.ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(0,auto)_1fr] gap-x-6 gap-y-2.5 text-sm">
      {items.map(([k, v], i) => (
        <React.Fragment key={i}>
          <dt className="text-muted-foreground">{k}</dt>
          <dd className="text-right font-semibold tabular">{v}</dd>
        </React.Fragment>
      ))}
    </dl>
  );
}
