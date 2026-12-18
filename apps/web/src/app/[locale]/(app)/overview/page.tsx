import { AlarmClock, ArrowUpRight, CalendarClock, HandCoins, Landmark, Wallet } from "lucide-react";
import { guardSection } from "@/components/no-access";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CollectionsChart, Ring, StatusBar } from "@/components/charts";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { CoverImage, StatCard } from "@/components/ui/layout";
import { ExportLink } from "@/components/export-link";
import { Link } from "@/i18n/navigation";
import { api, apiOptional, projectCovers, type Dashboard } from "@/lib/api";
import { getMe } from "@/lib/session";
import {
  formatArea,
  formatDate,
  formatEuro,
  formatEuroCompact,
  formatMonth,
  localized,
  niceMax,
  pct,
} from "@/lib/utils";

export default async function OverviewPage({ params, searchParams }: PageProps<"/[locale]/overview">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("overview");
  if (denied) return denied;
  const [me, labels, cards] = await Promise.all([
    getMe(),
    getTranslations(),
    api<{ key: string; value: string; href: string; money: boolean }[]>("/reports/workspace"),
  ]);
  const workspace = (
    <section className="grid gap-5">
      <h1 className="font-display text-3xl">{labels(`roles.${me.role}`)}</h1>
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        {cards.map((card) => (
          <Link
            key={card.key}
            href={card.href}
            className="rounded-xl border border-border bg-card p-4 shadow-card hover:border-primary"
          >
            <span className="block text-sm text-muted-foreground">{labels(`workspace.${card.key}`)}</span>
            <strong className="font-display text-3xl">
              {card.money ? formatEuro(card.value, locale) : card.value}
            </strong>
          </Link>
        ))}
      </div>
    </section>
  );
  if (!me.permissions.includes("finance:dashboard")) return workspace;
  const { project_id: projectId } = await searchParams;
  const projectQuery = typeof projectId === "string" ? `?project_id=${encodeURIComponent(projectId)}` : "";
  const [t, ts, d, covers] = await Promise.all([
    getTranslations("overview"),
    getTranslations("status"),
    apiOptional<Dashboard>(`/reports/dashboard${projectQuery}`),
    projectCovers(),
  ]);
  if (!d) return workspace;
  const money = (value: number | string | null | undefined) => formatEuro(value, locale, false, d.currency);
  const compactMoney = (value: number | string | null | undefined) =>
    formatEuroCompact(value, locale, d.currency);
  const activeProject = d.projects.find((project) => project.project_id === projectId);
  const collectedPct = pct(Number(d.collected_total), Number(d.sales_value));
  const soldUnits = d.by_status.SOLD + d.by_status.CONTRACTED;
  const hour = new Date().getHours();
  const months = d.months.map((m) => ({
    month: m.month,
    label: formatMonth(m.month, locale),
    collected: Number(m.collected),
    due: Number(m.due),
    collectedLabel: money(m.collected),
    dueLabel: money(m.due),
  }));
  const chartMax = niceMax(Math.max(1, ...months.flatMap((m) => [m.collected, m.due])));
  const greeting = hour < 12 ? t("morning") : hour < 18 ? t("afternoon") : t("evening");

  return (
    <div className="bn-enter grid gap-6">
      {!projectId && workspace}
      {/* Hero */}
      <section className="relative overflow-hidden rounded-[22px] bg-nav text-white shadow-card">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src="/media/gpk.webp"
          alt=""
          className="animate-drift absolute inset-0 size-full object-cover opacity-55"
        />
        <div className="absolute inset-0 bg-[linear-gradient(100deg,#07161f_25%,rgb(7_22_31/0.55)_60%,rgb(7_22_31/0.2))]" />
        <div className="bg-blueprint-dark absolute inset-0 opacity-50" />
        <div className="relative grid gap-8 p-6 sm:p-9 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-end">
          <div>
            <p className="text-[11px] font-bold tracking-[0.2em] text-[#8fe9d8] uppercase">{t("eyebrow")}</p>
            <h1 className="font-display mt-2 text-[34px] leading-[1.05] font-medium sm:text-[44px]">
              {greeting}, {me.full_name.split(" ")[0]}.
            </h1>
            <p className="mt-2 max-w-xl text-white/75">
              {t("projectScope")} ?{" "}
              {activeProject ? localized(activeProject.name, locale) : t("authorizedProjects")}
            </p>
            <p className="mt-1 max-w-xl text-white/75">
              {t("heroLine", { units: d.units_total, sold: soldUnits, projects: d.projects.length })}
            </p>
            <div className="mt-7 grid max-w-2xl grid-cols-2 gap-3 sm:grid-cols-3">
              {[
                [t("salesValue"), compactMoney(d.sales_value)],
                [t("stockValue"), compactMoney(d.stock_value)],
                [t("unsoldArea"), formatArea(d.unsold_area, locale)],
              ].map(([label, value]) => (
                <div key={label} className="glass rounded-xl px-4 py-3">
                  <p className="text-[11px] text-white/70">{label}</p>
                  <p className="font-display tabular text-2xl font-semibold">{value}</p>
                </div>
              ))}
            </div>
          </div>
          <div className="glass flex items-center gap-4 rounded-2xl p-4 pr-6">
            <Ring value={collectedPct} label={t("collectedRatio")} />
            <div>
              <p className="text-xs text-white/70">{t("collectedRatio")}</p>
              <p className="font-display tabular text-xl font-semibold">{money(d.collected_total)}</p>
              <p className="text-[11px] text-white/60">
                {t("ofContracted", { total: money(d.sales_value) })}
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* KPIs */}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          icon={HandCoins}
          label={t("collectedMonth")}
          value={money(d.collected_this_month)}
          note={t("dueMonth", { amount: money(d.due_this_month) })}
        />
        <StatCard
          icon={Wallet}
          tone="info"
          label={t("outstanding")}
          value={money(d.outstanding_total)}
          note={t("salesCount", { count: d.sales_count })}
        />
        <StatCard
          icon={AlarmClock}
          tone="danger"
          label={t("overdue")}
          value={money(d.overdue_amount)}
          note={t("overdueCount", { count: d.overdue_count })}
        />
        <StatCard
          icon={CalendarClock}
          tone="warning"
          label={t("reservations")}
          value={d.active_reservations}
          note={t("expiring", { count: d.expiring_reservations })}
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>{t("currentMonth")}</CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {(
              [
                ["bankCollected", d.bank_collected_this_month],
                ["cashCollected", d.cash_collected_this_month],
                ["bankExpected", d.bank_due_this_month],
                ["cashExpected", d.cash_due_this_month],
              ] as const
            ).map(([key, amount]) => (
              <div key={key}>
                <dt className="text-sm text-muted-foreground">{t(key)}</dt>
                <dd className="tabular font-semibold">{money(amount)}</dd>
              </div>
            ))}
          </dl>
        </CardContent>
      </Card>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>{t("cashflow")}</CardTitle>
              <CardDescription>{t("cashflowHint")}</CardDescription>
            </div>
            <Link
              href={me.role === "VIEWER" ? "/reports" : "/collections"}
              className={buttonVariants({ variant: "outline", size: "sm" })}
            >
              {t("openCollections")} <ArrowUpRight aria-hidden />
            </Link>
          </CardHeader>
          <CardContent>
            <CollectionsChart
              data={months}
              max={chartMax}
              ticks={[0, 0.25, 0.5, 0.75, 1].map((k) => ({
                value: chartMax * k,
                label: compactMoney(chartMax * k),
              }))}
              labels={{
                collected: t("collected"),
                due: t("due"),
                aria: t("chartAria"),
                showTable: t("showTable"),
                month: t("month"),
              }}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div>
              <CardTitle>{t("inventory")}</CardTitle>
              <CardDescription>{t("inventoryHint", { total: d.units_total })}</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="grid gap-5">
            <StatusBar counts={d.by_status} />
            <div className="grid gap-2">
              {d.upcoming.length > 0 && (
                <p className="text-[11px] font-bold tracking-[0.12em] text-muted-foreground uppercase">
                  {t("upcoming")}
                </p>
              )}
              <ul className="divide-y divide-border">
                {me.role !== "VIEWER" &&
                  d.upcoming.map((u) => (
                    <li key={`${u.sale_id}-${u.due_date}`}>
                      <Link
                        href={`/sales/${u.sale_id}`}
                        className="flex items-center justify-between gap-3 py-2.5 text-sm hover:text-primary"
                      >
                        <span className="min-w-0">
                          <b className="block truncate">{u.customer_name}</b>
                          <small className="text-muted-foreground">
                            {u.project_code} · {u.unit_code} · {formatDate(u.due_date, locale)}
                          </small>
                        </span>
                        <b className="tabular shrink-0">{money(u.balance)}</b>
                      </Link>
                    </li>
                  ))}
              </ul>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Projects */}
      <div className="flex items-end justify-between gap-3">
        <h2 className="font-display text-2xl font-medium">{t("portfolio")}</h2>
        <ExportLink kind="units" variant="ghost" label="CSV" />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        {d.projects.map((p) => {
          const sold = p.sold + p.contracted;
          return (
            <Link
              key={p.project_id}
              href={`/projects/${p.project_id}`}
              className="group overflow-hidden rounded-lg border border-border bg-card shadow-card transition-all hover:-translate-y-0.5 hover:shadow-xl"
            >
              <div className="relative h-40 overflow-hidden">
                <CoverImage
                  src={covers.get(p.project_id) ?? null}
                  alt=""
                  className="size-full object-cover transition-transform duration-700 group-hover:scale-105"
                />
                <div className="absolute inset-0 bg-[linear-gradient(0deg,rgb(6_22_29/0.85),transparent_60%)]" />
                <div className="absolute right-4 bottom-3 left-4 flex items-end justify-between text-white">
                  <div>
                    <p className="text-[10px] font-bold tracking-[0.16em] text-white/70 uppercase">
                      {p.city}
                    </p>
                    <p className="font-display text-xl font-semibold">{localized(p.name, locale)}</p>
                  </div>
                  <span className="glass rounded-full px-2.5 py-1 text-[11px] font-semibold">
                    {p.completion_label}
                  </span>
                </div>
              </div>
              <div className="grid gap-4 p-4">
                <StatusBar
                  compact
                  counts={{
                    AVAILABLE: p.available,
                    RESERVED: p.reserved,
                    CONTRACTED: p.contracted,
                    SOLD: p.sold,
                    BLOCKED: p.blocked,
                  }}
                />
                <div className="grid grid-cols-3 gap-2 text-center">
                  {[
                    [ts("AVAILABLE"), p.available],
                    [t("soldShort"), `${pct(sold, p.units)}%`],
                    [t("collectedShort"), compactMoney(p.collected)],
                  ].map(([l, v]) => (
                    <div key={String(l)} className="rounded-md bg-muted/70 px-2 py-2">
                      <p className="tabular text-[15px] font-bold">{v}</p>
                      <p className="text-[10.5px] text-muted-foreground">{l}</p>
                    </div>
                  ))}
                </div>
              </div>
            </Link>
          );
        })}
      </div>

      {me.role !== "VIEWER" && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>{t("recentSales")}</CardTitle>
              <CardDescription>{t("recentSalesHint")}</CardDescription>
            </div>
            <Link href="/sales" className={buttonVariants({ variant: "outline", size: "sm" })}>
              <Landmark aria-hidden /> {t("allSales")}
            </Link>
          </CardHeader>
          <CardContent>
            <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
              {d.recent_sales.map((s) => (
                <li key={s.id}>
                  <Link
                    href={`/sales/${s.id}`}
                    className="flex items-center justify-between gap-3 rounded-md border border-border p-3 transition-colors hover:border-primary/40 hover:bg-muted/40"
                  >
                    <span className="min-w-0">
                      <b className="block truncate text-sm">{s.customer_name}</b>
                      <small className="text-muted-foreground">
                        {s.project_code} · {s.unit_code}
                      </small>
                    </span>
                    <span className="grid justify-items-end gap-1">
                      <b className="tabular text-sm">{compactMoney(s.final_price)}</b>
                      <Badge status={s.status}>{ts(s.status)}</Badge>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
