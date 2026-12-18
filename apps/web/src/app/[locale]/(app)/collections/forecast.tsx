import { AlarmClock, Banknote, Handshake, Landmark, Wallet } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FilterForm } from "@/components/ui/filter-form";
import { Field, Input } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { LinkTabs, StatCard } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { api, type Forecast, type Project } from "@/lib/api";
import { formatDate, formatEuro, formatEuroCompact, formatMonth, niceMax } from "@/lib/utils";

const PERIODS = ["current_month", "next_month", "next_3_months", "custom"] as const;
const SERIES = [
  { key: "planned_bank", color: "var(--series-1)" },
  { key: "planned_cash", color: "var(--series-2)" },
  { key: "planned_clearing", color: "var(--status-clearing)" },
] as const;

/**
 * Expected collections by method (FR-018). Clearing compensation is shown separately and
 * is never counted as cash or bank collection. Planned = schedule; actual = receipts.
 */
export async function ForecastView({
  locale,
  period,
  from,
  to,
  project,
}: {
  locale: string;
  period: string;
  from: string;
  to: string;
  project: string;
}) {
  const p = (PERIODS as readonly string[]).includes(period) ? period : "current_month";
  const qs = new URLSearchParams({ period: p });
  if (p === "custom" && from) qs.set("date_from", from);
  if (p === "custom" && to) qs.set("date_to", to);
  if (project) qs.set("project_id", project);
  const [t, f, projects] = await Promise.all([
    getTranslations(),
    api<Forecast>(`/reports/collections-forecast?${qs}`),
    api<Project[]>("/projects"),
  ]);
  const S = f.summary;
  const max = niceMax(
    Math.max(
      ...f.months.map((m) => Number(m.planned_bank) + Number(m.planned_cash) + Number(m.planned_clearing)),
      1,
    ),
  );
  const W = 640;
  const H = 200;
  const band = (W - 70) / Math.max(1, f.months.length);
  const barW = Math.min(48, band * 0.55);
  const y = (v: number) => 10 + (H - 40) * (1 - v / max);

  return (
    <div className="grid gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <LinkTabs
          label={t("forecast.period")}
          active={p}
          tabs={PERIODS.filter((x) => x !== "custom").map((x) => ({
            key: x,
            label: t(`forecast.periods.${x}`),
            href: `/collections?tab=forecast&period=${x}${project ? `&project=${project}` : ""}`,
          }))}
        />
        <FilterForm action={`/${locale}/collections`}>
          <input type="hidden" name="tab" value="forecast" />
          <input type="hidden" name="period" value="custom" />
          <Field label={t("inventory.project")}>
            <Lookup
              name="project"
              defaultValue={project}
              className="min-w-40"
              emptyOption={t("common.all")}
              options={projects.map((pr) => ({ value: pr.id, label: pr.code }))}
            />
          </Field>
          <Field label={t("reports.from")}>
            <Input name="from" type="date" defaultValue={from || f.date_from} />
          </Field>
          <Field label={t("reports.to")}>
            <Input name="to" type="date" defaultValue={to || f.date_to} />
          </Field>
          <button
            type="submit"
            className="h-10 rounded-md bg-primary px-4 text-sm font-semibold text-primary-foreground"
          >
            {t("reports.apply")}
          </button>
        </FilterForm>
      </div>
      <p className="text-xs text-muted-foreground">
        {formatDate(f.date_from, locale)} – {formatDate(f.date_to, locale)}
      </p>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          icon={Wallet}
          label={t("forecast.expectedTotal")}
          value={formatEuro(S.expected_total, locale)}
          note={`${t("forecast.remaining")}: ${formatEuro(S.remaining_expected, locale)}`}
        />
        <StatCard
          icon={Landmark}
          tone="info"
          label={t("forecast.expectedBank")}
          value={formatEuro(S.expected_bank, locale)}
          note={`${t("forecast.actual")}: ${formatEuro(S.actual_bank, locale)} · ${t("forecast.remaining")}: ${formatEuro(S.remaining_bank, locale)}`}
        />
        <StatCard
          icon={Banknote}
          tone="warning"
          label={t("forecast.expectedCash")}
          value={formatEuro(S.expected_cash, locale)}
          note={`${t("forecast.actual")}: ${formatEuro(S.actual_cash, locale)} · ${t("forecast.remaining")}: ${formatEuro(S.remaining_cash, locale)}`}
        />
        <StatCard
          icon={Handshake}
          tone="brand"
          label={t("forecast.expectedClearing")}
          value={formatEuro(S.expected_clearing, locale)}
          note={`${t("forecast.compensated")}: ${formatEuro(S.clearing_compensated, locale)}`}
        />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <StatCard
          icon={AlarmClock}
          tone="danger"
          label={t("collections.overdue")}
          value={formatEuro(S.overdue_amount, locale)}
          note={t("collections.items", { count: S.overdue_count })}
        />
        <StatCard
          icon={Wallet}
          label={t("forecast.actualTotal")}
          value={formatEuro(S.actual_total, locale)}
          note={t("forecast.clearingExcluded")}
        />
      </div>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>{t("forecast.byMonth")}</CardTitle>
            <CardDescription>{t("forecast.byMonthHint")}</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="grid gap-4">
          <div className="flex flex-wrap gap-4 text-xs">
            {SERIES.map((s) => (
              <span key={s.key} className="inline-flex items-center gap-2 font-medium text-muted-foreground">
                <span className="size-2.5 rounded-sm" style={{ background: s.color }} aria-hidden />
                {t(`forecast.series.${s.key}`)}
              </span>
            ))}
          </div>
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={t("forecast.byMonth")}>
            {[0, 0.5, 1].map((k) => (
              <g key={k}>
                <line x1={64} x2={W} y1={y(max * k)} y2={y(max * k)} stroke="var(--border)" />
                <text
                  x={58}
                  y={y(max * k) + 4}
                  textAnchor="end"
                  className="fill-muted-foreground text-[10px]"
                >
                  {formatEuroCompact(max * k, locale)}
                </text>
              </g>
            ))}
            {f.months.map((m, i) => {
              let acc = 0;
              const cx = 70 + band * i + band / 2;
              return (
                <g key={m.month}>
                  {SERIES.map((s) => {
                    const v = Number(m[s.key]);
                    const top = y(acc + v);
                    const h = y(acc) - top;
                    acc += v;
                    return v > 0 ? (
                      <rect
                        key={s.key}
                        x={cx - barW / 2}
                        y={top}
                        width={barW}
                        height={h}
                        fill={s.color}
                        rx={2}
                      >
                        <title>{`${t(`forecast.series.${s.key}`)}: ${formatEuro(v, locale)}`}</title>
                      </rect>
                    ) : null;
                  })}
                  <text x={cx} y={H - 12} textAnchor="middle" className="fill-muted-foreground text-[10px]">
                    {formatMonth(m.month, locale)}
                  </text>
                </g>
              );
            })}
          </svg>
          <Table label={t("forecast.byMonth")}>
            <THead>
              <tr>
                <Th>{t("forecast.month")}</Th>
                <Th className="text-right">{t("forecast.series.planned_bank")}</Th>
                <Th className="text-right">{t("forecast.series.planned_cash")}</Th>
                <Th className="text-right">{t("forecast.series.planned_clearing")}</Th>
                <Th className="text-right">{t("forecast.actualBank")}</Th>
                <Th className="text-right">{t("forecast.actualCash")}</Th>
                <Th className="text-right">{t("forecast.remaining")}</Th>
              </tr>
            </THead>
            <tbody>
              {f.months.map((m) => (
                <Tr key={m.month}>
                  <Td>{m.month}</Td>
                  <Td numeric>{formatEuro(m.planned_bank, locale)}</Td>
                  <Td numeric>{formatEuro(m.planned_cash, locale)}</Td>
                  <Td numeric>{formatEuro(m.planned_clearing, locale)}</Td>
                  <Td numeric>{formatEuro(m.actual_bank, locale)}</Td>
                  <Td numeric>{formatEuro(m.actual_cash, locale)}</Td>
                  <Td numeric className="font-bold">
                    {formatEuro(m.remaining, locale)}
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
