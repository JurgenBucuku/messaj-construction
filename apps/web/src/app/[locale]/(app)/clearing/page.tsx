import { Handshake, Plus } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { guardSection } from "@/components/no-access";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { FilterForm } from "@/components/ui/filter-form";
import { Field, Input, Select } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { EmptyState, PageHeader, StatCard } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import { api, CLEARING_STATUSES, type ClearingRow, type Project } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { formatDate, formatEuro, localized } from "@/lib/utils";

/** Clearing agreements (FR-025): units exchanged for works, materials or services. */
export default async function ClearingPage({ params, searchParams }: PageProps<"/[locale]/clearing">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("clearing");
  if (denied) return denied;
  const sp = await searchParams;
  const one = (k: string) => (typeof sp[k] === "string" ? (sp[k] as string) : "");
  const qs = new URLSearchParams();
  if (one("status")) qs.set("status_filter", one("status"));
  if (one("project")) qs.set("project_id", one("project"));
  if (one("q")) qs.set("q", one("q"));
  const [t, me, rows, projects] = await Promise.all([
    getTranslations(),
    getMe(),
    api<ClearingRow[]>(`/clearing-agreements?${qs}`),
    api<Project[]>("/projects"),
  ]);
  const sum = (k: keyof ClearingRow["totals"]) =>
    rows.filter((r) => r.status !== "CANCELLED").reduce((a, r) => a + Number(r.totals[k]), 0);

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("clearing.eyebrow")}
        title={t("clearing.title")}
        description={t("clearing.subtitle")}
        actions={
          can(me, "clearing:write") && (
            <Link href="/clearing/new" className={buttonVariants({ size: "sm" })}>
              <Plus aria-hidden /> {t("clearing.new")}
            </Link>
          )
        }
      />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          icon={Handshake}
          label={t("clearing.propertyValue")}
          value={formatEuro(sum("property_value"), locale)}
        />
        <StatCard
          icon={Handshake}
          tone="info"
          label={t("clearing.compensationValue")}
          value={formatEuro(sum("compensation_value"), locale)}
        />
        <StatCard
          icon={Handshake}
          tone="brand"
          label={t("clearing.compensationSettled")}
          value={formatEuro(sum("compensation_settled"), locale)}
        />
        <StatCard
          icon={Handshake}
          tone="warning"
          label={t("clearing.compensationRemaining")}
          value={formatEuro(sum("compensation_remaining"), locale)}
        />
      </div>
      <Card>
        <CardContent className="pt-5">
          <FilterForm action={`/${locale}/clearing`}>
            <Field label={t("common.search")} className="min-w-56 flex-1">
              <Input
                name="q"
                type="search"
                defaultValue={one("q")}
                placeholder={t("clearing.searchPlaceholder")}
              />
            </Field>
            <Field label={t("inventory.project")}>
              <Lookup
                name="project"
                defaultValue={one("project")}
                className="min-w-40"
                emptyOption={t("common.all")}
                options={projects.map((p) => ({
                  value: p.id,
                  label: p.code,
                  description: localized(p.name, locale),
                }))}
              />
            </Field>
            <Field label={t("common.status")}>
              <Select name="status" defaultValue={one("status")}>
                <option value="">{t("common.all")}</option>
                {CLEARING_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {t(`status.${s}`)}
                  </option>
                ))}
              </Select>
            </Field>
          </FilterForm>
        </CardContent>
      </Card>
      {rows.length === 0 ? (
        <EmptyState icon={Handshake} title={t("clearing.empty")} description={t("clearing.emptyHint")} />
      ) : (
        <Table label={t("clearing.title")}>
          <THead>
            <tr>
              <Th>{t("clearing.number")}</Th>
              <Th>{t("clearing.partner")}</Th>
              <Th>{t("inventory.project")}</Th>
              <Th className="text-right">{t("clearing.propertyValue")}</Th>
              <Th className="text-right">{t("clearing.compensationValue")}</Th>
              <Th className="text-right">{t("clearing.difference")}</Th>
              <Th className="text-right">{t("clearing.compensationRemaining")}</Th>
              <Th>{t("common.status")}</Th>
            </tr>
          </THead>
          <tbody>
            {rows.map((r) => (
              <Tr key={r.id}>
                <Td>
                  <Link href={`/clearing/${r.id}`} className="font-bold hover:text-primary">
                    {r.number}
                  </Link>
                  <span className="block text-[11px] text-muted-foreground">
                    {formatDate(r.agreement_date, locale)} ·{" "}
                    {t("clearing.unitsCount", { count: r.units_count })}
                  </span>
                </Td>
                <Td>
                  {r.partner_name}
                  {r.partner_tax_id && (
                    <span className="block text-[11px] text-muted-foreground">{r.partner_tax_id}</span>
                  )}
                </Td>
                <Td>{r.project_code}</Td>
                <Td numeric>{formatEuro(r.totals.property_value, locale)}</Td>
                <Td numeric>{formatEuro(r.totals.compensation_value, locale)}</Td>
                <Td numeric className={Number(r.totals.difference) < 0 ? "text-destructive" : ""}>
                  {formatEuro(r.totals.difference, locale)}
                </Td>
                <Td numeric>{formatEuro(r.totals.compensation_remaining, locale)}</Td>
                <Td>
                  <Badge status={r.status}>{t(`status.${r.status}`)}</Badge>
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
