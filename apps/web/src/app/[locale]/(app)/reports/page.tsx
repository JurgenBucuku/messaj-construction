import { FileChartColumn, FileSpreadsheet, FileText, Lock } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { guardSection } from "@/components/no-access";
import { PrintButton } from "@/components/print-button";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FilterForm } from "@/components/ui/filter-form";
import { Field, Input, Select } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { EmptyState, PageHeader } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import {
  api,
  apiOptional,
  type CustomerRow,
  type Project,
  type ReportInfo,
  type ReportResult,
  UNIT_STATUSES,
  UNIT_TYPES,
} from "@/lib/api";
import { cn, formatDate, formatDateTime, formatEuro, formatNumber } from "@/lib/utils";

const FILTERS = [
  "project_id",
  "customer_id",
  "unit_type",
  "unit_status",
  "payment_method",
  "date_from",
  "date_to",
] as const;
const PREVIEW_ROWS = 300;

function cell(v: unknown, type: string | undefined, locale: string) {
  if (v === null || v === undefined || v === "") return "—";
  if (type === "money") return formatEuro(v as string, locale);
  if (type === "number" || type === "area") return formatNumber(v as string, locale, 2);
  if (type === "pct") return `${formatNumber(v as string, locale, 2)}%`;
  if (typeof v === "string" && /^\d{4}-\d{2}-\d{2}(T|$)/.test(v)) return formatDate(v.slice(0, 10), locale);
  return String(v);
}

/** Reports Center (FR-020): role-filtered catalogue, live preview, XLSX / PDF / CSV, print. */
export default async function ReportsPage({ params, searchParams }: PageProps<"/[locale]/reports">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("reports");
  if (denied) return denied;
  const sp = await searchParams;
  const one = (k: string) => (typeof sp[k] === "string" ? (sp[k] as string) : "");
  const [t, catalogue, projects, customers] = await Promise.all([
    getTranslations(),
    api<ReportInfo[]>("/reports/center"),
    api<Project[]>("/projects"),
    apiOptional<CustomerRow[]>("/customers"),
  ]);
  const allowed = catalogue.filter((r) => r.allowed);
  const key = allowed.find((r) => r.key === one("report"))?.key ?? allowed[0]?.key;
  const qs = new URLSearchParams();
  for (const f of FILTERS) if (one(f)) qs.set(f, one(f));
  const report = key ? await apiOptional<ReportResult>(`/reports/center/${key}?${qs}`) : null;
  const exportQs = new URLSearchParams(qs);
  exportQs.set("locale", locale);

  return (
    <div className="bn-enter grid grid-cols-[minmax(0,1fr)] gap-6">
      <PageHeader
        eyebrow={t("reports.eyebrow")}
        title={t("reports.title")}
        description={t("reports.subtitle")}
        actions={
          report && (
            <>
              <a
                href={`/api/reports/${report.key}/xlsx?${exportQs}`}
                download
                className={buttonVariants({ variant: "outline", size: "sm" })}
              >
                <FileSpreadsheet aria-hidden /> {t("reports.xlsx")}
              </a>
              <a
                href={`/api/reports/${report.key}/pdf?${exportQs}`}
                download
                className={buttonVariants({ variant: "outline", size: "sm" })}
              >
                <FileText aria-hidden /> {t("reports.pdf")}
              </a>
              <a
                href={`/api/reports/${report.key}/csv?${exportQs}`}
                download
                className={buttonVariants({ variant: "ghost", size: "sm" })}
              >
                CSV
              </a>
              <PrintButton label={t("reports.print")} />
            </>
          )
        }
      />

      <div className="grid gap-5 xl:grid-cols-[260px_minmax(0,1fr)]">
        <nav aria-label={t("reports.catalogue")} className="no-print grid content-start gap-1">
          {catalogue.map((r) =>
            r.allowed ? (
              <Link
                key={r.key}
                href={`/reports?report=${r.key}${qs.size ? `&${qs}` : ""}`}
                aria-current={r.key === key ? "page" : undefined}
                className={cn(
                  "flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium",
                  r.key === key ? "bg-primary text-primary-foreground" : "hover:bg-muted",
                )}
              >
                <FileChartColumn className="size-4 shrink-0" aria-hidden /> {r.title}
              </Link>
            ) : (
              <span
                key={r.key}
                className="flex items-center gap-2 rounded-md px-3 py-2 text-sm text-muted-foreground opacity-60"
                title={t("reports.notAllowed")}
              >
                <Lock className="size-4 shrink-0" aria-hidden /> {r.title}
              </span>
            ),
          )}
        </nav>

        <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] content-start gap-5">
          <Card className="no-print">
            <CardContent className="pt-5">
              <FilterForm action={`/${locale}/reports`}>
                <input type="hidden" name="report" value={key ?? ""} />
                <Field label={t("inventory.project")}>
                  <Lookup
                    name="project_id"
                    defaultValue={one("project_id")}
                    className="min-w-40"
                    emptyOption={t("common.all")}
                    options={projects.map((p) => ({ value: p.id, label: p.code }))}
                  />
                </Field>
                {customers && (
                  <Field label={t("common.customer")} className="min-w-48">
                    <Lookup
                      name="customer_id"
                      defaultValue={one("customer_id")}
                      emptyOption={t("common.all")}
                      options={customers.map((c) => ({ value: c.id, label: c.display_name }))}
                    />
                  </Field>
                )}
                <Field label={t("plan.unitType")}>
                  <Select name="unit_type" defaultValue={one("unit_type")}>
                    <option value="">{t("common.all")}</option>
                    {UNIT_TYPES.map((u) => (
                      <option key={u} value={u}>
                        {t(`unitType.${u}`)}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label={t("inventory.status")}>
                  <Select name="unit_status" defaultValue={one("unit_status")}>
                    <option value="">{t("common.all")}</option>
                    {UNIT_STATUSES.map((u) => (
                      <option key={u} value={u}>
                        {t(`status.${u}`)}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label={t("sales.method")}>
                  <Select name="payment_method" defaultValue={one("payment_method")}>
                    <option value="">{t("common.all")}</option>
                    <option value="BANK">{t("payment.BANK")}</option>
                    <option value="CASH">{t("payment.CASH")}</option>
                    <option value="CLEARING">{t("payment.CLEARING")}</option>
                  </Select>
                </Field>
                <Field label={t("reports.from")}>
                  <Input name="date_from" type="date" defaultValue={one("date_from")} />
                </Field>
                <Field label={t("reports.to")}>
                  <Input name="date_to" type="date" defaultValue={one("date_to")} />
                </Field>
                <button type="submit" className={buttonVariants({ size: "sm" })}>
                  {t("reports.apply")}
                </button>
                {qs.size > 0 && (
                  <Link
                    href={`/reports?report=${key}`}
                    className={buttonVariants({ variant: "ghost", size: "sm" })}
                  >
                    {t("common.clear")}
                  </Link>
                )}
              </FilterForm>
            </CardContent>
          </Card>

          {!report ? (
            <EmptyState icon={FileChartColumn} title={t("reports.none")} />
          ) : (
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>{report.title}</CardTitle>
                  <CardDescription>
                    {t("reports.generated", {
                      at: formatDateTime(report.generated_at, locale),
                      count: report.count,
                    })}
                    {report.count > PREVIEW_ROWS && ` · ${t("reports.previewLimit", { n: PREVIEW_ROWS })}`}
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent>
                {report.rows.length === 0 ? (
                  <EmptyState title={t("reports.noRows")} />
                ) : (
                  <Table label={report.title}>
                    <THead>
                      <tr>
                        {report.columns.map((c) => (
                          <Th
                            key={c.key}
                            className={cn(
                              ["money", "number", "area", "pct"].includes(c.type ?? "") && "text-right",
                            )}
                          >
                            {c.label}
                          </Th>
                        ))}
                      </tr>
                    </THead>
                    <tbody>
                      {report.rows.slice(0, PREVIEW_ROWS).map((row, i) => (
                        <Tr key={i}>
                          {report.columns.map((c) => (
                            <Td
                              key={c.key}
                              numeric={["money", "number", "area", "pct"].includes(c.type ?? "")}
                              className={
                                ["money", "number", "area", "pct"].includes(c.type ?? "")
                                  ? "whitespace-nowrap"
                                  : "min-w-24 whitespace-normal"
                              }
                            >
                              {cell(row[c.key], c.type, locale)}
                            </Td>
                          ))}
                        </Tr>
                      ))}
                      {report.totals && (
                        <tr className="border-t-2 border-border font-bold">
                          {report.columns.map((c, i) => (
                            <Td
                              key={c.key}
                              numeric={["money", "number", "area", "pct"].includes(c.type ?? "")}
                              className="whitespace-nowrap"
                            >
                              {i === 0 && report.totals?.[c.key] === undefined
                                ? t("reports.total")
                                : report.totals?.[c.key] !== undefined
                                  ? cell(report.totals[c.key], c.type, locale)
                                  : ""}
                            </Td>
                          ))}
                        </tr>
                      )}
                    </tbody>
                  </Table>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
