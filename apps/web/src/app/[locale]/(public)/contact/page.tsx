import { Mail, Phone } from "lucide-react";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ActionForm } from "@/components/ui/action-form";
import { publicInquiry } from "@/lib/actions";
import { publicApi, type PublicProject } from "@/lib/public";
import { localized } from "@/lib/utils";

export async function generateMetadata({ params }: PageProps<"/[locale]/contact">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "public.contactPage" });
  return { title: t("title"), description: t("subtitle") };
}

/** Contact form: routed into Customer Requests (CONTACT / VISIT). Consent, honeypot and rate limit. */
export default async function ContactPage({ params, searchParams }: PageProps<"/[locale]/contact">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const [t, projects] = await Promise.all([
    getTranslations("public"),
    publicApi<PublicProject[]>("/projects"),
  ]);
  const kind = sp.kind === "VISIT" ? "VISIT" : "CONTACT";
  const project = typeof sp.project === "string" ? sp.project : "";
  const field = "h-10 rounded-md border border-input bg-background px-3 text-sm";
  const today = new Date().toISOString().slice(0, 10);

  return (
    <div className="mx-auto grid max-w-7xl gap-10 px-5 py-12 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
      <div>
        <p className="text-[11px] font-extrabold tracking-[0.2em] text-primary uppercase dark:text-secondary-foreground">
          {t("contactPage.eyebrow")}
        </p>
        <h1 className="font-display mt-2 text-4xl font-medium">{t("contactPage.title")}</h1>
        <p className="mt-3 text-muted-foreground">{t("contactPage.subtitle")}</p>
        <ul className="mt-8 grid gap-3 text-sm">
          <li>
            <a
              href={`tel:${t("contactPage.phone").replace(/\s/g, "")}`}
              className="inline-flex items-center gap-2 hover:text-primary"
            >
              <Phone className="size-4 text-primary" aria-hidden /> {t("contactPage.phone")}
            </a>
          </li>
          <li>
            <a
              href={`mailto:${t("contactPage.email")}`}
              className="inline-flex items-center gap-2 hover:text-primary"
            >
              <Mail className="size-4 text-primary" aria-hidden /> {t("contactPage.email")}
            </a>
          </li>
        </ul>
      </div>
      <div className="rounded-2xl border border-border bg-card p-6 shadow-card">
        <ActionForm action={publicInquiry} submitLabel={t("contactPage.send")}>
          <fieldset className="grid gap-2">
            <legend className="mb-1 text-xs font-semibold">{t("contactPage.topic")}</legend>
            <div className="flex flex-wrap gap-4 text-sm">
              {(["CONTACT", "VISIT"] as const).map((k) => (
                <label key={k} className="inline-flex items-center gap-2">
                  <input
                    type="radio"
                    name="kind"
                    value={k}
                    defaultChecked={k === kind}
                    className="accent-[var(--primary)]"
                  />
                  {t(`contactPage.kind.${k}`)}
                </label>
              ))}
            </div>
          </fieldset>
          <label className="grid gap-1.5 text-xs font-semibold">
            {t("finder.project")}
            <select name="project" defaultValue={project} className={field}>
              <option value="">{t("finder.any")}</option>
              {(projects ?? []).map((p) => (
                <option key={p.code} value={p.code}>
                  {localized(p.name, locale)}
                </option>
              ))}
            </select>
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="grid gap-1.5 text-xs font-semibold">
              {t("request.name")}
              <input
                name="name"
                required
                minLength={2}
                maxLength={200}
                autoComplete="name"
                className={field}
              />
            </label>
            <label className="grid gap-1.5 text-xs font-semibold">
              {t("request.email")}
              <input name="email" type="email" required autoComplete="email" className={field} />
            </label>
            <label className="grid gap-1.5 text-xs font-semibold">
              {t("request.phone")}
              <input name="phone" type="tel" maxLength={32} autoComplete="tel" className={field} />
            </label>
            <label className="grid gap-1.5 text-xs font-semibold">
              {t("contactPage.visitDate")}
              <input name="preferred_date" type="date" min={today} className={field} />
            </label>
            <label className="grid gap-1.5 text-xs font-semibold">
              {t("request.slot")}
              <select name="preferred_slot" className={field} defaultValue="">
                <option value="">—</option>
                {(["morning", "afternoon", "evening"] as const).map((slot) => (
                  <option key={slot} value={slot}>
                    {t(`request.slots.${slot}`)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label className="grid gap-1.5 text-xs font-semibold">
            {t("request.message")}
            <textarea
              name="message"
              rows={5}
              maxLength={4000}
              required
              className="rounded-md border border-input bg-background p-3 text-sm"
            />
          </label>
          <input type="text" name="website" tabIndex={-1} autoComplete="off" aria-hidden className="hidden" />
          <label className="flex items-start gap-2 text-xs text-muted-foreground">
            <input
              type="checkbox"
              name="consent"
              required
              className="mt-0.5 size-4 accent-[var(--primary)]"
            />
            {t("request.consent")}
          </label>
        </ActionForm>
      </div>
    </div>
  );
}
