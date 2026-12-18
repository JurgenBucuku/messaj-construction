import { getTranslations, setRequestLocale } from "next-intl/server";
import { AssetTable } from "@/components/studio/asset-table";
import { LinkTabs, PageHeader } from "@/components/ui/layout";
import { api, type StudioAsset } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { param } from "@/lib/studio-data";

const TABS = ["PENDING_REVIEW", "REJECTED", "PUBLISHED"] as const;

/** Publication requests: architects follow their submissions, publishers review them. */
export default async function Reviews({ params, searchParams }: PageProps<"/[locale]/studio/reviews">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const tab = TABS.find((x) => x === param(sp, "tab")) ?? "PENDING_REVIEW";
  const [t, me, rows] = await Promise.all([
    getTranslations(),
    getMe(),
    api<StudioAsset[]>(`/studio/assets?status=${tab}`),
  ]);
  return (
    <div className="bn-enter grid gap-5">
      <PageHeader
        eyebrow={t("studio.eyebrow")}
        title={t("studio.reviews.title")}
        description={t(
          can(me, "architectural_assets:publish") ? "studio.reviews.reviewerHint" : "studio.reviews.hint",
        )}
      />
      <LinkTabs
        label={t("studio.reviews.title")}
        active={tab}
        tabs={TABS.map((k) => ({
          key: k,
          label: t(`architecture.status.${k}`),
          href: `/studio/reviews?tab=${k}`,
          count: k === tab ? rows.length : undefined,
        }))}
      />
      <AssetTable rows={rows} locale={locale} label={t("studio.reviews.title")} />
    </div>
  );
}
