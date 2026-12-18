import { BrandMark } from "@/components/brand-mark";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { perspectivesFor } from "@/lib/architecture-resolution";
import { Link } from "@/i18n/navigation";
import { assetImage } from "@/components/ui/layout";
import { publicApi, type PublishedAsset, type PublicProject, type PublicProjectDetail } from "@/lib/public";
import { localized } from "@/lib/utils";
import { NavModals } from "@/components/public/nav-modals";
import "@/components/public/all-buildings.css";

export async function generateMetadata({ params }: PageProps<"/[locale]/residences">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "public.immersive" });
  return {
    title: t("allTitle"),
    alternates: { canonical: `/${locale}/residences`, languages: { sq: "/sq/residences", en: "/en/residences" } },
  };
}

/** Every building of every project, in the same full-screen style as the building explorer. */
export default async function AllBuildingsPage({ params }: PageProps<"/[locale]/residences">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, projects] = await Promise.all([
    getTranslations("public"),
    publicApi<PublicProject[]>("/projects"),
  ]);
  const details = await Promise.all(
    (projects ?? []).map(async (p) => {
      const [detail, assets] = await Promise.all([
        publicApi<PublicProjectDetail>(`/projects/${encodeURIComponent(p.slug)}`),
        publicApi<PublishedAsset[]>(`/projects/${encodeURIComponent(p.slug)}/architecture`),
      ]);
      return { p, detail, assets: assets ?? [] };
    }),
  );
  const cards = details.flatMap(({ p, detail, assets }) =>
    (detail?.buildings ?? []).map((b) => {
      const facade = perspectivesFor(assets, { buildingCode: b.code }).find((v) => v.kind === "RENDER")?.asset;
      const floors = (b.floor_counts ?? []).filter((f) => f.level > 0).length || b.floors.length;
      return {
        key: `${p.slug}/${b.code}`,
        href: `/residences/${p.slug}/explore?building=${encodeURIComponent(b.code)}`,
        image: assetImage(facade?.id) ?? assetImage(p.cover_id),
        project: localized(p.name, locale),
        building: localized(b.name, locale) || b.code,
        place: [p.city, p.completion_label].filter(Boolean).join(" · "),
        floors,
      };
    }),
  );
  const backdrop = cards.find((c) => c.image)?.image;

  return (
    <main className="xa-root">
      {backdrop && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={backdrop} alt="" className="xa-backdrop" aria-hidden />
      )}
      <header className="xa-head">
        <Link href="/" className="xa-brand">
          <BrandMark on="dark" className="size-[72px]" />
          <b><strong>Messaj</strong> Construction</b>
        </Link>
        <nav className="xa-nav">
          <NavModals
            items={[
              { href: `/${locale}/apartments`, label: t("nav.finder") },
              { href: `/${locale}/about`, label: t("nav.about") },
              { href: `/${locale}/contact`, label: t("nav.contact") },
            ]}
          />
          <Link href="/" locale={locale === "sq" ? "en" : "sq"} className="xa-lang">
            {locale === "sq" ? "EN" : "SQ"}
          </Link>
        </nav>
      </header>
      <section className="xa-body">
        <p className="xa-kicker">{t("immersive.allKicker")}</p>
        <h1>{t("immersive.allTitle")}</h1>
        <p className="xa-sub">
          {t("immersive.allSub")} · {cards.length} {t("immersive.buildings")}
        </p>
        <ul className="xa-grid">
          {cards.map((c) => (
            <li key={c.key}>
              <Link href={c.href} className="xa-card">
                {c.image && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={c.image} alt={`${c.project} · ${c.building}`} loading="lazy" />
                )}
                <span className="xa-info">
                  <small>{c.project}</small>
                  <strong>{c.building}</strong>
                  <em>
                    {c.floors} {t("immersive.floors").toLowerCase()}
                    {c.place ? ` · ${c.place}` : ""}
                  </em>
                  <span className="xa-open">{t("immersive.open")} →</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
