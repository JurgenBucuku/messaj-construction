import { ExternalLink, Globe } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { updateProjectPublic } from "@/lib/actions";
import type { Project } from "@/lib/api";
import { can, getMe } from "@/lib/session";

/**
 * Public website content of a project (CMS): publication, featured, availability display,
 * bilingual description, amenities, video and URL slug. Shown only to roles with
 * public:manage; the API enforces the same permission. Prices follow PUBLIC_SHOW_PRICES.
 */
export async function ProjectPublicForm({ project, locale }: { project: Project; locale: string }) {
  const me = await getMe();
  if (!can(me, "public:manage")) return null;
  const t = await getTranslations("cms");
  const am = (lang: string) => (project.amenities?.[lang] ?? []).join("\n");
  const meta = (key: string) => project.public_meta?.[key] ?? "";
  const check = (
    name:
      | "is_published"
      | "is_featured"
      | "public_show_availability"
      | "public_price_total"
      | "public_price_per_m2"
      | "public_map",
  ) => (
    <label className="flex items-start gap-2.5 rounded-md border border-border p-3 text-sm">
      <input
        type="checkbox"
        name={name}
        defaultChecked={project[name] ?? name !== "is_featured"}
        className="mt-0.5 size-4 accent-[var(--primary)]"
      />
      <span>
        <b className="block">{t(`${name}.label`)}</b>
        <span className="text-xs text-muted-foreground">{t(`${name}.hint`)}</span>
      </span>
    </label>
  );

  return (
    <Card id="public" className="scroll-mt-20">
      <CardHeader>
        <div>
          <CardTitle className="flex items-center gap-2">
            <Globe className="size-4" aria-hidden /> {t("title")}
            <Badge tone={project.is_published === false ? "neutral" : "success"}>
              {project.is_published === false ? t("draft") : t("published")}
            </Badge>
          </CardTitle>
          <CardDescription>{t("hint")}</CardDescription>
        </div>
        {project.is_published !== false && project.slug && (
          <a
            href={`/${locale}/residences/${project.slug}`}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-sm font-semibold text-primary hover:underline dark:text-secondary-foreground"
          >
            {t("view")} <ExternalLink className="size-3.5" aria-hidden />
          </a>
        )}
      </CardHeader>
      <CardContent>
        <ActionForm action={updateProjectPublic} submitLabel={t("save")}>
          <input type="hidden" name="id" value={project.id} />
          <div className="grid gap-3 md:grid-cols-3">
            {check("is_published")}
            {check("is_featured")}
            {check("public_show_availability")}
            {check("public_price_total")}
            {check("public_price_per_m2")}
            {check("public_map")}
          </div>
          <div className="grid gap-3 md:grid-cols-4">
            {(["address", "latitude", "longitude", "featured_order"] as const).map((key) => (
              <Field key={key} label={t(key)} className={key === "address" ? "md:col-span-2" : undefined}>
                <Input
                  name={key}
                  type={key === "address" ? "text" : "number"}
                  step={key === "featured_order" ? "1" : "any"}
                  min={key === "featured_order" ? 0 : undefined}
                  defaultValue={project[key] ?? ""}
                />
              </Field>
            ))}
            <Field label={t("construction_status")}>
              <Select name="construction_status" defaultValue={project.status}>
                {["PLANNING", "IN_SALES", "COMPLETED"].map((s) => (
                  <option key={s} value={s}>
                    {t(s)}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <Field label={t("slug")} hint={t("slugHint")} required>
              <Input
                name="slug"
                required
                defaultValue={project.slug ?? project.code.toLowerCase()}
                pattern="[a-z0-9](?:[a-z0-9\-]{0,78}[a-z0-9])?"
                maxLength={80}
              />
            </Field>
            <Field label={t("video")} hint={t("videoHint")}>
              <Input
                name="video_url"
                type="url"
                pattern="https://.*"
                defaultValue={project.video_url ?? ""}
                maxLength={500}
              />
            </Field>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            {(["sq", "en"] as const).map((lang) => (
              <Field key={lang} label={t("description", { lang: lang.toUpperCase() })}>
                <Textarea
                  name={`description_${lang}`}
                  rows={4}
                  maxLength={4000}
                  defaultValue={project.description?.[lang] ?? ""}
                />
              </Field>
            ))}
            {(["sq", "en"] as const).map((lang) => (
              <Field
                key={lang}
                label={t("amenities", { lang: lang.toUpperCase() })}
                hint={t("amenitiesHint")}
              >
                <Textarea name={`amenities_${lang}`} rows={4} defaultValue={am(lang)} />
              </Field>
            ))}
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            {[
              "seo_title_sq",
              "seo_title_en",
              "seo_description_sq",
              "seo_description_en",
              "public_contact",
            ].map((key) => (
              <Field
                key={key}
                label={t(key)}
                className={key === "public_contact" ? "md:col-span-2" : undefined}
              >
                <Input
                  name={key}
                  defaultValue={meta(key)}
                  maxLength={key.includes("description") ? 320 : key === "public_contact" ? 500 : 160}
                />
              </Field>
            ))}
          </div>
          <p className="text-[11px] text-muted-foreground">{t("mediaNote")}</p>
          <p className="text-[11px] text-muted-foreground">{t("pricesNote")}</p>
        </ActionForm>
      </CardContent>
    </Card>
  );
}
