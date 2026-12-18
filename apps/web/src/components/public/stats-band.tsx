import { getTranslations } from "next-intl/server";
import type { LandingCopy, PublicStats } from "@/lib/public-types";
import { formatNumber } from "@/lib/utils";

/**
 * Company statistics: computed by the API from published inventory only (no financial
 * figures); years of experience are entered explicitly in the CMS. Hidden when disabled.
 */
export async function StatsBand({
  stats,
  copy,
  locale,
}: {
  stats: PublicStats | null;
  copy: LandingCopy;
  locale: string;
}) {
  if (!stats || copy.show_stats === false) return null;
  const t = await getTranslations("public.stats");
  const items: [number | string, string][] = [
    [stats.active_projects, t("active")],
    [stats.completed_projects, t("completed")],
  ];
  if (stats.residential_units !== null) items.push([stats.residential_units, t("residential")]);
  if (stats.development_area !== null)
    items.push([`${formatNumber(Number(stats.development_area), locale)} m²`, t("area")]);
  if (copy.years_experience) items.push([copy.years_experience, t("years")]);
  return (
    <section aria-label={t("label")} className="border-b border-border">
      <dl className="mx-auto grid max-w-7xl grid-cols-2 gap-x-10 gap-y-8 px-5 py-12 sm:px-8 md:grid-cols-5">
        {items.map(([value, label]) => (
          <div key={label} className="hairline-t pt-5">
            <dd className="font-display tabular text-[44px] leading-none font-normal">
              {typeof value === "number" ? formatNumber(value, locale) : value}
            </dd>
            <dt className="mt-2 text-sm text-muted-foreground">{label}</dt>
          </div>
        ))}
      </dl>
    </section>
  );
}
