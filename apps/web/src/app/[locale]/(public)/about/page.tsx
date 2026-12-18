import { ArrowRight, Building2, Compass, KeyRound, Mail, MapPin, Phone } from "lucide-react";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { StatsBand } from "@/components/public/stats-band";
import { buttonVariants } from "@/components/ui/button";
import { Link } from "@/i18n/navigation";
import { publicApi, type PublicStats } from "@/lib/public";
import { siteCopy } from "@/lib/site";

export async function generateMetadata({ params }: PageProps<"/[locale]/about">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "public.about" });
  return {
    title: t("title"),
    description: t("body"),
    alternates: { canonical: `/${locale}/about`, languages: { sq: "/sq/about", en: "/en/about" } },
  };
}

const SOCIAL = ["facebook_url", "instagram_url", "linkedin_url", "youtube_url", "social_url"] as const;

/** About MESSAJ CONSTRUCTION: CMS company description, statistics, contact details and social links. */
export default async function AboutPage({ params }: PageProps<"/[locale]/about">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, stats, { copy }] = await Promise.all([
    getTranslations("public"),
    publicApi<PublicStats>("/stats"),
    siteCopy(locale),
  ]);
  const social = SOCIAL.filter((k) => copy[k]);
  return (
    <>
      <section className="border-b border-border bg-nav text-white">
        <div className="mx-auto max-w-7xl px-5 pt-20 pb-16 sm:px-8">
          <p className="text-[11px] font-extrabold tracking-[0.2em] text-[#8fd8c6] uppercase">MESSAJ CONSTRUCTION</p>
          <h1 className="font-display mt-3 max-w-3xl text-5xl font-medium sm:text-6xl">{t("about.title")}</h1>
          <p className="mt-6 max-w-2xl text-lg leading-relaxed text-white/80">
            {copy.about || t("about.body")}
          </p>
          {copy.experience && <p className="mt-4 text-white/70">{copy.experience}</p>}
        </div>
      </section>
      <StatsBand stats={stats} copy={copy} locale={locale} />
      <section className="mx-auto grid max-w-7xl gap-8 px-5 py-16 sm:px-8 md:grid-cols-3">
        {(
          [
            [Compass, "explore"],
            [Building2, "choose"],
            [KeyRound, "track"],
          ] as const
        ).map(([Icon, k]) => (
          <div key={k} className="border-t border-border pt-6">
            <Icon className="size-6 text-primary" aria-hidden />
            <h2 className="font-display mt-4 text-2xl font-medium">{t(`about.${k}.title`)}</h2>
            <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{t(`about.${k}.body`)}</p>
          </div>
        ))}
      </section>
      <section className="mx-auto max-w-7xl px-5 pb-20 sm:px-8">
        <div className="grid gap-8 rounded-[22px] border border-border bg-card p-8 shadow-card md:grid-cols-2">
          <div>
            <h2 className="font-display text-3xl font-medium">{t("contact.title")}</h2>
            <p className="mt-2 text-muted-foreground">{copy.contact || t("contact.body")}</p>
            <ul className="mt-5 grid gap-2 text-sm">
              {copy.phone && (
                <li className="flex items-center gap-2">
                  <Phone className="size-4 text-primary" aria-hidden />
                  <a href={`tel:${copy.phone.replace(/[^0-9+]/g, "")}`}>{copy.phone}</a>
                </li>
              )}
              {copy.email && (
                <li className="flex items-center gap-2">
                  <Mail className="size-4 text-primary" aria-hidden />
                  <a href={`mailto:${copy.email}`}>{copy.email}</a>
                </li>
              )}
              {copy.office_address && (
                <li className="flex items-center gap-2">
                  <MapPin className="size-4 text-primary" aria-hidden /> {copy.office_address}
                </li>
              )}
            </ul>
          </div>
          <div className="grid content-start gap-4">
            {social.length > 0 && (
              <nav aria-label={t("social")} className="flex flex-wrap gap-2">
                {social.map((k) => (
                  <a
                    key={k}
                    href={copy[k]}
                    target="_blank"
                    rel="noopener noreferrer"
                    className={buttonVariants({ variant: "outline", size: "sm" })}
                  >
                    {t(`socialNames.${k}`)}
                  </a>
                ))}
              </nav>
            )}
            <div className="flex flex-wrap gap-3">
              <Link href="/residences" className={buttonVariants({})}>
                {t("hero.explore")} <ArrowRight aria-hidden />
              </Link>
              <Link href="/contact" className={buttonVariants({ variant: "outline" })}>
                {t("contact.cta")}
              </Link>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
