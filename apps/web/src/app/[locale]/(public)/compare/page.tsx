import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CompareButton, FavoriteButton, RemoveSelection } from "@/components/public/unit-tools";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Link } from "@/i18n/navigation";
import { publicApi, type PublishedAsset, type PublicUnitSearch } from "@/lib/public";
import { getMeOptional } from "@/lib/session";
import { formatArea, formatEuro, localized } from "@/lib/utils";

export async function generateMetadata({ params }: PageProps<"/[locale]/compare">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "public.compare" });
  return { title: t("title"), robots: { index: false } };
}

/** Side-by-side comparison (up to 3) or the visitor's favorites list (up to 12). */
export default async function ComparePage({ params, searchParams }: PageProps<"/[locale]/compare">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const favorites = sp.favorites === "1";
  const ids = (typeof sp.ids === "string" ? sp.ids : "")
    .split(",")
    .filter((x) => /^[0-9a-f-]{36}$/i.test(x))
    .slice(0, favorites ? 12 : 3);
  const [t, tu, ts, me] = await Promise.all([
    getTranslations("public"),
    getTranslations("unitType"),
    getTranslations("public.status"),
    getMeOptional(),
  ]);
  const result = ids.length
    ? await publicApi<PublicUnitSearch>(`/units?ids=${ids.join(",")}&limit=12`)
    : null;
  const units = (result?.items ?? []).sort((a, b) => ids.indexOf(a.id) - ids.indexOf(b.id));
  const projectAssets = await Promise.all(
    [...new Set(units.map((u) => u.project_slug))].map((slug) =>
      publicApi<PublishedAsset[]>("/projects/" + encodeURIComponent(slug) + "/architecture"),
    ),
  );
  const plans = projectAssets.flatMap((a) => a ?? []).filter((a) => a.kind === "UNIT_PLAN");
  const price = (p: string | null) => (result?.show_prices && p ? formatEuro(p, locale) : "—");
  const rows: [string, (u: (typeof units)[number]) => React.ReactNode][] = [
    [
      t("unit.plan"),
      (u) => {
        const plan = plans.find((p) => p.unit_id === u.id);
        if (!plan) return t("unit.planMissing");
        return (
          <a
            href={`/api/architecture/${plan.id}/pdf`}
            className="grid gap-1 text-xs underline"
            aria-label={t("unit.downloadPlan")}
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={`/api/architecture/${plan.id}`}
              alt={t("unit.planAlt", { code: u.code })}
              loading="lazy"
              className="w-40 rounded border border-border bg-white"
            />
            {t("unit.downloadPlan")}
          </a>
        );
      },
    ],
    [t("unit.project"), (u) => localized(u.project_name, locale)],
    [t("unit.status"), (u) => <Badge status={u.status}>{ts(u.status)}</Badge>],
    [t("unit.type"), (u) => tu(u.unit_type)],
    [t("unit.typology"), (u) => u.typology ?? "—"],
    [t("unit.building"), (u) => `${u.building}${u.entrance ? ` · ${u.entrance}` : ""}`],
    [t("unit.floor"), (u) => (u.floor === 0 ? t("ground") : u.floor)],
    [t("unit.netArea"), (u) => formatArea(u.net_area, locale)],
    [t("unit.area"), (u) => formatArea(u.gross_area, locale)],
    [t("unit.orientation"), (u) => u.orientation ?? "—"],
    [t("unit.listPrice"), (u) => price(u.price)],
    [t("unit.pricePerM2"), (u) => price(u.price_per_m2)],
  ];

  return (
    <div className="mx-auto max-w-7xl px-5 py-12 sm:px-8">
      <h1 className="font-display text-4xl font-medium">
        {favorites ? t("compare.favoritesTitle") : t("compare.title")}
      </h1>
      <p className="mt-2 text-muted-foreground">
        {favorites ? t("compare.favoritesSubtitle") : t("compare.subtitle")}
      </p>
      {units.length === 0 ? (
        <div className="mt-8 rounded-xl border border-dashed border-border p-8 text-center">
          <p className="text-sm text-muted-foreground">{t("compare.empty")}</p>
          <Link href="/apartments" className={buttonVariants({ className: "mt-4" })}>
            {t("hero.find")}
          </Link>
        </div>
      ) : (
        <div className="mt-8 overflow-x-auto rounded-2xl border border-border bg-card shadow-card">
          <table className="w-full min-w-[560px] text-sm">
            <caption className="sr-only">{t("compare.title")}</caption>
            <thead>
              <tr className="border-b border-border">
                <th
                  scope="col"
                  className="w-40 px-4 py-3 text-left text-xs font-semibold text-muted-foreground"
                >
                  {t("unit.code")}
                </th>
                {units.map((u) => (
                  <th key={u.id} scope="col" className="px-4 py-3 text-left align-top">
                    <Link
                      href={`/apartments/${u.id}`}
                      className="font-display text-xl font-medium hover:underline"
                    >
                      {u.code}
                    </Link>
                    <div className="mt-2 flex gap-1.5">
                      <FavoriteButton unitId={u.id} signedIn={me?.role === "CUSTOMER"} compact />
                      <CompareButton unitId={u.id} compact />
                      <RemoveSelection unitId={u.id} ids={ids} favorites={favorites} />
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map(([label, cell]) => (
                <tr key={label} className="border-b border-border last:border-0">
                  <th
                    scope="row"
                    className="px-4 py-2.5 text-left text-xs font-semibold text-muted-foreground"
                  >
                    {label}
                  </th>
                  {units.map((u) => (
                    <td key={u.id} className="tabular px-4 py-2.5">
                      {cell(u)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-4 text-[11px] text-muted-foreground">{t("unit.priceNote")}</p>
    </div>
  );
}
