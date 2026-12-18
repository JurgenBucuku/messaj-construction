import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CompareBar, CompareButton, FavoriteButton, FavoritesLink } from "@/components/public/unit-tools";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Link } from "@/i18n/navigation";
import {
  type FinderOptions,
  publicApi,
  type PublicProjectDetail,
  type PublicProject,
  type PublicUnitSearch,
} from "@/lib/public";
import { getMeOptional } from "@/lib/session";
import { cn, formatArea, formatEuro, localized } from "@/lib/utils";

const PAGE = 24;
const KEYS = [
  "project",
  "building",
  "entrance",
  "sort",
  "unit_type",
  "typology",
  "floor",
  "orientation",
  "min_area",
  "max_area",
  "min_price",
  "max_price",
] as const;

export async function generateMetadata({ params }: PageProps<"/[locale]/apartments">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "public.finder" });
  return { title: t("title"), description: t("subtitle") };
}

/** Apartment Finder: every filter is a GET parameter, so results are shareable links. */
export default async function FinderPage({
  params,
  searchParams,
  embedded = false,
}: PageProps<"/[locale]/apartments"> & { embedded?: boolean }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const one = (k: string) => (typeof sp[k] === "string" ? (sp[k] as string).slice(0, 64) : "");
  const page = Math.max(1, Number(one("page")) || 1);
  const q = new URLSearchParams();
  for (const k of KEYS) if (one(k)) q.set(k, one(k));
  const filterQs = q.toString();
  q.set("limit", String(PAGE));
  q.set("offset", String((page - 1) * PAGE));

  const [t, tu, ts, projects, options, result, me] = await Promise.all([
    getTranslations("public"),
    getTranslations("unitType"),
    getTranslations("public.status"),
    publicApi<PublicProject[]>("/projects"),
    publicApi<FinderOptions>("/finder-options"),
    publicApi<PublicUnitSearch>(`/units?${q}`),
    getMeOptional(),
  ]);
  const project = one("project")
    ? await publicApi<PublicProjectDetail>(`/projects/${encodeURIComponent(one("project"))}`)
    : null;
  const types = [...new Set((projects ?? []).flatMap((p) => p.unit_types))];
  const floors = project
    ? project.floors
    : [...new Set((projects ?? []).flatMap((p) => p.floors))].sort((a, b) => a - b);
  const pages = result ? Math.max(1, Math.ceil(result.total / PAGE)) : 1;
  const signedIn = me?.role === "CUSTOMER";
  const field = "h-10 w-full rounded-md border border-input bg-card px-3 text-sm";
  const select = (name: string, label: string, opts: [string, string][]) => (
    <label className="grid gap-1.5 text-xs font-semibold">
      {label}
      <select name={name} defaultValue={one(name)} className={field}>
        <option value="">{t("finder.any")}</option>
        {opts.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </select>
    </label>
  );
  const num = (name: string, label: string, step: number) => (
    <label className="grid gap-1.5 text-xs font-semibold">
      {label}
      <input
        name={name}
        type="number"
        min={0}
        step={step}
        defaultValue={one(name)}
        inputMode="numeric"
        className={field}
      />
    </label>
  );
  const pageHref = (p: number) => `/apartments?${filterQs}${filterQs ? "&" : ""}page=${p}`;

  return (
    <div className="mx-auto max-w-7xl px-5 py-12 sm:px-8">
      <p className="text-[11px] font-extrabold tracking-[0.2em] text-primary uppercase dark:text-secondary-foreground">
        {t("finder.eyebrow")}
      </p>
      <div className="mt-2 flex flex-wrap items-end justify-between gap-4">
        <div>
          {embedded ? (
            <h2 className="font-display text-4xl font-medium">{t("finder.title")}</h2>
          ) : (
            <h1 className="font-display text-4xl font-medium">{t("finder.title")}</h1>
          )}
          <p className="mt-2 text-muted-foreground">{t("finder.subtitle")}</p>
        </div>
        <FavoritesLink />
      </div>

      <form
        action={`/${locale}/apartments`}
        aria-label={t("finder.filters")}
        className="mt-8 grid gap-3 rounded-2xl border border-border bg-muted/40 p-4 sm:grid-cols-2 lg:grid-cols-6"
      >
        {select(
          "project",
          t("finder.project"),
          (projects ?? []).map((p) => [p.slug, localized(p.name, locale)]),
        )}
        {select(
          "building",
          t("finder.building"),
          (project?.buildings ?? []).map((b) => [b.code, localized(b.name, locale) || b.code]),
        )}
        {select(
          "entrance",
          t("unit.entrance"),
          [
            ...new Set(
              (project?.buildings ?? [])
                .filter((b) => !one("building") || b.code === one("building"))
                .flatMap((b) => b.entrances),
            ),
          ].map((e) => [e, e]),
        )}
        {select(
          "sort",
          t("finder.sort"),
          ["area_asc", "area_desc", "price_asc", "price_desc"].map((s) => [s, t("finder." + s)]),
        )}
        {select(
          "unit_type",
          t("finder.type"),
          types.map((u) => [u, tu(u)]),
        )}
        {select(
          "typology",
          t("finder.typology"),
          (options?.typologies ?? []).map((v) => [v, v]),
        )}
        {select(
          "floor",
          t("finder.floor"),
          floors.map((f) => [String(f), f === 0 ? t("ground") : String(f)]),
        )}
        {select(
          "orientation",
          t("finder.orientation"),
          (options?.orientations ?? []).map((v) => [v, v]),
        )}

        {num("min_area", t("finder.minArea"), 5)}
        {num("max_area", t("finder.maxArea"), 5)}
        {num("min_price", t("finder.minPrice"), 5000)}
        {num("max_price", t("finder.maxPrice"), 5000)}
        <div className="flex items-end gap-2">
          <button type="submit" className={buttonVariants({ className: "flex-1" })}>
            {t("finder.search")}
          </button>
          <Link href="/apartments" className={buttonVariants({ variant: "ghost" })}>
            {t("finder.reset")}
          </Link>
        </div>
      </form>
      {project && project.buildings.length > 1 && !one("building") && (
        <p className="mt-2 text-xs text-muted-foreground">{t("finder.buildingHint")}</p>
      )}

      {!result ? (
        <p className="mt-10 rounded-xl border border-border bg-muted/50 p-6 text-sm text-muted-foreground">
          {t("unavailable")}
        </p>
      ) : (
        <>
          <p className="mt-8 text-sm text-muted-foreground" aria-live="polite">
            {t("finder.results", { count: result.total })}
          </p>
          {result.items.length === 0 ? (
            <p className="mt-4 rounded-xl border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
              {t("finder.none")}
            </p>
          ) : (
            <ul className="mt-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {result.items.map((u) => (
                <li
                  key={u.id}
                  className="flex flex-col gap-3 rounded-2xl border border-border bg-card p-5 shadow-card"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-xs text-muted-foreground">
                        {localized(u.project_name, locale)} · {u.building}
                        {u.entrance ? ` · ${u.entrance}` : ""}
                      </p>
                      <Link
                        href={`/apartments/${u.id}`}
                        className="font-display text-2xl font-medium hover:underline"
                      >
                        {u.code}
                      </Link>
                    </div>
                    <Badge status={u.status}>{ts(u.status)}</Badge>
                  </div>
                  <dl className="grid grid-cols-3 gap-2 text-sm">
                    <div>
                      <dt className="text-[11px] text-muted-foreground">{t("unit.type")}</dt>
                      <dd className="font-semibold">{u.typology ?? tu(u.unit_type)}</dd>
                    </div>
                    <div>
                      <dt className="text-[11px] text-muted-foreground">{t("unit.floor")}</dt>
                      <dd className="font-semibold">{u.floor === 0 ? t("ground") : u.floor}</dd>
                    </div>
                    <div>
                      <dt className="text-[11px] text-muted-foreground">{t("unit.area")}</dt>
                      <dd className="font-semibold">{formatArea(u.gross_area, locale)}</dd>
                    </div>
                  </dl>
                  <p
                    className={cn(
                      "font-display tabular text-xl font-semibold",
                      !u.price && "text-base text-muted-foreground",
                    )}
                  >
                    {result.show_prices && u.price ? formatEuro(u.price, locale) : t("unit.priceOnRequest")}
                  </p>
                  <div className="mt-auto flex items-center gap-2">
                    <Link
                      href={`/apartments/${u.id}`}
                      className={buttonVariants({ size: "sm", className: "flex-1" })}
                    >
                      {t("unit.details")}
                    </Link>
                    <FavoriteButton unitId={u.id} signedIn={signedIn} compact />
                    <CompareButton unitId={u.id} compact />
                  </div>
                </li>
              ))}
            </ul>
          )}
          {pages > 1 && (
            <nav aria-label={t("finder.pages")} className="mt-8 flex flex-wrap justify-center gap-1.5">
              {Array.from({ length: pages }, (_, i) => i + 1).map((p) => (
                <Link
                  key={p}
                  href={pageHref(p)}
                  aria-current={p === page ? "page" : undefined}
                  className={cn(
                    "grid size-9 place-items-center rounded-md border text-sm font-semibold",
                    p === page
                      ? "border-primary bg-primary text-primary-foreground"
                      : "border-border bg-card",
                  )}
                >
                  {p}
                </Link>
              ))}
            </nav>
          )}
        </>
      )}
      <CompareBar />
    </div>
  );
}
