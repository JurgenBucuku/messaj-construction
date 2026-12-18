import { ClipboardCheck, FileArchive, PencilLine, RefreshCcw, Send, ShieldCheck } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, PageHeader, StatCard } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { REVIEW_TONE } from "@/components/architecture-editor";
import { Link } from "@/i18n/navigation";
import { CoverageMeters } from "@/components/studio/coverage";
import { api, type StudioSummary } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { formatDateTime, localized } from "@/lib/utils";

export default async function StudioDashboard({ params }: PageProps<"/[locale]/studio">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, me, s] = await Promise.all([getTranslations(), getMe(), api<StudioSummary>("/studio/summary")]);
  const publisher = can(me, "architectural_assets:publish");
  const tc = (k: string) => t(`studio.coverage.${k}` as never);
  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("studio.eyebrow")}
        title={t("studio.dashboard.title")}
        description={t(publisher ? "studio.dashboard.reviewerHint" : "studio.dashboard.hint")}
        actions={
          <>
            {can(me, "architectural_assets:map") && (
              <Link href="/studio/facade" className={buttonVariants()}>
                <PencilLine aria-hidden /> {t("studio.nav.facade")}
              </Link>
            )}
            {me.role !== "SITE_ARCHITECT" && (
              <Link href="/studio/reviews" className={buttonVariants({ variant: "outline" })}>
                <ClipboardCheck aria-hidden /> {t("studio.nav.reviews")}
              </Link>
            )}
          </>
        }
      />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label={t("architecture.status.DRAFT")} value={s.states.DRAFT} icon={PencilLine} />
        <StatCard
          label={t("architecture.status.PENDING_REVIEW")}
          value={s.states.PENDING_REVIEW}
          icon={Send}
          tone="info"
        />
        <StatCard
          label={t("architecture.status.REJECTED")}
          value={s.states.REJECTED}
          icon={RefreshCcw}
          tone="danger"
        />
        <StatCard label={t("architecture.status.PUBLISHED")} value={s.states.PUBLISHED} icon={ShieldCheck} />
        <StatCard
          label={t("studio.dashboard.cad")}
          value={s.cad_sources}
          note={s.realignment ? t("studio.dashboard.realignment", { n: s.realignment }) : undefined}
          icon={FileArchive}
          tone="warning"
        />
      </div>
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>{t("studio.coverage.title")}</CardTitle>
              <CardDescription>{t("studio.coverage.hint")}</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Table label={t("studio.coverage.title")}>
              <THead>
                <tr>
                  <Th>{t("studio.scope.project")}</Th>
                  <Th>{t("studio.coverage.title")}</Th>
                  <Th className="text-right">{t("studio.dashboard.work")}</Th>
                </tr>
              </THead>
              <tbody>
                {s.projects.map((p) => (
                  <Tr key={p.id}>
                    <Td>
                      <Link href={`/studio/facade?project=${p.id}`} className="font-semibold hover:underline">
                        {p.code}
                      </Link>
                      <span className="block text-xs text-muted-foreground">{localized(p.name, locale)}</span>
                    </Td>
                    <Td>
                      <CoverageMeters c={p.coverage} t={tc} />
                    </Td>
                    <Td className="text-right text-xs">
                      <span className="block">{t("studio.dashboard.drafts", { n: p.drafts })}</span>
                      <span className="block">{t("studio.dashboard.pending", { n: p.pending })}</span>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>{t("studio.reviews.title")}</CardTitle>
              <CardDescription>{t("studio.reviews.hint")}</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {s.pending.length === 0 ? (
              <EmptyState icon={ClipboardCheck} title={t("studio.reviews.empty")} />
            ) : (
              <ul className="grid gap-2">
                {s.pending.map((a) => (
                  <li
                    key={a.id}
                    className="flex items-center justify-between gap-3 rounded-lg border border-border p-3"
                  >
                    <div className="min-w-0 text-sm">
                      <Link
                        href={`/studio/reviews/${a.id}`}
                        className="font-semibold break-all hover:underline"
                      >
                        {a.filename}
                      </Link>
                      <span className="block text-xs text-muted-foreground">
                        {a.project_code} · {a.building}
                        {a.floor !== null ? ` · ${t("studio.scope.floor")} ${a.floor}` : ""} ·{" "}
                        {t(`architecture.${a.kind}` as never)} · v{a.version}
                      </span>
                      <span className="block text-xs text-muted-foreground">
                        {a.submitted_by_name} · {a.submitted_at ? formatDateTime(a.submitted_at, locale) : ""}
                      </span>
                    </div>
                    <Badge tone={REVIEW_TONE[a.review_status]}>
                      {t(`architecture.status.${a.review_status}`)}
                    </Badge>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
