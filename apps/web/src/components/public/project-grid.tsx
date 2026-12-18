import { ArrowUpRight, MapPin } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { buttonVariants } from "@/components/ui/button";
import { assetImage, CoverImage } from "@/components/ui/layout";
import { Link } from "@/i18n/navigation";
import type { PublicProject } from "@/lib/public-types";
import { cn, formatNumber, localized } from "@/lib/utils";

export const PROJECT_STATUSES = ["all", "IN_SALES", "PLANNING", "COMPLETED"] as const;

export type ProjectFilters = { status: string; city: string; type: string };

/** Read the project filters (status / location / property type) from search params. */
export function projectFilters(sp: Record<string, string | string[] | undefined>): ProjectFilters {
  const one = (k: string) => (typeof sp[k] === "string" ? (sp[k] as string) : "");
  const status = (PROJECT_STATUSES as readonly string[]).includes(one("status")) ? one("status") : "all";
  return { status, city: one("city"), type: one("type") };
}

export function filterProjects(list: PublicProject[], f: ProjectFilters) {
  return list.filter(
    (p) =>
      (f.status === "all" || p.status === f.status) &&
      (!f.city || p.city === f.city) &&
      (!f.type || p.unit_types.includes(f.type)),
  );
}

/** Filter form (GET, shareable URL, works without JavaScript). */
export async function ProjectFilterForm({
  projects,
  filters,
  action,
}: {
  projects: PublicProject[];
  filters: ProjectFilters;
  action: string;
}) {
  const [t, tu] = await Promise.all([getTranslations("public"), getTranslations("unitType")]);
  const cities = [...new Set(projects.map((p) => p.city).filter(Boolean))] as string[];
  const types = [...new Set(projects.flatMap((p) => p.unit_types))];
  const fields: [string, string, [string, string][], string][] = [
    [
      "status",
      t("projects.filter.status"),
      PROJECT_STATUSES.map((s) => [s === "all" ? "" : s, t(`projects.filter.${s}`)]),
      filters.status === "all" ? "" : filters.status,
    ],
    [
      "city",
      t("projects.filter.city"),
      [["", t("projects.filter.allCities")], ...cities.map((c): [string, string] => [c, c])],
      filters.city,
    ],
    [
      "type",
      t("projects.filter.type"),
      [["", t("projects.filter.allTypes")], ...types.map((u): [string, string] => [u, tu(u)])],
      filters.type,
    ],
  ];
  return (
    <form
      action={action}
      className="mt-8 flex flex-wrap items-end gap-3"
      aria-label={t("projects.filterLabel")}
    >
      {fields.map(([name, label, opts, value]) => (
        <label key={name} className="grid min-w-44 gap-1.5 text-xs font-semibold">
          {label}
          <select
            name={name}
            defaultValue={value}
            className="h-10 rounded-md border border-input bg-card px-3 text-sm"
          >
            {opts.map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
      ))}
      <button type="submit" className={buttonVariants({ variant: "outline" })}>
        {t("projects.filter.apply")}
      </button>
    </form>
  );
}

/** Premium project cards: render, status, location, description, types, availability. */
export async function ProjectGrid({ projects, locale }: { projects: PublicProject[]; locale: string }) {
  const [t, tu] = await Promise.all([getTranslations("public"), getTranslations("unitType")]);
  if (!projects.length) return <p className="mt-10 text-sm text-muted-foreground">{t("projects.none")}</p>;
  return (
    <div className="mt-10 grid gap-x-8 gap-y-12 md:grid-cols-2 xl:grid-cols-3">
      {projects.map((p, i) => (
        <article key={p.code} className="group flex flex-col">
          <Link
            href={`/residences/${p.slug}`}
            className="relative block overflow-hidden rounded-[18px] bg-muted"
            tabIndex={-1}
            aria-hidden
          >
            {p.cover_id ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={assetImage(p.cover_id)!}
                alt=""
                loading={i < 3 ? "eager" : "lazy"}
                decoding="async"
                className="aspect-[4/3] w-full object-cover transition-transform duration-700 ease-out group-hover:scale-[1.04] motion-reduce:transition-none"
              />
            ) : (
              <CoverImage src={null} alt="" className="aspect-[4/3] w-full" />
            )}
            <span className="absolute top-4 left-4 rounded-full bg-black/55 px-3 py-1 text-[11px] font-semibold tracking-wide text-white uppercase backdrop-blur">
              {t(`phase.${p.status}`)}
            </span>
            {p.cover_illustrative && (
              <span className="absolute right-4 bottom-4 rounded bg-black/55 px-2 py-0.5 text-[10px] font-semibold text-white">
                {t("detail.illustrativeShort")}
              </span>
            )}
          </Link>
          <div className="flex flex-1 flex-col gap-2.5 pt-5">
            <p className="text-[11px] font-semibold tracking-[0.16em] text-muted-foreground uppercase">
              {p.unit_types.map((type) => tu(type)).join(" · ")}
            </p>
            <h3 className="font-display text-3xl font-medium">
              <Link
                href={`/residences/${p.slug}`}
                className="hover:text-primary dark:hover:text-secondary-foreground"
              >
                {localized(p.name, locale)}
              </Link>
            </h3>
            {(p.city || p.address) && (
              <p className="inline-flex items-center gap-1.5 text-sm text-muted-foreground">
                <MapPin className="size-3.5" aria-hidden /> {[p.address, p.city].filter(Boolean).join(", ")}
              </p>
            )}
            {p.description && (
              <p className="line-clamp-2 text-sm leading-relaxed text-foreground/75">
                {localized(p.description, locale)}
              </p>
            )}
            {p.counts && (
              <p className="text-sm">
                <b className="tabular">{formatNumber(p.counts.available, locale)}</b>{" "}
                <span className="text-muted-foreground">
                  {t("projects.availableOf", { total: formatNumber(p.counts.units, locale) })}
                </span>
              </p>
            )}
            <Link
              href={`/residences/${p.slug}`}
              className={cn(
                "mt-auto inline-flex items-center gap-1.5 pt-2 text-sm font-bold text-primary hover:underline dark:text-secondary-foreground",
              )}
            >
              {t("projects.view")} <ArrowUpRight className="size-4" aria-hidden />
            </Link>
          </div>
        </article>
      ))}
    </div>
  );
}
