import { Building2 } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CoverageMeters } from "@/components/studio/coverage";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/layout";
import { Link } from "@/i18n/navigation";
import { api, type StudioSummary } from "@/lib/api";
import { localized } from "@/lib/utils";

export default async function StudioProjects({ params }: PageProps<"/[locale]/studio/projects">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, s] = await Promise.all([getTranslations(), api<StudioSummary>("/studio/summary")]);
  const tc = (k: string) => t(`studio.coverage.${k}` as never);
  const links = [
    ["facade", "/studio/facade"],
    ["floor", "/studio/floor-plans"],
    ["apartments", "/studio/apartments"],
    ["technical", "/studio/technical"],
    ["versions", "/studio/versions"],
  ] as const;
  return (
    <div className="bn-enter grid gap-5">
      <PageHeader
        eyebrow={t("studio.eyebrow")}
        title={t("studio.nav.projects")}
        description={t("studio.projects.hint")}
      />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {s.projects.map((p) => (
          <Card key={p.id} data-project={p.code}>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Building2 className="size-4" aria-hidden /> {p.code} · {localized(p.name, locale)}
              </CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4">
              <CoverageMeters c={p.coverage} t={tc} />
              <p className="text-xs text-muted-foreground">
                {t("studio.dashboard.drafts", { n: p.drafts })} ·{" "}
                {t("studio.dashboard.pending", { n: p.pending })}
              </p>
              <div className="flex flex-wrap gap-x-3 gap-y-1 text-sm">
                {links.map(([k, href]) => (
                  <Link
                    key={k}
                    href={`${href}?project=${p.id}`}
                    className="font-semibold text-primary hover:underline"
                  >
                    {t(`studio.nav.${k}`)}
                  </Link>
                ))}
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
