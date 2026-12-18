import { ExternalLink, Globe, Star } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { guardSection } from "@/components/no-access";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Textarea } from "@/components/ui/form";
import { PageHeader } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import { saveWebsite } from "@/lib/actions";
import { api, type Project } from "@/lib/api";
import type { SiteCopy } from "@/lib/public-types";
import { localized } from "@/lib/utils";

const TEXTS = [
  ["title", 140, 2],
  ["introduction", 800, 3],
  ["explore_label", 80, 1],
  ["find_label", 80, 1],
  ["about", 2000, 5],
  ["contact", 500, 3],
  ["experience", 100, 1],
] as const;
const SHARED = [
  ["phone", 40, "tel"],
  ["email", 254, "email"],
  ["office_address", 300, "text"],
  ["facebook_url", 500, "url"],
  ["instagram_url", 500, "url"],
  ["linkedin_url", 500, "url"],
  ["youtube_url", 500, "url"],
  ["hero_image_url", 1000, "url"],
  ["hero_video_url", 1000, "url"],
] as const;

/**
 * Public website CMS (homepage): bilingual texts, hero media, company contact details,
 * social links and statistics. Draft → preview → publish. public:manage only; the API
 * enforces the same permission. Project content is edited on each project page.
 */
export default async function WebsitePage({ params }: PageProps<"/[locale]/website">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("website");
  if (denied) return denied;
  const [t, draft, published, projects] = await Promise.all([
    getTranslations(),
    api<SiteCopy | null>("/website/draft"),
    api<SiteCopy | Record<string, never>>("/public/website").catch(() => ({})),
    api<Project[]>("/projects"),
  ]);
  const shared = draft?.sq ?? draft?.en;
  const differs = JSON.stringify(draft ?? null) !== JSON.stringify("sq" in published ? published : null);
  const ordered = [...projects].sort(
    (a, b) =>
      Number(!!b.is_featured) - Number(!!a.is_featured) ||
      (a.featured_order ?? 0) - (b.featured_order ?? 0) ||
      a.code.localeCompare(b.code),
  );

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("website.eyebrow")}
        title={t("website.title")}
        description={t("website.subtitle")}
      />
      <Card>
        <CardHeader>
          <div>
            <CardTitle className="flex items-center gap-2">
              <Globe className="size-4" aria-hidden /> {t("website.homepage")}
              <Badge tone={draft && differs ? "warning" : "success"}>
                {draft && differs ? t("website.unpublished") : t("website.live")}
              </Badge>
            </CardTitle>
            <CardDescription>{t("website.homepageHint")}</CardDescription>
          </div>
          <a
            href={`/${locale}?preview=1`}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-sm font-semibold text-primary hover:underline dark:text-secondary-foreground"
          >
            {t("public.preview")} <ExternalLink className="size-3.5" aria-hidden />
          </a>
        </CardHeader>
        <CardContent>
          <ActionForm action={saveWebsite} submitLabel={t("common.save")}>
            <div className="grid gap-6 md:grid-cols-2">
              {(["sq", "en"] as const).map((lang) => (
                <fieldset key={lang} className="grid content-start gap-3 rounded-xl border border-border p-4">
                  <legend className="px-1 text-sm font-bold">{t(`website.lang.${lang}`)}</legend>
                  {TEXTS.map(([key, max, rows]) => (
                    <Field key={key} label={t(`siteCopy.${key}`)}>
                      {rows === 1 ? (
                        <Input
                          name={`${lang}_${key}`}
                          maxLength={max}
                          defaultValue={draft?.[lang]?.[key] ?? ""}
                        />
                      ) : (
                        <Textarea
                          name={`${lang}_${key}`}
                          maxLength={max}
                          rows={rows}
                          defaultValue={draft?.[lang]?.[key] ?? ""}
                        />
                      )}
                    </Field>
                  ))}
                </fieldset>
              ))}
            </div>
            <fieldset className="grid gap-3 rounded-xl border border-border p-4 md:grid-cols-3">
              <legend className="px-1 text-sm font-bold">{t("website.shared")}</legend>
              {SHARED.map(([key, max, type]) => (
                <Field
                  key={key}
                  label={t(`siteCopy.${key}`)}
                  hint={type === "url" ? t("website.httpsHint") : undefined}
                >
                  <Input
                    name={key}
                    type={type}
                    maxLength={max}
                    pattern={type === "url" ? "https://.*" : undefined}
                    defaultValue={shared?.[key] ?? ""}
                  />
                </Field>
              ))}
              <Field label={t("siteCopy.years_experience")} hint={t("website.yearsHint")}>
                <Input
                  name="years_experience"
                  type="number"
                  min={0}
                  max={200}
                  defaultValue={shared?.years_experience ?? ""}
                />
              </Field>
              <label className="flex items-start gap-2.5 rounded-md border border-border p-3 text-sm">
                <input
                  type="checkbox"
                  name="show_stats"
                  defaultChecked={shared?.show_stats ?? true}
                  className="mt-0.5 size-4 accent-[var(--primary)]"
                />
                <span>
                  <b className="block">{t("siteCopy.show_stats")}</b>
                  <span className="text-xs text-muted-foreground">{t("website.statsHint")}</span>
                </span>
              </label>
            </fieldset>
            <label className="flex items-center gap-2 text-sm font-semibold">
              <input type="checkbox" name="publish" className="size-4 accent-[var(--primary)]" />
              {t("siteCopy.publish")}
            </label>
            <p className="text-[11px] text-muted-foreground">{t("website.draftNote")}</p>
          </ActionForm>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle className="flex items-center gap-2">
              <Star className="size-4" aria-hidden /> {t("website.projects")}
            </CardTitle>
            <CardDescription>{t("website.projectsHint")}</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <Table>
            <THead>
              <Tr>
                <Th>{t("website.project")}</Th>
                <Th>{t("cms.is_published.label")}</Th>
                <Th>{t("cms.is_featured.label")}</Th>
                <Th>{t("cms.featured_order")}</Th>
                <Th />
              </Tr>
            </THead>
            <tbody>
              {ordered.map((p) => (
                <Tr key={p.id}>
                  <Td className="font-semibold">
                    {p.code} · {localized(p.name, locale)}
                  </Td>
                  <Td>
                    <Badge tone={p.is_published === false ? "neutral" : "success"}>
                      {p.is_published === false ? t("cms.draft") : t("cms.published")}
                    </Badge>
                  </Td>
                  <Td>{p.is_featured ? "★" : "—"}</Td>
                  <Td className="tabular">{p.featured_order ?? 0}</Td>
                  <Td>
                    <Link
                      href={`/projects/${p.id}#public`}
                      className="text-sm font-semibold text-primary hover:underline dark:text-secondary-foreground"
                    >
                      {t("website.editProject")}
                    </Link>
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
